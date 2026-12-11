# -*- coding: utf-8 -*-
"""
외부 공개용 무료 사주 리포트 생성기 (기본 모드: API 키 불필요)

- engine.py가 계산한 만세력(원국·오행·십성·12운성·대운·세운·합충)만을 근거로
  결혼/신년/기질 세 가지 리포트를 상담 에디토리얼 문체의 장문으로 생성한다.
- 어떤 문장도 계산되지 않은 간지·수치를 만들어 넣지 않는다.
- 모든 문장은 chart의 실제 값에서 파생되며, 같은 입력에는 항상 같은 글이 나온다.
- GEMINI_API_KEY가 있으면 Gemini가 계산값 전체를 근거로 챕터를 장문으로 다시 쓰고,
  실패한 챕터는 이 파일의 기본 문장으로 자동 폴백한다.
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import engine

TOPICS = {
    "marriage": {
        "title": "결혼 시기 · 배우자 사주",
        "short": "결혼 · 배우자",
        "icon": "💍",
        "kicker": "인연의 지도",
        "desc": "배우자궁과 인연의 별, 대운·세운으로 읽는 결혼의 때와 어울리는 사람",
    },
    "newyear": {
        "title": "2027 신년운세",
        "short": "2027 신년운세",
        "icon": "🐍",
        "kicker": "한 해의 흐름",
        "desc": "2027 丁未년의 총운과 재물·직업·연애, 열두 달의 흐름과 고비",
    },
    "nature": {
        "title": "나의 기질 · 타고난 성향",
        "short": "기질 · 성향",
        "icon": "🌿",
        "kicker": "나라는 사람",
        "desc": "일간과 오행의 균형, 강한 십성과 부족한 기운, 나를 살리는 환경",
    },
}

GENDER_LABEL = {"F": "여성", "M": "남성"}

# ---------------------------------------------------------------------------
# 1. 해석용 어휘 사전 (계산값을 사람의 언어로 옮기는 표)
# ---------------------------------------------------------------------------

STEM_META = {
    "甲": {"read": "갑목(큰 나무)", "image": "하늘로 곧게 뻗는 큰 나무",
           "core": "원칙과 방향", "light": "한번 세운 목표를 향해 길을 내는 추진력이 또렷합니다. 앞에 서서 기준을 제시하는 자리가 익숙하고, 남이 정해 준 길보다 스스로 그은 선을 믿습니다.",
           "shadow": "유연하게 휘는 대신 부러질 때가 있습니다. 옳고 그름을 먼저 따지다 보면 상대의 사정을 놓치고, 이미 내린 결정을 되돌리기 어려워합니다."},
    "乙": {"read": "을목(풀·덩굴)", "image": "바위틈에서도 자리를 찾는 덩굴과 풀",
           "core": "적응과 생존", "light": "상황을 읽는 감각이 빠르고, 부드럽게 파고들어 결국 원하는 자리에 닿습니다. 강하게 밀어붙이기보다 관계의 결을 타고 움직이는 사람입니다.",
           "shadow": "주변의 분위기에 몸이 먼저 반응합니다. 싫은 말도 웃으며 넘기다 속으로 삭이고, 중심을 잡아 주는 사람이 없으면 방향이 흔들립니다."},
    "丙": {"read": "병화(태양)", "image": "가림 없이 세상을 비추는 태양",
           "core": "표현과 온기", "light": "감정과 생각이 얼굴에 그대로 드러나 사람들이 믿고 따릅니다. 분위기를 밝히는 힘이 있어 처음 만난 자리에서도 존재감이 남습니다.",
           "shadow": "빠르게 타오르는 만큼 식는 속도도 빠릅니다. 화가 났다가 금방 풀리지만 그 사이에 한 말이 오래 남고, 안으로 삭히는 일을 잘 못합니다."},
    "丁": {"read": "정화(등불·촛불)", "image": "어둠 속에서 한 점을 밝히는 등불",
           "core": "집중과 배려", "light": "좁고 깊게 파고드는 집중력이 있습니다. 말수는 적어도 상대의 필요를 먼저 알아채고, 조용히 오래 곁을 지키는 쪽입니다.",
           "shadow": "생각이 많아 혼자 끌어안습니다. 겉으로는 담담한데 안에서는 이미 여러 번 상처받았고, 그 사실을 상대는 늦게 압니다."},
    "戊": {"read": "무토(큰 산)", "image": "쉽게 움직이지 않는 큰 산",
           "core": "신뢰와 중심", "light": "무게가 있어 사람들이 기대게 됩니다. 급한 일에도 흔들리지 않고, 맡은 일을 끝까지 지고 가는 힘이 있습니다.",
           "shadow": "한번 굳으면 바꾸기 어렵습니다. 변화가 필요할 때도 익숙한 방식을 붙들고, 속 이야기를 꺼내기까지 시간이 오래 걸립니다."},
    "己": {"read": "기토(밭·대지)", "image": "씨를 받아 키워 내는 기름진 땅",
           "core": "실무와 돌봄", "light": "현실을 꼼꼼히 챙기는 감각이 있습니다. 눈에 띄지 않게 사람과 일을 받아 내고, 살림과 업무의 자잘한 부분을 놓치지 않습니다.",
           "shadow": "겉으로는 맞춰 주면서 속으로는 이해득실을 세고 있습니다. 손해를 보면서도 말하지 않다가 어느 순간 선을 긋습니다."},
    "庚": {"read": "경금(원석·도끼)", "image": "아직 다듬어지지 않은 단단한 원석",
           "core": "결단과 실행", "light": "옳고 그름이 분명하고 결단이 빠릅니다. 미루지 않고 정면으로 부딪혀 일을 매듭짓는 힘이 있습니다.",
           "shadow": "표현이 칼처럼 곧습니다. 잘못을 지적할 때 상대의 체면을 계산하지 않아, 옳은 말로 사람을 잃는 일이 생깁니다."},
    "辛": {"read": "신금(보석·칼날)", "image": "세공을 거친 보석과 예리한 칼날",
           "core": "정밀과 심미", "light": "기준이 높고 마무리가 깔끔합니다. 작은 결점을 알아보는 눈이 있어 품질과 디테일에서 남보다 앞섭니다.",
           "shadow": "자존심이 강해 스스로를 가장 혹독하게 평가합니다. 완벽하지 않으면 시작하지 못하거나, 사소한 일에 마음이 오래 걸립니다."},
    "壬": {"read": "임수(바다)", "image": "넓게 흐르는 바다",
           "core": "포용과 흐름", "light": "스케일이 크고 두뇌가 빠릅니다. 흐름을 읽고 사람과 정보를 연결하는 감각이 있어, 판이 바뀔 때 오히려 기회를 잡습니다.",
           "shadow": "생각이 넓은 만큼 결정이 늦습니다. 여러 가능성을 붙들고 있다가 때를 놓치고, 겉은 유연해도 속은 쉽게 정하지 못합니다."},
    "癸": {"read": "계수(이슬·샘물)", "image": "땅에 스며드는 이슬과 샘물",
           "core": "직관과 섬세", "light": "상대의 마음을 읽는 감수성이 예민합니다. 조용히 파고들어 남이 놓친 것을 알아채고, 말보다 눈치로 먼저 압니다.",
           "shadow": "일어나지 않은 일을 미리 걱정합니다. 에너지가 얇아 사람이 많은 자리에서 쉽게 지치고, 감정의 파동이 오래 갑니다."},
}

BRANCH_META = {
    "子": {"read": "자수", "image": "한겨울 밤의 깊은 물",
           "palace": "속마음을 잘 드러내지 않고, 가까워지는 데 시간이 걸리는 사람이 앉습니다. 대신 한번 마음을 열면 매우 깊고, 말보다 분위기로 통하는 관계를 원합니다."},
    "丑": {"read": "축토", "image": "겨울 끝의 얼어 있는 땅",
           "palace": "무뚝뚝하지만 책임감이 강한 사람이 앉습니다. 표현이 느린 대신 약속을 지키고, 함께 살수록 신뢰가 두꺼워지는 결입니다."},
    "寅": {"read": "인목", "image": "이른 봄에 힘차게 올라오는 나무",
           "palace": "자기 세계가 또렷하고 앞으로 나아가려는 사람이 앉습니다. 관계보다 목표가 앞설 때가 있지만, 그 추진력이 가정의 방향을 만들어 줍니다."},
    "卯": {"read": "묘목", "image": "봄볕에 부드럽게 피어나는 풀과 꽃",
           "palace": "섬세하고 다정한 사람이 앉습니다. 표정과 말투의 결이 부드럽고, 관계의 온도를 세심하게 살피는 쪽입니다. 대신 상처도 곱게 오래 남습니다."},
    "辰": {"read": "진토", "image": "봄 끝의 젖은 땅",
           "palace": "포용력이 있으면서 현실 감각이 있는 사람이 앉습니다. 겉으로는 시원시원한데 속으로는 계산이 서 있고, 집안의 살림과 사람 사이를 실질적으로 챙깁니다."},
    "巳": {"read": "사화", "image": "초여름의 뜨거운 불",
           "palace": "열정이 분명하고 표현이 시원한 사람이 앉습니다. 좋고 싫음이 드러나며, 관계에서도 먼저 다가가고 먼저 말하는 쪽입니다. 자존심이 세서 서운함을 말로 꺼내는 데 시간이 걸립니다."},
    "午": {"read": "오화", "image": "한여름 정오의 태양",
           "palace": "화끈하고 직진하는 사람이 앉습니다. 감정이 크게 오르내리지만 뒤끝이 길지 않고, 함께 있으면 생활에 활기가 돕니다. 말의 속도가 빨라 오해가 생기기 쉽습니다."},
    "未": {"read": "미토", "image": "늦여름의 마른 땅",
           "palace": "정이 많고 배려가 깊은 사람이 앉습니다. 남을 먼저 챙기다 자기 몫을 미루고, 속으로 앓는 일이 많습니다. 관계가 오래 갈수록 진가가 드러납니다."},
    "申": {"read": "신금", "image": "초가을의 단단한 쇠",
           "palace": "실용적이고 머리 회전이 빠른 사람이 앉습니다. 유머와 요령이 있어 관계가 지루하지 않고, 생활의 문제를 현실적으로 해결하는 쪽입니다."},
    "酉": {"read": "유금", "image": "가을의 맑은 보석",
           "palace": "깔끔하고 기준이 분명한 사람이 앉습니다. 미적 감각과 정돈된 생활을 좋아하고, 예민한 만큼 사소한 어긋남을 잘 알아챕니다."},
    "戌": {"read": "술토", "image": "늦가을의 마른 언덕",
           "palace": "의리와 책임을 중시하는 사람이 앉습니다. 한번 정한 관계를 쉽게 저버리지 않지만 고집이 세고, 감정 표현보다 행동으로 마음을 보여 줍니다."},
    "亥": {"read": "해수", "image": "초겨울의 넉넉한 물",
           "palace": "속이 깊고 포용력이 있는 사람이 앉습니다. 상대를 크게 받아 주지만 자기 감정은 잘 드러내지 않아, 말해 주지 않으면 알기 어렵습니다."},
}

ELEM_META = {
    "木": {"kw": "성장", "verb": "키우고 뻗는", "color": "청록·초록", "season": "봄",
           "place": "숲·공원·서점·배움의 자리", "act": "새로 시작하기, 계획 세우기, 긴 산책",
           "taste": "신맛", "body": "간과 눈", "shape": "긴 직선"},
    "火": {"kw": "표현", "verb": "드러내고 밝히는", "color": "붉은색·주황", "season": "여름",
           "place": "햇빛 드는 창가·무대·사람 많은 카페", "act": "사람 만나기, 발표하기, 땀 흘리는 운동",
           "taste": "쓴맛", "body": "심장과 혈액", "shape": "뾰족한 삼각"},
    "土": {"kw": "안정", "verb": "담고 중재하는", "color": "황토·베이지", "season": "환절기",
           "place": "집·부엌·흙길·조용한 방", "act": "정리정돈, 저축, 규칙적인 식사",
           "taste": "단맛", "body": "위와 소화기", "shape": "네모"},
    "金": {"kw": "결단", "verb": "베고 정리하는", "color": "흰색·은색", "season": "가을",
           "place": "정돈된 사무실·도심·금속이 닿는 자리", "act": "마감하기, 버리기, 근력 운동",
           "taste": "매운맛", "body": "폐와 피부", "shape": "둥근 원"},
    "水": {"kw": "지혜", "verb": "흐르고 스며드는", "color": "검정·남색", "season": "겨울",
           "place": "물가·밤의 방·조용한 서재", "act": "충분한 수면, 기록하기, 이동하기",
           "taste": "짠맛", "body": "신장과 방광", "shape": "물결선"},
}

TEN_GOD_META = {
    "비견": {"short": "나와 같은 기운", "work": "동료와 어깨를 나란히 하는 자리, 독립", "love": "친구처럼 대등한 관계"},
    "겁재": {"short": "경쟁과 추진", "work": "경쟁 속에서 실력을 증명하는 자리", "love": "주도권을 주고받는 긴장"},
    "식신": {"short": "편안한 표현과 재주", "work": "내 손으로 만들어 내는 일, 먹고사는 재주", "love": "편안하게 돌보고 함께 먹는 관계"},
    "상관": {"short": "재능과 비판", "work": "기획·발표·콘텐츠처럼 재능을 드러내는 일", "love": "표현이 앞서 말로 상처를 주기 쉬운 관계"},
    "편재": {"short": "활동적인 돈과 기회", "work": "영업·사업·투자처럼 판을 키우는 일", "love": "설레는 만남이 잦은 관계"},
    "정재": {"short": "꾸준한 수입과 관리", "work": "관리·회계·운영처럼 쌓아 가는 일", "love": "생활을 함께 꾸리는 안정된 관계"},
    "편관": {"short": "압박과 돌파", "work": "책임이 무겁고 강한 추진이 필요한 자리", "love": "강하게 끌리지만 긴장이 있는 관계"},
    "정관": {"short": "질서와 신뢰", "work": "조직·직함·공적인 책임이 따르는 자리", "love": "예의와 약속을 지키는 반듯한 관계"},
    "편인": {"short": "직관과 전문성", "work": "연구·분석·전문 기술처럼 파고드는 일", "love": "혼자만의 시간이 필요한 관계"},
    "정인": {"short": "배움과 보호", "work": "교육·자격·문서처럼 기반을 다지는 일", "love": "보호하고 보호받는 관계"},
}

SPOUSE_STAR = {"F": ("관성", ["정관", "편관"], "남자·배우자"), "M": ("재성", ["정재", "편재"], "여자·배우자")}

GOD_GROUP_OF = {"비견": "비겁", "겁재": "비겁", "식신": "식상", "상관": "식상",
                "편재": "재성", "정재": "재성", "편관": "관성", "정관": "관성",
                "편인": "인성", "정인": "인성"}

GROUP_META = {
    "비겁": {"kw": "나·동료", "work": "혼자서도 밀고 나가는 힘, 동료와의 협업과 경쟁",
             "love": "대등함과 주도권",
             "shadow": "자존심이 앞서 도움을 청하지 못하고, 비교의식이 생기면 에너지를 엉뚱한 곳에 씁니다."},
    "식상": {"kw": "표현·창작", "work": "말·글·기획·손기술로 결과를 만드는 힘",
             "love": "표현과 애정 표현, 말의 온도",
             "shadow": "하고 싶은 말이 먼저 나가 관계를 긁고, 시작은 잘하지만 마무리가 느슨해집니다."},
    "재성": {"kw": "현실·재물", "work": "숫자와 성과로 증명하는 힘, 관리와 운영",
             "love": "생활력과 책임감",
             "shadow": "성과가 보이지 않으면 쉽게 지치고, 돈과 사람을 같은 저울에 올려 놓는 습관이 생깁니다."},
    "관성": {"kw": "책임·질서", "work": "조직과 규칙 안에서 신뢰를 쌓는 힘",
             "love": "약속과 예의, 관계의 틀",
             "shadow": "평가와 기준에 민감해 스스로를 몰아세우고, 남의 시선이 두려워 결정을 미룹니다."},
    "인성": {"kw": "배움·보호", "work": "배우고 정리해 전문성으로 남기는 힘",
             "love": "기대고 보호하는 마음",
             "shadow": "생각이 많아 실행이 늦고, 보호받는 것이 익숙해 스스로 나설 기회를 놓칩니다."},
}

TEN_GOD_CAUTION = {
    "비견": "친구처럼 편한 만큼 고마움을 말로 표현하지 않게 되는 것",
    "겁재": "주도권을 놓지 않으려는 마음이 사소한 일로 커지는 것",
    "식신": "편안함에 기대어 해야 할 말을 미루는 것",
    "상관": "맞는 말을 세게 해서 상대의 자존심을 긁는 것",
    "편재": "새로운 만남과 가능성에 마음이 흔들리는 것",
    "정재": "생활의 안정만 챙기다 설렘을 잊는 것",
    "편관": "긴장이 길어져 상대를 경계하는 눈으로 보는 것",
    "정관": "규칙과 예의를 앞세워 감정을 뒤로 미루는 것",
    "편인": "혼자만의 시간이 필요해 상대를 밀어내는 것",
    "정인": "말하지 않아도 알아주기를 바라는 것",
}

MONTH_SEASON = {
    "寅": ("초봄", "움트는 기운"), "卯": ("봄", "가장 왕성하게 뻗는 기운"),
    "辰": ("봄 끝", "젖은 흙처럼 담아 두는 기운"), "巳": ("초여름", "불이 막 오르는 기운"),
    "午": ("한여름", "가장 뜨거운 기운"), "未": ("늦여름", "열기를 머금은 흙의 기운"),
    "申": ("초가을", "쇠가 서늘해지는 기운"), "酉": ("가을", "가장 맑고 단단한 기운"),
    "戌": ("늦가을", "거둔 것을 갈무리하는 기운"), "亥": ("초겨울", "물이 깊어지는 기운"),
    "子": ("한겨울", "가장 차고 고요한 기운"), "丑": ("겨울 끝", "얼었다가 풀리는 기운"),
}

UNSEONG_READ = {
    "장생": "새로 태어나 자라나는 자리", "목욕": "물러나 씻고 다시 결을 정하는 자리",
    "관대": "옷을 갖춰 입고 세상에 나서는 자리", "임관": "자리를 얻어 책임을 지는 자리",
    "제왕": "기운이 가장 왕성해 주도권이 강한 자리", "쇠": "한 고비를 넘겨 결실을 거두는 자리",
    "병": "힘은 약해도 경륜이 쌓이는 자리", "사": "한 시대를 마무리하는 자리",
    "묘": "안으로 갈무리해 저장하는 자리", "절": "끊어지고 다시 시작하는 자리",
    "태": "잉태되어 아직 드러나지 않은 자리", "양": "길러지며 다음을 준비하는 자리",
}

AREA_LABEL = {"재물": "재물", "사업": "사업", "직업": "직업", "승진이직": "이직·승진",
              "자산관리": "자산관리", "연애": "연애", "결혼": "결혼", "귀인": "귀인",
              "이사이동": "이사·이동", "공부자격": "공부·자격", "새프로젝트": "새 프로젝트",
              "휴식재정비": "휴식·재정비"}


REPORT_NOTE = ("이 리포트는 전통 명리 규칙(원국·오행·십성·12운성·대운·세운·합충)을 계산해 문장으로 옮긴 "
               "참고 자료입니다. 미래를 확정하지 않으며, 의료·법률·투자 판단의 근거로 쓰일 수 없습니다. "
               "같은 사주라도 살아온 환경과 선택에 따라 삶은 얼마든지 달라집니다.")


# ---------------------------------------------------------------------------
# 2. 계산값 정리 도우미
# ---------------------------------------------------------------------------

def _nm(chart, name=None):
    name = (name or chart.get("name") or "").strip()
    return name if name and name not in ("나", "테스트") else "당신"


def _pct(chart):
    return (chart.get("elements") or {}).get("percent") or {}


def _tg_counts(chart):
    """십성 개수: 천간·지지 정기 + 지장간(중기·여기)까지 포함해 겉/속을 함께 센다."""
    vis, hid = {}, {}
    for pos in ("year", "month", "day", "hour"):
        tg = (chart.get("ten_gods") or {}).get(pos)
        if not tg:
            continue
        for k in ("stem_god", "branch_god"):
            g = tg.get(k)
            if g and not g.startswith("일간"):
                vis[g] = vis.get(g, 0) + 1
        for h in (tg.get("hidden") or [])[1:]:
            g = h.get("god")
            hid[g] = hid.get(g, 0) + 1
    return vis, hid


def _groups(vis, hid, include_hidden=False):
    out = {k: 0 for k in GROUP_META}
    for g, n in vis.items():
        out[GOD_GROUP_OF.get(g, "비겁")] += n
    if include_hidden:
        for g, n in hid.items():
            out[GOD_GROUP_OF.get(g, "비겁")] += n * 0.5
    return {k: (round(v, 1) if isinstance(v, float) else v) for k, v in out.items()}


def _spouse_star_info(chart):
    gender = chart.get("gender", "F")
    label, gods, who = SPOUSE_STAR.get(gender, SPOUSE_STAR["F"])
    vis, hid = _tg_counts(chart)
    vis_n = sum(vis.get(g, 0) for g in gods)
    hid_n = sum(hid.get(g, 0) for g in gods)
    where = []
    pos_kr = {"year": "년주", "month": "월주", "day": "일주", "hour": "시주"}
    for pos in ("year", "month", "day", "hour"):
        tg = (chart.get("ten_gods") or {}).get(pos) or {}
        got = [g for g in (tg.get("stem_god"), tg.get("branch_god")) if g in gods]
        if got:
            where.append(f"{pos_kr[pos]} {'·'.join(dict.fromkeys(got))}")
    hidden_where = []
    for pos in ("year", "month", "day", "hour"):
        tg = (chart.get("ten_gods") or {}).get(pos) or {}
        if any(h.get("god") in gods for h in (tg.get("hidden") or [])[1:]):
            hidden_where.append(pos_kr[pos])
    return {"label": label, "gods": gods, "who": who, "visible": vis_n, "hidden": hid_n,
            "total": vis_n + hid_n, "where": where, "hidden_where": hidden_where}


def _root_elems(chart):
    """천간에 드러난 오행과 그 개수."""
    out = {}
    for pos in ("year", "month", "day", "hour"):
        p = (chart.get("pillars_struct") or {}).get(pos)
        if p and p.get("stem"):
            e = engine.element_of_stem(p["stem"])
            out[e] = out.get(e, 0) + 1
    return out


def _rel_to_branch(chart, branch):
    """세운·대운 지지가 일지(배우자궁)와 맺는 관계."""
    res = []
    b = (chart.get("pillars_struct") or {}).get("day", {}).get("branch")
    if not b or branch == b:
        return res
    if any({branch, b} == set(x) for x in engine.YUKHAP):
        res.append("육합")
    if any({branch, b} == set(x) for x in engine.CHUNG):
        res.append("충")
    if any({branch, b} == set(x) for x in engine.PA):
        res.append("파")
    if any({branch, b} == set(x) for x in engine.HAE):
        res.append("해(害)")
    for tri in engine.HYEONG_TRI:
        if branch in tri and b in tri:
            res.append("형")
    if {branch, b} == {"子", "卯"}:
        res.append("형")
    return sorted(set(res))


def _branch_year_relations(chart, branch):
    """세운 지지가 원국 사지와 맺는 관계 전체(표시용)."""
    out = []
    pos_kr = {"year": "년", "month": "월", "day": "일", "hour": "시"}
    for pos in ("year", "month", "day", "hour"):
        b = ((chart.get("pillars_struct") or {}).get(pos) or {}).get("branch")
        if not b:
            continue
        if any({branch, b} == set(x) for x in engine.YUKHAP):
            out.append(f"{pos_kr[pos]}지와 육합")
        if any({branch, b} == set(x) for x in engine.CHUNG):
            out.append(f"{pos_kr[pos]}지와 충")
        if any({branch, b} == set(x) for x in engine.PA):
            out.append(f"{pos_kr[pos]}지와 파")
        for tri in engine.HYEONG_TRI:
            if branch in tri and b in tri and branch != b:
                out.append(f"{pos_kr[pos]}지와 형")
        for elem, tri in engine.SAMHAP.items():
            if branch in tri and b in tri and branch != b:
                out.append(f"{pos_kr[pos]}지와 같은 {elem} 삼합")
    return list(dict.fromkeys(out))


def _luck(chart, stem, branch):
    try:
        return engine.luck_score(chart, stem, branch)[0]
    except Exception:
        return {k: 50 for k in engine.AREA_RULES}


def _avg(d, keys=None):
    keys = keys or list(d.keys())
    vals = [d.get(k, 50) for k in keys]
    return round(sum(vals) / len(vals)) if vals else 50


def _year_flow_label(score):
    if score >= 82:
        return "크게 트이는"
    if score >= 72:
        return "순조로운"
    if score >= 62:
        return "무난한"
    if score >= 52:
        return "힘을 아껴야 하는"
    return "조심스러운"


def _grade(score):
    if score >= 85:
        return "매우 좋음"
    if score >= 75:
        return "좋음"
    if score >= 65:
        return "순조"
    if score >= 55:
        return "무난"
    if score >= 45:
        return "주의"
    return "신중"


def _month_advice(pillar, god, score, favor=None, avoid=None, month=1):
    favor, avoid = favor or set(), avoid or set()
    base = {
        "정관": "일과 책임이 앞서는 달", "편관": "일과 책임이 앞서는 달",
        "정재": "돈의 흐름이 움직이는 달", "편재": "돈의 흐름이 움직이는 달",
        "식신": "표현과 시도가 통하는 달", "상관": "표현과 시도가 통하는 달",
        "정인": "배우고 정리하기 좋은 달", "편인": "배우고 정리하기 좋은 달",
    }.get(god, "사람과 경쟁이 얽히는 달")
    e_stem = engine.element_of_stem(pillar[0])
    e_branch = engine.element_of_branch(pillar[1])
    if (e_stem in favor) or (e_branch in favor):
        extra = ["용신 기운이 보태져 몸이 가볍습니다",
                 "필요한 기운이 들어와 막힘이 덜합니다",
                 "기운의 균형이 맞아 판단이 또렷합니다"][(month - 1) % 3]
    elif (e_stem in avoid) or (e_branch in avoid):
        extra = ["기신이 겹치니 확장보다 정리가 낫습니다",
                 "기운이 과해져 감정 소모가 생기기 쉽습니다",
                 "속도를 줄이면 손실이 적은 달입니다"][(month - 1) % 3]
    else:
        extra = ["특별히 치우치지 않아 평소대로 하면 됩니다",
                 "무난하게 흐르니 하던 일을 이어 가세요",
                 "평소의 리듬을 지키는 쪽이 이득입니다"][(month - 1) % 3]
    tail = ""
    if score >= 75:
        tail = " 한 걸음 더 나가도 좋습니다."
    elif score <= 55:
        tail = " 큰 결정은 미루는 편이 안전합니다."
    else:
        tail = ""
    return f"{base}입니다. {extra}.{tail}"


def _daewoon_rows(chart):
    return ((chart.get("daewoon_struct") or {}).get("list") or [])


def _current_daewoon(chart, when=None):
    d = when or date.today().isoformat()
    try:
        return engine.find_daewoon_at(chart["daewoon_struct"], d)
    except Exception:
        return None


def _future_daewoons(chart, from_year=None):
    from_year = from_year or date.today().year
    rows = []
    for r in _daewoon_rows(chart):
        try:
            start_y = int(str(r["start_date"])[:4])
        except Exception:
            continue
        if start_y + 9 >= from_year:
            rows.append(r)
    return rows


def _fmt_dw_window(row):
    try:
        y1, y2 = int(str(row["start_date"])[:4]), int(str(row["end_date"])[:4])
    except Exception:
        return ""
    return f"{y1}~{y2}년"


def _unknown_note(chart):
    if (chart.get("birth") or {}).get("time_unknown"):
        return ("출생시간을 몰라 시주는 비어 있습니다. 이 리포트는 년·월·일 세 기둥으로 계산했고, "
                "시주가 있어야 정확해지는 말년·자녀·개인 프로젝트의 영역은 단정하지 않았습니다.")
    return ""


def _dw_rel_label(raw):
    """엔진의 '육합 일巳' 같은 문자열을 '일지와 육합'으로 바꾼다."""
    m = re.match(r"(천간합|천간충|육합|자형|충|파|해|형)\s*([년월일시])(.)", raw or "")
    if not m:
        return raw or ""
    kind, pos, _char = m.groups()
    if kind.startswith("천간"):
        return f"{pos}간과 {kind}"
    return f"{pos}지와 {kind}"


STEM_READ = {"甲": "갑", "乙": "을", "丙": "병", "丁": "정", "戊": "무",
             "己": "기", "庚": "경", "辛": "신", "壬": "임", "癸": "계"}
BRANCH_READ = {"子": "자", "丑": "축", "寅": "인", "卯": "묘", "辰": "진", "巳": "사",
               "午": "오", "未": "미", "申": "신", "酉": "유", "戌": "술", "亥": "해"}
ELEM_READ = {"木": "목", "火": "화", "土": "토", "金": "금", "水": "수"}


def _josa(text, form="이"):
    """한자·한글 단어 뒤에 알맞은 조사를 붙인다. 예: _josa('水', '이') → '가'."""
    key = str(text)
    read = STEM_READ.get(key) or BRANCH_READ.get(key) or ELEM_READ.get(key) or key
    last = read[-1] if read else ""
    code = ord(last) if last else 0
    batchim = 0xAC00 <= code <= 0xD7A3 and (code - 0xAC00) % 28 != 0
    if form == "으로":
        if batchim and (code - 0xAC00) % 28 == 8:  # ㄹ 받침은 '로'
            return "로"
        return "으로" if batchim else "로"
    pair = {"이": ("이", "가"), "은": ("은", "는"), "을": ("을", "를"),
            "와": ("과", "와"), "으로": ("으로", "로")}.get(form, (form, form))
    return pair[0] if batchim else pair[1]


def _has_batchim(text):
    key = str(text)
    read = STEM_READ.get(key) or BRANCH_READ.get(key) or ELEM_READ.get(key) or key
    last = read[-1] if read else ""
    code = ord(last) if last else 0
    return 0xAC00 <= code <= 0xD7A3 and (code - 0xAC00) % 28 != 0


def _ira(text):
    """'이라/라'를 받침에 맞춰 붙인다."""
    return "이라" if _has_batchim(text) else "라"


def _join_kr(items):
    items = [str(x) for x in items if str(x)]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items)


def _stem_of_elem(elem):
    return [s for s in engine.STEMS if engine.element_of_stem(s) == elem]


def _branch_of_elem(elem):
    return [b for b in engine.BRANCHES if engine.element_of_branch(b) == elem]


# ---------------------------------------------------------------------------
# 3. 심층 해석 어휘 — 계산값을 '구조'와 '행동'의 언어로 옮기는 표
# ---------------------------------------------------------------------------

POS_KR = {"year": "년주", "month": "월주", "day": "일주", "hour": "시주"}
POS_JI = {"year": "년지", "month": "월지", "day": "일지", "hour": "시지"}
POS_AREA = {
    "year": "집안의 배경과 대외 첫인상, 스무 살 이전의 판",
    "month": "부모와 직장, 사회가 나를 규율하는 자리",
    "day": "배우자궁과 내면, 몸의 리듬",
    "hour": "자녀와 말년, 내가 세상에 내놓는 결과물",
}
POS_AREA_SHORT = {"year": "집안·초년", "month": "직장·사회", "day": "배우자·내면", "hour": "자녀·말년"}

SEASON_META = {
    "寅": {"season": "초봄", "elem": "木", "johu": "습윤", "need": "火",
           "feel": "땅이 풀리고 물기가 도는 초봄"},
    "卯": {"season": "봄", "elem": "木", "johu": "습윤", "need": "火",
           "feel": "싹이 한꺼번에 올라오는 봄"},
    "辰": {"season": "봄 끝", "elem": "土", "johu": "습윤", "need": "火",
           "feel": "비 온 뒤 물기를 머금은 진흙"},
    "巳": {"season": "초여름", "elem": "火", "johu": "조열", "need": "水",
           "feel": "불기운이 막 오르는 초여름"},
    "午": {"season": "한여름", "elem": "火", "johu": "조열", "need": "水",
           "feel": "정오의 볕이 내리쬐는 한여름"},
    "未": {"season": "늦여름", "elem": "土", "johu": "조열", "need": "水",
           "feel": "볕에 바짝 마른 늦여름 흙"},
    "申": {"season": "초가을", "elem": "金", "johu": "건조", "need": "火",
           "feel": "바람이 서늘해지는 초가을"},
    "酉": {"season": "가을", "elem": "金", "johu": "건조", "need": "火",
           "feel": "공기가 맑고 바짝 마른 가을"},
    "戌": {"season": "늦가을", "elem": "土", "johu": "건조", "need": "水",
           "feel": "낙엽이 마르는 늦가을 흙"},
    "亥": {"season": "초겨울", "elem": "水", "johu": "한랭", "need": "火",
           "feel": "물이 깊어지고 기운이 가라앉는 초겨울"},
    "子": {"season": "한겨울", "elem": "水", "johu": "한랭", "need": "火",
           "feel": "모든 것이 얼어붙은 한겨울 밤"},
    "丑": {"season": "겨울 끝", "elem": "土", "johu": "한랭", "need": "火",
           "feel": "얼었다 풀리기를 반복하는 겨울 끝 흙"},
}

# 일간 하나하나가 특정 계절의 냉난조습 안에서 어떻게 변질되는지
STEM_SEASON = {
    "甲": {
        "한랭": ("얼어붙은 땅에 선 겨울나무",
                 "뿌리는 살아 있는데 물이 얼어 올라오지 않습니다. 하고 싶은 것은 많은데 환경이 따라주지 않는 시기가 길고, 그 시기를 버틴 사람만이 봄에 한꺼번에 뻗습니다."),
        "습윤": ("봄비를 머금은 어린 큰 나무",
                 "물과 볕이 다 있어 뻗는 힘이 좋습니다. 다만 빨리 자란 만큼 속이 무르니, 기본을 다시 다지지 않으면 중간에 휩니다."),
        "조열": ("볕에 바싹 마른 여름나무",
                 "잎은 넓은데 물이 없습니다. 기세는 좋으나 마르기 쉬워, 크게 벌이기보다 물을 대듯 쉬어 가야 오래 갑니다."),
        "건조": ("가을바람에 잎을 다 떨군 나무",
                 "속이 비어 보이지만 목질은 단단해집니다. 겉의 화려함보다 남은 뼈대가 오래가고, 그 뼈대가 사람을 지킵니다."),
    },
    "乙": {
        "한랭": ("얼어붙은 담장에 붙은 겨울 덩굴",
                 "줄기는 말라도 뿌리는 살아 있습니다. 남에게 기대는 법을 일찍 배웠고, 그 눈치가 봄이 오면 가장 먼저 자리를 잡습니다."),
        "습윤": ("봄비에 하루가 다르게 자라는 덩굴",
                 "어디든 붙어 자라지만 붙는 대상을 가리지 않는 것이 문제입니다. 좋은 울타리를 만나면 크게 피고, 아니면 그 울타리째 엉킵니다."),
        "조열": ("볕에 바짝 마른 여름 덩굴",
                 "잎은 시들어도 줄기 속 물은 남아 있습니다. 겉으로 드러난 초라함과 실제 생존력이 다릅니다."),
        "건조": ("가을에 씨앗을 맺은 덩굴",
                 "화려함은 없지만 다음 해를 위한 씨를 남겼습니다. 눈에 띄지 않는 마무리에서 남보다 강합니다."),
    },
    "丙": {
        "한랭": ("겨울 오후의 낮은 해",
                 "빛은 있지만 온도가 부족합니다. 사람을 밝히려 애써도 정작 자기 몸은 얼어 있으니, 남을 데우다 자기가 식는 구조입니다."),
        "습윤": ("봄볕에 얼음을 녹이는 해",
                 "비추는 것만으로 주변이 자랍니다. 다만 모두를 비추려다 정작 자기 자리는 비워 둡니다."),
        "조열": ("정오의 태양",
                 "가장 강한 빛입니다. 그런데 그 아래에는 그늘이 없어 모두가 지치니, 존재감이 곧 압박이 됩니다."),
        "건조": ("가을의 맑은 햇살",
                 "따뜻하되 타지 않습니다. 힘을 빼고 비추는 법을 배운 상태라 사람이 오래 머뭅니다."),
    },
    "丁": {
        "한랭": ("찬 바람 앞의 촛불",
                 "조금만 바람이 불어도 흔들립니다. 그런데 그 흔들림을 보는 사람이 있어 오히려 곁에 모이니, 약한 빛이 사람을 부르는 구조입니다."),
        "습윤": ("젖은 심지에 겨우 붙은 불",
                 "불씨는 있지만 잘 타오르지 않습니다. 혼자서는 오래 못 밝히고, 마른 사람·마른 자리를 만나야 제대로 탑니다."),
        "조열": ("한낮에 켜 둔 등불",
                 "자기 빛이 보이지 않습니다. 재능은 있는데 더 큰 빛에 가려 존재감이 죽으니, 자기 자리를 찾아야 합니다."),
        "건조": ("어둠 속의 등불",
                 "좁지만 깊게 비춥니다. 많은 사람보다 한 사람을 정확히 비추는 쪽에 강합니다."),
    },
    "戊": {
        "한랭": ("눈 덮인 겨울 산",
                 "겉은 고요한데 속은 얼어 있습니다. 말수가 줄고 움직임이 느려지지만, 그 고요가 다음 계절을 견디게 합니다."),
        "습윤": ("봄비를 맞은 산",
                 "물을 머금어 무겁습니다. 책임을 다 받아 내다 보니 정작 자기 길을 낼 시간이 없습니다."),
        "조열": ("볕에 달궈진 여름 산",
                 "돌이 뜨거워 곁에 있기 힘듭니다. 믿음직한데 고집이 열기가 되어 사람을 지치게 합니다."),
        "건조": ("낙엽이 쌓인 가을 산",
                 "비울 것을 비워 낸 상태입니다. 무게는 그대로인데 걸음은 훨씬 가볍습니다."),
    },
    "己": {
        "한랭": ("얼어붙은 겨울 논",
                 "겉은 딱딱한데 아래는 아직 살아 있습니다. 지금은 씨를 받지 못하지만 때가 오면 가장 먼저 싹을 내놓습니다. 문제는 겨울에 씨를 뿌리려는 조급함입니다."),
        "습윤": ("봄비를 머금은 밭",
                 "무엇을 심어도 잘 크는데, 심는 사람이 없으면 잡초만 자랍니다. 능력보다 무엇을 심을지 정하는 일이 관건입니다."),
        "조열": ("볕에 바짝 마른 밭",
                 "금이 가고 물이 마릅니다. 남을 받아 내다 바닥이 드러나면 그때서야 쉬어야 한다는 것을 압니다."),
        "건조": ("거둔 것을 갈무리한 가을 밭",
                 "비어 있어도 힘은 있습니다. 채우는 계절보다 정리하는 계절에 강합니다."),
    },
    "庚": {
        "한랭": ("얼어붙은 쇠",
                 "두드려도 소리가 둔합니다. 지금은 벼려도 날이 서지 않으니, 때를 기다리는 법을 배워야 합니다."),
        "습윤": ("물기를 머금은 무쇠",
                 "녹이 슬기 쉽습니다. 강한데 감정에 오래 젖어, 결단과 미련이 공존합니다."),
        "조열": ("불에 달군 쇠",
                 "벼리면 날카롭지만 식히지 않으면 부러집니다. 열정과 분노의 경계가 없습니다."),
        "건조": ("잘 벼려진 도끼",
                 "무엇을 베어 낼지 알면 빠릅니다. 문제는 벨 것과 지킬 것을 구분하는 일입니다."),
    },
    "辛": {
        "한랭": ("겨울 금속 위의 서리",
                 "차갑고 맑습니다. 말이 칼처럼 나가고, 그 정확함이 사람을 벱니다."),
        "습윤": ("물에 깎인 보석",
                 "세공이 깊습니다. 남이 못 보는 결점을 먼저 보니, 그 눈이 일에서는 무기이고 관계에서는 상처입니다."),
        "조열": ("볕에 뜨거워진 보석",
                 "빛나되 만지면 뜨겁습니다. 기준이 높아 자기 자신을 가장 심하게 깎습니다."),
        "건조": ("가을의 맑은 보석",
                 "거품이 빠진 상태입니다. 장식보다 본질만 남아 오히려 강합니다."),
    },
    "壬": {
        "한랭": ("얼음 밑에서 흐르는 바다",
                 "겉은 언 것 같은데 속은 멈추지 않았습니다. 드러내지 않으면서 판을 다 읽고 있습니다."),
        "습윤": ("봄비를 받은 넓은 강",
                 "넘칠 듯 흐릅니다. 가능성이 많아 결정을 미루고, 미루는 동안 판이 바뀝니다."),
        "조열": ("여름에 증발하는 바다",
                 "스케일은 큰데 기운이 빠져나갑니다. 벌이는 일보다 회복이 급합니다."),
        "건조": ("깊어지는 가을 바다",
                 "표면은 잔잔하고 속은 깊습니다. 사람을 크게 담아 내는 힘이 여기서 나옵니다."),
    },
    "癸": {
        "한랭": ("얼어붙은 이슬",
                 "맑고 예민합니다. 감정이 얼면 말이 줄고, 그 침묵을 상대는 냉담으로 읽습니다."),
        "습윤": ("봄 안개",
                 "부드럽게 스며들지만 잘 보이지 않습니다. 사람을 편하게 하는데 정작 자기 필요는 말하지 않습니다."),
        "조열": ("볕에 마르는 샘",
                 "기운이 얇아 쉽게 소진됩니다. 사람 많은 자리와 빡빡한 일정에서 먼저 바닥납니다."),
        "건조": ("가을의 찬 샘물",
                 "맑고 정확합니다. 남의 마음을 읽는 눈이 예민해, 말하지 않은 것까지 알아채고 혼자 앓습니다."),
    },
}

UNSEONG_SHARP = {
    "장생": "새로 시작하는 힘은 강한데 이미 익은 관계를 오래 유지하는 데는 약합니다. 시작이 반복되면 친밀함이 쌓일 틈이 없습니다.",
    "목욕": "관계의 거리에서 자꾸 흔들립니다. 마음을 정했다가 다시 씻어내는 버릇이 있어 상대는 확신을 못 잡습니다.",
    "관대": "관계에서 옷을 먼저 갖춰 입습니다. 속마음보다 보이는 모습이 앞서서, 가까워질수록 실망을 주거나 실망합니다.",
    "임관": "관계의 책임을 혼자 지려 합니다. 상대가 못 할 일을 대신 해 주다가 어느 순간 대가를 기대하게 됩니다.",
    "제왕": "내 기세가 상대를 압도합니다. 맞춰 오는 사람과는 편하고, 자기 중심이 있는 사람과는 자존심 싸움이 길어집니다.",
    "쇠": "한 고비 넘긴 자리라 관계에서도 전성기보다 안정기에 어울립니다. 화려한 시작보다 오래 가는 쪽에 강합니다.",
    "병": "물러나 있으면서도 마음은 여전히 왕성합니다. 겉의 온도와 속의 온도가 달라 상대가 자주 헷갈립니다.",
    "사": "관계를 끝내는 결단이 빠릅니다. 정이 남아 있어도 손절이 먼저 나가, 스스로를 차갑게 만듭니다.",
    "묘": "감정을 안으로 갈무리해 저장합니다. 말하지 않으면 상대는 없다고 여기고, 그 오해가 쌓여 문이 닫힙니다.",
    "절": "관계가 끊겼다 다시 이어지는 리듬입니다. 이별과 재회가 반복되기 쉽고, 그 반복이 신뢰를 깎습니다.",
    "태": "아직 드러나지 않은 마음입니다. 시작 전에 오래 머물러, 상대가 먼저 지쳐 떠나는 일이 생깁니다.",
    "양": "길러지며 다음을 준비하는 자리입니다. 내가 키워 주는 쪽에 익숙해, 대등한 관계에서 어색해합니다.",
}

GROUP_EXCESS = {
    "비겁": "내 몫이 먼저 계산됩니다. 혼자 하면 빠른데 같이 하면 갑자기 느려지고, 돈이 오가는 자리에서 '내 것'과 '우리 것'의 선을 자꾸 다시 긋습니다. 주는 것은 잘하는데 받는 것은 어색해합니다.",
    "식상": "말과 아이디어가 손보다 먼저 나갑니다. 시작은 남보다 빠른데 마감에서 신뢰를 잃습니다. 대신 내 이름으로 보여 줄 수 있는 일에서는 남보다 빨리 인정받습니다.",
    "재성": "돈과 기회가 눈에 먼저 들어옵니다. 쥔 것보다 지나가는 것을 더 세다 보니 벌어도 남는 느낌이 적고, 관계도 조건으로 재단하는 버릇이 생깁니다.",
    "관성": "평가와 기준이 머릿속을 채웁니다. 일은 잘하는데 스스로를 인정하지 못해 늘 압박 속에 있고, 남의 기대에 맞추다 정작 내가 원하는 것을 늦게 알아챕니다.",
    "인성": "생각이 실행보다 앞섭니다. 배우고 정리하는 데는 강한데 시작 버튼을 누르는 데 남보다 오래 걸리고, 보호받는 자리가 편해 스스로 나설 기회를 흘려보냅니다.",
}

GROUP_MISSING = {
    "비겁": "내 편이라는 감각이 비어 있습니다. 혼자 해내는 데는 강하지만 도움을 청하는 타이밍을 놓쳐, 힘든 일을 다 짊어진 뒤에야 주변에 알립니다.",
    "식상": "표현의 통로가 좁습니다. 속으로는 정리돼 있는데 밖으로 꺼내는 데 시간이 걸려, 실력보다 낮게 평가받는 자리가 생깁니다. 말보다 글이나 결과물로 보여 주는 쪽이 정확합니다.",
    "재성": "돈을 '벌어서 모은다'는 감각이 늦게 옵니다. 숫자를 챙기는 일이 귀찮게 느껴지고, 통장을 비워 두는 습관이 생기기 쉽습니다. 관리 도구 하나를 정해 두는 것만으로 결과가 달라집니다.",
    "관성": "권위·소속·서열의 축이 비어 있습니다. 조직의 규칙이 답답하고, 승진 라인에 서는 감각보다 실무 평판으로 인정받는 쪽이 편합니다. 대신 스스로 기준을 세우지 않으면 일이 흐려집니다.",
    "인성": "기댈 곳이 없다는 감각이 있습니다. 배움을 자기 것으로 만드는 데 시간이 걸리고, 혼자 부딪혀 익히는 쪽이 빠릅니다. 대신 남의 조언을 늦게 듣는 대가를 치릅니다.",
}

ELEM_EXCESS = {
    "木": "나무가 빽빽하면 서로 볕을 가립니다. 시작은 많은데 제각기 자리를 뺏고, 벌인 일들이 서로를 막습니다.",
    "火": "불이 크면 곁을 태웁니다. 열정이 관계의 여유를 말리고, 감정이 한 번 올라오면 주변까지 데웁니다.",
    "土": "흙이 두꺼우면 물이 고이지 않습니다. 안정은 두꺼운데 변화가 막혀 같은 자리에서 오래 맴돕니다.",
    "金": "쇠가 많으면 서로 부딪혀 소리가 납니다. 기준이 칼이 되어, 옳은 말로 사람을 베는 일이 생깁니다.",
    "水": "물이 넘치면 뿌리가 썩습니다. 생각과 정보가 많아 결정이 늦고, 감정의 파동이 오래 갑니다.",
}

ELEM_MISSING = {
    "木": "새로 시작하는 일, 사람을 새로 사귀는 일, 계획을 세워 뻗는 일이 늘 한 박자 늦습니다.",
    "火": "드러내고 표현하는 일이 서툽니다. 속으로는 뜨거운데 밖으로 꺼내는 통로가 좁아 오해를 삽니다.",
    "土": "담아 두고 중재하는 일이 약합니다. 벌인 일을 마무리해 붙잡아 두는 힘이 늦게 옵니다.",
    "金": "끊고 정리하는 일이 어렵습니다. 끝내야 할 것을 미루고, 버려야 할 것을 붙듭니다.",
    "水": "쉬어 가고 흐름을 읽는 일이 없습니다. 멈추지 않고 밀어붙이다 몸이 먼저 신호를 보냅니다.",
}

REL_MEANING = {
    "천간합": ("묶는다", "두 자리가 서로를 잡아당겨 한쪽을 움직이면 다른 쪽도 따라 움직입니다"),
    "천간충": ("정면으로 부딪힌다", "겉으로 드러난 두 자리가 매번 같은 지점에서 충돌합니다"),
    "육합": ("붙잡아 준다", "서로를 붙들어 관계가 쉽게 끊기지 않습니다"),
    "삼합": ("한 방향으로 모인다", "기운이 한 곳에 모여 그 영역이 유난히 강해집니다"),
    "방합": ("계절처럼 밀어붙인다", "같은 계절 기운이 겹쳐 그 성향이 행동으로 굳습니다"),
    "충": ("흔든다", "변동과 이동으로 관계를 다시 맞추게 합니다"),
    "형": ("마찰을 만든다", "규칙과 자존심이 부딪혀 같은 자리에서 반복해서 긁힙니다"),
    "파": ("흐트러뜨린다", "약속과 마무리가 느슨해져 '하다 만 일'이 쌓입니다"),
    "해": ("서먹하게 한다", "오해와 뒷말이 생겨 가까운데도 이유 없이 어색해집니다"),
    "원진": ("이유 없이 어긋난다", "설명하기 어려운 서먹함과 질투가 끼어듭니다"),
    "자형": ("안에서 맴돈다", "밖으로 나가지 못하고 자기 안에서 같은 생각을 되풀이합니다"),
}

WONJIN = [("子", "未"), ("丑", "午"), ("寅", "酉"), ("卯", "申"), ("辰", "亥"), ("巳", "戌")]

SINSAL_MEANING = {
    "천을귀인": "막힐 때 누군가 손을 내미는 자리입니다. 다만 먼저 도움을 청해야 오고, 이 사주는 청하는 법을 늦게 배웁니다.",
    "문창귀인": "글·문서·시험에서 남보다 빨리 인정받습니다. 말로 설득하기보다 글로 남길 때 힘이 실립니다.",
    "천덕귀인": "큰 사고를 피해 가는 완충 장치입니다. 위기가 와도 마지막에 한 칸이 남습니다.",
    "월덕귀인": "어려울 때 주변의 도움으로 회복하는 자리입니다. 사람을 함부로 끊지 않는 것이 이 자리를 지킵니다.",
    "역마살": "한곳에 오래 머물면 답답해집니다. 이동·출장·이사에서 기회가 오고, 정착이 곧 침체가 됩니다.",
    "화개살": "혼자 파고드는 몰입입니다. 사람 많은 자리보다 한 곳에 깊이 박히는 일에서 빛납니다.",
    "도화살": "시선을 끄는 힘입니다. 호감은 쉽게 생기지만 관계로 만드는 것은 별개의 일입니다.",
    "양인살": "칼 같은 결단입니다. 옳다고 믿으면 베고 나아가, 그 직선이 사람을 두렵게 합니다.",
    "현침살": "바늘처럼 찌르는 정확함입니다. 예민함이 무기이자 상처라, 같은 칼날이 안팎으로 향합니다.",
    "공망": "그 자리의 일은 애써도 허무하게 돌아옵니다. 성과를 기대하기보다 정리하고 놓는 쪽에 쓰면 오히려 편합니다.",
    "괴강살": "강한 자존심과 극단으로 가는 결단입니다. 한번 정하면 뒤를 돌아보지 않아 크게 얻고 크게 잃습니다.",
    "백호살": "몸으로 부딪히는 기운입니다. 급할 때 과격해지고, 그 과격함이 사고를 부르거나 일을 뚫습니다.",
}

# 구조 판정에 쓰는 문장 — 십성의 '모양'이 실제 삶에서 만드는 패턴
STRUCT_TEXT = {
    "무관": "관성이 원국에 하나도 없습니다. 권위·소속·평가의 축이 비어 있다는 뜻으로, 조직의 서열에 무관심하거나 반대로 인정 욕구가 뒤늦게 터집니다. 승진 라인보다 실무 평판으로 움직이는 사람이고, 그 평판이 없으면 일이 흐려집니다.",
    "무재": "재성이 원국에 하나도 없습니다. 돈을 '벌어서 모은다'는 감각이 늦게 오고, 숫자를 챙기는 일이 귀찮게 느껴집니다. 돈은 큰 수익보다 새는 곳을 막는 데서 남습니다.",
    "무식": "식상이 원국에 하나도 없습니다. 표현의 통로가 좁아, 속으로는 다 정리돼 있는데 밖으로 꺼내는 데 시간이 걸립니다. 실력보다 낮게 평가받는 자리가 반복되니, 말보다 문서와 결과물로 보여 주는 쪽이 정확합니다.",
    "무인": "인성이 원국에 하나도 없습니다. 기댈 곳이 없다는 감각이 있어 혼자 부딪혀 익히는 쪽이 빠릅니다. 대신 남의 조언을 늦게 듣는 대가를 치릅니다.",
    "무비": "비겁이 원국에 하나도 없습니다. 내 편이라는 감각이 비어 있어, 도움을 청하는 타이밍을 놓친 뒤 힘든 일을 다 짊어지고 나서야 주변에 알립니다.",
    "재다신약": "재성이 나보다 큰 구조입니다. 돈과 기회는 눈에 잘 보이는데 그것을 감당할 몸과 기준이 약해, 벌이려 달려들수록 몸이 먼저 상합니다. 벌기보다 지키는 규칙 하나를 정하는 쪽이 남습니다.",
    "비겁쟁재": "비겁과 재성이 맞붙어 있습니다. 동업·보증·지인 거래처럼 돈과 사람이 겹치는 자리에서 돈이 새고, 나눈 뒤에야 후회하는 일이 반복됩니다. 처음에 선을 문서로 그어 두는 것이 유일한 예방입니다.",
    "식상생재": "식상이 재성으로 이어지는 통로가 뚫려 있습니다. 내가 만들고 말한 것이 돈으로 바뀌는 구조라, 결과물이 보이는 일에서 특히 강합니다. 다만 통로가 열려 있다고 저절로 채워지지는 않으니, 마감과 정산을 습관으로 붙여야 합니다.",
    "인성극식": "인성이 식상을 누르고 있습니다. 머릿속에서는 이미 여러 번 해 본 일인데 실제로 꺼내는 순간이 늦습니다. 남들은 준비가 덜 된 줄 알지만, 사실은 완성도를 못 견디는 쪽입니다. 초안을 일단 내놓는 규칙이 이 구조의 유일한 해법입니다.",
    "관살혼잡": "정관과 편관이 섞여 있습니다. 기준이 두 개라 한 사람에게도 애인과 상사를 동시에 기대하고, 일에서는 편안함과 압박을 번갈아 요구합니다. 관계가 반복해서 어긋나는 이유가 여기에 있습니다.",
    "신강무관": "힘은 넘치는데 나를 눌러 줄 기준이 없습니다. 자기 규칙으로 살다가 조직에서 부딪히고, 그때서야 남의 기준을 배웁니다. 상사나 멘토를 일부러 두는 것이 이 사주에 약이 됩니다.",
    "신약관강": "나보다 압박이 큽니다. 평가와 기대가 먼저 다가오고, 그 앞에서 몸이 굳어 실력이 나오지 않습니다. 작은 성공을 먼저 쌓아 기준을 내 쪽으로 옮겨야 합니다.",
    "인다무식": "인성은 많은데 식상이 없습니다. 배우고 생각하는 힘만 쌓여 정작 세상에 내놓을 것이 늦습니다. 공부를 더 하기보다 하나를 끝내서 내놓는 연습이 급합니다.",
    "재관상생": "재성과 관성이 서로를 밀어 줍니다. 돈이 자리를 만들어 주고 자리가 돈을 불러오는 구조라, 일과 수입이 따로 놀지 않습니다. 다만 둘 다 챙기려다 몸을 혹사하기 쉽습니다.",
}

# ---------------------------------------------------------------------------
# 4. 구조 사실 정리 — 원국에서 바로 읽어낼 수 있는 것만 모은다
# ---------------------------------------------------------------------------

def _poss(nm):
    return "당신의" if nm == "당신" else f"{nm} 님의"


def _subj(nm):
    return "당신은" if nm == "당신" else f"{nm} 님은"


def _subj_ga(nm):
    return "당신이" if nm == "당신" else f"{nm} 님이"


def _group_of_elem(dm_elem, elem):
    """오행 하나가 일간 기준으로 어떤 십성 집단인지."""
    if elem == dm_elem:
        return "비겁"
    if engine.ELEM_GEN.get(dm_elem) == elem:
        return "식상"
    if engine.ELEM_CTL.get(dm_elem) == elem:
        return "재성"
    if engine.ELEM_CTL.get(elem) == dm_elem:
        return "관성"
    if engine.ELEM_GEN.get(elem) == dm_elem:
        return "인성"
    return "비겁"


POS_SHORT = {"year": "년", "month": "월", "day": "일", "hour": "시"}


def _wonjin_rels(chart):
    ps = chart.get("pillars_struct") or {}
    out = []
    pos = [p for p in ("year", "month", "day", "hour") if (ps.get(p) or {}).get("branch")]
    for i in range(len(pos)):
        for j in range(i + 1, len(pos)):
            b1 = ps[pos[i]]["branch"]
            b2 = ps[pos[j]]["branch"]
            if any({b1, b2} == set(x) for x in WONJIN):
                out.append({"type": "원진", "pair": f"{POS_SHORT[pos[i]]}{b1}–{POS_SHORT[pos[j]]}{b2}",
                            "effect": "서먹함·질투"})
    return out


def _all_rels(chart):
    rels = list(chart.get("relations") or [])
    seen = {(r.get("type"), r.get("pair")) for r in rels}
    for r in _wonjin_rels(chart):
        if (r["type"], r["pair"]) not in seen:
            rels.append(r)
            seen.add((r["type"], r["pair"]))
    for r in rels:
        r["positions"] = _rel_positions(r)
    return rels


def _rel_positions(rel):
    pair = rel.get("pair") or ""
    if "–" not in pair:
        return []
    left, right = pair.split("–")[:2]
    out = []
    for side in (left, right):
        if side and side[0] in ("년", "월", "일", "시"):
            out.append({"년": "year", "월": "month", "일": "day", "시": "hour"}[side[0]])
    return out


def _rel_line(rel):
    """합충형파해 한 건을 '어느 기둥이 어떻게'까지 붙여 문장으로."""
    kind = rel.get("type") or ""
    pair = rel.get("pair") or ""
    verb, what = REL_MEANING.get(kind, ("작용한다", "두 자리가 서로 영향을 줍니다"))
    positions = rel.get("positions") or []
    if not positions:
        return f"원국 간지의 {pair}가 {kind}을 이루어 {verb} — {what}."
    areas = [POS_AREA[p] for p in positions if p in POS_AREA]
    if len(areas) < 2:
        return f"{pair}에 {kind}이 걸려 {verb} — {what}."
    return f"{pair}의 {kind} — {areas[0]}와 {areas[1]} 사이에서 {verb}. {what}."


def _elem_tone(e, p, y_pri, y_sec, avoid):
    tag = []
    if e == y_pri:
        tag.append("용신")
    elif e == y_sec:
        tag.append("희신")
    if e in (avoid or []):
        tag.append("기신")
    tail = f" ({'·'.join(tag)})" if tag else ""
    if p >= 30:
        base = "넘치는"
    elif p >= 18:
        base = "든든한"
    elif p >= 8:
        base = "중간의"
    elif p > 0:
        base = "얇은"
    else:
        base = "비어 있는"
    return f"{base} 기운{tail}"


def _facts(chart):
    ps = chart.get("pillars_struct") or {}
    pillars = chart.get("pillars") or {}
    dm = chart["day_master"]
    dm_elem = chart["day_master_elem"]
    pct = _pct(chart)
    month_branch = (ps.get("month") or {}).get("branch", "")
    season = SEASON_META.get(month_branch, {"season": "", "elem": "", "johu": "", "need": "", "feel": ""})
    vis, hid = _tg_counts(chart)
    vg = _groups(vis, {})
    wg = _groups(vis, hid, include_hidden=True)
    god_tot = {}
    for g_, n_ in list(vis.items()) + list(hid.items()):
        god_tot[g_] = god_tot.get(g_, 0) + n_
    group_tot = {k: 0 for k in GROUP_META}
    for g_, n_ in god_tot.items():
        group_tot[GOD_GROUP_OF.get(g_, "비겁")] += n_
    rels = _all_rels(chart)
    tg = chart.get("ten_gods") or {}
    day_rels = [r for r in rels if "day" in (r.get("positions") or [])]
    month_rels = [r for r in rels if "month" in (r.get("positions") or [])]
    ordered = [(g, round(wg.get(g, 0), 1)) for g in
               sorted(group_tot, key=lambda g: (-wg.get(g, 0), -vg.get(g, 0), -group_tot[g], list(GROUP_META).index(g)))]
    flows = [e for e in engine.ELEMS if pct.get(e, 0) >= 30]
    zeros = [e for e in engine.ELEMS if pct.get(e, 0) == 0]
    by_pct = sorted(engine.ELEMS, key=lambda e: -pct.get(e, 0))
    eg = {e: _group_of_elem(dm_elem, e) for e in engine.ELEMS}
    strength = (chart.get("strength") or {})
    return {
        "ps": ps, "pillars": pillars, "dm": dm, "dm_elem": dm_elem, "pct": pct,
        "month_branch": month_branch, "season": season,
        "vis": vis, "hid": hid, "vg": vg, "wg": wg, "god_tot": god_tot, "group_tot": group_tot,
        "groups": _groups(vis, hid), "ordered": ordered,
        "rels": rels, "day_rels": day_rels, "month_rels": month_rels,
        "flows": flows, "zeros": zeros, "by_pct": by_pct, "eg": eg,
        "strength": strength, "verdict": strength.get("verdict", ""),
        "deukryeong": bool(strength.get("deukryeong")), "deukji": bool(strength.get("deukji")),
        "deukse": bool(strength.get("deukse")),
        "gyeok": (chart.get("gyeokguk") or {}).get("name", ""),
        "gyeok_basis": (chart.get("gyeokguk") or {}).get("basis", ""),
        "yong": chart.get("yongsin") or {},
        "day_branch": (ps.get("day") or {}).get("branch", ""),
        "day_god": (tg.get("day") or {}).get("branch_god", ""),
        "day_unseong": (tg.get("day") or {}).get("unseong", ""),
        "month_god": (tg.get("month") or {}).get("branch_god", ""),
        "month_unseong": (tg.get("month") or {}).get("unseong", ""),
        "year_god": (tg.get("year") or {}).get("branch_god", ""),
        "hour_god": (tg.get("hour") or {}).get("branch_god", ""),
        "spouse": _spouse_star_info(chart),
        "gongmang": (chart.get("gongmang") or {}),
        "sinsal": [s for s in (chart.get("sinsal") or []) if s.get("hit") and s.get("name") != "공망"],
    }


def _flags(f):
    """원국 십성 구조에서 실제로 말할 만한 판정만 골라 우선순위로."""
    gt = f["group_tot"]
    v = f["verdict"]
    out = []
    jae, gwan, sik, in_, bi = gt["재성"], gt["관성"], gt["식상"], gt["인성"], gt["비겁"]
    if gwan == 0:
        out.append("신강무관" if v == "신강" else "무관")
    if jae == 0:
        out.append("무재")
    if sik == 0 and in_ >= 2:
        out.append("인다무식")
    elif sik == 0:
        out.append("무식")
    if in_ == 0:
        out.append("무인")
    if bi == 0:
        out.append("무비")
    if jae >= 3 and v == "신약":
        out.append("재다신약")
    if bi >= 2 and jae >= 1:
        out.append("비겁쟁재")
    if sik >= 2 and jae >= 1:
        out.append("식상생재")
    if in_ >= 2 and sik >= 1 and in_ > sik:
        out.append("인성극식")
    if f["god_tot"].get("정관", 0) >= 1 and f["god_tot"].get("편관", 0) >= 1:
        out.append("관살혼잡")
    if v == "신약" and gwan >= 3:
        out.append("신약관강")
    if jae >= 2 and gwan >= 1:
        out.append("재관상생")
    return list(dict.fromkeys(out))

# ---------------------------------------------------------------------------
# 5. 결혼 리포트 — 배우자궁 · 배우자성 · 대운 · 세운의 실제 작용
# ---------------------------------------------------------------------------

def _marriage_year_candidates(chart, start=None, end=None):
    gender = chart.get("gender", "F")
    gods = SPOUSE_STAR.get(gender, SPOUSE_STAR["F"])[1]
    dm = chart["day_master"]
    start = start or (date.today().year if date.today().month <= 9 else date.today().year + 1)
    end = end or start + 14
    rows = []
    for y in range(start, end + 1):
        sw = engine.sewoon_for(y, dm)
        tags = {engine.ten_god(dm, sw["stem"]), engine.ten_god_of_branch(dm, sw["branch"])}
        hid_tags = [engine.ten_god(dm, h) for h in engine.HIDDEN[sw["branch"]]]
        for h in hid_tags:
            tags.add(h)
        rels = _rel_to_branch(chart, sw["branch"])
        other_rels = _branch_year_relations(chart, sw["branch"])
        luck = _luck(chart, sw["stem"], sw["branch"])
        score = luck.get("연애", 50) * 0.45 + luck.get("결혼", 50) * 0.55
        star_hit = [g for g in gods if g in tags and g in (sw["stem_god"], sw["branch_god"])]
        star_hidden = [g for g in gods if g in [engine.ten_god(dm, h) for h in engine.HIDDEN[sw["branch"]]]
                       and g not in star_hit]
        if star_hit:
            score += 11
        if any(r.startswith("육합") for r in rels):
            score += 8
        if any(r.startswith("충") for r in rels):
            score -= 9
        if any(r.startswith("형") for r in rels):
            score -= 4
        if sw["unseong"] in ("장생", "관대", "임관", "제왕"):
            score += 3
        try:
            dw = engine.find_daewoon_at(chart["daewoon_struct"], f"{y}-06-01")
        except Exception:
            dw = None
        if dw:
            if dw.get("favor") == "용신·희신 포함":
                score += 5
            elif dw.get("favor") == "기신 포함":
                score -= 4
        rows.append({"year": y, "age": y - chart.get("birth_year", y), "pillar": sw["pillar"],
                     "stem": sw["stem"], "branch": sw["branch"], "stem_god": sw["stem_god"],
                     "branch_god": sw["branch_god"], "unseong": sw["unseong"],
                     "star": star_hit, "star_hidden": star_hidden, "relations": rels,
                     "other_relations": other_rels, "score": round(score),
                     "daewoon": dw["pillar"] if dw else None,
                     "daewoon_favor": dw.get("favor") if dw else None})
    rows.sort(key=lambda r: -r["score"])
    picked = []
    for r in rows:
        if all(abs(r["year"] - p["year"]) >= 2 for p in picked):
            picked.append(r)
        if len(picked) >= 4:
            break
    return sorted(picked, key=lambda r: r["year"])


def _marriage_daewoon_candidates(chart):
    gods = SPOUSE_STAR.get(chart.get("gender", "F"), SPOUSE_STAR["F"])[1]
    today = date.today().year
    cur = _current_daewoon(chart)
    age_cap = min(55, max(45, (today - int(chart.get("birth_year") or today)) + 15))
    rows = []
    for r in _daewoon_rows(chart):
        try:
            start_y = int(str(r["start_date"])[:4])
            start_age = int(r.get("start_age") or 0)
        except Exception:
            continue
        if start_y + 9 < today:
            continue
        if start_y > today + 30 or start_age > age_cap:
            continue
        score = 0
        reasons = []
        if r.get("stem_god") in gods and r.get("branch_god") in gods and r.get("stem_god") == r.get("branch_god"):
            score += 6
            reasons.append(f"천간 {r['stem']}·지지 {r['branch']}{_josa(r['branch'], '이')} 모두 {r['stem_god']}")
        elif r.get("stem_god") in gods:
            score += 3
            reasons.append(f"천간 {r['stem']}{_josa(r['stem'], '이')} {r['stem_god']}")
        if r.get("branch_god") in gods and r.get("stem_god") != r.get("branch_god"):
            score += 3
            reasons.append(f"지지 {r['branch']}{_josa(r['branch'], '이')} {r['branch_god']}")
        if any(x.startswith("육합 일") for x in (r.get("relations") or [])):
            score += 2
            reasons.append("일지와 육합")
        for raw in (r.get("relations") or []):
            if raw.startswith("육합 일"):
                continue
            lab = _dw_rel_label(raw)
            if lab and lab not in reasons:
                reasons.append(lab)
            if len(reasons) >= 3:
                break
        if any(x.startswith("충 일") for x in (r.get("relations") or [])):
            score -= 2
        if r.get("favor") == "용신·희신 포함":
            score += 1
        rows.append({**r, "m_score": score, "m_reasons": reasons, "is_current": r is cur})
    chrono = sorted(rows, key=lambda x: x.get("start_age", 0))
    picked = [r for r in rows if r["is_current"]][:1]
    for r in sorted(rows, key=lambda x: (-x["m_score"], x.get("start_age", 0))):
        if r in picked or r["m_score"] <= 0:
            continue
        picked.append(r)
        if len(picked) >= 3:
            break
    if len(picked) < 2:
        later = [r for r in chrono if r not in picked]
        if later:
            picked.append(later[0])
    if not picked and rows:
        picked = chrono[:1]
    return sorted(picked, key=lambda r: r.get("start_age", 0))


PALACE_TAG = {
    "비겁": "배우자를 친구처럼 대등하게 두고 싶어 합니다. 문제는 대등함과 주도권을 혼동한다는 것 — 내가 정한 방향과 다르면 웃으면서도 끝까지 내 쪽으로 끌고 갑니다.",
    "식상": "내가 먼저 챙기고 말로 이끄는 쪽입니다. 상대가 조용하면 서운함이 쌓이는데, 정작 그 서운함을 꺼내는 일도 내 몫이 됩니다.",
    "재성": "관계를 생활로 판단합니다. 감정보다 조건·일정·돈이 맞는지를 먼저 보고, 그 계산이 겉으로 드러나면 상대가 상처받습니다.",
    "관성": "관계에도 규칙과 책임을 먼저 둡니다. 상대가 약속을 어기면 감정보다 원칙이 먼저 나와 차갑게 보이고, 그 차가움이 상대를 지치게 합니다.",
    "인성": "보호받고 이해받는 쪽을 먼저 바랍니다. 상대가 내 마음을 알아채 주기를 기다리다가, 못 알아채면 말없이 마음을 닫습니다.",
}

GROWTH_NOTE = {
    "비겁": "혼자서도 끝까지 해내는 힘과, 사람을 오래 곁에 두는 의리가 있습니다.",
    "식상": "내가 만든 것을 세상에 내놓는 재주가 있고, 그 재주가 사람을 웃게 합니다.",
    "재성": "현실을 숫자로 잡는 감각과, 생활을 꾸려 내는 책임감이 있습니다.",
    "관성": "맡은 일을 끝까지 지고 가는 신뢰가 있고, 그 신뢰가 오래 쌓입니다.",
    "인성": "배운 것을 자기 것으로 정리해 남기는 힘과, 사람을 깊이 이해하는 눈이 있습니다.",
}

PALACE_LIKE = {
    "비겁": "친구처럼 대등한 사이",
    "식상": "표현이 오가는 사이",
    "재성": "생활을 함께 꾸리는 사이",
    "관성": "약속과 예의가 지켜지는 사이",
    "인성": "보호하고 보호받는 사이",
}

STAR_WHERE_MEAN = {
    "year": "년주는 먼 곳·소개·집안을 통해 닿는 인연",
    "month": "월주는 직장과 사회 활동에서 만나는 인연",
    "day": "일주는 내 일상 가장 가까운 자리에서 시작되는 인연",
    "hour": "시주는 아래 사람이나 늦게 이어지는 인연",
}


def _star_positions(chart, star):
    out = []
    for pos in ("year", "month", "day", "hour"):
        tg = (chart.get("ten_gods") or {}).get(pos) or {}
        if tg.get("stem_god") in star["gods"] or tg.get("branch_god") in star["gods"]:
            out.append(pos)
    return out


def _spouse_star_element(chart, star):
    for pos in ("year", "month", "day", "hour"):
        tg = (chart.get("ten_gods") or {}).get(pos) or {}
        if tg.get("stem_god") in star["gods"] and tg.get("stem"):
            return engine.element_of_stem(tg["stem"]), "stem"
        if tg.get("branch_god") in star["gods"] and tg.get("branch"):
            return engine.element_of_branch(tg["branch"]), "branch"
    for pos in ("year", "month", "day", "hour"):
        tg = (chart.get("ten_gods") or {}).get(pos) or {}
        for h in (tg.get("hidden") or [])[1:]:
            if h.get("god") in star["gods"]:
                return engine.element_of_stem(h["stem"]), "hidden"
    return "", ""


def _elem_rel(dm_elem, elem):
    """일간 오행 기준으로 다른 오행이 하는 일."""
    if not elem:
        return ""
    if elem == dm_elem:
        return "같은"
    if engine.ELEM_GEN.get(elem) == dm_elem:
        return "나를 낳는"
    if engine.ELEM_GEN.get(dm_elem) == elem:
        return "내가 낳는"
    if engine.ELEM_CTL.get(elem) == dm_elem:
        return "나를 누르는"
    if engine.ELEM_CTL.get(dm_elem) == elem:
        return "내가 누르는"
    return ""


PALACE_REL_SCENE = {
    "나를 낳는": {
        "head": "배우자 자리가 나를 채워 주는 구조",
        "body": ("생활에서 먼저 채워 주는 쪽이 상대입니다. 기분이 가라앉은 날 말하지 않아도 눈치채고 밥을 챙기고 주말 일정을 비워 주는 사람이 편합니다. "
                 "문제는 그 편안함이 굳는다는 것 — 받는 몫이 당연해지면 상대는 어느 순간 '이 사람은 나 없이도 잘 산다'고 판단하고, "
                 "먼저 마음을 접는 쪽은 늘 그 사람입니다. 한 달에 한 번은 내가 먼저 채우는 날을 정해 두지 않으면, 편안함이 무심함으로 읽힙니다."),
    },
    "내가 낳는": {
        "head": "배우자 자리에 내 기운이 흘러나가는 구조",
        "body": ("내가 먼저 챙기고 설명하고 길을 만들어 주는 쪽입니다. 상대의 일정을 대신 챙기고, 상대가 모르는 것은 미리 알아봐 두고, "
                 "관계의 불편한 대화도 내가 먼저 꺼냅니다. 여기까지는 장점인데, 문제는 그 다음입니다. 내가 낸 만큼을 나중에 조용히 계산하게 되고, "
                 "상대가 같은 방식으로 나를 챙기지 않으면 서운함이 말이 아니라 태도로 나옵니다. 챙긴 일을 한 번도 말하지 않으면 상대는 그 일이 있었는지도 모릅니다."),
    },
    "나를 누르는": {
        "head": "배우자 자리가 나를 조이는 구조",
        "body": ("상대의 기준과 속도가 내 생활을 정합니다. 어디서 무엇을 먹고 주말에 누구를 만나느냐 같은 사소한 결정에서 상대의 눈치를 먼저 보고, "
                 "그 눈치를 맞추는 데 익숙해집니다. 문제는 맞춰 주는 동안 쌓이는 피로가 말이 되지 않는다는 것 — 어느 날 갑자기 '이제 안 해'가 나오고, "
                 "상대는 그날 처음 듣습니다. 맞출 때마다 한 줄씩 말로 남기는 습관이 없으면, 순응은 오래가지 않고 반발로 끝납니다."),
    },
    "내가 누르는": {
        "head": "배우자 자리를 내가 관리하는 구조",
        "body": ("관계의 규칙을 내가 정합니다. 돈을 어떻게 쓸지, 집을 어떻게 유지할지, 사람을 언제 만날지를 내 기준으로 정리해 두고 "
                 "상대가 그 안에서 움직이면 편안합니다. 문제는 상대가 그 편안함에 익숙해져 스스로 제안하지 않게 된다는 것 — "
                 "데이트 코스도, 이사 계획도, 갈등의 해결도 늘 내 몫이 됩니다. 어느 순간 '이 사람은 나 없으면 아무것도 안 한다'는 생각이 들고, "
                 "그 생각이 존중을 깎습니다. 한 달에 한 번은 결정권을 통째로 넘겨 보세요."),
    },
    "같은": {
        "head": "배우자 자리에 나와 같은 기운이 앉은 구조",
        "body": ("닮은 사람끼리 붙습니다. 취향과 생활 리듬이 비슷해 초반이 편하고, 말이 길지 않아도 통합니다. 문제는 둘이 같은 방식으로 화를 낸다는 것 — "
                 "둘 다 물러서지 않으면 조용한 자존심 싸움이 길어지고, 둘 다 말을 아끼면 같은 집에서 각자의 방에 사는 기간이 생깁니다. "
                 "한쪽이 먼저 말문을 여는 규칙을 정해 두지 않으면, 닮은 점이 관계의 이유가 아니라 피로의 이유가 됩니다."),
    },
}

GOD_PASSAGE = {
    "비견": "동료·친구 모임", "겁재": "경쟁이 붙는 모임이나 동호회",
    "식신": "취미·요리·기술을 배우는 자리", "상관": "글·콘텐츠·발표하는 자리",
    "편재": "일과 돈이 오가는 자리, 영업·거래", "정재": "직장·관리하는 일자리",
    "편관": "책임이 무거운 조직, 소개 자리", "정관": "회사·공적인 자리, 소개",
    "편인": "배움·전문 공부·온라인 커뮤니티", "정인": "학교·자격·가르치는 자리",
}

AREA_SCENE = {
    "재물": "정산·견적·대출 조건을 확인하는 일", "사업": "새로 벌이는 일과 거래처",
    "직업": "평가·보고·이직 서류", "승진이직": "면접·발령·연봉 협상",
    "자산관리": "보험·연금·집 문서", "연애": "만남·고백·관계 정리",
    "결혼": "양가 인사·혼인 일정", "귀인": "도움을 청하는 일",
    "이사이동": "이사·출장·차량", "공부자격": "시험·자격·강의",
    "새프로젝트": "새 프로젝트·부업", "휴식재정비": "쉬는 일·병원·정리",
}

PALACE_HIDDEN_TONE = {
    "상관": "표면에서는 웃고 넘기지만 속에서는 상대의 말과 행동을 계속 채점합니다",
    "겁재": "겉으로는 양보하는데 속으로는 '내가 더 냈다'는 계산이 남습니다",
    "편관": "말하지 않은 채 상대를 시험하고, 기준에 못 미치면 조용히 마음을 닫습니다",
    "정관": "예의와 약속을 속으로 세고, 어긋난 순간부터 마음의 문을 반쯤 닫습니다",
    "편재": "지금 있는 사람보다 아직 오지 않은 가능성을 자꾸 떠올립니다",
    "정재": "생활의 안정을 기준으로 상대를 재고, 흔들리는 사람을 오래 견디지 못합니다",
    "식신": "편안함을 기준으로 사람을 고르고, 불편한 대화를 미루다 문제를 키웁니다",
    "편인": "혼자 정리하는 시간이 필요해, 상대는 갑자기 밀려났다는 느낌을 받습니다",
    "정인": "설명하지 않고 알아주기를 바라고, 못 알아채면 말없이 거리를 둡니다",
    "비견": "대등함을 원하면서 주도권은 놓지 않으려 합니다",
}

def build_marriage(chart, name=None):
    nm = _nm(chart, name)
    f = _facts(chart)
    ps, pillars = f["ps"], f["pillars"]
    dm, dm_elem = f["dm"], f["dm_elem"]
    pct = f["pct"]
    day_branch, day_god, day_unseong = f["day_branch"], f["day_god"], f["day_unseong"]
    bm = BRANCH_META.get(day_branch, {"read": day_branch, "image": day_branch, "palace": ""})
    star = f["spouse"]
    yong = f["yong"]
    y_pri, y_sec = yong.get("primary", ""), yong.get("secondary", "")
    avoid = yong.get("avoid") or []
    fav = set([y_pri, y_sec])
    strength = f["verdict"]
    gyeok = f["gyeok"]
    groups = f["wg"]
    years = _marriage_year_candidates(chart)
    dws = _marriage_daewoon_candidates(chart)
    cur_dw = _current_daewoon(chart)
    gen_me = [k for k, v in engine.ELEM_GEN.items() if v == dm_elem][0]
    my_gen = engine.ELEM_GEN[dm_elem]
    ctl_me = [k for k, v in engine.ELEM_CTL.items() if v == dm_elem][0]
    my_ctl = engine.ELEM_CTL[dm_elem]
    hap_partner = []
    for a, b in engine.YUKHAP:
        if a == day_branch:
            hap_partner.append(b)
        if b == day_branch:
            hap_partner.append(a)
    sam_partner = []
    for elem, tri in engine.SAMHAP.items():
        if day_branch in tri:
            sam_partner = [x for x in tri if x != day_branch]
    chung_partner = [b for a, b in engine.CHUNG if a == day_branch] + \
                    [a for a, b in engine.CHUNG if b == day_branch]
    star_positions = _star_positions(chart, star)
    star_elem, star_place = _spouse_star_element(chart, star)

    # --- 1장: 배우자궁 -----------------------------------------------------
    palace_group = GOD_GROUP_OF.get(day_god, "비겁")
    palace_note = PALACE_TAG.get(palace_group, "")
    if day_god in ("정관", "편관") and chart.get("gender") == "F":
        palace_note += (f" 여성 사주에서 배우자성인 {day_god}{_josa(day_god, '이')} 일지에 제자리를 잡았습니다. "
                        "인연이 '내 자리'에 앉은 구조라, 결혼이 삶의 중심축이 되기 쉽습니다.")
    elif day_god in ("정재", "편재") and chart.get("gender") == "M":
        palace_note += (f" 남성 사주에서 배우자성인 {day_god}{_josa(day_god, '이')} 일지에 제자리를 잡았습니다. "
                        "생활을 함께 꾸리는 인연이 자연스럽게 들어옵니다.")
    unseong_line = UNSEONG_SHARP.get(day_unseong, "")

    if f["day_rels"]:
        rel_bits = []
        for r in f["day_rels"][:3]:
            kind = r.get("type")
            verb, what = REL_MEANING.get(kind, ("작용한다", ""))
            rel_bits.append(f"{r.get('pair')}의 {kind} — {what}")
        rel_para = ("배우자궁에 직접 걸린 작용부터 보면 " + " / ".join(rel_bits) + ". "
                    "이 자리에 충이 오면 관계가 들어오는 방식이 사건처럼 급하고, 형이 오면 가까울수록 예의가 사라져 마찰이 반복됩니다. "
                    "파는 마무리가 흐려지는 신호라, 약속을 문서로 남기는 습관이 관계를 지킵니다.")
    else:
        rel_para = ("배우자궁이 원국 안에서 크게 흔들리지 않습니다. 극적인 사건보다 평범한 날의 반복으로 관계가 깊어지는 구조입니다. "
                    "대신 흔들림이 없다는 것은 먼저 나서지 않으면 아무 일도 일어나지 않는다는 뜻이기도 합니다.")

    # --- 2장: 배우자성 -----------------------------------------------------
    if star["total"] == 0:
        star_para = ("이 별이 없다는 것을 인연이 없다는 뜻으로 읽지는 않습니다. "
                     "인연의 기준이 밖에서 정해지지 않는다는 뜻입니다. "
                     "그래서 내가 세운 기준이 유일한 필터가 되는데, 문제는 그 기준이 말로 꺼내지지 않는다는 것 — "
                     "상대는 계속 시험받는 느낌을 받고, 나는 '이 사람이 아니다'라는 결론만 먼저 내립니다. "
                     "인연은 대운·세운으로 들어오는 구조라, 그 기운이 올 때 이미 곁에 있는 사람이 답이 되는 경우가 많습니다.")
    elif star["total"] == 1:
        where = f" {star['where'][0]}에 한 자리" if star["where"] else " 지장간 한 자리"
        star_para = (f"{star['label']}({star['who']})이{where} 있습니다. 별이 하나라는 것은 방향이 흐트러지지 않는다는 뜻입니다. "
                     "많은 사람에게 마음을 나누기보다 한 사람을 깊게 보는 쪽이고, 그 한 사람이 들어오는 데 시간이 걸릴 뿐 "
                     "한번 자리 잡으면 오래갑니다. 다만 그 하나가 지장간에만 있으면 마음은 있는데 표현이 없어, 상대가 먼저 지쳐 떠납니다.")
    elif star["total"] == 2:
        star_para = (f"{star['label']}({star['who']})이 원국에 두 자리 있습니다. 인연의 기회가 두 번 오는 구조입니다. "
                     "대신 선택지가 늘어날수록 기준이 흔들리기 쉬워, '나를 편하게 하는 사람'과 '나를 긴장시키는 사람'을 구분하는 눈이 중요합니다. "
                     "두 번째 인연을 첫 번째의 대안으로 쓰면 같은 실패를 반복합니다.")
    else:
        star_para = (f"{star['label']}({star['who']})이 원국에 {star['total']}개로 넉넉합니다. 사람을 향한 관심과 인연의 기회가 많은 구조입니다. "
                     "다만 배우자성이 과하면 관계의 기준이 사람마다 달라져, 확신 없이 시작한 관계가 오래 끌다 끝나는 일이 생깁니다. "
                     "처음부터 '이 사람과 10년을 살 수 있는가'를 기준으로 거르면 흔들림이 줄어듭니다.")

    star_qual = []
    if star["total"]:
        if star_elem in fav:
            star_qual.append(f"배우자성의 오행은 {star_elem}{_josa(star_elem, '으로')}, 이 사주에 필요한 용신·희신에 닿아 있습니다. "
                             "끌림이 실제로 삶을 편하게 해 주는 쪽이라, 배우자의 조언과 인맥이 내 일에 도움이 됩니다.")
        elif star_elem in avoid:
            star_qual.append(f"배우자성의 오행은 {star_elem}, 이 사주가 피해야 하는 기운입니다. 끌림은 강하지만 함께 살수록 소모가 커지니, "
                             "감정보다 생활 리듬이 맞는지를 먼저 확인해야 합니다.")
        else:
            star_qual.append("배우자성의 오행이 용신도 기신도 아닌 중간에 놓여 있습니다. 좋고 나쁨이 사람과 상황에 따라 갈리니, "
                             "상대를 바꾸려 하기보다 함께 맞춰 가는 노력이 결과를 좌우합니다.")
        if star["hidden"] and not star["visible"]:
            star_qual.append("겉으로 드러난 자리는 없고 지장간에만 숨어 있습니다. 마음은 있는데 표현하지 않아 인연을 놓치는 패턴이 생기니, "
                             "호감이 생기면 상대가 알아채도록 한 번은 말로 표현해야 합니다.")
        if star_positions:
            where_means = _join_kr([STAR_WHERE_MEAN[p] for p in star_positions])
            star_qual.append(f"자리로 보면 {where_means}입니다. 이 통로를 막지 않는 것이 인연을 부르는 가장 현실적인 방법입니다.")
    if not star_qual:
        star_qual.append("인연의 별이 원국 밖에서 오는 만큼, 새로운 사람을 만날 자리를 스스로 만드는 것이 가장 확실한 방법입니다.")

    # --- 3장: 대운 ---------------------------------------------------------
    dw_paras = []
    fav_used = False
    star_dw_used = False
    for r in sorted(dws, key=lambda x: x.get("start_age", 0)):
        age = r.get("start_age") or 0
        bits = []
        if r.get("stem_god") or r.get("branch_god"):
            bits.append(f"천간 {r['stem']}{_josa(r['stem'], '은')} {r['stem_god']}, 지지 {r['branch']}{_josa(r['branch'], '은')} {r['branch_god']}")
        rels = [_dw_rel_label(x) for x in (r.get("relations") or [])]
        rels = [x for x in dict.fromkeys(rels) if x]
        if rels:
            bits.append(_join_kr(rels[:3]))
        star_in_dw = any(g in (r.get("stem_god"), r.get("branch_god")) for g in star["gods"])
        if star_in_dw and age <= 45 and not star_dw_used:
            star_dw_used = True
            tail = "배우자성이 대운으로 들어오는 구간이라 만남이 관계로 이어지는 문턱이 낮아집니다. 다만 기다리기만 하면 지나가므로, 이 10년에는 사람을 만나는 판을 넓히는 쪽에 힘을 써야 합니다."
        elif star_in_dw and age <= 45:
            tail = "인연의 별이 한 번 더 들어오는 구간입니다. 앞선 구간에서 놓친 것이 있다면 이 10년에 형태를 바꿔 다시 옵니다. 같은 실수를 반복하지 않으려면 그때 무엇이 걸렸는지를 먼저 적어 두세요."
        elif star_in_dw:
            tail = "인연의 별은 들어오지만 삶의 틀이 이미 잡힌 시기라, 새로 시작하기보다 이미 있는 관계의 형태를 다시 정하는 쪽에 가깝습니다."
        elif any(x.startswith("충 일") for x in (r.get("relations") or [])):
            tail = "일지가 흔들리는 구간입니다. 관계가 들어오더라도 형태가 바뀌어 오니, 처음의 조건을 그대로 고집하면 오래가지 못합니다."
        elif r.get("favor") == "용신·희신 포함" and not fav_used:
            fav_used = True
            tail = "대운의 기운이 용신에 닿아, 일과 관계가 함께 풀리는 10년입니다. 관계만 따로 떼어 보지 말고 삶 전체의 흐름으로 읽으세요."
        elif r.get("favor") == "용신·희신 포함":
            tail = "이 구간도 용신이 받쳐 줍니다. 일이 먼저 풀리고 관계가 따라오는 순서라, 관계의 속도가 늦어도 조급해하지 마세요."
        else:
            tail = "관계의 사건보다 생활의 기반을 다지는 쪽에 쓰이는 10년입니다. 이때 만든 안정이 다음 인연의 그릇이 됩니다."
        dw_paras.append(f"{r['pillar']} 대운({age}~{age + 9}세, {_fmt_dw_window(r)}) — {' · '.join(bits)}. {tail}")

    # --- 4장: 세운 ---------------------------------------------------------
    year_paras = []
    used_year_tails = set()
    for yi, r in enumerate(years):
        bits = []
        if r["star"]:
            bits.append(f"{r['star'][0]}{_josa(r['star'][0], '이')} 세운 지지에 직접 서서 배우자성을 정면으로 건드립니다")
        elif r["star_hidden"]:
            bits.append(f"{r['star_hidden'][0]}{_josa(r['star_hidden'][0], '이')} 지장간으로 스며들어 인연이 조용히 시작됩니다")
        if r["relations"]:
            bits.append(f"일지와 {'·'.join(r['relations'])}{_josa(r['relations'][-1][-1], '이')} 걸립니다")
        if not bits:
            bits.append(f"{r['stem_god']}·{r['branch_god']}의 기운이 관계의 방향을 정리합니다")
        prefix = f"대운 {r['daewoon']} 위에서 " if r["daewoon"] else ""
        if r["score"] >= 75 and not r["star"] and not r["star_hidden"] and not r["relations"]:
            tail = [
                ("새 인연의 신호는 약하지만 지수가 높은 해라, 이미 아는 사람과의 관계가 한 단계 깊어지기 좋습니다. "
                 "새로 만나는 것보다 있던 인연을 다시 보는 쪽이 남습니다."),
                ("관계의 사건은 없는데 체감이 좋은 해입니다. 오래 연락이 끊긴 사람에게 먼저 안부를 넣어 보세요. "
                 "그 연락이 예상 밖의 자리에서 다시 이어집니다."),
                ("겉으로 조용한 해입니다. 대신 이 해에 만든 생활 습관이 다음 인연의 조건이 되니, "
                 "사는 곳과 일하는 방식부터 정리해 두세요."),
                ("지수가 높은데 배우자성이 직접 서지 않는 해입니다. 결혼을 서두르기보다 서로의 가족과 친구를 아는 사이가 되는 데 쓰세요."),
            ][yi % 4]
        elif r["score"] >= 75:
            tail = [
                "관계를 다음 단계로 넘기는 논의가 자연스러운 해입니다. 만남 자체보다 '이 사람과 어떻게 살 것인가'를 꺼내 보세요.",
                "주변의 인정이 따라오는 해입니다. 양가나 가까운 사람에게 관계를 말로 꺼내면 그 말이 관계를 단단하게 만듭니다.",
                "결정을 미루다 놓치기 쉬운 해입니다. 이 해 안에 답을 내지 않으면 다음 후보까지 공백이 길어집니다.",
                "관계의 속도가 갑자기 빨라지는 해입니다. 속도보다 서로의 생활 조건을 확인하는 순서를 지키세요.",
            ][(yi + 1) % 4]
        elif r["score"] >= 65:
            tail = [
                "작은 약속을 지키는 일이 쌓여 관계의 방향이 잡히는 해입니다. 확정을 서두르지 않으면 다음 해가 편해집니다.",
                "대화의 횟수가 관계의 질을 바꾸는 해입니다. 주에 한 번은 얼굴을 보거나 통화로 목소리를 확인하세요.",
                "큰 사건보다 생활의 조건을 맞추는 해입니다. 돈과 일정의 기준을 이 해에 말로 합의해 두면 다음이 편합니다.",
                "감정의 기복이 관계의 온도를 흔드는 해입니다. 기분이 가라앉은 날에 결정을 내리지 마세요.",
            ][yi % 4]
        else:
            tail = "관계의 사건보다 서로의 생활 조건을 확인하는 대화가 남는 해입니다. 큰 결정은 한 해 미루는 편이 안전합니다."
        if tail in used_year_tails:
            tail += (f" {r['pillar']} 세운의 12운성은 {r['unseong']}{_ira(r['unseong'])} "
                     + ("시작보다 마무리에 힘이 실리는 자리라, 이미 시작한 관계를 정리하는 쪽으로 쓰세요."
                        if r["unseong"] in ("쇠", "병", "사", "묘", "절") else
                        "앞으로 나아가는 자리라, 미뤄 둔 말을 이 해에 꺼내도 된다는 뜻입니다."))
        used_year_tails.add(tail)
        year_paras.append(f"{r['year']}년({r['pillar']}) · 만 {r['age']}세 — " + prefix + ". ".join(bits) +
                          f". 관계 지수 {r['score']}점, 흐름은 '{_year_flow_label(r['score'])}' 쪽입니다. " + tail)
    best = max(years, key=lambda y: y["score"]) if years else None
    if len(years) >= 2:
        near = [y for y in years if y["year"] <= years[0]["year"] + 4]
        if near and best in near and len(near) >= 2:
            window = (f"가장 가까운 {near[0]['year']}년({near[0]['pillar']})이 이 구간의 중심이고, "
                      f"{near[-1]['year']}년까지 관계를 다음 단계로 넘기기 좋은 흐름이 이어집니다.")
        elif near:
            window = (f"가장 가까운 후보는 {near[0]['year']}년({near[0]['pillar']})이고, 흐름이 가장 강한 해는 "
                      f"{best['year']}년({best['pillar']})입니다. 그 사이에 관계의 방향이 정해지기 쉬우니, "
                      "해를 기다리기보다 만남의 폭을 넓히는 쪽이 현실적입니다.")
        else:
            window = (f"가장 또렷한 후보는 {best['year']}년({best['pillar']})입니다. 특정 해를 기다리기보다 "
                      "관계가 무르익는 속도를 신뢰하세요.")
    else:
        window = "후보 연도의 간격이 고르지 않습니다. 특정 해를 기다리기보다 관계가 무르익는 속도를 신뢰하세요."

    # --- 5장: 어떤 사람 ----------------------------------------------------
    spouse_elem_hint = star_elem or y_pri or gen_me
    why_spouse = []
    why_spouse.append(
        f"이 사주가 필요로 하는 기운은 {y_pri}·{y_sec}이고, 배우자에게서 기대하는 기운은 {spouse_elem_hint}입니다. "
        f"배우자에게서 {ELEM_META.get(spouse_elem_hint, {}).get('kw', '')}의 결이 느껴지고, 함께 있으면 "
        f"{ELEM_META.get(y_pri, {}).get('verb', '')} 힘이 생기는 사람이 오래 편합니다.")
    why_spouse.append(
        f"일간 {dm}({dm_elem}) 기준으로 보면, 끌리는 사람과 편한 사람이 다릅니다. "
        f"나를 생해 주는 {gen_me} 쪽 사람은 내가 지칠 때 말없이 채워 주고, 내가 생해 주는 {my_gen} 쪽 사람에게는 내가 자꾸 더 내주게 됩니다. "
        f"그리고 나를 누르는 {ctl_me} 쪽은 긴장을 주는데, 그 긴장을 사랑으로 착각하면 오래 못 갑니다. "
        f"내가 누르는 {my_ctl} 쪽은 내가 책임지려는 마음이 앞서 상대가 편해하는 대신 내가 지칩니다.")
    if hap_partner or sam_partner:
        why_spouse.append(
            f"일지 {day_branch}와 짝이 맞는 지지는 {_join_kr([f'{b}(육합)' for b in hap_partner] + [f'{b}(삼합)' for b in sam_partner])}입니다. "
            "이 지지를 일지나 월지에 둔 사람과는 처음부터 말이 통하고 생활 리듬이 비슷하게 맞습니다. "
            + (f"반대로 {_join_kr(chung_partner)}{_josa(chung_partner[-1], '은')} 부딪히는 짝이라, 서로의 속도 차이를 인정하지 않으면 같은 문제로 반복해 다툽니다."
               if chung_partner else ""))
    if strength == "신강":
        why_spouse.append("이 사주는 기운이 강한 편이라 나를 눌러 주는 상대보다, 부드럽게 받아 주면서도 자기 중심이 있는 사람이 잘 맞습니다. "
                          "지나치게 맞춰 주기만 하는 사람은 시간이 지나면 내가 무심해집니다.")
    elif strength == "신약":
        why_spouse.append("이 사주는 기운이 얇은 편이라 에너지가 큰 사람과 있으면 쉽게 지칩니다. 말이 많고 일정이 빡빡한 사람보다 "
                          "생활의 속도가 느리고 안정된 사람이 오래 편합니다.")
    else:
        why_spouse.append("기운이 균형에 가까워 상대의 성향을 크게 가리지 않는 편입니다. 대신 그만큼 기준이 흐려질 수 있으니, "
                          "내가 반복해서 참는 지점을 기준으로 사람을 고르면 정확합니다.")

    # --- 6장: 반복되는 패턴 ------------------------------------------------
    risk = []
    bad_day = [r for r in f["day_rels"] if r.get("type") in ("충", "형", "해", "원진", "파")]
    if bad_day:
        kinds = _join_kr(list(dict.fromkeys([r.get("type") for r in bad_day])))
        risk.append(f"배우자궁에 {kinds}{_josa(kinds[-1], '이')} 걸려 있습니다. 싸움이 잦다는 뜻이 아니라, 감정이 쌓인 뒤에야 말이 나온다는 뜻입니다. "
                    "서운함이 생긴 날 안에 말로 꺼내는 습관 하나가 관계의 절반을 바꿉니다.")
    if groups["식상"] >= 3.5:
        risk.append(f"식상 세력이 {groups['식상']:.1f}로 많은 편입니다. 옳은 말로 상대를 몰아세우는 순간이 생기고, 그 말이 맞을수록 관계는 상합니다. "
                    "다툴 때 결론을 내려 하지 말고 24시간을 두는 규칙이 효과적입니다.")
    if groups["관성"] >= 3.5 and chart.get("gender") == "F":
        risk.append(f"관성 세력이 {groups['관성']:.1f}로 많은 편입니다. 상대의 기세에 눌리거나, 반대로 내가 관계의 규칙을 지나치게 정하려 합니다. "
                    "기대와 요구를 구분해 말하는 연습이 필요합니다.")
    if groups["비겁"] >= 3.5:
        risk.append(f"비겁 세력이 {groups['비겁']:.1f}로 많은 편입니다. 둘 다 물러서지 않으면 자존심 싸움이 길어집니다. "
                    "관계에서 '이기는 대화'를 포기하는 것이 유일한 해법입니다.")
    if groups["인성"] >= 3.5:
        risk.append(f"인성 세력이 {groups['인성']:.1f}로 많은 편입니다. 생각은 많은데 말로 꺼내지 않아 상대는 영문을 모른 채 서운해합니다. "
                    "머릿속 정리를 글로 해 두고 한 가지만 전달하는 방식이 잘 맞습니다.")
    if star["total"] >= 3:
        risk.append("배우자성이 많은 편이라 사람이 끊이지 않습니다. 문제는 선택이 아니라 정리입니다. "
                    "확신이 없는 관계를 오래 끌면 진짜 인연이 들어올 자리가 없어집니다.")
    if star["total"] == 0 and chart.get("gender") == "F":
        risk.append("인연의 별이 원국에 없다는 것은, 남자를 '조건'으로 재단하는 기준이 내 안에만 있다는 뜻입니다. "
                    "그 기준을 말로 꺼내지 않으면 상대는 이유를 모른 채 탈락하고, 나는 늘 같은 이유로 실망합니다.")
    if "관살혼잡" in _flags(f):
        risk.append("정관과 편관이 섞여 있어 기준이 두 개입니다. 편안함을 주는 사람에게는 책임을 요구하고, 책임지는 사람에게는 설렘을 요구합니다. "
                    "한 사람에게 두 가지를 다 기대하는 한 반복은 끝나지 않습니다.")
    if len(risk) < 2:
        top = f["ordered"][0][0]
        risk.append(f"이 사주에서 관계를 흔드는 것은 사건이 아니라 {top}({GROUP_META[top]['kw']})의 습관입니다. "
                    f"관계에서 '{GROUP_META[top]['love']}'의 결을 중요하게 여기는 만큼, 상대가 그 방식을 모를 때 서운함이 쌓입니다.")
    if len(risk) > 3:
        risk = risk[:3]
    if len(risk) < 2:
        risk.append("관계의 큰 위험 신호가 적다는 것은 안정적이라는 뜻이지만, 그만큼 대화를 미루기 쉽다는 뜻이기도 합니다. "
                    "한 달에 한 번은 서로의 요즘을 묻는 시간을 정해 두세요.")

    # --- 심화: 일지의 오행·지장간이 배우자 자리에서 하는 일 --------------------
    day_elem = engine.element_of_branch(day_branch)
    day_hidden = ((chart.get("ten_gods") or {}).get("day") or {}).get("hidden") or []
    hid_bits = [f"{h.get('stem')}({h.get('god')})" for h in day_hidden if h.get("stem")]
    rel_kind = _elem_rel(dm_elem, day_elem)
    scene = PALACE_REL_SCENE.get(rel_kind)
    if scene:
        hidden_tone = ""
        for h in day_hidden:
            tone = PALACE_HIDDEN_TONE.get(h.get("god") or "")
            if tone:
                hidden_tone = f" 특히 지장간의 {h.get('god')}{_josa(h.get('god'), '이')} 드러날 때는 {tone}."
                break
        palace_extra = (
            f"{_poss(nm)} 배우자 자리의 기운부터 보겠습니다. 일지 {day_branch}의 오행은 {day_elem}이고, "
            f"일간 {dm}({dm_elem})에게 '{rel_kind}' 자리입니다. {scene['head']}입니다. {scene['body']} "
            + (f"지지 {day_branch} 속에는 {', '.join(hid_bits)}{_josa(day_hidden[-1].get('god') or '', '이')} 겹겹이 들어 있습니다. "
               if hid_bits else "")
            + f"겉으로 드러난 {day_god} 하나가 전부가 아니라는 뜻입니다. " + hidden_tone
        ).strip()
    else:
        palace_extra = ""

    # --- 심화: 일지와 다른 기둥의 거리 -----------------------------------------
    pos_name = {"year": "년지", "month": "월지", "hour": "시지"}
    day_links = []
    for r in f["rels"]:
        positions = r.get("positions") or []
        if "day" not in positions:
            continue
        other = next((p for p in positions if p != "day"), None)
        if other:
            day_links.append(f"{pos_name[other]}와 {r.get('type')}")
    same_branch = [pos_name[p] for p in ("year", "month", "hour")
                   if ((ps.get(p) or {}).get("branch") == day_branch)]
    sam_partners = []
    for elem, tri in engine.SAMHAP.items():
        if day_branch in tri:
            for p in ("year", "month", "hour"):
                b = (ps.get(p) or {}).get("branch")
                if b in tri and b != day_branch:
                    sam_partners.append((pos_name[p], b, elem))
    palace_links = []
    if same_branch:
        palace_links.append(
            f"{_join_kr(same_branch)}{_josa(same_branch[-1], '이')} 일지 {day_branch}와 똑같은 글자로 겹쳐 있습니다. "
            "배우자 자리와 그 기둥의 영역이 같은 사건으로 엮인다는 뜻이라, 부부 문제와 집안·자녀 문제가 따로 오지 않습니다. "
            "시댁·처가 문제가 부부 싸움으로 번지고, 아이 문제가 관계의 온도를 통째로 바꾸는 식입니다. "
            "그럴 때 두 문제를 한 자리에서 풀려고 하면 반드시 한쪽이 상합니다. 무엇이 원인이고 무엇이 결과인지 먼저 나누세요.")
    for p_name, b, elem in sam_partners:
        palace_links.append(
            f"{p_name} {b}{_josa(b, '와')} 일지 {day_branch}가 같은 {elem} 삼합의 반쪽을 이룹니다. "
            f"그 영역의 사람이 내 배우자 자리와 같은 방향으로 움직인다는 뜻입니다. "
            "가족이 소개한 사람, 오래 다닌 직장에서 만난 사람처럼 이미 생활에 붙어 있던 인연이 관계로 이어지기 쉽습니다. "
            "반대로 그 영역이 흔들리는 해에는 관계까지 같이 흔들리니, 일이 힘든 시기에 관계를 새로 시작하는 것은 피하는 편이 낫습니다.")
    if day_links:
        palace_links.append(
            f"일지에 직접 걸린 작용은 {_join_kr(list(dict.fromkeys(day_links)))}입니다. "
            "이 작용이 있는 사주는 관계의 문제가 '감정'이 아니라 '일정과 조건'에서 먼저 터집니다. "
            "이사·이직·가족 일정처럼 생활의 틀이 바뀌는 순간에 말투가 거칠어지고, 그때 한 말이 오래 남습니다. "
            "중요한 결정이 있는 주에는 대화를 결정 다음 날로 미루세요.")
    palace_links_para = " ".join(palace_links)

    # --- 심화: 배우자성의 오행과 성향의 간극 -----------------------------------
    if star["total"] and star_elem:
        star_god_names = [g for g in star["gods"]]
        star_work = " / ".join(TEN_GOD_META.get(g, {}).get("work", "") for g in star_god_names if TEN_GOD_META.get(g))
        if star_elem not in fav and y_pri:
            star_gap = (
                f"끌리는 사람과 편한 사람이 다르다는 점을 먼저 말해야겠습니다. 배우자성의 오행은 {star_elem}인데, 이 사주가 필요로 하는 기운은 "
                f"{y_pri}입니다. {star_elem}의 결을 가진 사람에게서는 긴장과 설렘이 생기고, 실제로 오래 편한 사람은 {y_pri}의 결을 가진 쪽입니다. "
                f"그래서 처음 만난 사람에게 끌려 관계를 시작하고, 몇 달 뒤 '이 사람이 아닌데'라는 감각이 오는 패턴이 반복되기 쉽습니다. "
                "끌림을 무시하라는 뜻이 아니라, 끌림이 확인된 다음에 생활 리듬이 맞는지를 한 번 더 보라는 뜻입니다. "
                "같이 하루를 보내 보고, 돈 쓰는 방식과 아침에 일어나는 시간을 확인하는 것이 설렘보다 정확합니다.")
        else:
            star_gap = (
                f"배우자성의 오행은 {star_elem}{_josa(star_elem, '으로')}, 이 사주가 필요로 하는 기운에 닿아 있습니다. "
                "끌리는 사람이 곧 편한 사람인 드문 구조라, 감정이 생기면 생활도 같이 맞아 들어갑니다. "
                "문제는 그 편안함이 판단을 흐린다는 것 — 상대의 조건이나 생활 방식에서 걸리는 부분을 '나중에 맞추면 된다'고 넘기게 됩니다. "
                "결혼 전에 반드시 확인해야 할 세 가지는 돈을 쓰는 기준, 양가와의 거리, 그리고 갈등이 났을 때 누가 먼저 말을 거는지입니다.")
        star_work_line = f" 배우자성의 결은 {star_work} 쪽입니다. 이 사람은 관계에서 감정보다 자기 일의 리듬을 먼저 지키는 편이라, 그 리듬을 존중해 주는 쪽이 오래 갑니다." if star_work else ""
        star_extra = star_gap + star_work_line
    else:
        star_extra = ""
    # --- 심화: 인연이 들어오는 문 -------------------------------------------------
    PASSAGE = GOD_PASSAGE
    if star["total"] == 0:
        passages = [PASSAGE.get(f.get("month_god"), "직장"), PASSAGE.get(f.get("hour_god"), "일상")]
        passage_para = (
            f"배우자성이 없을 때 사람이 들어오는 문은 따로 있습니다. 이 사주에서는 월지의 {f.get('month_god') or '기운'}와 "
            f"시지의 {f.get('hour_god') or '기운'}{_josa(f.get('hour_god') or '기운', '이')} 그 문 역할을 합니다. 월지 쪽 문은 {passages[0]}, 시지 쪽 문은 {passages[1]}입니다. "
            "그래서 이 사주는 소개팅 앱이나 낯선 자리보다, 이미 하고 있는 일과 취미의 연장선에서 인연이 생깁니다. "
            "문제는 그 자리에서 '일하는 사람'으로만 보인다는 것 — 일을 잘 끝내는 모습만 보여 주고 자기 이야기를 꺼내지 않으면, "
            "상대는 호감은 있어도 다가울 명분을 찾지 못합니다. 일이 끝난 뒤 한 잔, 수업이 끝난 뒤 한 시간처럼 문이 열리는 틈을 일부러 만들어 두세요.")
    else:
        where_txt = _join_kr(star.get("where") or star.get("hidden_where") or [])
        where_means = " / ".join(STAR_WHERE_MEAN[p] for p in star_positions) if star_positions else ""
        passage_para = (
            f"인연이 들어오는 문은 배우자성이 놓인 자리입니다. 이 사주는 {where_txt or '지장간'} 쪽에서 문이 열립니다. "
            + (f"{where_means}. " if where_means else "")
            + "그 자리가 곧 만남의 통로라, 그 영역을 넓히는 일이 사람을 만나는 일과 같습니다. "
            "반대로 그 영역을 닫아 두면 다른 자리에서 아무리 사람을 만나도 관계로 이어지지 않습니다.")

    LOSS_SIGN = {
        "묘": "마음이 생겨도 표현하기 전에 안으로 갈무리합니다",
        "절": "호감이 생기면 금방 끊고 다시 시작하는 쪽을 택합니다",
        "태": "시작 전에 오래 재 보고, 그 사이에 상대가 지쳐 떠납니다",
        "병": "마음은 있는데 행동으로 옮기는 데 시간이 걸립니다",
        "사": "마음이 식으면 정리부터 하고, 그 결단이 너무 빠릅니다",
        "목욕": "마음을 정했다가 다시 재는 버릇이 있습니다",
        "제왕": "상대가 다가와야 움직이고, 내가 먼저 손을 내미는 데 자존심이 걸립니다",
        "관대": "보이는 모습을 먼저 갖추느라 속마음을 꺼낼 때를 놓칩니다",
        "건록": "생활이 안정될 때까지 관계를 미루고, 안정되면 그때는 시간이 없습니다",
        "쇠": "지난 관계의 기억과 비교하며 새 사람을 재단합니다",
        "양": "상대를 키워 주는 쪽에 익숙해, 나를 채워 주는 사람을 낯설어합니다",
    }
    loss_tail = LOSS_SIGN.get(day_unseong, "호감을 확인하는 데 시간이 걸립니다")
    if groups["인성"] >= 3:
        loss_tail += ". 여기에 인성 세력이 두꺼워 '아직 준비가 안 됐다'는 판단이 시작을 미룹니다"
    elif groups["식상"] >= 3:
        loss_tail += ". 여기에 식상이 앞서 말이 먼저 나가 호감을 확인하기도 전에 분위기가 달라집니다"
    loss_para = (
        f"이 사주가 인연을 놓치는 방식은 정해져 있습니다. 일지 {day_branch}의 12운성이 {day_unseong}{_ira(day_unseong)} {loss_tail}. "
        f"한번 놓치면 후회하는데, 다음에도 같은 자리에서 같은 방식으로 놓칩니다. "
        "그래서 필요한 것은 용기가 아니라 절차입니다. 호감이 생긴 날 안에 한 번은 연락하고, "
        "답이 늦어도 이틀 안에 두 번째 연락을 넣는 식으로 횟수를 정해 두면 이 습관이 끊깁니다.")

    # --- 심화: 지금 대운에서 할 일 -----------------------------------------------
    if cur_dw:
        dw_now = (
            f"지금 {cur_dw.get('pillar')} 대운({cur_dw.get('start_age')}~{cur_dw.get('start_age', 0) + 9}세)에서 할 일은 정해져 있습니다. "
            f"[{_fmt_dw_window(cur_dw)}] 이 10년은 {cur_dw.get('favor') or '중립'} 구간입니다. "
            + ("용신·희신이 받쳐 주는 구간이니 벌인 만큼 남습니다. 다만 결과가 늦게 보이는 시기라, 3년짜리 일을 시작하기에 가장 좋은 때입니다."
               if cur_dw.get("favor") == "용신·희신 포함" else
               "기신이 섞인 구간이라 새로 벌이기보다 정리하는 쪽이 남습니다. 이 10년에 손에 쥔 사람과 일을 가려내고, 남길 것을 골라 두세요."
               if cur_dw.get("favor") == "기신 포함" else
               "중립 구간이라 운이 밀어 주지도 막지도 않습니다. 그래서 선택이 그대로 결과가 됩니다. 이 10년에 정한 기준이 다음 구간을 통째로 바꿉니다.")
            + f" 이 대운 안에서 {star['label']}이 직접 들어오는 해가 관계의 문턱이 된다는 것만 기억하면 충분합니다. "
            "나머지 해는 사람을 알아 가는 데 쓰세요. 인연은 준비된 사람에게 카드처럼 건네지 않고, 이미 곁에 있던 사람의 얼굴이 새로 보이게 하는 방식으로 옵니다.")
    else:
        dw_now = ""

    # --- 심화: 대운의 순서 ------------------------------------------------------
    seq_rows = sorted(dws, key=lambda x: x.get("start_age", 0))
    if seq_rows:
        first, last = seq_rows[0], seq_rows[-1]
        fav_rows = [r for r in seq_rows if r.get("favor") == "용신·희신 포함"]
        gap_line = ""
        if len(seq_rows) >= 2:
            gap_line = (f"{first['pillar']} 대운이 끝나고 {seq_rows[1]['pillar']} 대운이 시작되는 사이의 공백을 주의하세요. "
                        "대운이 바뀌는 해에는 관계의 판이 새로 깔리는데, 그해에 시작한 만남은 다음 대운의 성격을 그대로 물려받습니다. "
                        "그래서 대운이 바뀌는 전후 1년은 '누구를 만나느냐'보다 '내가 어떤 상태이냐'를 먼저 정리하는 데 쓰는 편이 좋습니다.")
        elif fav_rows:
            gap_line = ("용신 대운 안에 있어 관계의 문이 비교적 열려 있는 구간입니다. 다만 이 구간을 지나면 같은 조건의 사람이라도 훨씬 수고롭게 느껴지니, "
                        "지금 곁에 있는 사람과의 관계를 정리하는 결정을 미루지 마세요.")
        seq_txt = _join_kr(["{}{}({}세~)".format(r["pillar"], "", r.get("start_age")) for r in seq_rows])
        dw_seq_para = (
            f"이 사주의 인연 대운을 나열해 보면 {seq_txt} 순서입니다. "
            f"그중 관계의 문이 열리는 대운은 {_join_kr([r['pillar'] for r in seq_rows if r['m_score'] > 0]) or seq_rows[0]['pillar']}입니다. "
            "대운은 그 자체로 결혼을 만들어 주지 않습니다. 대운이 깔리는 동안 내 생활의 틀이 바뀌고, 그 틀에 맞는 사람이 들어오는 구조입니다. "
            "그래서 인연 대운에 해야 할 일은 사람을 찾는 것이 아니라, 내가 살고 싶은 생활을 먼저 만들어 두는 것입니다. "
            + gap_line)
    else:
        dw_seq_para = ""

    # --- 심화: 문이 열리는 해를 준비하는 순서 ----------------------------------
    if years:
        first_year = years[0]
        prep = (
            f"시기 이야기를 준비의 언어로 바꿔 보겠습니다. 가장 가까운 후보 {first_year['year']}년({first_year['pillar']})은 "
            f"{first_year['stem_god']}·{first_year['branch_god']}의 해입니다. "
            "이 해가 오기 전 12개월 동안 해 둘 일은 세 가지입니다. "
            "첫째, 지금 관계가 있다면 서로의 생활 조건(돈, 직장, 사는 곳)을 한 번은 말로 확인해 두세요. "
            "둘째, 관계가 없다면 소개·직장·취미 중 하나를 골라 사람을 만나는 자리를 정기적으로 만드세요. "
            "셋째, 몸과 일정의 리듬을 정리하세요. 인연은 여유가 있는 사람에게 먼저 보입니다. "
            "이 세 가지가 되어 있으면 후보 연도는 그냥 지나가는 해가 아니라 실제로 문이 열리는 해가 됩니다.")
    else:
        prep = ""

    # --- 심화: 피해야 할 유형 --------------------------------------------------
    avoid_people = []
    if chung_partner:
        avoid_people.append(f"{_join_kr(chung_partner)}의 결을 가진 사람")
    if avoid:
        avoid_people.append(f"{'·'.join(avoid)} 기운이 강한 사람")
    caution_text = (f"거리가 필요한 유형도 분명합니다. {_join_kr(avoid_people)}은 처음의 끌림이 강한 대신 생활에서 부딪히는 간격이 좁습니다. "
                    if avoid_people else
                    "거리가 필요한 유형은 특정 글자로 정해지지 않습니다. 대신 이 사주에서는 '나를 긴장시키는 사람'이 늘 같은 방식으로 다가옵니다. ")
    avoid_type_para = (caution_text +
                       f"특히 {TEN_GOD_CAUTION.get(day_god, '서로의 속도를 맞추지 못하는 것')}{_josa(TEN_GOD_CAUTION.get(day_god, '것'), '이')} 반복되는 상대와는 오래 가기 어렵습니다. "
                       "이런 관계는 싸움으로 끝나지 않고, 어느 순간 말수가 줄고 일정이 어긋나면서 조용히 멀어집니다. "
                       "그 조용한 이별이 이 사주에 가장 큰 상처를 남깁니다. "
                       "상대를 고르는 기준을 세 줄로 적어 보세요. '대화가 되는가', '생활 리듬이 맞는가', '갈등 뒤에 먼저 말을 거는 사람인가'. "
                       "세 줄에 모두 표시가 되지 않으면 서두르지 마세요.")

    # --- 심화: 이별이 오는 방식과 회복 -------------------------------------------
    if bad_day or groups["식상"] >= 3.5 or star["total"] == 0:
        break_para = (
            "이 사주에서 관계가 끝나는 방식은 싸움이 아닙니다. "
            + ("배우자궁에 흉작용이 있어 불만이 쌓이다 한 번에 터집니다. 터질 때 하는 말이 정확하고, 그 정확함이 상대에게는 오래 남습니다."
               if bad_day else
               "말이 앞서는 구조라 다툼 자체는 금방 끝나는데, 그때 오간 말이 남아 다음 다툼의 재료가 됩니다.")
            + (" 배우자성이 없는 구조에서는 상대가 아니라 내 기준이 먼저 문을 닫습니다. "
               if star["total"] == 0 else " ")
            + "그래서 이별 뒤에 오는 감정은 후회보다 '역시'라는 확인입니다. 그 확인이 다음 관계에서도 같은 기준을 들게 합니다. "
            "헤어진 관계가 있다면, 그 사람의 어떤 장면에서 마음이 닫혔는지를 한 줄로 적어 보세요. "
            "그 한 줄이 다음 사람을 고르는 기준이 되고, 그 기준을 말로 꺼낼 수 있으면 같은 이별을 반복하지 않습니다.")
    else:
        break_para = ""

    # --- 심화: 실행 전략 --------------------------------------------------------
    exec_bits = []
    if bad_day:
        exec_bits.append("서운함이 생긴 날, 그날 안에 한 문장으로 말하기")
    if groups["식상"] >= 3.5:
        exec_bits.append("다툼이 길어지면 24시간 뒤에 다시 말하기")
    if groups["인성"] >= 3.5:
        exec_bits.append("머릿속 정리를 세 줄로 적어서 전달하기")
    if star["total"] == 0:
        exec_bits.append("한 달에 한 번, 조건 없이 만나는 자리 만들기")
    if groups["비겁"] >= 3.5:
        exec_bits.append("관계에서 '이기는 대화'를 일부러 포기하기")
    while len(exec_bits) < 3:
        for cand in ("주 1회, 상대의 하루를 묻는 시간 정하기",
                     "돈과 일정의 기준을 관계 초반에 말로 합의하기",
                     "결정이 필요한 대화는 결정 다음 날로 미루기"):
            if cand not in exec_bits:
                exec_bits.append(cand)
            if len(exec_bits) >= 3:
                break
    exec_para = ("오늘부터 바꿀 수 있는 것은 세 가지입니다. "
                 + " ".join(f"{i + 1}) {b}." for i, b in enumerate(exec_bits[:3]))
                 + " 이 세 가지는 사주를 바꾸는 일이 아니라, 사주가 반복해서 만드는 장면을 한 번씩 끊는 일입니다. "
                 "관계의 결과는 큰 결심이 아니라 그 장면에서 무엇을 했는지로 정해집니다.")

    chapters = [
        {"no": 1, "title": "배우자궁 — 함께 사는 사람의 자리",
         "subtitle": f"일지 {day_branch}({bm['read']}) · {day_god} · {day_unseong}",
         "paragraphs": [
             f"배우자의 자리는 태어난 날의 지지, 곧 일지입니다. {_poss(nm)} 일지는 {day_branch}({bm['read']}), "
             f"'{bm['image']}'의 자리입니다. 그 위에 {day_god}{_josa(day_god, '이')} 앉았고 12운성은 {day_unseong}"
             f"({UNSEONG_READ.get(day_unseong, '')})입니다. {bm['palace']}",
             f"이 자리에서 {_subj_ga(nm)} 반복하는 태도가 있습니다. {palace_note} {unseong_line}",
             palace_extra,
             rel_para,
             palace_links_para,
             _unknown_note(chart),
         ],
         "bullets": [
             f"배우자의 인상 — {day_branch}의 결({bm['image']})과 {TEN_GOD_META.get(day_god, {}).get('love', day_god)}의 결이 겹칩니다.",
             f"관계의 리듬 — 12운성 {day_unseong}, {UNSEONG_READ.get(day_unseong, '')}의 분위기가 결혼 생활에 흐릅니다.",
             "조심할 지점 — 배우자궁은 '상대'보다 '내가 그 자리에서 반복하는 방식'을 먼저 보여 줍니다.",
         ]},
        {"no": 2, "title": "인연의 별 — 배우자성이 놓인 자리",
         "subtitle": f"{star['label']} {star['total']}개 (겉 {star['visible']} · 속 {star['hidden']})",
         "paragraphs": [
             f"배우자를 상징하는 별은 {GENDER_LABEL.get(chart.get('gender'), '')} 사주에서 {star['label']}입니다. "
             f"{_poss(nm)} 원국에는 이 별이 겉으로 {star['visible']}개, 지장간에 {star['hidden']}개로 모두 {star['total']}개 있습니다."
             + (f" 자리는 {_join_kr(star['where'])}입니다." if star["where"] else " 겉으로 드러난 자리는 없습니다.")
             if star["total"] else
             f"배우자를 상징하는 별은 {GENDER_LABEL.get(chart.get('gender'), '')} 사주에서 {star['label']}입니다. "
             f"{_poss(nm)} 원국에는 이 별이 겉으로도, 지장간에도 보이지 않습니다.",
            star_para,
             *star_qual,
             star_extra,
             passage_para,
             loss_para,
         ]},
        {"no": 3, "title": "인연이 강해지는 대운",
         "subtitle": "10년 단위로 바뀌는 관계의 판",
         "paragraphs": [
             f"대운은 10년마다 바뀌는 큰 계절입니다. 이 사주는 {chart.get('daewoon_struct', {}).get('direction', '')}으로 흐르고, "
             + (f"첫 대운이 생후 {chart.get('daewoon_struct', {}).get('months', 0)}개월에 시작했습니다. "
                if chart.get("daewoon_struct", {}).get("years", 0) == 0 else
                f"대운수는 {chart.get('daewoon_struct', {}).get('years', 0)}년"
                + (f" {chart.get('daewoon_struct', {}).get('months', 0)}개월입니다. "
                   if chart.get("daewoon_struct", {}).get("months", 0) else "입니다. "))
             + (f"지금은 {cur_dw['pillar']} 대운({cur_dw.get('start_age')}~{cur_dw.get('start_age', 0) + 9}세) 안에 있습니다. " if cur_dw else "")
             + "결혼은 세운의 사건이지만, 그 사건을 감당할 판은 대운이 만듭니다.",
             dw_seq_para,
             *dw_paras,
             dw_now,
         ]},
        {"no": 4, "title": "결혼 시기 — 문이 열리는 해",
         "subtitle": "세운 간지 · 배우자성 · 일지 합충 · 용신을 함께 본 결과",
         "paragraphs": [
             "시기는 세운이 배우자성과 배우자궁을 건드리는 해로 봅니다. 여기에 그해의 관계 지수와 대운의 용신·기신 여부를 겹쳐 후보를 추렸습니다. "
             "아래 연도는 '이 해에 결혼한다'는 예언이 아니라, 관계를 다음 단계로 넘기기 좋은 흐름이 오는 순서입니다.",
             *year_paras,
             window + " 다만 시기는 사람과 조건이 절반입니다. 같은 해라도 만나는 사람이 없으면 흐름은 그냥 지나갑니다.",
             prep,
             (f"후보 사이가 {years[1]['year'] - years[0]['year']}년 벌어졌습니다. 그 사이 해들은 결혼의 사건보다 "
              "생활을 정비하고 사람을 알아 가는 시기로 보면 됩니다.")
             if len(years) >= 2 and years[1]["year"] - years[0]["year"] > 3 else "",
             "세운만으로 결혼을 단정하지는 않습니다. 대운이 배우자성을 받쳐 주지 않으면 세운의 신호는 짧은 만남으로 끝나기 쉽고, "
             "반대로 대운이 좋으면 세운이 조용해도 관계가 자연스럽게 깊어집니다.",
         ]},
        {"no": 5, "title": "어떤 사람이 어울리나",
         "subtitle": f"용신 {y_pri}·{y_sec} · 일간 {dm}({dm_elem}) 기준",
         "paragraphs": why_spouse + [avoid_type_para],
         "bullets": [
             f"{ELEM_META.get(y_pri, {}).get('kw', '')}의 결 — {ELEM_META.get(y_pri, {}).get('place', '')}에서 편안함을 느끼는 사람.",
             f"생활의 속도 — {ELEM_META.get(y_pri, {}).get('season', '')}의 리듬처럼 급하지 않고 자기 주기가 있는 사람.",
             f"대화의 방식 — {PALACE_LIKE.get(GOD_GROUP_OF.get(day_god, '비겁'), '서로의 말을 끝까지 듣는 사이')}가 편한 사람.",
             "나를 살리는 쪽 — 내가 더 내주기만 하는 관계보다, 내 빈 곳을 채워 주는 관계.",
         ]},
        {"no": 6, "title": "피해야 할 패턴과 관계의 기술",
         "subtitle": "원국 구조에서 반복되는 신호",
         "paragraphs": [
             *risk,
             (f"반대로 이 사주의 강점은 분명합니다. {GROWTH_NOTE.get(GOD_GROUP_OF.get(day_god, '비겁'), '')} "
              if GROWTH_NOTE.get(GOD_GROUP_OF.get(day_god, '비겁')) else ""),
             exec_para,
             break_para,
             "정리하면 세 가지입니다. 첫째, 감정이 식기 전에 말합니다. 둘째, 상대를 고치려 하지 않고 조건을 맞춥니다. "
             "셋째, 관계의 속도를 남과 비교하지 않습니다. 사주는 타고난 결을 보여 줄 뿐, 그 결을 어떻게 다룰지는 매일의 선택에 달려 있습니다.",
             f"{_poss(nm)} 사주는 {gyeok}의 틀 안에서 움직입니다. 이 틀이 요구하는 것은 화려한 사건이 아니라 "
             "자기 자리를 지키는 꾸준함이고, 결혼도 같은 원리로 풀립니다.",
         ]},
    ]

    lede = (f"{_poss(nm)} 배우자 자리는 일지 {day_branch}, 그 위에 {day_god}{_josa(day_god, '이')} 앉아 있습니다. "
            + (f"인연의 별인 {star['label']}은 원국에 하나도 없고, 지장간에도 없습니다. "
               if star["total"] == 0 else
               f"인연의 별인 {star['label']}은 원국에 {star['total']}개"
               + ("이고, 모두 겉으로 드러나 있습니다. " if star["visible"] == star["total"] else
                  (f", 그중 겉으로 드러난 것이 {star['visible']}개입니다. " if star["visible"] else "이고, 겉으로 드러난 자리는 없습니다. ")))
            + "결혼의 문은 대운과 세운이 이 자리를 건드리는 해에 열립니다.")
    keys = [f"일지 {day_branch} · {day_god}", f"{star['label']} {star['total']}개",
            f"용신 {y_pri} · 희신 {y_sec}"]
    if dws:
        keys.append(f"인연 대운 {dws[0]['pillar']}")
    if best:
        keys.append(f"결혼 후보 {best['year']}년")
    basis = [
        f"원국 {pillars.get('year', '')} · {pillars.get('month', '')} · {pillars.get('day', '')} · {pillars.get('hour') or '시 미상'}",
        f"일간 {dm}({dm_elem}) · {strength} · {gyeok}",
        f"용신 {y_pri} / 희신 {y_sec}" + (f" / 기신 {', '.join(avoid)}" if avoid else ""),
    ]
    return _assemble("marriage", nm, lede, keys, chapters, basis)

# ---------------------------------------------------------------------------
# 6. 2027 신년운세 — 丁未가 원국 어느 기둥을 어떻게 건드리는지
# ---------------------------------------------------------------------------

def _month_advice(pillar, god, score, favor=None, avoid=None, month=1):
    favor, avoid = favor or set(), avoid or set()
    base = {
        "정관": "보고·평가가 몰리는 달 — 성과를 문서로 남기세요",
        "편관": "책임이 무거워지는 달 — 무리한 일정은 줄이세요",
        "정재": "돈의 흐름이 움직이는 달 — 정산을 미루지 마세요",
        "편재": "기회가 지나가는 달 — 잡을 것만 잡으세요",
        "식신": "표현이 통하는 달 — 미뤄 둔 제안을 꺼내세요",
        "상관": "말이 앞서는 달 — 맞는 말도 부드럽게",
        "정인": "배우기 좋은 달 — 자격·문서를 정리하세요",
        "편인": "혼자 파고들기 좋은 달 — 결정은 미루세요",
        "비견": "사람이 모이는 달 — 돈 약속은 문서로",
        "겁재": "경쟁이 붙는 달 — 주도권 다툼을 피하세요",
    }.get(god, "사람과 일이 얽히는 달 — 우선순위를 먼저 정하세요")
    e_stem = engine.element_of_stem(pillar[0])
    e_branch = engine.element_of_branch(pillar[1])
    if (e_stem in favor) or (e_branch in favor):
        extra = {0: " 필요한 기운이 들어와 막힘이 덜합니다.", 1: " 몸이 가볍고 판단이 또렷합니다.",
                 2: " 기운의 균형이 맞아 밀어붙일 만합니다."}[(month - 1) % 3]
    elif (e_stem in avoid) or (e_branch in avoid):
        extra = {0: " 기운이 과해져 감정 소모가 생깁니다.", 1: " 속도를 줄이면 손실이 적습니다.",
                 2: " 확장보다 정리가 낫습니다."}[(month - 1) % 3]
    else:
        extra = " 평소의 리듬을 지키는 쪽이 이득입니다."
    if score >= 75:
        extra += " 한 걸음 더 나가도 좋습니다."
    elif score <= 55:
        extra += " 큰 결정은 다음 달로 미루세요."
    return f"{base}.{extra}"


def _natal_stem_hits(chart, stem):
    ps = chart.get("pillars_struct") or {}
    out = []
    for pos in ("year", "month", "day", "hour"):
        s = (ps.get(pos) or {}).get("stem")
        if not s:
            continue
        if any({stem, s} == set(x) for x in engine.CHEONGAN_HAP):
            out.append((pos, s, "합"))
        elif any({stem, s} == set(x) for x in engine.CHEONGAN_CHUNG):
            out.append((pos, s, "충"))
    return out


def _natal_branch_hits(chart, branch):
    ps = chart.get("pillars_struct") or {}
    out = []
    for pos in ("year", "month", "day", "hour"):
        b = (ps.get(pos) or {}).get("branch")
        if not b:
            continue
        if any({branch, b} == set(x) for x in engine.YUKHAP):
            out.append((pos, b, "육합"))
        if any({branch, b} == set(x) for x in engine.CHUNG):
            out.append((pos, b, "충"))
        if any({branch, b} == set(x) for x in engine.PA):
            out.append((pos, b, "파"))
        if any({branch, b} == set(x) for x in engine.HAE):
            out.append((pos, b, "해"))
        if any({branch, b} == set(x) for x in WONJIN):
            out.append((pos, b, "원진"))
        for tri in engine.HYEONG_TRI:
            if branch in tri and b in tri and branch != b:
                out.append((pos, b, "형"))
        if {branch, b} == {"子", "卯"}:
            out.append((pos, b, "형"))
        if branch == b and branch in engine.JAHYEONG:
            out.append((pos, b, "자형"))
    return out


HIT_MEAN = {
    "합": "묶여서 그 영역이 함께 움직입니다",
    "충": "정면으로 흔들려 그 영역에 변동이 생깁니다",
    "파": "약속과 마무리가 느슨해집니다",
    "해": "오해와 뒷말이 끼어듭니다",
    "원진": "이유 없이 서먹해집니다",
    "형": "규칙과 자존심이 부딪혀 마찰이 생깁니다",
    "자형": "같은 자리에서 같은 생각을 반복합니다",
}


def _johu_shift_para(f, sw):
    """원국 계절의 냉난조습에 세운의 화토수가 어떻게 더해지는지."""
    season = f["season"]
    natal = season.get("johu", "")
    y_elem = engine.element_of_stem(sw["stem"])
    b_elem = engine.element_of_branch(sw["branch"])
    adds = []
    if y_elem in ("火", "土") or b_elem in ("火", "土"):
        adds.append("火·土")
    if y_elem in ("水", "金") or b_elem in ("水", "金"):
        adds.append("水·金")
    if not adds:
        return ""
    add = adds[0]
    if natal == "한랭" and add == "火·土":
        return ("원국의 계절이 한랭한데 이 해의 丁未는 火와 마른 土입니다. 얼어 있던 사주에 처음 들어오는 온기라, "
                "몸이 풀리고 미뤄 둔 일이 움직이기 시작합니다. 다만 마른 흙은 물을 더 말리므로, 한 번에 다 태우면 다음 해가 빕니다.")
    if natal == "한랭":
        return ("원국이 한랭한데 이 해에도 水·金이 더해집니다. 온기가 필요한 사주에 찬 기운이 겹치니, "
                "몸을 따뜻하게 두고 결정을 서두르지 않는 편이 안전합니다.")
    if natal in ("조열", "건조") and add == "火·土":
        return ("원국이 이미 마르고 뜨거운데 이 해의 丁未가 火와 마른 土를 더합니다. 열기가 겹쳐 판단이 급해지고, "
                "관계와 몸에 열이 오릅니다. 물과 쉼을 일정에 먼저 넣어야 합니다.")
    if natal in ("조열", "건조"):
        return ("원국이 마르고 뜨거운데 이 해에 水·金이 들어옵니다. 메마른 판에 물이 대어지니, "
                "막혀 있던 일이 풀리고 생각이 식습니다. 이 해의 기회는 냉정해질 때 옵니다.")
    if add == "火·土":
        return ("원국의 계절이 습윤한데 이 해에 火·土가 들어옵니다. 눅눅한 기운이 마르면서 "
                "미뤄 둔 일이 정리되고 몸이 가벼워집니다.")
    return ("원국의 계절이 습윤한데 이 해에 水·金이 더해집니다. 물기가 더해져 생각은 깊어지지만 "
            "실행이 무거워지니, 결정에 마감을 정해 두세요.")


def build_newyear(chart, name=None, year=2027):
    nm = _nm(chart, name)
    f = _facts(chart)
    ps, pillars = f["ps"], f["pillars"]
    dm, dm_elem = f["dm"], f["dm_elem"]
    pct = f["pct"]
    strength = f["verdict"]
    gyeok = f["gyeok"]
    yong = f["yong"]
    y_pri, y_sec = yong.get("primary", ""), yong.get("secondary", "")
    avoid = yong.get("avoid") or []
    star = f["spouse"]
    groups = f["group_tot"]
    sw = engine.sewoon_for(year, dm)
    prev = engine.sewoon_for(year - 1, dm)
    luck = _luck(chart, sw["stem"], sw["branch"])
    luck_prev = _luck(chart, prev["stem"], prev["branch"])
    overall = _avg(luck)
    overall_prev = _avg(luck_prev)
    rank = sorted(luck.items(), key=lambda kv: -kv[1])
    top3, low3 = rank[:3], rank[-3:]
    try:
        dw = engine.find_daewoon_at(chart["daewoon_struct"], f"{year}-06-01")
    except Exception:
        dw = None
    terms = engine.solar_terms_year(year)
    ipchun = terms["입춘"]["local"]
    month_rows = []
    for m in engine.monthly_for(year, dm):
        scores = _luck(chart, m["pillar"][0], m["branch"])
        avg = _avg(scores)
        month_rows.append({
            "month": m["month"], "pillar": m["pillar"], "start_term": m["start_term"],
            "start": m["start"][:10], "branch": m["branch"],
            "god": m["branch_god"], "score": avg,
            "label": _grade(avg), "advice": _month_advice(m["pillar"], m["branch_god"], avg, set([y_pri, y_sec]), set(avoid), m["month"]),
        })
    best_months = sorted(month_rows, key=lambda r: -r["score"])[:3]
    worst_months = sorted(month_rows, key=lambda r: r["score"])[:3]
    gongmang = (chart.get("gongmang") or {}).get("gongmang") or []
    is_gongmange = sw["branch"] in gongmang
    elem_of_stem = engine.element_of_stem(sw["stem"])
    elem_of_branch = engine.element_of_branch(sw["branch"])
    favor_hit = [e for e in (elem_of_stem, elem_of_branch) if e in (y_pri, y_sec)]
    avoid_hit = [e for e in (elem_of_stem, elem_of_branch) if e in avoid]
    stem_hits = _natal_stem_hits(chart, sw["stem"])
    branch_hits = _natal_branch_hits(chart, sw["branch"])
    hidden_gods = [engine.ten_god(dm, h) for h in engine.HIDDEN[sw["branch"]]]
    star_visible = [g for g in star["gods"] if g in (sw["stem_god"], sw["branch_god"])]
    star_hidden = [g for g in star["gods"] if g in hidden_gods and g not in star_visible]

    # --- 1장: 丁未의 작용 ---------------------------------------------------
    stem_line = (f"{year}년의 세운은 {sw['pillar']}입니다. 천간 {sw['stem']}({elem_of_stem}){_josa(sw['stem'], '은')} "
                 f"일간 {dm}에게 {sw['stem_god']}, 지지 {sw['branch']}({elem_of_branch}){_josa(sw['branch'], '은')} "
                 f"{sw['branch_god']}{_josa(sw['branch_god'], '으로')} 들어옵니다. 12운성으로는 {sw['unseong']}"
                 f"({UNSEONG_READ.get(sw['unseong'], '')})입니다.")
    if stem_hits:
        parts = []
        for pos, s, kind in stem_hits:
            parts.append(f"{POS_KR[pos]} {s}{_josa(s, '와')} {kind}")
        areas = _join_kr([f"{POS_AREA_SHORT[pos]}({POS_JI[pos]})" for pos, _s, _k in stem_hits])
        stem_para = (f"천간 {sw['stem']}{_josa(sw['stem'], '은')} 원국의 " + _join_kr(parts) + "을 이룹니다. "
                     f"천간은 겉으로 드러나는 태도와 말의 자리라, 이 해에는 특히 {areas}의 말과 결정이 눈에 띄게 달라집니다. "
                     + ("합은 묶임이라 좋은 쪽으로도 나쁜 쪽으로도 오래갑니다. 끌려가며 결정하지 않도록 한 번은 서서 확인해야 합니다."
                        if any(k == "합" for _, _, k in stem_hits) else
                        "충은 정면 충돌이라 피할 수 없습니다. 미루면 더 크게 터지니 먼저 꺼내는 쪽이 손해가 적습니다."))
    else:
        stem_para = (f"천간 {sw['stem']}과 정면으로 부딪히거나 묶이는 글자는 원국 천간에 없습니다. "
                     "그래서 이 해의 변화는 겉으로 크게 드러나지 않고, 안에서 방향이 바뀌는 방식으로 옵니다. "
                     "남들이 보기에는 조용한데 본인은 이미 결정을 내리고 있는 해입니다.")
    if branch_hits:
        grouped = {}
        for pos, b, kind in branch_hits:
            grouped.setdefault((pos, b), []).append(kind)
        parts = []
        for (pos, b), kinds in grouped.items():
            kind_txt = "·".join(kinds)
            parts.append(f"{POS_JI[pos]} {b}와 {kind_txt}{_josa(kind_txt, '이')} 걸립니다({HIT_MEAN.get(kinds[0], '')})")
        branch_para = (f"지지 {sw['branch']}{_josa(sw['branch'], '은')} 원국의 " + " / ".join(parts) + ". "
                       "지지는 생활의 무대라, 이 작용이 나오는 영역에서 실제 사건이 생깁니다. "
                       + (f"특히 {POS_AREA_SHORT[branch_hits[0][0]]}{_josa(POS_AREA_SHORT[branch_hits[0][0]], '이')} 먼저 흔들립니다."
                          if branch_hits[0][0] in POS_AREA_SHORT else ""))
    else:
        branch_para = (f"지지 {sw['branch']}{_josa(sw['branch'], '와')} 크게 부딪히거나 묶이는 원국 지지는 없습니다. "
                       "이 해의 변화는 외부 사건보다 내 안의 방향 전환에서 옵니다. "
                       "바깥이 조용할 때 스스로 판을 만들지 않으면 한 해가 그냥 지나갑니다.")
    if is_gongmange:
        branch_para += (f" 다만 {sw['branch']}{_josa(sw['branch'], '이')} 이 사주의 공망({', '.join(gongmang)})에 걸려 있습니다. "
                        "공망의 해는 애써 밀어도 결과가 허무하게 느껴질 수 있어, 성과보다 과정과 정리에 무게를 두는 편이 좋습니다.")
    GOD_ROLE = {"비견": "내 힘", "겁재": "경쟁심", "식신": "표현", "상관": "비판", "편재": "돈",
                "정재": "관리", "편관": "압박", "정관": "책임", "편인": "생각", "정인": "배움"}
    hidden_line = ", ".join(f"{h}({g})" for h, g in zip(engine.HIDDEN[sw["branch"]], hidden_gods))
    hidden_roles = list(dict.fromkeys(GOD_ROLE.get(g, g) for g in hidden_gods))
    hidden_para = (f"{sw['branch']}의 지장간은 {hidden_line}입니다. 겉으로 드러난 {sw['branch_god']} 하나가 이 해의 얼굴이지만, "
                   f"속에는 {_join_kr(hidden_roles)}{_josa(hidden_roles[-1], '이')} 같이 들어 있습니다. "
                   + ("그래서 이 해에는 명분(생각)과 실제 권한(압박)과 몸의 힘이 서로 다른 방향으로 당깁니다. "
                      "겉의 명분만 믿고 움직이면 속의 압박에 발목이 잡힙니다."
                      if any(g in ("편관", "정관") for g in hidden_gods) else
                      "겉으로 내세우는 것과 속으로 원하는 것이 달라, 남들이 보는 이 해의 모습과 실제 속내가 어긋납니다. "
                      "겉의 얼굴만 따라가면 정작 필요한 것을 놓칩니다."))
    johu_para = _johu_shift_para(f, sw)

    # --- 2장: 총평 ---------------------------------------------------------
    diff = overall - overall_prev
    if diff >= 6:
        mood = "흐름이 한 단계 올라섭니다"
    elif diff >= -5:
        mood = "지난해와 비슷한 온도로 이어집니다"
    else:
        mood = "속도를 줄이고 안을 다지는 쪽이 유리합니다"
    strength_line = {
        "신강": "기운이 강한 사주라 밀어붙이는 힘은 충분합니다. 문제는 방향이 아니라 체력과 관계의 소모입니다.",
        "신약": "기운이 얇은 사주라 많이 벌이기보다 하나를 깊게 가는 쪽이 남습니다. 무리한 확장은 다음 해로 미루세요.",
        "중화(경계)": "기운이 균형에 가까워 어느 한쪽으로 치우치지 않습니다. 대신 결정을 미루면 흐름이 그냥 지나갑니다.",
    }.get(strength, "기운의 균형을 함께 보며 읽습니다.")
    fav_line = ""
    if favor_hit and not avoid_hit:
        fav_line = (f"이 해의 간지가 용신·희신({', '.join(favor_hit)})에 닿아 있습니다. 사주가 필요로 하던 기운이 들어오는 해라, "
                    "애쓰지 않아도 일이 풀리는 순간이 있습니다. 다만 그 순간을 알아채려면 평소에 정리해 둔 것이 있어야 합니다.")
    elif avoid_hit and not favor_hit:
        fav_line = (f"이 해의 간지가 기신({', '.join(avoid_hit)})에 닿아 있습니다. 운이 나쁘다는 뜻이 아니라, "
                    "기운이 과해져 균형을 잃기 쉬운 해라는 뜻입니다. 확장보다 관리가 낫습니다.")
    elif favor_hit and avoid_hit:
        fav_line = "용신과 기신이 한 해에 함께 들어옵니다. 기회와 시험대가 같이 오는 구조라, 좋은 일이 와도 한 번 더 확인하는 절차가 필요합니다."
    else:
        fav_line = "용신·기신 어느 쪽도 강하게 걸리지 않는 중립의 해입니다. 결국 선택과 실행이 결과를 만듭니다."

    # --- 3장: 재물·일 -------------------------------------------------------
    year_god_groups = [GOD_GROUP_OF.get(sw["stem_god"], ""), GOD_GROUP_OF.get(sw["branch_god"], "")]
    def _money_of(g_):
        return {
            "재성": "돈이 직접 움직입니다",
            "인성": "수입이 문서·자격·강의처럼 '아는 것'에서 나옵니다",
            "식상": "내가 만든 결과물이 돈으로 바뀝니다",
            "비겁": "돈이 들어와도 사람과 나누는 자리가 생깁니다",
            "관성": "돈보다 자리와 책임이 먼저 오고 수입은 늦게 따라옵니다",
        }.get(g_, "돈의 흐름이 크게 달라지지 않습니다")
    sg_money, bg_money = _money_of(year_god_groups[0]), _money_of(year_god_groups[1])
    if sg_money == bg_money:
        money_line = (f"이 해에는 {sg_money}. "
                      + ("정산과 지출을 같은 장부에 적어야 남는 것이 보입니다." if year_god_groups[0] == "재성"
                         else "그 통로를 일정에 먼저 넣어야 실제 수입이 됩니다."))
    else:
        money_line = (f"천간으로는 {sg_money}. 지지로는 {bg_money}. "
                      "겉으로 보이는 수입의 방향과 실제로 남는 돈의 방향이 다르니, 둘을 한 장부에 놓고 봐야 합니다.")
    stock = (f"원국의 재성은 {groups['재성']}개, 관성은 {groups['관성']}개, 식상은 {groups['식상']}개입니다. "
             + ("재성과 식상이 함께 있어 만들고 버는 구조가 갖춰져 있습니다." if groups["재성"] and groups["식상"]
                else "재성과 식상 중 한쪽이 비어 있어, 버는 힘과 지키는 힘 중 약한 쪽을 먼저 채워야 합니다." if (groups["재성"] == 0 or groups["식상"] == 0)
                else "재성은 과하지도 부족하지도 않아, 버는 것보다 지키는 규칙이 결과를 가릅니다."))
    career_line = ""
    if groups["관성"] >= 2:
        career_line = ("관성이 있는 사주라 조직·직책과 인연이 깊습니다. 이 해에는 맡은 자리의 책임이 늘거나 평가받는 자리가 생기니, "
                       "눈에 띄는 성과 하나를 문서로 남기면 다음 해까지 이어집니다.")
    elif groups["관성"] == 0:
        career_line = ("관성이 원국에 없습니다. 이 해에 직함이나 소속으로 인정받으려 하면 오히려 공허해지니, "
                       "실무 평판과 결과물로 말하는 쪽이 맞습니다. 이직을 생각한다면 조건보다 사람과 문화를 먼저 보세요.")
    elif groups["식상"] >= 3:
        career_line = ("식상이 강해 내 이름으로 결과를 내는 일이 맞습니다. 이 해에는 부업·외주·콘텐츠처럼 "
                       "내 실력이 바로 드러나는 쪽에서 기회가 옵니다.")
    else:
        career_line = "이 해의 일은 큰 전환보다 현재 자리에서의 완성도에 달려 있습니다. 하나를 끝내는 것이 새로 벌이는 것보다 남습니다."
    money_rows = sorted(month_rows, key=lambda x: -_luck(chart, x["pillar"][0], x["branch"]).get("재물", 50))[:3]
    money_months = _join_kr([str(r["month"]) + "월" for r in money_rows])

    # --- 4장: 연애 ----------------------------------------------------------
    if star_visible:
        love_line = (f"배우자성({star['label']}) 중 {_join_kr(star_visible)}{_josa(star_visible[0], '이')} 세운에 직접 서서 "
                     "인연이 표면으로 떠오릅니다. 새로운 만남이 생기거나, 있던 관계가 다음 단계를 논의하게 됩니다.")
    elif star_hidden:
        love_line = (f"배우자성({star['label']})이 겉으로는 서지 않지만 {_join_kr(star_hidden)}{_josa(star_hidden[0], '이')} "
                     f"{sw['branch']}의 지장간으로 들어옵니다. 화려한 만남보다 이미 아는 사람, 소개 자리, 일하는 사이에서 "
                     "조용히 스며드는 인연입니다. 알아채지 못하면 그냥 지나갑니다.")
    elif star["total"] == 0:
        love_line = ("원국에 배우자성이 없고 이 해에도 그 별이 들어오지 않습니다. 관계보다 나를 정비하는 해로 보는 편이 자연스럽습니다. "
                     "다만 인연은 사주 밖에서도 오니, 만남의 자리를 피할 이유는 없습니다.")
    else:
        love_line = ("배우자성이 세운으로 새로 들어오지는 않습니다. 관계의 큰 변화보다 이미 있는 인연의 온도를 조절하는 해입니다. "
                     "기대를 낮추고 상대의 속도를 존중하면 오히려 가까워집니다.")
    if "도화" in [s["name"] for s in (chart.get("sinsal") or []) if s.get("hit")]:
        love_line += (" 원국에 도화가 살아 있어 사람의 시선을 끄는 힘이 있습니다. 호감은 쉽게 생기지만, "
                      "그 호감을 관계로 만드는 것은 내 결정입니다.")

    # --- 5장: 월별 ----------------------------------------------------------
    monthly_paragraphs = [
        "2027년의 문은 입춘, 곧 "
        f"{ipchun.strftime('%Y년 %m월 %d일 %H시 %M분')}에 열립니다. 사주에서 한 해는 1월 1일이 아니라 입춘부터 시작하므로, "
        f"2027년의 기운은 {ipchun.strftime('%Y-%m-%d')}부터 2028년 입춘 전까지 이어집니다. 아래 표는 절입일을 기준으로 "
        "그 달의 월건과 지수를 정리한 것입니다.",
        f"이 해의 월건은 {sw['stem_god']}·{sw['branch_god']}의 큰 틀 안에서 움직입니다. 같은 달이라도 원국의 어느 기둥과 "
        "부딪히는지에 따라 체감이 달라지므로, 표의 지수는 절대 점수가 아니라 달끼리 비교하는 상대값으로 보세요.",
        "지수는 원국의 용신·기신과 월건의 십성을 규칙으로 점수화한 참고값입니다. 60점 아래라고 해서 나쁜 달이 아니라, "
        "속도를 줄이면 손실이 적은 달로 읽으면 됩니다.",
    ]

    # --- 6장: 기회/주의 -----------------------------------------------------
    good_names = _join_kr([f"{r['month']}월({r['pillar']})" for r in best_months])
    bad_names = _join_kr([f"{r['month']}월({r['pillar']})" for r in worst_months])
    action = []
    if top3 and top3[0][0] in ("재물", "사업", "자산관리"):
        action.append("돈이 움직이는 달에는 계약·견적·정산을 그 달 안에 끝내세요. 미루면 다음 달로 넘어가면서 조건이 흐려집니다.")
    if top3 and top3[0][0] in ("직업", "승진이직", "공부자격"):
        action.append("일이 평가받는 달에는 눈에 보이는 결과물 하나를 남기세요. 구두 보고보다 문서와 숫자가 오래 남습니다.")
    if top3 and top3[0][0] in ("연애", "결혼"):
        action.append("관계가 트이는 달에는 만남의 자리를 스스로 만드세요. 이 해의 인연은 기다린다고 오지 않습니다.")
    action.append("지수가 낮은 달에는 큰 계약·이사·전세처럼 되돌리기 어려운 결정을 피하고, 정리와 점검에 쓰세요.")
    action.append(f"용신 {y_pri}의 결을 일상에 넣으세요. {ELEM_META.get(y_pri, {}).get('place', '')}에서 보내는 시간, "
                  f"{ELEM_META.get(y_pri, {}).get('act', '')} 같은 작은 습관이 이 해의 균형을 잡아 줍니다.")

    # --- 심화: 대운과 세운이 겹치는 지점 ---------------------------------------
    dw_overlap_para = ""
    if dw:
        dw_groups = {GOD_GROUP_OF.get(dw.get("stem_god"), ""), GOD_GROUP_OF.get(dw.get("branch_god"), "")}
        sw_groups = {GOD_GROUP_OF.get(sw["stem_god"], ""), GOD_GROUP_OF.get(sw["branch_god"], "")}
        same = sorted(g for g in (dw_groups & sw_groups) if g)
        GROUP_EFFECT = {
            "재성": "돈의 판이 넓어지고, 동시에 정산할 것도 두 배로 눌어납니다. 버는 일보다 마감하는 일에 시간을 먼저 배정하세요",
            "관성": "책임과 평가가 겹칩니다. 맡을 일을 늘리면 그해에 이미 꼬인 일이 더 꼬입니다",
            "식상": "말과 결과물이 밖으로 나가는 일이 겹칩니다. 시작한 일을 끝내는 힘이 생기지만, 말이 앞서는 순간 관계가 상합니다",
            "인성": "배움과 보호가 겹칩니다. 공부·자격에는 좋지만, 준비만 하다 결정을 미루기 가장 쉬운 해입니다",
            "비겁": "사람과 경쟁이 겹칩니다. 모임·동업·소개가 늘어나고, 돈이 오가는 자리에서 선을 그어야 합니다",
        }
        if same:
            dw_overlap_para = (
                f"{dw['pillar']} 대운과 {sw['pillar']} 세운이 {_join_kr(same)} 계열로 겹칩니다. "
                f"같은 힘이 두 번 들어오는 해라, 이 영역은 평소보다 크게 움직입니다. {GROUP_EFFECT.get(same[0], '')}. "
                "문제는 이 힘이 좋은 쪽으로만 오지 않는다는 것 — 잘 풀리는 달에는 일이 몰리고, 막히는 달에는 같은 이유로 막힙니다. "
                "그래서 이 해에는 '많이 하는 것'보다 '몇 개만 확실히 끝내는 것'이 남습니다.")
        else:
            dw_overlap_para = (
                f"{dw['pillar']} 대운과 {sw['pillar']} 세운의 십성이 서로 다른 계열입니다. "
                "대운이 깔아 둔 판 위에 다른 색의 기운이 한 해만 얹히는 구조라, 평소 하던 방식이 갑자기 어색하게 느껴지는 해입니다. "
                "일이 잘못되는 것이 아니라, 익숙한 방법이 통하지 않는 순간이 몇 번 생깁니다. 그때 '내가 원래 이렇다'고 밀어붙이면 "
                "한 해를 통째로 잃고, 한 번만 방식을 바꿔 보면 다음 해에 그 방식이 자산이 됩니다.")

    # --- 심화: 영역별 체감 ------------------------------------------------------
    top_name = AREA_LABEL.get(top3[0][0], top3[0][0]) if top3 else ""
    low_name = AREA_LABEL.get(low3[0][0], low3[0][0]) if low3 else ""
    area_para = (
        f"영역별로는 {_join_kr([AREA_LABEL.get(k, k) for k, v in top3])} 순서로 힘이 실립니다. "
        f"그중 {top_name}{_josa(top_name, '은')} {AREA_SCENE.get(top3[0][0], '미뤄 둔 일')}에서 특히 드러나는 해입니다. "
        "이 영역은 운이 좋아서 저절로 되는 것이 아니라, 미뤄 둔 것을 꺼낼 때 반응이 오는 쪽입니다. "
        f"반대로 {_join_kr([AREA_LABEL.get(k, k) for k, v in low3])}는 힘이 덜 실립니다. "
        f"특히 {low_name}{_josa(low_name, '은')} {AREA_SCENE.get(low3[0][0], '큰 결정')}에서 되돌리기 어려운 결정을 피하는 편이 낫습니다. "
        "다만 지수가 낮다는 것은 '하면 안 된다'가 아니라 '서두르면 손해가 크다'는 뜻입니다.")

    # --- 심화: 지난해와 달라지는 영역 -------------------------------------------
    diff_rows = []
    for k in luck:
        delta = luck.get(k, 50) - luck_prev.get(k, 50)
        if abs(delta) >= 4:
            diff_rows.append((k, delta))
    diff_rows.sort(key=lambda x: -abs(x[1]))
    if diff_rows:
        up = [(AREA_LABEL.get(k, k), d) for k, d in diff_rows if d > 0][:2]
        down = [(AREA_LABEL.get(k, k), d) for k, d in diff_rows if d < 0][:2]
        delta_para = "지난해와 비교하면 체감이 갈리는 영역이 분명합니다. "
        if up:
            delta_para += _join_kr([f"{n}{_josa(n, '은')} 지난해보다 {d}점 올랐습니다" for n, d in up]) + ". "
        if down:
            delta_para += _join_kr([f"{n}{_josa(n, '은')} {abs(d)}점 내렸습니다" for n, d in down]) + ". "
        delta_para += ("올랐다고 해서 저절로 채워지는 것이 아니라, 지난해 미뤄 둔 것이 이 해에 반응을 얻는다는 뜻입니다. "
                       "그래서 상승한 영역은 상반기에 먼저 꺼내세요. 반대로 내린 영역은 힘을 아끼라는 신호가 아니라 "
                       "지난해 방식이 통하지 않는다는 신호라, 같은 방법을 반복하기 전에 한 번 물어보는 편이 낫습니다.")
    else:
        delta_para = ""

    # --- 심화: 돈이 새는 경로 ----------------------------------------------------
    leak = []
    flags_now = _flags(f)
    if "비겁쟁재" in flags_now:
        leak.append("비겁과 재성이 맞물려 있어 사람과 돈이 함께 오갑니다. 지인 거래·동업·보증·더치페이에서 새고, 나눈 뒤에 후회하는 일이 반복됩니다. "
                    "올해는 돈이 오가는 약속을 문서로 남기는 것만으로 새는 금액이 줄어듭니다")
    if "재다신약" in flags_now:
        leak.append("재성이 나보다 커서 벌이는 벌수록 관리가 따라가지 못합니다. 카드·구독·자동결제를 한 번에 정리하고, 수입의 일정 비율을 자동이체로 떼어 두세요")
    if "무재" in flags_now:
        leak.append("재성이 원국에 없어 돈은 새는 곳을 막는 데서 남습니다. 정기결제·멤버십·보험을 한 장에 적어 보는 것만으로 체감이 달라집니다")
    if "식상생재" in flags_now:
        leak.append("식상이 재성으로 이어지는 구조라, 만든 것을 마감하고 정산할 때 돈이 됩니다. 올해는 '만들었는데 안 받은 것'을 먼저 회수하세요")
    if "인성극식" in flags_now:
        leak.append("인성이 식상을 누르는 구조라, 준비만 하다 기회를 놓치는 방식으로 새어 나갑니다. 완성도를 80%로 낮춰서 먼저 내놓는 규칙이 필요합니다")
    if not leak:
        leak.append("원국 구조에 큰 새는 구멍은 없습니다. 대신 이 해의 십성 쪽으로 돈이 몰리니, 들어오는 경로와 나가는 경로를 같은 장부에 적어야 남는 것이 보입니다")
    leak_para = (f"돈이 새는 경로는 성격이 아니라 구조에서 정해집니다. {leak[0]}. "
                 + (f"{leak[1]}. " if len(leak) > 1 else "")
                 + f"올해의 수입 통로는 {sw['stem_god']}·{sw['branch_god']}입니다. "
                 "들어오는 돈과 나가는 돈을 다른 통장에 두면, 이 해에는 그 차이만큼이 남습니다.")

    # --- 심화: 일의 장면 --------------------------------------------------------
    work_scene = (
        f"올해 일의 장면은 세운의 {sw['stem_god']}·{sw['branch_god']}이 정합니다. "
        + {
            "편인": "혼자 파고들어 정리하는 일이 빛나는 해입니다. 회의에서 말하기보다 문서로 정리해 남길 때 인정이 붙고, 대신 보고를 미루면 일한 것이 사라집니다",
            "정인": "배우고 자격을 다지는 쪽으로 힘이 떨어집니다. 새 일을 벌이기보다 지금 가진 것을 문서화하면 다음 해에 그 문서가 발이 됩니다",
            "비견": "동료와 어깨를 나란히 하는 일이 늘어납니다. 협업이 잘 풀리지만 성과의 몫을 두고 다툼이 생기기 쉬우니, 역할을 처음에 나눠 두세요",
            "겁재": "경쟁이 붙는 해입니다. 누가 먼저 하느냐로 판이 갈리니, 속도보다 마감이 정확한 쪽이 이깁니다",
            "식신": "내 손으로 만든 결과가 평가받는 해입니다. 기획서·콘텐츠·납품물처럼 끝이 보이는 일을 하나 끝내세요",
            "상관": "말과 재능이 드러나는 해입니다. 대신 윗사람과의 말에서 부딪히기 쉬우니, 맞는 말도 순서를 바꿔 전하세요",
            "편재": "판이 넓어지는 해입니다. 새 거래처·새 시장 같은 바깥 일이 들어오고, 관리할 것이 같이 늘어납니다",
            "정재": "관리와 운영이 성과로 남는 해입니다. 정산·재고·일정처럼 손대기 미뤄 둔 것을 정리하면 그 숫자가 평가가 됩니다",
            "편관": "책임이 무거워지는 해입니다. 맡으면 커지고, 미루면 더 커집니다. 받을 일과 거절할 일을 처음에 나누세요",
            "정관": "자리와 평가가 붙는 해입니다. 직함이나 소속으로 인정받을 기회가 생기고, 그 기회는 문서와 결과물로만 잡힙니다",
        }.get(sw["branch_god"], "맡은 일의 완성도가 평가로 이어지는 해입니다")
        + f" 그리고 이 해의 재성은 {groups.get('재성', 0)}개, 식상은 {groups.get('식상', 0)}개라 "
        + ("만들고 파는 통로는 있지만 관리하는 힘이 약합니다. 정산 담당을 정해 두는 것만으로 수입이 달라집니다"
           if groups.get("재성", 0) <= 1 else
           "벌고 지키는 구조가 함께 있습니다. 문제는 둘 다 내가 하려는 습관이라, 하나는 넘길 줄 알아야 합니다")
        + ".")

    # --- 심화: 만남의 통로와 갈등의 장면 -------------------------------------
    if star_visible or star_hidden:
        love_scene = (
            "관계가 움직이는 해의 실제 장면은 화려하지 않습니다. 같은 자리에서 몇 번 마주친 사람과 대화가 길어지고, "
            "그 대화가 한 번 더 이어지면서 관계의 성격이 바뀝니다. 이 해에는 먼저 말을 거는 쪽이 유리합니다")
    else:
        love_scene = (
            f"올해 인연의 문은 배우자성이 아니라 {GOD_PASSAGE.get(f.get('month_god'), '직장')}과 {GOD_PASSAGE.get(f.get('hour_god'), '일상')} 쪽에 있습니다. "
            "이미 하고 있는 일과 취미의 연장선에서 사람이 들어오고, 그 자리에서 자기 이야기를 꺼내는 사람만 관계로 이어집니다")
    conflict_scene = ("갈등이 터지는 장면은 정해져 있습니다. "
                      + ("말이 앞서는 기운이 들어오는 해라, 맞는 말을 세게 해서 상대의 자존심을 긁는 순간이 생깁니다. "
                         if sw["branch_god"] in ("상관", "겁재") else
                         "감정이 안으로 쌓이는 기운이 들어오는 해라, 말하지 않다가 어느 날 갑자기 선을 긋습니다. ")
                      + "두 경우 모두 관계의 원인은 상대가 아니라 말의 타이밍입니다. 화가 난 날은 결론을 내지 말고, "
                      "다음 날 한 문장으로 정리해서 전달하세요.")
    love_extra = f"{love_scene}. {conflict_scene}"

    # --- 심화: 가장 좋은 달·조심할 달의 실제 내용 -------------------------------
    def _month_detail(row):
        return (f"{row['month']}월({row['pillar']}, {row['god']})은 {row['label']} 구간입니다. {row['advice']}")
    month_detail_para = (
        "표를 그대로 읽으면 감이 잘 안 오므로, 세 달만 예로 들어 보겠습니다. "
        + " ".join(_month_detail(r) for r in best_months[:2])
        + " " + _month_detail(worst_months[0])
        + " 이 세 달의 차이는 운의 좋고 나쁨이 아니라, 같은 일을 꺼냈을 때 돌아오는 반응의 속도입니다. "
        "반응이 빠른 달에는 결정을, 느린 달에는 확인을 배치하세요.")

    # --- 심화: 상반기·하반기 ---------------------------------------------------
    h1 = [r for r in month_rows if r["month"] <= 6]
    h2 = [r for r in month_rows if r["month"] >= 7]
    h1_avg = round(sum(r["score"] for r in h1) / len(h1)) if h1 else 0
    h2_avg = round(sum(r["score"] for r in h2) / len(h2)) if h2 else 0
    if h1_avg - h2_avg >= 4:
        half = (f"상반기 평균 {h1_avg}점, 하반기 {h2_avg}점으로 앞쪽이 더 뜨겁습니다. 벌일 일은 상반기에 꺼내고, "
                "하반기는 마무리와 정산에 쓰세요. 상반기에 시작한 일을 하반기에 정리하지 못하면 그 일이 다음 해까지 끌려갑니다")
    elif h2_avg - h1_avg >= 4:
        half = (f"상반기 평균 {h1_avg}점, 하반기 {h2_avg}점으로 뒤쪽이 더 뜨겁습니다. 상반기는 준비와 정리에 쓰고, "
                "하반기에 결정을 몰아넣으세요. 상반기에 성급하게 벌이면 하반기에 그 일을 처리하느라 정작 좋은 달을 놓칩니다")
    else:
        half = (f"상반기 평균 {h1_avg}점, 하반기 {h2_avg}점으로 온도 차가 크지 않습니다. 어느 쪽에 몰아도 되지만, "
                "그래서 더 위험합니다. 미루면 한 해가 통째로 흘러가므로 달마다 할 일을 미리 정해 두세요")
    half_para = half + f". 가장 좋은 달이 {best_months[0]['month']}월, 가장 조심할 달이 {worst_months[0]['month']}월이라는 것도 이 배치와 맞물립니다."

    # --- 심화: 분기 실행 -------------------------------------------------------
    quarters = []
    for qi, (lo, hi) in enumerate(((1, 3), (4, 6), (7, 9), (10, 12)), start=1):
        rows_q = [r for r in month_rows if lo <= r["month"] <= hi]
        avg_q = round(sum(r["score"] for r in rows_q) / len(rows_q)) if rows_q else 0
        quarters.append({"q": qi, "avg": avg_q, "lo": lo, "hi": hi})
    q_best = max(quarters, key=lambda x: x["avg"])
    q_low = min(quarters, key=lambda x: x["avg"])
    q_lines = [f"{r['q']}분기({r['lo']}~{r['hi']}월) 평균 {r['avg']}점" for r in quarters]
    quarter_para = (
        f"분기로 나누면 {_join_kr(q_lines)}입니다. 가장 힘이 실리는 곳은 {q_best['q']}분기, 가장 아껴야 할 곳은 {q_low['q']}분기입니다. "
        f"{q_best['q']}분기에는 미뤄 둔 제안·지원·계약을 몰아넣고, {q_low['q']}분기에는 새 일을 벌이지 말고 정리와 점검에 쓰세요. "
        "연말에는 잘된 일과 안 된 일을 각각 세 줄로 적어 두세요. 같은 달에 같은 실수를 반복하지 않는 것이 이 해의 가장 큰 수확입니다.")

    chapters = [
        {"no": 1, "title": f"{year}년의 문 — {sw['pillar']}{_josa(sw['pillar'], '이')} 들어오는 방식",
         "subtitle": f"입춘 {ipchun.strftime('%Y-%m-%d %H:%M')}부터 · {sw['stem_god']} / {sw['branch_god']}",
         "paragraphs": [stem_line, stem_para, branch_para, johu_para, hidden_para, dw_overlap_para, _unknown_note(chart)]},
        {"no": 2, "title": "한 해 총평", "subtitle": f"종합 지수 {overall}점 · {mood}",
         "paragraphs": [
             f"{_poss(nm)} {year}년 종합 지수는 {overall}점입니다. 지난해({prev['pillar']}) {overall_prev}점보다 "
             f"{abs(diff)}점 {'높습니다' if diff > 0 else ('낮습니다' if diff < 0 else '같습니다')}. {mood}. "
             f"가장 힘이 실리는 영역은 {_join_kr([AREA_LABEL.get(k, k) for k, v in top3])}이고, "
             f"상대적으로 힘을 아껴야 하는 영역은 {_join_kr([AREA_LABEL.get(k, k) for k, v in low3])}입니다.",
             strength_line,
             fav_line,
             f"이 해의 키워드는 세 가지입니다. '{sw['stem_god']}'의 태도, '{sw['branch_god']}'의 무대, "
             f"그리고 {ELEM_META.get(y_pri, {}).get('kw', '균형')}의 보충. 이 셋이 겹치는 순간이 이 해의 기회입니다.",
             (f"한 가지 더, {year}년의 세운은 {'대운 ' + dw['pillar'] + ' 위에서 ' if dw else ''}"
              f"{sw['unseong']}({UNSEONG_READ.get(sw['unseong'], '')})의 자리에 놓입니다. "
              + ("새로 나서는 기운이 강한 해라 시작하는 일이 잘 붙습니다."
                 if sw["unseong"] in ("장생", "관대", "임관", "제왕") else
                 "안으로 갈무리하는 기운이 섞여 있어, 벌이기보다 지키는 쪽이 남는 해입니다.")),
             area_para,
             delta_para,
         ],
         "bullets": [f"{AREA_LABEL.get(k, k)} {v}점" for k, v in top3] +
                    [f"{AREA_LABEL.get(k, k)} {v}점 — 상대적으로 주의" for k, v in low3]},
        {"no": 3, "title": "재물과 일", "subtitle": f"재성 {groups['재성']} · 관성 {groups['관성']} · 식상 {groups['식상']}",
         "paragraphs": [
             (f"이 해는 {dw['pillar']} 대운({dw.get('start_age')}~{dw.get('start_age', 0) + 9}세) 위에 놓입니다. "
              f"대운의 기운이 {'용신·희신에 닿아' if dw.get('favor') == '용신·희신 포함' else ('기신에 걸려' if dw.get('favor') == '기신 포함' else '중립에 있어')} "
              "한 해의 결정도 이 큰 방향 안에서 읽어야 합니다."
              if dw else "대운의 흐름을 함께 보면 한 해의 결정이 어디에 놓이는지 더 분명해집니다."),
             money_line,
             stock,
             career_line,
             f"월별로 보면 재물·직업 흐름이 가장 좋은 달은 {money_months}입니다. 그 달에 미뤄 둔 정산·협의·지원을 처리하세요. "
             "반대로 지수가 낮은 달에는 결제일과 마감일을 미리 적어 두면 새는 돈을 막을 수 있습니다.",
             leak_para,
             work_scene,
         ]},
        {"no": 4, "title": "연애와 관계", "subtitle": f"배우자성 {star['total']}개 · 세운 {sw['pillar']}",
         "paragraphs": [
             love_line,
             ("사람 사이의 문제는 대부분 말의 속도에서 생깁니다. 이 해에는 특히 "
              + ("말이 앞서는 기운이 들어오므로" if sw["branch_god"] in ("상관", "겁재") else "감정이 안으로 쌓이는 기운이 들어오므로")
              + " 결론을 서둘러 내리지 말고 한 번 더 확인하는 대화가 관계를 지킵니다."),
             ("이 해에 관계를 원한다면 새로운 사람을 기다리지 말고, 이미 인연이 닿은 사람과의 대화 횟수를 늘리는 편이 현실적입니다. "
              "한 달에 한 번, 일상을 공유하는 자리를 정해 두면 관계의 온도가 유지됩니다."),
             love_extra,
             (f"관계의 온도를 지키는 방법은 이 해의 십성에 달려 있습니다. {sw['branch_god']}의 기운이 들어오는 해에는 "
              + ("말이 빨라지는 만큼 한 번 더 듣는 연습이 필요합니다. 상대가 말을 끝내기 전에 반박하지 않는 것만으로 다툼의 절반이 줄어듭니다."
                 if sw["branch_god"] in ("상관", "겁재", "식신") else
                 "감정이 안으로 쌓이는 만큼 한 달에 한 번은 먼저 꺼내는 연습이 필요합니다. 서운함을 세 문장으로 정리해 두었다가 때를 골라 전하세요.")
              + f" 그리고 이 해는 {star['label']}이 {'세운에 직접 서는' if star_visible else ('지장간으로 스며드는' if star_hidden else '세운에 서지 않는')} 해입니다. "
              + ("관계의 사건이 생긴다면 대개 상반기에 시작되고, 하반기에 성격이 정해집니다."
                 if (star_visible or star_hidden) else
                 "관계의 큰 사건을 기대하기보다 지금 있는 사람과의 거리를 정리하는 해로 보는 편이 맞습니다.")),
         ]},
        {"no": 5, "title": "열두 달의 흐름", "subtitle": "절입일 기준 월건과 지수",
         "paragraphs": monthly_paragraphs + [half_para, month_detail_para],
         "table": {
             "caption": f"{year}년 월별 흐름 (절입일 기준)",
             "head": ["월", "절입", "월건", "지수", "흐름"],
             "rows": [[f"{r['month']}월", f"{r['start'][5:].replace('-', '/')} {r['start_term']}",
                       r["pillar"], str(r["score"]), f"{r['label']} · {r['advice']}"] for r in month_rows],
             "align": ["center", "center", "center", "center", "left"],
         }},
        {"no": 6, "title": "기회의 달, 조심할 달", "subtitle": f"가장 좋은 달 {best_months[0]['month']}월 · 가장 조심할 달 {worst_months[0]['month']}월",
         "paragraphs": [
             f"가장 흐름이 좋은 달은 {good_names}입니다. 이 달들에는 미뤄 둔 제안·계약·지원·고백처럼 '한 번 말해야 하는 일'을 꺼내기 좋습니다. "
             "기회는 준비한 사람에게만 보이지만, 말하지 않으면 아무 일도 일어나지 않습니다.",
             f"상대적으로 힘을 아껴야 하는 달은 {bad_names}입니다. 이 달에 큰 결정을 내려야 한다면 하루만 미루세요. "
             "지수가 낮은 달의 문제는 판단이 흐려지는 것이 아니라 감정이 조급해지는 데 있습니다.",
             *action,
             quarter_para,
             f"마지막으로, {year}년은 {gyeok}의 틀을 다시 확인하는 해입니다. 잘된 일은 기록하고 안 된 일은 원인을 한 줄로 남기세요. "
             "그 기록이 다음 해의 판단을 훨씬 정확하게 만듭니다.",
         ]},
    ]
    lede = (f"{year}년은 {sw['pillar']}의 해입니다. 천간 {sw['stem_god']}, 지지 {sw['branch_god']}. "
            f"종합 지수 {overall}점으로 {mood}. "
            f"가장 힘이 실리는 곳은 {AREA_LABEL.get(top3[0][0], top3[0][0])}, "
            f"가장 아껴야 할 곳은 {AREA_LABEL.get(low3[0][0], low3[0][0])}입니다.")
    keys = [f"{sw['pillar']}년", f"{sw['stem_god']} / {sw['branch_god']}",
            f"종합 {overall}점", f"기회 {best_months[0]['month']}월 · 주의 {worst_months[0]['month']}월"]
    basis = [
        f"세운 {year} {sw['pillar']} (입춘 {ipchun.strftime('%Y-%m-%d %H:%M')} 기준)",
        f"원국 {pillars.get('year', '')} · {pillars.get('month', '')} · {pillars.get('day', '')} · {pillars.get('hour') or '시 미상'}",
        f"일간 {dm}({dm_elem}) · {strength} · {gyeok} · 용신 {y_pri}/{y_sec}",
        (f"대운 {dw['pillar']}({dw.get('start_age')}~{dw.get('start_age', 0) + 9}세)" if dw else "대운 정보 없음"),
    ]
    return _assemble("newyear", nm, lede, keys, chapters, basis)

# ---------------------------------------------------------------------------
# 7. 기질·성향 리포트 — 일간 × 계절 × 자리, 오행 쏠림, 십성 구조
# ---------------------------------------------------------------------------

ZERO_GROUP_BEHAVIOR = {
    "비겁": "혼자 다 해내고 나서야 힘들었다고 말합니다.",
    "식상": "하고 싶은 말이 있어도 때를 고르다 지나가고, 글로 쓸 때 훨씬 정확해집니다.",
    "재성": "벌이는 잘해도 모으는 데서 새고, 숫자보다 감으로 결정합니다.",
    "관성": "지시와 평가가 없는 자리에서 오히려 잘하고, 규칙이 많은 곳에서는 몸이 굳습니다.",
    "인성": "혼자 부딪혀 익히는 쪽이 빠르고, 남의 조언은 결과를 본 뒤에야 듣습니다.",
}

GROUP_TENSION = {
    ("비겁", "관성"): "내 주도권과 남의 기준이 서로를 당깁니다. 하고 싶은 대로 하다가 평가가 붙으면 갑자기 굳고, 기준에 맞추다 보면 속이 터집니다.",
    ("식상", "인성"): "표현과 생각이 서로를 누릅니다. 말하려는 순간 '아직 정리가 안 됐다'는 생각이 먼저 들어 입을 닫습니다.",
    ("재성", "비겁"): "돈과 사람이 서로를 잡아먹습니다. 벌어들인 만큼 관계에서 새고, 관계를 챙기다 돈을 놓칩니다.",
    ("관성", "식상"): "규칙과 재능이 부딪힙니다. 시키는 대로 하면 답답하고, 하고 싶은 대로 하면 평가가 흔들립니다.",
    ("인성", "재성"): "배움과 현실이 서로를 막습니다. 더 알아야 움직일 것 같아서 미루는데, 현실은 이미 결정을 요구합니다.",
    ("비겁", "식상"): "내 힘과 표현이 같은 방향으로 나갑니다. 문제는 둘 다 앞으로만 가서, 멈추고 듣는 일이 없다는 것입니다.",
    ("재성", "관성"): "돈과 자리가 서로를 밀어 줍니다. 대신 둘 다 챙기려다 몸을 혹사합니다.",
    ("관성", "인성"): "책임과 배움이 겹칩니다. 준비가 끝날 때까지 책임을 미루고, 책임이 커지면 준비할 시간이 없어집니다.",
}


def _tension(a, b):
    return GROUP_TENSION.get((a, b)) or GROUP_TENSION.get((b, a)) or ""


REL_VERB = {"충": "부딪힌다", "천간충": "부딪힌다", "형": "서로 긁는다", "파": "어긋난다", "해": "서먹해진다",
            "원진": "이유 없이 어긋난다", "육합": "묶여 있다", "천간합": "붙어 있다", "삼합": "한 덩어리로 굳어 있다",
            "방합": "한 덩어리로 굳어 있다", "자형": "제자리에서 맴돈다"}


def _natal_rel_para(f):
    rels = f["rels"]
    if not rels:
        return ("원국 네 기둥 사이에 두드러진 합·충·형·파·해는 없습니다. 흔들림이 적다는 것은 안정적이라는 뜻이지만, "
                "바깥에서 자극이 오기 전에는 스스로 판을 만들지 않는다는 뜻이기도 합니다.")
    bits = []
    for r in rels[:4]:
        kind = r.get("type")
        verb = REL_VERB.get(kind, "영향을 준다")
        positions = r.get("positions") or []
        if len(positions) >= 2:
            a = f"{POS_AREA_SHORT[positions[0]]}({POS_JI[positions[0]]})"
            b = f"{POS_AREA_SHORT[positions[1]]}({POS_JI[positions[1]]})"
            bits.append(f"{r['pair']}의 {kind} — {a}와 {b} 사이가 {verb}")
        else:
            bits.append(f"{r['pair']}의 {kind} — {verb}")
    types = list(dict.fromkeys([r.get("type") for r in rels]))
    tail = []
    if "충" in types or "천간충" in types:
        tail.append("충은 변동이라, 그 두 영역은 한쪽이 바뀔 때 다른 쪽도 같이 흔들립니다. 큰 결심이 늘 두 가지를 동시에 건드리는 이유입니다.")
    if "파" in types:
        tail.append("파는 마무리에서 새는 구조라, 일의 인수인계와 약속을 문서로 남겨야 손실이 줄어듭니다.")
    if "형" in types:
        tail.append("형은 가까운 사이일수록 예의가 사라져 생기는 마찰이라, 관계가 편해질 때 오히려 말을 골라야 합니다.")
    if "해" in types or "원진" in types:
        tail.append("해와 원진은 싸우지 않는데도 서먹해지는 자리라, 의심이 생기면 추측 대신 한 번 물어보는 쪽이 낫습니다.")
    if any(t in ("육합", "천간합", "삼합", "방합") for t in types):
        tail.append("합은 두 영역을 묶어, 하나가 좋아지면 다른 하나도 따라옵니다. 대신 한쪽이 막히면 다른 쪽도 같이 굳습니다.")
    return ("원국 기둥끼리 얽힌 곳은 " + " / ".join(bits) + ". " + " ".join(tail[:2]))


def _contradiction_para(f):
    season = f["season"]
    elem = season.get("elem", "")
    sg = f["eg"].get(elem, "")
    role = {"비겁": "동료이자 경쟁자로", "식상": "만들어 내는 사람으로", "재성": "성과를 내는 사람으로",
            "관성": "책임지는 사람으로", "인성": "배우고 보호받는 사람으로"}.get(sg, "한 사람으로")
    support = f["strength"].get("support_pct", "")
    d, j, s = f["deukryeong"], f["deukji"], f["deukse"]
    out = [f"태어난 달 {f['month_branch']}의 기운은 {elem}이고, 일간 {f['dm']}({f['dm_elem']})에게는 {sg}{_josa(sg, '이')} 됩니다. "
           f"계절이 {sg}{_josa(sg, '이')}라는 것은 사회가 나를 {role} 재단한다는 뜻입니다. "]
    if d:
        out.append("이 달은 나를 받쳐 주는 득령(得令) 구조라 계절의 힘을 타고났습니다. ")
    else:
        out.append("이 달은 나를 받쳐 주지 않습니다(실령). 그래서 환경이 따라주지 않아도 몸으로 버텨 온 쪽입니다. ")
    if j:
        out.append(f"여기에 일지 {f['day_branch']}가 {f['day_unseong']}{_josa(f['day_unseong'], '으로')} 나를 받칩니다. ")
    else:
        out.append(f"일지 {f['day_branch']}{_josa(f['day_branch'], '은')} 나를 받쳐 주지는 않습니다. ")
    if s:
        out.append("주변에 같은 편의 기운이 있어 혼자보다 여럿 속에서 힘이 납니다. ")
    else:
        out.append("주변에 같은 편이 적어, 힘든 일을 나눌 사람을 스스로 만들어야 합니다. ")
    out.append(f"비겁과 인성의 세력은 {support}%로 판정은 {f['verdict']}입니다. ")
    if f["verdict"] == "신강" and not d:
        out.append("계절은 나를 누르는데 일지와 주변이 버티는 구조입니다. 힘들어도 티를 내지 않고 끝까지 붙드는 대신, "
                   "이미 끝난 일에도 미련을 오래 둡니다. 이 사주의 강함은 '버티는 강함'이고, 약점은 '놓아주지 못하는 것'입니다.")
    elif f["verdict"] == "신강":
        out.append("계절과 몸이 같은 방향이라 밀어붙이는 힘이 큽니다. 대신 남의 속도를 기다리지 못해 관계에서 부딪히고, "
                   "그 부딪힘을 '내가 옳아서'라고 넘겨 버립니다.")
    elif f["verdict"] == "신약" and not d:
        out.append("계절도, 일지도 나를 받쳐 주지 않습니다. 그래서 눈치가 빠르고 시작이 늦지만, 한 번 붙으면 오래갑니다. "
                   "문제는 좋은 기회 앞에서도 '내가 감당할 수 있을까'를 먼저 묻는다는 것입니다.")
    elif f["verdict"] == "신약":
        out.append("받쳐 주는 계절은 있는데 세력이 얇습니다. 남이 보기에는 안정돼 보이는데 속은 늘 기운을 아끼고 있습니다.")
    else:
        out.append("균형에 가까워 어느 쪽으로도 치우치지 않습니다. 대신 그 균형이 결정을 미루는 핑계가 되기 쉽습니다.")
    return "".join(out)


def build_nature(chart, name=None):
    nm = _nm(chart, name)
    f = _facts(chart)
    ps, pillars = f["ps"], f["pillars"]
    dm, dm_elem = f["dm"], f["dm_elem"]
    meta = STEM_META.get(dm, {"read": dm, "image": dm, "core": ""})
    pct = f["pct"]
    dom = chart.get("dominant_elem") or max(pct, key=pct.get)
    lack = chart.get("lacking_elem") or min(pct, key=pct.get)
    strength = f["verdict"]
    gyeok = f["gyeok"]
    yong = f["yong"]
    y_pri, y_sec = yong.get("primary", ""), yong.get("secondary", "")
    avoid = yong.get("avoid") or []
    season = f["season"]
    day_branch, day_god, day_unseong = f["day_branch"], f["day_god"], f["day_unseong"]
    roots = _root_elems(chart)
    ordered = f["ordered"]
    top_grp, top_n = ordered[0]
    second_grp = ordered[1][0] if len(ordered) > 1 else ""
    zero_groups = [k for k, v in f["group_tot"].items() if v == 0]
    empty_kw = [f"{e}({ELEM_META[e]['kw']})" for e in f["zeros"]]
    flags = _flags(f)
    groups = f["group_tot"]
    env = ELEM_META.get(y_pri, ELEM_META["土"])
    fs = {}
    try:
        fs = engine.fengshui_module(chart, chart.get("birth_year"), chart.get("gender", "F"))
    except Exception:
        fs = {}

    # --- 1장 ---------------------------------------------------------------
    big_shift = (not f["deukryeong"]) or season.get("johu") in ("한랭", "조열")
    p1 = (f"{_poss(nm)} 일간은 {dm}, {meta['read']}입니다. '{meta['image']}'에 빗대는 글자이고, 핵심 성질은 {meta['core']}입니다. "
          "일간은 사주에서 유일하게 '나'를 가리키는 글자라, 여기서부터 모든 해석이 갈라집니다. "
          + ("같은 일간이라도 계절과 앉은 자리에 따라 정반대로 쓰이는데, 이 사주는 그 편차가 큰 쪽입니다."
             if big_shift else "이 사주는 일간의 성질이 계절과 자리에서 크게 어긋나지 않아, 타고난 결이 비교적 곧게 드러납니다."))
    img, sline = STEM_SEASON.get(dm, {}).get(season.get("johu", ""), ("", ""))
    season_para = (f"{f['month_branch']}월, {season.get('season', '')}입니다. {season.get('feel', '')} 같은 계절에 태어났습니다. "
                   f"일간의 결로 보면 '{img}'입니다. {sline}")
    day_para = (f"일지 {day_branch}({BRANCH_META.get(day_branch, {}).get('read', day_branch)})에는 {day_god}{_josa(day_god, '이')} 앉아 있고, "
                f"12운성은 {day_unseong}({UNSEONG_READ.get(day_unseong, '')})입니다. 이 자리는 몸의 리듬이자 사람을 대하는 방식입니다. "
                f"{UNSEONG_SHARP.get(day_unseong, '')}")
    body_elem = lack if pct.get(lack, 0) < 10 else dom
    stress_para = (
        f"{_subj(nm)} 스트레스를 받으면 말보다 몸이 먼저 반응하는 쪽입니다. 이 사주에서 가장 얇은 {lack}({pct.get(lack, 0)}%)은 "
        f"{ELEM_META.get(lack, {}).get('body', '')} 쪽으로 드러나고, 가장 두꺼운 {dom}({pct.get(dom, 0)}%)는 "
        f"{ELEM_META.get(dom, {}).get('body', '')} 쪽으로 부담이 몰립니다. "
        "그래서 힘든 시기에 잠이 먼저 흔들리거나 소화가 먼저 멈추면, 그것은 몸이 아니라 일정의 문제입니다. "
        f"이럴 때 {ELEM_META.get(body_elem, {}).get('act', '쉬기')}을 일정에 먼저 넣으세요. "
        "그리고 컨디션이 좋은 날에는 결정을 몰아넣지 말고 미뤄 둔 정리를 하세요. "
        "기질을 고치려 하기보다 몸이 편한 조건을 먼저 찾는 편이 이 사주에는 빠릅니다.")

    chapters = [
        {"no": 1, "title": "일간 — 나라는 사람의 뿌리",
         "subtitle": f"{dm} · {meta['read']} · {season.get('season', '')} · {season.get('johu', '')}",
         "paragraphs": [p1, season_para, _contradiction_para(f), day_para, stress_para, _unknown_note(chart)]},
    ]

    # --- 2장: 오행 ---------------------------------------------------------
    root_txt = _join_kr([f"{e} {n}개" for e, n in roots.items()]) or "없음"
    e1 = (f"오행 분포는 가장 두꺼운 {dom} {pct.get(dom, 0)}%, 가장 얇은 {lack} {pct.get(lack, 0)}%입니다. "
          f"천간에 드러난 기운은 {root_txt}이고, 개수와 무게를 다르게 세기 때문에 비율과 인상이 어긋나기도 합니다. "
          "두꺼운 곳은 장점이자 습관이 되고, 얇은 곳은 재능이 아니라 숙제가 됩니다.")
    if f["flows"]:
        flood_paras = []
        for e in f["flows"][:2]:
            g_ = f["eg"][e]
            flood_paras.append(f"{e}{_josa(e, '이')} {pct.get(e, 0)}%로 넘칩니다. 이 사주에서 {e}{_josa(e, '은')} {g_}입니다. "
                               f"{ELEM_EXCESS[e]} {GROUP_EXCESS[g_]}")
        e2 = " ".join(flood_paras)
    else:
        e2 = (f"30%를 넘는 기운이 없습니다. 어느 하나가 넘치지 않는다는 것은 극단이 없다는 뜻이지만, "
              f"반대로 결정적인 무기가 약하다는 뜻이기도 합니다. 가장 두꺼운 {dom} {pct.get(dom, 0)}%도 "
              "'이걸로 밀어붙인다'기보다 '이게 편하다' 정도라, 한 가지를 깊게 파는 훈련이 필요합니다.")
    if f["zeros"]:
        zero_bits = []
        for e in f["zeros"][:2]:
            g_ = f["eg"][e]
            zero_bits.append(f"{e}({ELEM_META[e]['kw']}) 0% — {g_}의 축이 통째로 비어 있습니다. {ELEM_MISSING[e]} {GROUP_MISSING[g_]}")
        if len(f["zeros"]) > 2:
            zero_bits.append(f"이밖에 {_join_kr(f['zeros'][2:])}도 비어 있습니다.")
        e3 = " ".join(zero_bits)
    else:
        e3 = (f"완전히 비어 있는 오행은 없습니다. 가장 얇은 {lack} {pct.get(lack, 0)}%가 그래도 남아 있어, "
              f"그 영역은 '없는 것'이 아니라 '약한 것'입니다. 약한 곳은 평소에는 티가 안 나다가, 그 기운이 필요한 순간에 드러납니다.")
    if y_pri in f["zeros"]:
        e4 = (f"이 사주가 필요로 하는 기운은 {y_pri}인데 원국에 0%로 없습니다. 균형의 열쇠가 타고난 것이 아니라 빌려 와야 하는 것이니, "
              "어떤 환경에 두는지가 곧 운을 고르는 일이 됩니다. 사람·장소·습관을 그 기운 쪽으로 의식적으로 옮겨야 합니다.")
    elif y_pri in f["flows"]:
        e4 = (f"이 사주가 필요로 하는 기운은 {y_pri}인데 이미 {pct.get(y_pri, 0)}%로 넘칩니다. 더 넣을 것이 아니라, "
              "말라붙지 않게 흐르게 하는 쪽이 과제입니다. 희신 "
              f"{y_sec}의 결을 곁들이면 넘치는 기운이 막히지 않고 쓰입니다.")
    else:
        e4 = (f"이 사주가 필요로 하는 기운은 {y_pri}({pct.get(y_pri, 0)}%)입니다. 넘치지도 비지도 않아 쓰기 좋은 상태입니다. "
              + (f"다만 희신 {y_sec}{_josa(y_sec, '은')} 원국에 0%라, 이 사주는 필요한 것을 스스로 만들지 못하고 환경에서 빌려 와야 합니다. "
                 "사람·장소·습관을 그 기운 쪽으로 옮기는 일이 곧 운을 고르는 일이 됩니다."
                 if y_sec in f["zeros"] else
                 f"희신 {y_sec}{_josa(y_sec, '을')} 곁들이면 균형이 더 오래 갑니다. 문제는 부족한 것이 아니라, 필요한 것을 채울 시간을 내지 않는 일입니다."))
    if avoid:
        e4 += f" 반대로 {_join_kr(avoid)}의 기운이 과해지면 같은 장점이 고집과 피로로 바뀝니다."
    fill_para = (
        f"보충은 거창할 필요가 없습니다. 이 사주에 필요한 {y_pri}의 결은 {ELEM_META.get(y_pri, {}).get('act', '작은 습관')} 쪽입니다. "
        f"{ELEM_META.get(y_pri, {}).get('place', '')}에서 보내는 시간, {ELEM_META.get(y_pri, {}).get('color', '')} 계열의 물건, "
        f"{ELEM_META.get(y_pri, {}).get('taste', '')}이 도는 식사처럼 하루 안에 넣을 수 있는 것부터 시작하세요. "
        f"그래서 이 사주에서 가장 효과가 큰 변화는 새로운 것을 더하는 일이 아니라, 이미 넘치는 {dom}의 방식을 하루에 한 번 덜 쓰는 일입니다. "
        "일주일만 기록해 보면 어느 시간대에 그 방식이 튀어나오는지 보입니다. 기록만으로도 절반은 줄어듭니다.")
    elem_lines = []
    for e in sorted(engine.ELEMS, key=lambda x: -pct.get(x, 0)):
        p = pct.get(e, 0)
        elem_lines.append(f"{e}({ELEM_META[e]['kw']}) {p}% · {f['eg'][e]} — {_elem_tone(e, p, y_pri, y_sec, avoid)}. "
                          + (f"{ELEM_META[e]['place']}에서 살아납니다." if p >= 8 else
                             f"{ELEM_META[e]['place']} 같은 장면으로 보충해야 합니다."))
    chapters.append(
        {"no": 2, "title": "오행의 지도 — 어디가 두껍고 어디가 비었나",
         "subtitle": f"{dom} {pct.get(dom, 0)}% · {lack} {pct.get(lack, 0)}%",
         "paragraphs": [e1, e2, e3, e4, fill_para],
         "bullets": elem_lines})

    # --- 3장: 십성 ---------------------------------------------------------
    flood_groups = {f["eg"][e] for e in (f["flows"] or [])[:2]}
    top_note = (GROUP_META[top_grp]["shadow"] if top_grp in flood_groups else GROUP_EXCESS[top_grp])
    s1 = (f"십성은 재능의 목록이 아니라 에너지가 가는 순서입니다. 겉으로 드러난 자리와 지장간을 절반으로 쳐서 더하면, "
          f"가장 두꺼운 것은 {top_grp}({GROUP_META[top_grp]['kw']}) 세력 {top_n:.1f}입니다. "
          f"{GROUP_META[top_grp]['work']}이 자연스럽게 살아납니다. {top_note}")
    s2 = ""
    if second_grp and ordered[1][1] > 0:
        tension = _tension(top_grp, second_grp)
        s2 = (f"두 번째는 {second_grp}({GROUP_META[second_grp]['kw']}) 세력 {ordered[1][1]:.1f}입니다. "
              f"{GROUP_META[second_grp]['work']}도 함께 작동합니다. "
              + (f"그런데 이 둘은 한 방향이 아닙니다. {tension}" if tension else
                 f"두 힘이 같은 방향은 아니지만 심하게 부딪히지는 않아, 상황에 따라 역할을 바꿔 쓸 수 있습니다."))
    s3_bits = []
    for key in flags[:2]:
        s3_bits.append(STRUCT_TEXT.get(key, ""))
    s3 = " ".join([b for b in s3_bits if b])
    if not s3:
        s3 = (f"눈에 띄는 결손이나 과다는 없습니다. 다만 {top_grp}이 두껍다는 것은 같은 자리에서 약점도 두껍다는 뜻입니다. "
              f"{GROUP_META[top_grp]['shadow']}")
    s4 = ""
    if zero_groups:
        miss = []
        for g_ in zero_groups[:2]:
            miss.append(f"{g_}({GROUP_META[g_]['kw']}) — {ZERO_GROUP_BEHAVIOR.get(g_, '')}")
        s4 = ("비어 있는 영역은 " + " / ".join(miss) +
              " 이 영역은 노력으로 억지로 채우는 것이 아니라, 대운이나 환경으로 들어오는 것을 받아들이는 쪽에 가깝습니다. "
              "그 기운이 들어오는 시기에 결정을 미루지 않는 것이 중요하고, 반대로 그 기운이 없는 시기에는 "
              "그 영역으로 승부하지 않는 것이 낫습니다.")
    else:
        s4 = (f"다섯 십성이 모두 살아 있습니다. 어느 한쪽에 치우치지 않아 역할을 바꾸는 유연함이 있지만, "
              f"그만큼 '전문'이라는 이름을 얻는 데 시간이 걸립니다. 가장 두꺼운 {top_grp}을 기준으로 삼으면 흔들림이 줄어듭니다.")
    group_lines = [f"{g}({GROUP_META[g]['kw']}) {n:.1f} — {GROUP_META[g]['work']}"
                   for g, n in ordered if n > 0]
    talent_para = (
        f"이 구조가 돈이 되는 통로는 {top_grp}입니다. {GROUP_META[top_grp]['work']}이 실제 수입과 연결되는 지점을 찾아야 합니다. "
        + (f"여기에 {second_grp}이 받쳐 주면 {GROUP_META[second_grp]['work']} 쪽 일이 함께 붙습니다. " if second_grp and ordered[1][1] > 0 else "")
        + ("식상과 재성이 이어져 있어 만들고 말한 것이 돈으로 바뀌는 구조입니다. 결과물이 보이는 일, 곧 콘텐츠·기획·판매처럼 끝이 눈에 보이는 쪽이 맞습니다."
           if ("식상생재" in flags) else
           "재성이 약한 구조라 재능이 바로 돈이 되지 않습니다. 내가 만든 것을 누군가 대신 팔아 주는 구조를 만들어야 수입이 남습니다."
           if (groups.get("재성", 0) == 0) else
           "재성과 관성이 함께 있어 일의 자리가 곧 수입이 되는 구조입니다. 직함이 붙는 자리에서 협상력이 생깁니다.")
        + " 다만 재능은 있는데 그 재능을 상품으로 포장하는 일을 미루면, 이 사주는 늘 '일은 잘하는데 남는 것이 적은' 상태에 머뭅니다.")
    chapters.append(
        {"no": 3, "title": "강한 십성과 비어 있는 기운",
         "subtitle": f"{top_grp} {top_n:.1f} 중심 · 비어 있는 기운 {_join_kr(zero_groups) or '없음'}",
         "paragraphs": [s1, s2, s3, s4, talent_para],
         "bullets": group_lines})

    # --- 4장: 세기와 그릇 ---------------------------------------------------
    st = f["strength"]
    strength_text = {
        "신강": (f"비겁과 인성의 세력이 {st.get('support_pct', '')}%로 기운이 강한 편입니다. 압박을 받으면 물러서기보다 밀어붙이고, "
                 "한번 결정하면 쉽게 바꾸지 않습니다. 강점은 버티는 힘이고, 약점은 남의 속도를 기다리지 못하는 것입니다."),
        "신약": (f"비겁과 인성의 세력이 {st.get('support_pct', '')}%로 기운이 얇은 편입니다. 압박을 받으면 안으로 움츠러들고, "
                 "결정 전에 남의 반응을 오래 살핍니다. 강점은 섬세함과 눈치이고, 약점은 좋은 기회 앞에서도 자신을 의심하는 것입니다."),
        "중화(경계)": (f"비겁과 인성의 세력이 {st.get('support_pct', '')}%로 균형에 가깝습니다. 상황에 따라 밀기도 물러서기도 하며, "
                       "그 유연함이 강점입니다. 다만 기준이 없으면 결정이 늦어집니다."),
    }.get(strength, "기운의 세력을 함께 보며 읽습니다.")
    gyeok_text = {
        "정관격": "규칙과 신뢰로 평가받는 틀입니다. 조직·공직·관리처럼 책임의 범위가 분명한 자리에서 강합니다.",
        "편관격(칠살격)": "압박을 돌파하는 틀입니다. 경쟁이 치열한 곳, 책임이 무거운 자리에서 오히려 실력이 드러납니다.",
        "정재격": "꾸준히 쌓아 관리하는 틀입니다. 수입과 지출을 숫자로 다루는 일에서 안정적으로 성과가 납니다.",
        "편재격": "판을 키우는 틀입니다. 영업·사업·투자처럼 흐름을 읽고 움직이는 일에서 감각이 살아납니다.",
        "식신격": "만들어 내는 틀입니다. 콘텐츠·요리·기술처럼 손으로 결과를 만드는 일이 맞습니다.",
        "상관격": "드러내는 틀입니다. 기획·발표·비판처럼 재능을 밖으로 꺼내는 일에서 빛납니다.",
        "정인격": "배우고 정리하는 틀입니다. 교육·연구·문서처럼 지식을 구조화하는 일이 맞습니다.",
        "편인격(효신격)": "파고드는 틀입니다. 전문 기술·분석·직관이 필요한 일에서 남다른 감각을 냅니다.",
        "건록격": "스스로 서는 틀입니다. 독립·전문직처럼 내 이름으로 책임지는 자리에서 강합니다.",
    }.get(gyeok, f"{gyeok}은 이 사주의 그릇을 규정하는 틀입니다. 그 틀에 맞는 일을 고르면 힘이 덜 듭니다.")
    g2 = (f"그릇을 보는 틀은 {gyeok}이고, 근거는 '{f['gyeok_basis']}'입니다. {gyeok_text} "
          + (f"다만 이 사주는 {strength}{_ira(strength)}, 격이 요구하는 방식과 몸이 가는 방향이 어긋날 때가 있습니다. "
             "격은 '어떤 판에서 인정받는가'이고, 신강·신약은 '그 판에서 얼마나 버티는가'입니다."
             if strength in ("신강", "신약") else
             "격과 세기가 크게 어긋나지 않아, 그 틀 안에서 흔들림 없이 갈 수 있습니다."))
    ch_ = yong.get('johu') or '없음'
    eok_ = yong.get('eokbu') or '없음'
    tong_ = yong.get('tonggwan') or '없음'
    g3 = (f"용신은 {y_pri}, 희신은 {y_sec}입니다. 계산은 조후 {ch_}·억부 {eok_}·통관 {tong_}{_josa(tong_, '을')} 함께 봤고, "
          f"이 사주는 '{yong.get('basis', '')}' 쪽을 먼저 택했습니다. "
          "조후는 계절의 온도, 억부는 넘치고 부족한 힘의 균형, 통관은 막힌 기운을 이어 주는 역할입니다. "
          f"이 사주에서 {y_pri}{_josa(y_pri, '은')} '더 넣어야 하는 것'이 아니라 '막히지 않게 흘려보내야 하는 것'에 가깝습니다. "
          + (f"기신 {_join_kr(avoid)}{_josa(avoid[-1], '은')} 이미 원국에 자리하고 있어, 그 기운이 강한 사람·공간·일정을 피하는 것만으로 체감이 달라집니다."
             if avoid else "기신이 뚜렷하지 않아, 무엇을 줄일지보다 무엇을 유지할지가 과제입니다."))
    ev = []
    ev.append("태어난 달이 나를 받쳐 주는 득령(得令) 구조입니다. 계절의 힘을 타고나, 힘든 일이 와도 회복이 빠릅니다."
              if f["deukryeong"] else
              "태어난 달은 나를 받쳐 주지 않습니다(실령). 계절의 힘을 빌리지 못하니, 같은 일을 해도 환경을 잘 고르는 쪽이 오래갑니다.")
    ev.append("일지가 나를 받쳐 중심이 쉽게 흔들리지 않습니다. 대신 그 중심이 너무 단단해 남의 말이 들어올 틈이 적습니다."
              if f["deukji"] else
              "일지가 나를 받쳐 주지 않아, 중심을 잡아 주는 사람과 공간이 필요합니다. 혼자 결정을 오래 붙들면 판단이 굳습니다.")
    ev.append("주변에 같은 편이 있어 혼자보다 함께할 때 힘이 납니다. 다만 그 편에 기대는 습관이 들면 스스로 서는 힘이 줄어듭니다."
              if f["deukse"] else
              "주변에 같은 편이 적어, 힘을 나눌 사람을 스스로 만들어야 합니다. 혼자 해내는 능력은 좋지만 그 대가를 몸으로 치릅니다.")
    ev.append(f"이 세 가지가 {strength} 판정의 근거입니다. 컨디션이 나쁜 날에는 판정이 한 칸 흔들릴 만큼 여유가 얇다는 것도 함께 기억하세요.")
    future_dws = _future_daewoons(chart)[:3]
    if future_dws:
        shift_bits = []
        for r in future_dws:
            favor = r.get("favor") or "중립"
            shift_bits.append(f"{r.get('pillar')} 대운({r.get('start_age')}세~, {_fmt_dw_window(r)})은 {favor}")
        dw_shift_para = (
            "이 그릇이 같게 유지되는 것은 아닙니다. 앞으로의 대운을 보면 " + ", ".join(shift_bits) + "입니다. "
            "용신이 받쳐 주는 구간에는 지금의 강점이 그대로 결과로 남고, 기신이 겹치는 구간에는 같은 장점이 고집으로 읽힙니다. "
            "그래서 대운이 바뀌는 해에는 성격을 고치려 하지 말고 환경을 바꾸는 편이 빠릅니다. "
            "이사·직장·사람을 한 번 정리하는 결정을 그 전후 1년 안에 끝내 두면, 다음 구간을 훨씬 편하게 시작합니다.")
    else:
        dw_shift_para = ""
    chapters.append(
        {"no": 4, "title": "기운의 세기와 그릇 — 신강·신약, 그리고 격국",
         "subtitle": f"{strength} · {gyeok}",
         "paragraphs": [strength_text, " ".join(ev), _natal_rel_para(f), g2, g3, dw_shift_para]})

    # --- 5장: 일과 관계 -----------------------------------------------------
    work = []
    if groups.get("관성", 0) == 0:
        work.append("관성이 없어 지시받는 일보다 내가 이해한 일을 해야 움직입니다. 상사의 지시가 애매하면 스스로 기준을 만들어 버려서, "
                    "조직에서는 '멋대로'로 읽히기도 합니다. 기준을 만들되 확인은 받는 습관이 필요합니다.")
    elif groups.get("관성", 0) >= 3:
        work.append("관성이 강해 역할과 마감이 분명할 때 집중력이 올라갑니다. 반대로 기준이 흐린 조직에서는 스스로 규칙을 만들어야 하고, "
                    "그 규칙이 없으면 일이 손에 안 잡힙니다.")
    if groups.get("식상", 0) >= 3:
        work.append("일할 때는 '내가 만든 결과'가 보여야 동기가 생깁니다. 회의보다 실행, 보고서보다 결과물이 맞습니다.")
    elif groups.get("식상", 0) == 0:
        work.append("식상이 없어 결과물을 밖으로 내놓는 데 시간이 걸립니다. 일은 잘하는데 보여 주는 데 약해서, "
                    "평가가 늘 한 박자 늦습니다. 중간 보고를 습관으로 만들면 이 격차가 줄어듭니다.")
    if groups.get("인성", 0) >= 3:
        work.append("새 일을 시작하기 전에 충분히 공부해야 안심이 됩니다. 준비 기간을 일정에 미리 넣어 두지 않으면, "
                    "준비만 하다 마감에 쫓깁니다.")
    if groups.get("재성", 0) >= 3:
        work.append("성과가 숫자로 남는 일에서 힘이 납니다. 노력이 평가로 이어지지 않으면 빠르게 지칩니다.")
    if not work:
        work.append("한 가지에 오래 매달리는 쪽보다 여러 일을 조율하는 쪽이 편합니다. 역할이 고정되면 답답해지고, "
                    "새로운 일이 생길 때 오히려 집중이 살아납니다.")
    money = ""
    if groups.get("재성", 0) == 0:
        money = ("재성이 없어 돈은 '버는 감각'보다 '관리 습관'에서 만들어집니다. 통장·카드·구독을 한 곳에 모아 두는 것만으로 "
                 "새는 돈이 눈에 보입니다. 이 사주는 수입을 늘리는 것보다 지출을 구조화할 때 남는 것이 커집니다.")
    elif groups.get("재성", 0) >= 3:
        money = ("재성이 많아 돈과 기회가 눈에 잘 들어옵니다. 다만 쥔 것보다 지나가는 것을 세다 보니 벌어도 남는 느낌이 적습니다. "
                 "수입의 일정 비율을 자동으로 떼어 두는 장치가 없으면, 버는 만큼 새는 구조가 반복됩니다.")
    else:
        money = ("재성이 과하지도 부족하지도 않아, 돈은 재능보다 규칙에서 갈립니다. 들어온 돈을 어디에 둘지 정하는 일이 "
                 "버는 일보다 중요하고, 그 결정을 매달 미루면 숫자가 흐려집니다.")
    love = (f"관계에서는 {PALACE_LIKE.get(GOD_GROUP_OF.get(day_god, '비겁'), '서로의 속도를 맞추는 사이')}를 중요하게 봅니다. "
            f"일지 {day_branch}에 앉은 {day_god}{_josa(day_god, '이')} 그 방식을 정하고, "
            f"{day_unseong}의 자리라 관계를 시작할 때보다 유지할 때 진가가 드러납니다.")
    if groups.get("식상", 0) >= 3:
        love += " 좋아하는 마음을 말과 행동으로 잘 표현하지만, 기분이 상하면 말이 먼저 나가 상처를 남깁니다."
    if groups.get("인성", 0) >= 3:
        love += " 상대가 나를 얼마나 이해하는지를 중요하게 여기고, 설명 없이 알아주기를 바라면 오해가 쌓입니다."
    if groups.get("비겁", 0) >= 3:
        love += " 친구처럼 편한 관계를 원하고, 구속받는 느낌이 들면 거리를 둡니다."
    caution = TEN_GOD_CAUTION.get(day_god, "서로의 속도를 맞추지 못하는 것")
    decision = (f"결정 앞에서는 혼자 오래 고민하는 편입니다. 특히 {caution}이 반복되면 다른 장점이 가려집니다. "
                "중요한 선택 앞에서는 기준을 세 줄로 적어 보세요. 적고 나면 답은 대개 이미 정해져 있습니다.")
    recognized_para = (
        "일에서 인정받는 방식도 이 구조에서 나옵니다. "
        + ("관성이 {n}개라 ".format(n=groups.get("관성", 0))
           + ("책임의 범위가 분명한 자리에서 평가가 붙습니다. 상사에게 '이 일은 내가 끝냈다'를 숫자와 문서로 남기면 다음 평가가 달라집니다."
              if groups.get("관성", 0) else "직함으로 인정받기 어려운 사주입니다. 대신 실무 평판이 쌓이면 그 평판이 먼저 사람을 데려옵니다."))
        + (f" 식상이 {groups.get('식상', 0)}개라 결과물이 보이는 일에서 속도가 붙습니다." if groups.get("식상", 0) >= 2 else "")
        + (f" 재성이 {groups.get('재성', 0)}개라 성과가 숫자로 남지 않으면 빨리 지칩니다." if groups.get("재성", 0) >= 2 else "")
        + " 반대로 이 사주가 일에서 자주 놓치는 것은 '보여 주기'입니다. 일을 다 끝내고 나서 알리면, 그 사이에 다른 사람이 먼저 인정받습니다. "
        "중간 보고를 습관으로 만들면 같은 실력이 두 배로 평가받습니다.")
    chapters.append(
        {"no": 5, "title": "일과 관계의 스타일",
         "subtitle": "같은 기질이 일과 사랑에서 다르게 나타나는 방식",
         "paragraphs": [" ".join(work[:2]), " ".join(work[2:]) if len(work) > 2 else "", money, love, decision, recognized_para]})

    # --- 6장: 환경 ----------------------------------------------------------
    env_lines = [
        f"이 사주를 살리는 기운은 {y_pri}입니다. 방향으로는 {env['kw']}의 결, 곧 {env['verb']} 쪽입니다. "
        f"이미 잘하는 일에 이 결을 한 스푼 더하는 것이지, 다른 사람이 되는 것이 아닙니다.",
        f"색은 {env['color']}, 계절은 {env['season']}입니다. 옷이나 소품, 방의 한쪽에 이 색을 두면 기분의 중심이 잡힙니다. "
        f"장소는 {env['place']}이고, 주 1~2회라도 이 결의 공간에 몸을 두면 회복이 빠릅니다.",
    ]
    if fs and fs.get("good") and fs.get("gua_name"):
        direction = list(fs["good"].items())[:2]
        env_lines.append(f"참고로 전통 팔택 풍수에서는 {fs.get('gua_name', '')}의 사주로 보아 "
                         f"{', '.join([f'{k} {v}' for k, v in direction])} 방향을 길하게 봅니다. "
                         "집이나 자리의 방향은 채광·동선·소음 같은 현실 조건을 먼저 보세요.")
    sinsal_bits = []
    for s_ in f["sinsal"][:3]:
        meaning = SINSAL_MEANING.get(s_["name"], "")
        if meaning:
            sinsal_bits.append(f"{s_['name']}({', '.join(s_['hit'])}) — {meaning}")
    if sinsal_bits:
        sinsal_para = ("원국에 살아 있는 신살은 " + " / ".join(sinsal_bits) +
                       " 신살은 길흉을 정하는 표가 아니라 성향이 어디로 쏠리는지를 보는 표입니다.")
    else:
        sinsal_para = ("두드러지는 신살 없이 오행과 십성으로 결이 잡히는 사주입니다. 대신 그만큼 기질이 단순하고 예측 가능해서, "
                       "좋은 습관 하나가 오래 남습니다.")
    if f["gongmang"].get("hits"):
        sinsal_para += (f" 공망은 {', '.join(f['gongmang']['hits'])}에 걸려 있습니다. 그 자리의 일은 애써도 허무하게 돌아오니, "
                        "성과를 기대하기보다 정리하고 놓는 쪽에 쓰는 편이 낫습니다.")
    week3_para = (
        f"이번 주에 바꿀 수 있는 것은 세 가지입니다. 첫째, 퇴근 뒤 집이나 방에서 {ELEM_META.get(y_pri, {}).get('color', '')} 계열의 조명을 켜 두세요. "
        f"둘째, {ELEM_META.get(y_pri, {}).get('taste', '')}이 나는 차나 음식을 하루 한 번 드세요. "
        "셋째, 하루 15분은 휴대폰을 뒤집어 두고 아무것도 하지 않는 시간을 만드세요")
    week3_para += (
        ". 셋 다 돈이 들지 않고, 이번 주 안에 시작할 수 있는 일입니다. "
        "환경을 바꾸는 일은 기분 전환이 아니라 판단의 기준을 바꾸는 일이라, 같은 상황에서 다른 선택을 하게 만듭니다.")
    chapters.append(
        {"no": 6, "title": "나를 살리는 환경",
         "subtitle": f"용신 {y_pri} · 희신 {y_sec}",
         "paragraphs": [
             *env_lines,
             sinsal_para,
             week3_para,
             f"정리하면 {_poss(nm)} 사주는 가장 두꺼운 {dom}({f['eg'][dom]})의 힘으로 밀고 {y_pri}의 결로 균형을 잡는 구조입니다. "
             "타고난 결을 바꾸려 하기보다, 결에 맞는 자리와 사람을 고르는 쪽이 훨씬 편하고 오래갑니다."
             + (" 다만 그 가장 두꺼운 힘이 기신이라, 있는 힘을 더 쓰는 쪽보다 방향을 트는 쪽이 이 사주에 맞습니다."
                if dom in avoid else ""),
         ],
         "bullets": [
             f"색 — {env['color']}", f"계절 — {env['season']}", f"장소 — {env['place']}",
             f"행동 — {env['act']}", f"맛 — {env['taste']} · 몸 — {env['body']}",
         ]})

    lede = (f"{_subj(nm)} {dm}, {meta['read']} 일간에 {gyeok}, {strength}입니다. "
            f"{dom} {pct.get(dom, 0)}%로 가장 두껍고 {lack} {pct.get(lack, 0)}%로 가장 얇습니다. "
            f"기질의 중심은 {top_grp}, 균형의 열쇠는 {y_pri}입니다.")
    keys = [f"{dm} · {meta['read']}", f"{gyeok} · {strength}", f"{top_grp} {top_n:.1f}",
            f"용신 {y_pri} · 희신 {y_sec}"]
    basis = [
        f"원국 {pillars.get('year', '')} · {pillars.get('month', '')} · {pillars.get('day', '')} · {pillars.get('hour') or '시 미상'}",
        f"오행 " + " · ".join([f"{e} {pct.get(e, 0)}%" for e in engine.ELEMS]),
        f"십성 " + " · ".join([f"{g} {n:.1f}" for g, n in ordered]),
        f"{strength} · {gyeok} · 용신 {y_pri}({yong.get('basis', '')})",
    ]
    return _assemble("nature", nm, lede, keys, chapters, basis)



# ---------------------------------------------------------------------------
# 8. 조립·직렬화
# ---------------------------------------------------------------------------

def _assemble(topic, nm, lede, keys, chapters, basis):
    for ch in chapters:
        ch["paragraphs"] = [re.sub(r" {2,}", " ", p).strip() for p in (ch.get("paragraphs") or []) if p and p.strip()]
        if "bullets" in ch:
            ch["bullets"] = [re.sub(r" {2,}", " ", str(b)).strip() for b in ch["bullets"] if b and str(b).strip()]
    body = " ".join(p for ch in chapters for p in ch.get("paragraphs", []) if p)
    body += " ".join(b for ch in chapters for b in ch.get("bullets", []) if b)
    report = {
        "topic": topic,
        "title": TOPICS[topic]["title"],
        "kicker": TOPICS[topic]["kicker"],
        "name": nm,
        "lede": lede,
        "key_points": [k for k in keys if k][:4],
        "chapters": chapters,
        "basis": basis,
        "note": REPORT_NOTE,
        "chars": len(re.sub(r"\s+", "", body)),
        "mode": "rule",
    }
    return report


def build_report(chart, topic="marriage", name=None):
    if topic not in TOPICS:
        raise ValueError("지원하지 않는 주제입니다.")
    if topic == "marriage":
        return build_marriage(chart, name)
    if topic == "newyear":
        return build_newyear(chart, name)
    return build_nature(chart, name)


def public_chart(chart):
    """프론트엔드로 보내는 원국 요약 (개인정보 최소화)."""
    return {
        "pillars": chart.get("pillars"),
        "day_master": chart.get("day_master"),
        "day_master_elem": chart.get("day_master_elem"),
        "day_master_read": STEM_META.get(chart.get("day_master"), {}).get("read", ""),
        "elements": (chart.get("elements") or {}).get("percent"),
        "strength": (chart.get("strength") or {}).get("verdict"),
        "gyeokguk": (chart.get("gyeokguk") or {}).get("name"),
        "yongsin": {"primary": (chart.get("yongsin") or {}).get("primary"),
                    "secondary": (chart.get("yongsin") or {}).get("secondary")},
        "birth": {"solar": (chart.get("birth") or {}).get("solar"),
                  "lunar": (chart.get("birth") or {}).get("lunar"),
                  "time": (chart.get("birth") or {}).get("time"),
                  "time_unknown": (chart.get("birth") or {}).get("time_unknown"),
                  "gender": (chart.get("birth") or {}).get("gender")},
        "ten_gods": {pos: {"stem_god": v.get("stem_god"), "branch_god": v.get("branch_god"),
                            "unseong": v.get("unseong")}
                     for pos, v in (chart.get("ten_gods") or {}).items()},
        "notes": (chart.get("pillars_struct") or {}).get("notes") or [],
    }


# ---------------------------------------------------------------------------
# 9. 선택 AI 모드 (Gemini) — 실패하면 기본 모드로 폴백
# ---------------------------------------------------------------------------
#
# 2026-12 실측: gemini-2.0-flash / 2.5-flash / 2.5-flash-lite는 신규 사용자에게 404
# ("no longer available to new users")이고, gemini-3.6-flash·3.5-flash는 무료 한도(429)가
# 자주 차며, gemini-3.5-flash-lite만 안정적으로 응답한다. 그래서 체인에서 404 확정 모델은
# 아예 빼고, 살아 있는 Flash 계열만 순서대로 시도한다.
#
# 22초 지연의 원인은 (1) 매 호출마다 thinkingConfig를 붙였다가 400을 받고 다시 보내는 이중 요청,
# (2) 이미 죽은(404)·한도가 찬(429) 모델을 매 요청마다 다시 확인하며 전체 예산(22초)을 끝까지
# 쓰는 체인 설계였다. 이제 모델별로 쿨다운을 기억해 한 번 확인된 모델은 즉시 건너뛰고,
# 전부 쓸 수 없으면 기다리지 않고 곧바로 규칙 모드로 내려간다.
def _env_num(name, default, cast=float):
    try:
        return cast(os.environ.get(name) or default)
    except Exception:
        return cast(default)


GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_MODEL_FALLBACKS = ("gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite")
# 신규 사용자에게 404가 확정된 모델 — GEMINI_MODEL로 직접 지정하지 않는 한 체인에 넣지 않는다.
GEMINI_RETIRED_MODELS = ("gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-2.5-flash",
                         "gemini-2.5-flash-lite")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_TEMPERATURE = 0.62
# 한국어 장문은 글자당 토큰이 많다(2,900자 ≈ 8,192토큰). 2챕터를 잘리지 않게 받으려면 32K가 필요하다.
GEMINI_MAX_OUTPUT_TOKENS = _env_num("GEMINI_MAX_OUTPUT_TOKENS", 32768, int)
# Vercel 서버리스 maxDuration 30초 안에서 끝나는 전체 예산. 규칙 모드 결과는 이미 만들어져 있으므로
# AI가 늦어지면 그만큼 손해다. 16초를 넘기면 다음 요청은 쿨다운된 모델을 건너뛰고 바로 답한다.
GEMINI_TIMEOUT = _env_num("GEMINI_TIMEOUT", 14)
# 모델 한 번 시도에 쓸 수 있는 최대 시간(챕터 2개 생성에 8~12초 걸린다).
GEMINI_ATTEMPT_TIMEOUT = _env_num("GEMINI_ATTEMPT_TIMEOUT", 12.0)
# 연결 자체가 막히거나 응답이 시작되지 않은 뒤에는 남은 모델을 짧게만 확인한다.
GEMINI_PROBE_TIMEOUT = _env_num("GEMINI_PROBE_TIMEOUT", 4.5)
# 429(무료 한도 소진)·404(모델 종료)를 확인한 모델은 이 시간 동안 다시 호출하지 않는다.
GEMINI_COOLDOWN = _env_num("GEMINI_COOLDOWN", 300)
GEMINI_GONE_COOLDOWN = _env_num("GEMINI_GONE_COOLDOWN", 1800)
GEMINI_TIMEOUT_COOLDOWN = _env_num("GEMINI_TIMEOUT_COOLDOWN", 60)

# 챕터 하나가 갖춰야 할 최소 분량/문단 수 (6챕터 × 1,900~2,300자 ≈ 12,000~14,000자)
AI_MIN_PARAGRAPHS = 4
AI_MIN_CHAPTER_CHARS = 1050
AI_TARGET_CHAPTER_CHARS = "1,900~2,300자(공백 제외 기준 1,700자 이상)"
AI_MIN_PARA_CHARS = 300
# 무료 등급 RPD(모델당 20회/일) 때문에 한 리포트의 호출 수를 3번 이하로 묶는다.
AI_CHAPTERS_PER_CALL = _env_num("GEMINI_CHAPTERS_PER_CALL", 2, int)

# 프로세스(=서버리스 인스턴스) 안에서만 유효한 모델 상태. {"model": {"until": monotonic, "reason": str}}
_MODEL_STATE = {}
_MODEL_LOCK = threading.Lock()


def gemini_available():
    return bool(os.environ.get("GEMINI_API_KEY"))


def _reset_gemini_state():
    """테스트·진단용: 쿨다운 기억을 지운다."""
    with _MODEL_LOCK:
        _MODEL_STATE.clear()


def _model_cooldown(model):
    """(남은 초, 이유) — 쿨다운이 없으면 (0, '')."""
    with _MODEL_LOCK:
        row = _MODEL_STATE.get(model)
        if not row:
            return 0.0, ""
        left = row.get("until", 0.0) - time.monotonic()
        if left <= 0:
            _MODEL_STATE.pop(model, None)
            return 0.0, ""
        return left, row.get("reason", "")


def _block_model(model, seconds, reason):
    if seconds <= 0:
        return
    with _MODEL_LOCK:
        _MODEL_STATE[model] = {"until": time.monotonic() + float(seconds), "reason": reason or ""}


def _gemini_models():
    out = []
    forced = (os.environ.get("GEMINI_MODEL") or "").strip()
    for m in ((forced or GEMINI_MODEL),) + tuple(GEMINI_MODEL_FALLBACKS):
        m = (m or "").strip()
        if not m or m in out:
            continue
        if m in GEMINI_RETIRED_MODELS and m != forced:
            continue
        out.append(m)
    return out


def _gemini_chart_data(chart, base, facts=None):
    """Gemini에 넘길 만세력 계산값 전체. 계산에 없는 값은 여기 들어가지 않는다."""
    f = facts or _facts(chart)
    ps = f["ps"]
    tg = chart.get("ten_gods") or {}
    label_of = (("year", "년주"), ("month", "월주"), ("day", "일주"), ("hour", "시주"))

    won = {}
    for key, label in label_of:
        p = ps.get(key) or {}
        if p.get("pillar"):
            won[label] = p["pillar"]
        elif p.get("stem"):
            won[label] = p["stem"] + "(시 미상)"

    jijanggan = {}
    for key, label in label_of:
        hid = (tg.get(key) or {}).get("hidden") or []
        if hid:
            jijanggan[label] = [f"{h.get('stem')}({h.get('god')})" for h in hid if h.get("stem")]

    season = f["season"] or {}
    strength = f["strength"] or {}
    gyeok = chart.get("gyeokguk") or {}
    yong = f["yong"] or {}

    daewoon = []
    for row in (chart.get("daewoon_struct") or {}).get("list") or []:
        daewoon.append({
            "간지": row.get("pillar"),
            "나이": f"{row.get('start_age')}~{(row.get('start_age') or 0) + 10}세",
            "기간": f"{(row.get('start_date') or '')[:4]}~{(row.get('end_date') or '')[:4]}",
            "십성": f"{row.get('stem_god')}/{row.get('branch_god')}",
            "용신여부": row.get("favor"),
            "원국관계": row.get("relations") or [],
        })

    try:
        seun = engine.sewoon_for(2027, chart["day_master"])
        seun = {"연도": seun.get("year"), "간지": seun.get("pillar"),
                "십성": f"{seun.get('stem_god')}/{seun.get('branch_god')}",
                "12운성": seun.get("unseong")}
    except Exception:
        seun = None

    months = []
    try:
        for m in engine.monthly_for(2027, chart["day_master"]):
            months.append({"월": m.get("month"), "간지": m.get("pillar"),
                           "절입": (m.get("start") or "")[:10],
                           "십성": f"{m.get('stem_god')}/{m.get('branch_god')}"})
    except Exception:
        pass

    rels = [f"{r.get('type')} {r.get('pair')} — {r.get('effect')}" for r in (f["rels"] or [])]
    sinsal = [{"이름": s.get("name"), "자리": s.get("hit")} for s in (f["sinsal"] or [])]
    gongmang = f.get("gongmang") or {}

    chapters = base.get("chapters") or []
    return {
        "주제": base.get("title"),
        "한줄요약": base.get("lede"),
        "핵심포인트": base.get("key_points"),
        "원국": won,
        "지장간": jijanggan,
        "일간": {"글자": f["dm"], "오행": f["dm_elem"],
                 "상징": (chart.get("analysis") or {}).get("day_master_desc")},
        "월지": {"지지": f["month_branch"], "계절": season.get("season"),
                 "조후": season.get("johu"), "계절감": season.get("feel"),
                 "필요한 기운": season.get("need")},
        "신강신약": {"판정": f["verdict"], "근거": strength.get("basis"),
                     "비겁+인성 비율": strength.get("support_pct"),
                     "득령": bool(strength.get("deukryeong")),
                     "득지": bool(strength.get("deukji")),
                     "득세": bool(strength.get("deukse"))},
        "격국": {"이름": gyeok.get("name"), "근거": gyeok.get("basis")},
        "용신": {"용신": yong.get("primary"), "희신": yong.get("secondary"),
                 "기신": yong.get("avoid"), "조후": yong.get("johu"),
                 "근거": yong.get("reason") or yong.get("basis")},
        "오행": {"비율": f["pct"], "개수": (chart.get("elements") or {}).get("count")},
        "십성": {"세력": [{"묶음": g, "가중치": w} for g, w in (f["ordered"] or [])],
                 "십성별 개수": f["group_tot"]},
        "원국관계": rels,
        "공망": {"공망": gongmang.get("gongmang"), "맞은 자리": gongmang.get("hits")},
        "신살": sinsal,
        "대운": daewoon,
        "2027세운": seun,
        "2027월운": months,
        "근거목록": base.get("basis"),
        "챕터": [{"no": c.get("no"), "제목": c.get("title"), "부제": c.get("subtitle"),
                  "초안문단": c.get("paragraphs")} for c in chapters],
    }


_GEMINI_RULES = (
    "당신은 20년 넘게 한국 사주를 상담해 온 명리 상담가입니다. 인터넷에 흔한 운세 문장이 아니라, "
    "유료 심층 리포트(운명서재)를 돈 주고 받은 사람이 '내 얘기다' 하고 읽어 내려가는 글을 씁니다.\n"
    "문체는 '~입니다/~합니다'체로, 의뢰인 한 사람에게 직접 말하듯 씁니다.\n"
    "\n"
    "[가장 중요한 원칙]\n"
    "- 추상어로 끝내지 마세요. '균형이 중요합니다', '에너지를 잘 쓰세요' 같은 문장은 실패입니다. "
    "모든 주장은 장면으로 착지해야 합니다 — 요일과 시간, 장소, 대화의 한 줄, 돈이 나가는 경로, 몸의 반응, "
    "결정을 미루는 그 순간의 행동.\n"
    "- 바넘 효과 금지: '겉으로는 밝지만 속으로는 외롭다'처럼 누구에게나 맞는 이중 수용 문장, "
    "'긍정적인 마음가짐이 중요합니다' 같은 덕담, '~한 편입니다'로 끝나는 무난한 총평을 쓰지 마세요.\n"
    "- 모든 문단은 제공된 계산값의 특정 항목(어느 기둥의 어느 글자, 어느 십성, 어느 오행 비율, "
    "어느 합충, 어느 대운·세운 간지)을 최소 한 번 인용합니다. 근거를 댈 수 없는 문장은 쓰지 마세요.\n"
    "- 계산 데이터에 없는 간지·연도·퍼센트·신살·격국을 만들면 실패입니다. 특히 대운·세운 연도는 제공된 값만 씁니다.\n"
    "\n"
    "[문단 구성 — 챕터마다 이 순서를 지키세요]\n"
    "분량: 챕터마다 문단 5개에서 6개, 문단당 360~430자(5~7문장). 챕터 합계가 1,700자(공백 제외)에 못 미치면 분량 미달로 실패입니다. "
    "문단을 짧게 끝내면 읽는 사람이 유료 리포트를 산 느낌을 못 받으므로, 한 문단에 주장·장면·대가를 끝까지 풀어 씁니다.\n"
    "1) 진단 — 이 챕터의 결론을 첫 문장에서 단정합니다(60~90자). 근거가 되는 글자를 같은 문단에서 밝힙니다.\n"
    "2) 작동 방식 — 그 구조가 일상에서 굴러가는 구체적 장면. 직장에서 누구에게 어떻게 말하는지, 돈이 어디서 새는지, "
    "관계에서 같은 요구를 몇 번째 반복하는지, 결정을 미룰 때 실제로 하는 행동.\n"
    "3) 모순과 대가 — 원국 안의 어긋남(한랭한 월지와 숨은 불, 비어 있는 오행, 상극하는 십성, 합과 충의 동시 발생, "
    "신강한데 관성이 없는 구조)이 만드는 내적 갈등과, 그 갈등을 그렇게 처리한 대가를 짚습니다. 이 챕터에서만 나오는 통찰이어야 합니다.\n"
    "4) 시기 — 제공된 대운·세운·월운 값만으로 분기점을 짚습니다. 어떤 달·해에 무엇이 달라지는지, 그때 무엇을 준비할지.\n"
    "5) 실행 — 오늘부터 할 수 있는 행동 2~3가지. '~해 보세요'가 아니라 '무엇을, 언제, 어떻게'까지 적습니다.\n"
    "\n"
    "[문장 규칙]\n"
    "- '~입니다'로 끝나는 문장을 세 번 연속 쓰지 마세요. 종결을 섞고, 문장 길이를 짧게·길게 번갈아 리듬을 만드세요.\n"
    "- 같은 단어를 문단 안에서 세 번 이상 반복하지 마세요. '에너지', '흐름', '균형'은 챕터당 한 번까지만 씁니다.\n"
    "- 다른 챕터와 같은 문장·같은 사례를 재사용하지 마세요. 챕터마다 전면에 세우는 근거가 달라야 합니다.\n"
    "- 냉철하고 직설적으로 씁니다. 위로보다 정확히 찌르는 쪽을 택하되 모욕하거나 겁주지 않습니다.\n"
    "- 미래는 '~하는 흐름입니다', '~할 가능성이 큽니다'로 씁니다. 결혼·임신 시기, 질병, 투자 수익의 확정 예언과 "
    "의료·법률·투자 조언은 금지입니다.\n"
    "- 초안의 사실관계와 근거는 유지하되 문장은 완전히 새로 씁니다. 초안 문장을 그대로 옮기지 마세요.\n"
)

# 챕터별로 전면에 세울 각도 — 같은 사주라도 챕터마다 다른 근거를 쓰게 만든다.
AI_CHAPTER_ANGLES = {
    "marriage": {
        1: "배우자궁(일지)만 봅니다: 일지의 글자·오행·십성·12운성·지장간, 일지에 걸린 합충형파해. "
           "'상대가 어떤 사람인가'보다 '내가 그 자리에서 반복하는 태도'를 먼저 씁니다. "
           "장면은 같이 사는 집 안의 규칙(수납·청소·돈 관리·주말 계획)과, 서운함을 꺼내는 방식.",
        2: "배우자성만 봅니다: 개수(겉·지장간), 놓인 자리, 그 오행이 용신인지 기신인지, 공망 여부. "
           "만남의 통로(소개·직장·일상·온라인)와 마음이 열리는 조건을 씁니다. "
           "배우자성이 0개라면 '기준이 내 안에만 있다'는 구조를 중심에 둡니다.",
        3: "대운만 봅니다: 제공된 대운표의 간지·십성·용신 여부·원국관계·시작 나이. "
           "10년 단위로 관계의 판이 어떻게 바뀌는지, 지금 대운에서 무엇을 만들어 두어야 다음 대운에 쓰이는지.",
        4: "세운만 봅니다: 후보 연도·간지·관계 지수·일지와의 합충·배우자성 접촉. "
           "'결혼한다'는 예언이 아니라, 어떤 사건 형태로 문이 열리는지(동거 논의·양가 인사·이사·직장 이동)를 씁니다.",
        5: "어떤 사람이 맞는지만 봅니다: 용신·희신, 일간과 배우자성의 생극, 일지의 육합·삼합·충 짝. "
           "직업군·생활 리듬·대화 속도·돈 쓰는 방식까지 구체적으로. 피해야 할 유형도 한 문단.",
        6: "반복되는 패턴과 기술만 봅니다: 십성 세력, 구조 판정(플래그), 신살, 배우자궁에 걸린 흉작용. "
           "갈등이 터지는 장면과 그 대가를 쓰고, 마지막 문단은 오늘 할 수 있는 행동 3가지로 끝냅니다.",
    },
    "newyear": {
        1: "세운이 원국에 들어오는 방식만 봅니다: 천간의 십성과 원국 천간 합충, 지지의 십성과 원국 지지 관계, "
           "지장간, 12운성, 조후(냉난조습) 변화. '올해 이런 일이 생긴다'가 아니라 '어느 자리가 먼저 흔들리는가'.",
        2: "한 해 총평만 봅니다: 종합 지수와 지난해 대비, 영역별 상위·하위, 대운 위에서의 위치, "
           "용신·기신 접촉. 좋고 나쁨의 나열이 아니라 '올해 무엇에 힘을 싣고 무엇을 미룰지'를 정합니다.",
        3: "재물과 일만 봅니다: 재성·관성·식상 개수, 세운 십성의 돈 통로, 원국 구조 판정(재다신약·비겁쟁재 등). "
           "돈이 새는 구체적 경로와 수입 구조를 바꾸는 방법. 직장에서의 장면(평가·보고·이직)도 함께.",
        4: "연애와 관계만 봅니다: 배우자성 접촉, 세운 십성이 말의 속도에 미치는 영향, 갈등이 터지는 장면. "
           "관계를 원한다면 무엇을 해야 하는지 구체적으로.",
        5: "열두 달의 흐름만 봅니다: 절입일 기준 월건, 상반기와 하반기의 온도 차, 특정 달에 몰리는 일. "
           "표의 지수를 절대 점수로 읽지 말고 달끼리 비교하는 상대값으로 설명합니다.",
        6: "기회의 달과 조심할 달만 봅니다: 상위 3개월·하위 3개월의 월건과 이유, 분기별로 무엇을 할지, "
           "되돌리기 어려운 결정을 피할 달. 마지막 문단은 올해의 실행 3가지로 끝냅니다.",
    },
    "nature": {
        1: "일간 하나만 봅니다: 일간의 글자와 상징, 태어난 달의 계절(냉난조습), 득령·득지·득세, 일지의 12운성과 십성. "
           "기질의 강점과 그림자, 스트레스를 받을 때 몸과 말이 먼저 보이는 신호.",
        2: "오행 분포만 봅니다: 비율, 30%를 넘는 기운, 0%인 기운, 용신·희신·기신 접촉. "
           "가장 두꺼운 기운이 만드는 습관과 가장 얇은 기운이 만드는 숙제를 생활 장면으로.",
        3: "십성 구조만 봅니다: 세력 순위, 두 번째 세력과의 긴장, 비어 있는 축, 구조 판정(플래그). "
           "일하는 방식, 사람을 대하는 방식, 결정을 내리는 순서를 구체적으로.",
        4: "기운의 세기와 그릇만 봅니다: 신강·신약 판정 근거(비겁+인성 비율, 득령·득지·득세), 격국, 용신 산출 근거. "
           "그 그릇이 어떤 판에서 인정받는지, 대운에서 세기가 바뀌는 때.",
        5: "일과 관계의 스타일만 봅니다: 재성·관성·식상의 유무와 세력, 일지의 십성. "
           "직업 적성, 돈 버는 방식, 관계에서 반복하는 요구를 장면으로.",
        6: "나를 살리는 환경만 봅니다: 용신·희신 오행, 신살, 공망, 팔택 방위. "
           "색·장소·사람·습관·시간대를 구체적으로. 마지막 문단은 이번 주에 바꿀 수 있는 3가지로 끝냅니다.",
    },
}


def _gemini_prompt(chart, base, chapter_index=None, facts=None):
    """챕터 묶음(또는 전체)을 위한 프롬프트. 계산값 전체와 초안을 함께 넘긴다."""
    data = _gemini_chart_data(chart, base, facts)
    chapters = base.get("chapters") or []
    angles = AI_CHAPTER_ANGLES.get(base.get("topic") or "", {})
    if chapter_index is None:
        idxs = list(range(len(chapters)))
    else:
        idxs = list(chapter_index) if isinstance(chapter_index, (list, tuple)) else [chapter_index]
        idxs = sorted({max(0, min(int(i), len(chapters) - 1)) for i in idxs})
    targets = [{"no": (chapters[i] or {}).get("no"), "제목": (chapters[i] or {}).get("title"),
                "부제": (chapters[i] or {}).get("subtitle"),
                "이_챕터의_각도": angles.get(i + 1, ""),
                "초안문단": (chapters[i] or {}).get("paragraphs")} for i in idxs]
    others = [f"{c.get('no')}. {c.get('title')}" for i, c in enumerate(chapters) if i not in idxs]
    ask = (
        f"이번 작업: 아래 '이번 챕터' {len(targets)}개만 다시 쓰세요. 제목과 순서는 주어진 그대로 씁니다.\n"
        f"챕터마다 문단 5~6개, 각 문단 360~430자, 챕터 합계 {AI_TARGET_CHAPTER_CHARS}.\n"
        "각 챕터의 '이_챕터의_각도'에 적힌 근거만 전면에 세우고, 다른 챕터의 근거를 가져와 반복하지 마세요.\n"
        + (f"같은 리포트의 다른 챕터(내용을 겹치지 말 것): {', '.join(others)}\n" if others else "")
        + "출력: {\"chapters\":[{\"title\":\"...\",\"paragraphs\":[\"...\"]}, ...]} — 정확히 "
        + str(len(targets)) + "개. JSON 외의 문장은 쓰지 마세요.\n"
    )
    return (
        _GEMINI_RULES
        + "\n[계산 데이터 — 이 값 밖의 간지·수치를 쓰지 마세요]\n"
        + json.dumps(data, ensure_ascii=False)
        + "\n\n" + ask
        + "\n[이번 챕터]\n" + json.dumps(targets, ensure_ascii=False)
    )


def _gemini_call(prompt, api_key, timeout=GEMINI_TIMEOUT, model=None):
    """모델 한 번 호출. 실패하면 예외를 그대로 올려 상위에서 다음 모델로 넘어간다."""
    model = model or GEMINI_MODEL
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": GEMINI_TEMPERATURE,
            "maxOutputTokens": GEMINI_MAX_OUTPUT_TOKENS,
            "responseMimeType": "application/json",
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        GEMINI_URL.format(model=model) + "?key=" + urllib.parse.quote(api_key),
        data=body, headers={"Content-Type": "application/json"}, method="POST")
    # thinkingConfig를 보내면 이 모델군에서 400이 나 다시 한 번 호출하게 된다(요청 2배). 보내지 않는다.
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    text = ""
    finish = None
    for cand in payload.get("candidates") or []:
        finish = cand.get("finishReason") or finish
        for part in (cand.get("content") or {}).get("parts") or []:
            text += part.get("text") or ""
    if finish == "MAX_TOKENS":
        raise GeminiTruncated(f"gemini: 출력 한도에서 잘렸습니다 ({len(text)}자)")
    if not text.strip():
        raise ValueError(f"gemini: 빈 응답 (finishReason={finish})")
    return text


class GeminiTruncated(RuntimeError):
    """출력 토큰 한도에서 응답이 잘린 경우."""


class GeminiUnavailable(RuntimeError):
    """지금 호출할 수 있는 모델이 하나도 없는 경우(전부 쿨다운)."""


def _error_detail(exc):
    """HTTP 오류 본문에서 사람이 읽을 짧은 사유만 뽑는다."""
    if not isinstance(exc, urllib.error.HTTPError):
        return ""
    try:
        raw = exc.read().decode("utf-8", "ignore")
    except Exception:
        return ""
    try:
        msg = (json.loads(raw).get("error") or {}).get("message") or raw
    except Exception:
        msg = raw
    return re.sub(r"\s+", " ", msg)[:80]


def _reason_of(errs):
    """모델 체인 실패 내역 → 화면·검증에 남길 짧은 사유."""
    joined = " ".join(errs)
    if ":429" in joined or ":403" in joined or ":402" in joined:
        return "quota"
    if re.search(r":50[0234]", joined):
        return "overload"
    if re.search(r"TimeoutError|URLError|OSError|시간 예산", joined):
        return "timeout"
    if ":404" in joined:
        return "gone"
    if "truncated" in joined:
        return "truncated"
    return "error"


def _gemini_generate(prompt, api_key, timeout=None):
    """모델 체인을 순서대로 시도하고, 전체 시간 예산 안에서 첫 성공 응답을 돌려준다.

    - 쿨다운에 걸린 모델(429·404·연결 실패 확인)은 아예 호출하지 않는다 → 남은 모델이 없으면 즉시 종료.
    - 429/404는 응답이 빨리 오므로 쿨다운만 남기고 바로 다음 모델로 넘어간다.
    - 연결이 막히거나 응답이 시작되지 않은 경우에는 남은 모델을 짧은 타임아웃으로만 확인한다.
    """
    budget = GEMINI_TIMEOUT if timeout is None else max(1.0, float(timeout))
    deadline = time.monotonic() + budget
    errs = []
    last = None
    probe_only = False
    skipped = []
    retried = {}
    for model in _gemini_models():
        left = deadline - time.monotonic()
        if left <= 0.8:
            errs.append("시간 예산 소진")
            break
        cool, why = _model_cooldown(model)
        if cool:
            skipped.append(f"{model}({why or '쿨다운'})")
            continue
        attempt = min(left, GEMINI_ATTEMPT_TIMEOUT)
        if probe_only:
            attempt = min(attempt, GEMINI_PROBE_TIMEOUT)
        while True:
            try:
                return _gemini_call(prompt, api_key, timeout=attempt, model=model)
            except urllib.error.HTTPError as exc:
                last = exc
                detail = _error_detail(exc)
                # 503(모델 과부하)은 잠시 뒤 같은 모델이 정상으로 돌아오는 경우가 많다 — 한 번만 다시.
                if exc.code in (500, 502, 503, 504) and retried.get(model, 0) < 2 \
                        and deadline - time.monotonic() > 4.5:
                    retried[model] = retried.get(model, 0) + 1
                    errs.append(f"{model}:{exc.code}{(' ' + detail) if detail else ''}")
                    time.sleep(1.2 if retried[model] == 1 else 0.8)
                    attempt = min(deadline - time.monotonic(), GEMINI_ATTEMPT_TIMEOUT)
                    continue
                errs.append(f"{model}:{exc.code}{(' ' + detail) if detail else ''}")
                if exc.code in (429, 403, 402):
                    # 무료 한도 소진 — 같은 요청에서 다시 부르지 않고, 5분간 이 모델을 건너뛴다.
                    _block_model(model, GEMINI_COOLDOWN, "quota")
                elif exc.code == 404:
                    _block_model(model, GEMINI_GONE_COOLDOWN, "gone")
                elif exc.code == 400:
                    _block_model(model, GEMINI_GONE_COOLDOWN, "bad-request")
                else:
                    probe_only = True
                break
            except GeminiTruncated as exc:
                last = exc
                errs.append(f"{model}:truncated")
                break
            except Exception as exc:  # 타임아웃·연결 실패·JSON 오류
                last = exc
                name = type(exc).__name__
                errs.append(f"{model}:{name}")
                if isinstance(exc, (urllib.error.URLError, TimeoutError, OSError)):
                    _block_model(model, GEMINI_TIMEOUT_COOLDOWN, "timeout")
                    probe_only = True
                break
    if last is not None:
        err = RuntimeError("gemini 실패: " + ", ".join(errs))
        err.reason = _reason_of(errs)
        raise err from last
    if skipped:
        raise GeminiUnavailable("gemini: 사용할 수 있는 모델이 없습니다 (" + ", ".join(skipped) + ")")
    raise RuntimeError("gemini: 사용할 수 있는 모델이 없습니다." + ((" (" + ", ".join(errs) + ")") if errs else ""))


def _parse_chapters(raw):
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.M).strip()
    try:
        obj = json.loads(text)
    except Exception:
        i, j = text.find("{"), text.rfind("}")
        if i < 0 or j <= i:
            raise ValueError("gemini: JSON을 찾지 못했습니다.")
        obj = json.loads(text[i:j + 1])
    chapters = obj.get("chapters") if isinstance(obj, dict) else None
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("gemini: chapters 없음")
    return chapters


def _ai_chunk(chart, base, idxs, api_key, prompt, deadline):
    """한 번의 호출로 받은 챕터들을 ({챕터 인덱스: 문단 목록}, 실패 사유)로 돌려준다."""
    left = deadline - time.monotonic()
    if left <= 1.5:
        return {}, "timeout"
    try:
        raw = _gemini_generate(prompt, api_key, timeout=left)
        chapters = _parse_chapters(raw)
    except GeminiUnavailable:
        return {}, "cooling"
    except GeminiTruncated:
        return {}, "truncated"
    except Exception as exc:
        try:
            print(f"[gemini] chapters {[i + 1 for i in idxs]} fallback:", exc, flush=True)
        except Exception:
            pass
        return {}, getattr(exc, "reason", "error")

    out = {}
    titles = {i: str((base["chapters"][i] or {}).get("title") or "").strip() for i in idxs}
    for src in chapters:
        if not isinstance(src, dict):
            continue
        title = str(src.get("title") or "").strip()
        idx = next((i for i in idxs if title and titles.get(i) == title), None)
        if idx is None:
            idx = next((i for i in idxs if i not in out), None)  # 제목이 바뀌었으면 순서대로
        if idx is None or idx in out:
            continue
        paras = [re.sub(r"\s+", " ", str(p)).strip() for p in (src.get("paragraphs") or []) if str(p).strip()]
        paras = [p for p in paras if p]
        if len(paras) < AI_MIN_PARAGRAPHS:
            continue
        rule_chars = sum(len(p) for p in ((base["chapters"][idx] or {}).get("paragraphs") or []))
        # AI가 규칙 모드보다 눈에 띄게 얇으면 교체하지 않는다(분량이 줄어드는 교체는 품질 후퇴).
        need = max(AI_MIN_CHAPTER_CHARS, int(rule_chars * 0.8))
        if sum(len(p) for p in paras) < need:
            continue
        out[idx] = paras
    return out, ("" if out else "rejected")


def _models_live():
    """지금 쿨다운에 걸리지 않은 모델 목록."""
    return [m for m in _gemini_models() if not _model_cooldown(m)[0]]


def apply_ai(chart, base):
    """Gemini가 있으면 챕터를 묶음으로 나눠 장문을 쓴다. 실패한 챕터는 초안을 그대로 둔다."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return base
    chapters = base.get("chapters") or []
    if not chapters:
        return base
    # 모든 모델이 쿨다운이면 프롬프트 조립도 없이 곧바로 규칙 모드(응답 0.1초 이내).
    if not _models_live():
        return _mark_rule(base, "cooling")
    try:
        facts = _facts(chart)
    except Exception:
        facts = None

    # 무료 등급은 모델당 하루 요청 수가 매우 적다(20 RPD). 한 리포트가 6번을 쓰지 않도록
    # 챕터를 2개씩 묶어 3번의 호출로 끝낸다.
    per_call = max(1, min(AI_CHAPTERS_PER_CALL, len(chapters)))
    chunks = [list(range(i, min(i + per_call, len(chapters)))) for i in range(0, len(chapters), per_call)]

    deadline = time.monotonic() + GEMINI_TIMEOUT
    try:
        prompts = [_gemini_prompt(chart, base, c, facts) for c in chunks]
    except Exception as exc:
        try:
            print("[gemini] prompt fallback:", exc, flush=True)
        except Exception:
            pass
        return _mark_rule(base, "prompt")

    try:
        with ThreadPoolExecutor(max_workers=len(chunks)) as pool:
            results = list(pool.map(
                lambda k: _ai_chunk(chart, base, chunks[k], key, prompts[k], deadline),
                range(len(chunks))))
    except Exception as exc:
        try:
            print("[gemini] fallback:", exc, flush=True)
        except Exception:
            pass
        return _mark_rule(base, "error")

    # 동시 호출이 겹치면 모델이 503(과부하)을 내는 경우가 있어, 실패한 묶음만 한 번 더 순서대로 시도한다.
    for k, (res, why) in enumerate(results):
        if res or why == "truncated":
            continue
        if deadline - time.monotonic() < 4.5 or not _models_live():
            break
        retry_res, retry_why = _ai_chunk(chart, base, chunks[k], key, prompts[k], deadline)
        if retry_res:
            results[k] = (retry_res, retry_why)

    out = json.loads(json.dumps(base, ensure_ascii=False))
    ok = 0
    reasons = []
    for res, why in results:
        for i, paras in (res or {}).items():
            out["chapters"][i]["paragraphs"] = paras
            ok += 1
        if why and why not in reasons:
            reasons.append(why)
    if ok == 0:
        return _mark_rule(base, reasons[0] if reasons else "error")

    body = " ".join(p for ch in out["chapters"] for p in ch.get("paragraphs") or [])
    chars = len(re.sub(r"\s+", "", body))
    # AI로 바꿨는데 전체 분량이 줄었으면(빈약한 챕터로 교체) 규칙 모드를 그대로 쓴다.
    if chars < max(1500, int((base.get("chars") or 0) * 0.98)):
        return _mark_rule(base, "short")
    out["chars"] = chars
    out["mode"] = "gemini"
    out["ai_chapters"] = ok
    if reasons:
        out["ai_reason"] = reasons[0]
    return out


def _mark_rule(base, reason):
    """규칙 모드로 내려갔을 때 이유만 남긴다(화면에는 쓰지 않고 진단·검증용)."""
    out = json.loads(json.dumps(base, ensure_ascii=False))
    out["mode"] = base.get("mode", "rule")
    out["ai_reason"] = reason
    return out


if __name__ == "__main__":
    # 간단한 CLI: python3 interpret_public.py 1990-01-04 18:16 F marriage
    import sys

    y, m, d = [int(x) for x in (sys.argv[1] if len(sys.argv) > 1 else "1990-01-04").split("-")]
    t = sys.argv[2] if len(sys.argv) > 2 else "18:16"
    g = sys.argv[3] if len(sys.argv) > 3 else "F"
    topic = sys.argv[4] if len(sys.argv) > 4 else "marriage"
    chart = engine.build_chart({"year": y, "month": m, "day": d, "time": None if t == "-" else t,
                                "gender": g, "calendar": "solar",
                                "time_unknown": t == "-"})
    rep = apply_ai(chart, build_report(chart, topic))
    rep["chart"] = public_chart(chart)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
