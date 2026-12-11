# -*- coding: utf-8 -*-
"""
사주 서재 — 요청 검증과 리포트 응답을 만드는 공통 모듈.

server.py(로컬 실행)와 api/index.py(Vercel)가 같은 함수를 쓴다.
외부 패키지 없이 표준 라이브러리만 사용한다.
"""

import json
import os
import re
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import engine  # noqa: E402
import interpret_public  # noqa: E402

PUBLIC_DIR = os.path.join(HERE, "public")
MAX_BODY = 4096
TOPIC_KEYS = list(interpret_public.TOPICS.keys())


class BadRequest(Exception):
    pass


def _josa(word, form="을"):
    """한국어 단어 뒤에 알맞은 조사 (예: '연도' + '를')."""
    last = (word or "")[-1:]
    code = ord(last) if last else 0
    batchim = 0xAC00 <= code <= 0xD7A3 and (code - 0xAC00) % 28 != 0
    pair = {"을": ("을", "를"), "은": ("은", "는"), "이": ("이", "가")}.get(form, (form, form))
    return pair[0] if batchim else pair[1]


def _int(payload, key, label, lo, hi):
    raw = payload.get(key)
    if raw is None or str(raw).strip() == "":
        raise BadRequest(f"{label}{_josa(label, '을')} 입력해 주세요.")
    try:
        val = int(str(raw).strip())
    except (TypeError, ValueError):
        raise BadRequest(f"{label}{_josa(label, '은')} 숫자로 입력해 주세요.")
    if not (lo <= val <= hi):
        raise BadRequest(f"{label}{_josa(label, '은')} {lo}~{hi} 사이여야 합니다.")
    return val


def validate(payload):
    if not isinstance(payload, dict):
        raise BadRequest("요청 형식이 올바르지 않습니다.")
    topic = str(payload.get("topic") or "marriage").strip()
    if topic not in TOPIC_KEYS:
        raise BadRequest("리포트 종류를 선택해 주세요.")
    name = str(payload.get("name") or "").strip()[:20]
    if re.search(r"[<>{}\\]", name):
        raise BadRequest("이름에는 특수 문자를 쓸 수 없습니다.")
    gender = str(payload.get("gender") or "F").upper()
    if gender not in ("F", "M"):
        raise BadRequest("성별을 선택해 주세요.")
    calendar = str(payload.get("calendar") or "solar").lower()
    if calendar not in ("solar", "lunar"):
        raise BadRequest("양력/음력을 선택해 주세요.")
    leap = bool(payload.get("leap")) and calendar == "lunar"
    year = _int(payload, "year", "출생 연도", 1900, date.today().year)
    month = _int(payload, "month", "출생 월", 1, 12)
    day = _int(payload, "day", "출생 일", 1, 31)
    time_unknown = bool(payload.get("time_unknown"))
    time_str = None
    if not time_unknown:
        raw = str(payload.get("time") or "").strip()
        if not re.fullmatch(r"\d{1,2}:\d{2}", raw):
            raise BadRequest("출생시간을 선택하거나 '시간을 몰라요'를 체크해 주세요.")
        hh, mm = [int(x) for x in raw.split(":")]
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise BadRequest("출생시간이 올바르지 않습니다.")
        time_str = f"{hh:02d}:{mm:02d}"
    if calendar == "solar":
        try:
            date(year, month, day)
        except ValueError:
            raise BadRequest("달력에 없는 날짜입니다. 생년월일을 다시 확인해 주세요.")
    return {
        "topic": topic, "name": name, "gender": gender, "calendar": calendar, "leap": leap,
        "year": year, "month": month, "day": day,
        "time": time_str, "time_unknown": time_unknown,
    }


def make_chart(p):
    """검증된 입력 → 만세력 차트. 음력 변환 실패는 안내 문구로 바꾼다."""
    b = {
        "name": p["name"] or "나",
        "year": p["year"], "month": p["month"], "day": p["day"],
        "calendar": p["calendar"], "leap": p["leap"],
        "time": p["time"], "time_unknown": p["time_unknown"],
        "gender": p["gender"],
        "place": "대한민국",
        "longitude": 127.5,
        # 공개 사이트는 출생지를 받지 않으므로 경도·균시차 보정 없이 한국 표준시로 계산한다.
        "time_basis": "standard",
        "zi_rule": "jo",
    }
    try:
        return engine.build_chart(b)
    except ValueError as exc:
        msg = str(exc)
        if "윤달" in msg or "음력" in msg:
            raise BadRequest("해당 음력 날짜를 찾을 수 없습니다. 윤달 표시와 날짜를 확인해 주세요.")
        raise BadRequest("생년월일을 확인해 주세요. (" + msg + ")")
    except Exception:
        raise BadRequest("만세력 계산 중 문제가 생겼습니다. 날짜를 다시 확인해 주세요.")


def handle_report(payload):
    """POST /api/report 본체. (status_code, dict)를 돌려준다."""
    try:
        p = validate(payload)
        chart = make_chart(p)
        report = interpret_public.build_report(chart, p["topic"], p["name"])
        report = interpret_public.apply_ai(chart, report)
        return 200, {
            "ok": True,
            "topic": p["topic"],
            "chart": interpret_public.public_chart(chart),
            "report": report,
            "mode": report.get("mode", "rule"),
        }
    except BadRequest as exc:
        return 400, {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - 공개 서비스이므로 내부 오류를 노출하지 않는다
        try:
            print("[error]", repr(exc), file=sys.stderr, flush=True)
        except Exception:
            pass
        return 500, {"ok": False, "error": "리포트를 만들지 못했습니다. 잠시 후 다시 시도해 주세요."}


def meta():
    return {
        "ok": True,
        "service": "사주 서재",
        "topics": [{"key": k, "title": v["title"], "short": v["short"], "icon": v["icon"]}
                   for k, v in interpret_public.TOPICS.items()],
        "ai_mode": interpret_public.gemini_available(),
        "engine": engine.VERSION,
    }


def read_json_body(raw, content_length):
    if content_length is None:
        raise BadRequest("요청 본문이 없습니다.")
    try:
        n = int(content_length)
    except (TypeError, ValueError):
        raise BadRequest("요청 본문 길이가 올바르지 않습니다.")
    if n <= 0:
        raise BadRequest("요청 본문이 비어 있습니다.")
    if n > MAX_BODY:
        raise BadRequest("요청이 너무 큽니다.")
    try:
        return json.loads(raw[:n].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BadRequest("요청 형식이 올바르지 않습니다.")
