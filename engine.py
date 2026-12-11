# -*- coding: utf-8 -*-
"""
MY LIFE SAJU AI — 정밀 만세력 계산 엔진 (v1.0)

설계 원칙
1. 만세력 계산(역법·천문)과 해석(명리 규칙)을 분리한다. 계산은 천문 알고리즘,
   해석은 이 파일에 명시된 전통 규칙 표만 사용한다.
2. 계산하지 않은 간지·수치를 만들지 않는다. 불확실한 입력(출생시간 미상,
   신시/유시 경계)은 후보를 모두 계산하고 잠정으로 표시한다.
3. 해석 지수(0~100)는 '전통 명리 규칙을 점수화한 참고 지표'이며 미래 예측이나
   성취 보장이 아니다. 화면·리포트에도 같은 문구를 표시한다.

천문 계산
- 태양 겉보기 황경: VSOP87D 지구 황경 절단급수(Meeus, Astronomical Algorithms
  Appendix III) + 장동(Δψ) + 광행차. 대조 검증 결과 공표된 KASI 절입 시각과
  ±1분 이내 일치(verify_manseryeok.py 참고).
- ΔT: Espenak & Meeus 다항식.
- 24절기는 태양 겉보기 황경이 목표 각도에 도달하는 시각을 뉴턴 반복으로 푼다.

음양력
- 한국천문연구원(KARI) 음양력 데이터를 담은 korean_lunar_calendar 0.4.0의
  연도별 월 길이/윤달 테이블(1000~2050) 중 1900~2050 구간을 내장했다.
  (표는 build 시 1회 생성, 런타임 의존성 없음)

시간대
- 한국 표준시 변천(1908~)과 서머타임(1948~1960, 1987~1988)을 반영한다.
- 사주 계산 기준은 '표준시' 또는 '진태양시(경도+균시차)'를 선택할 수 있다.
"""

import json
import math
import random
import secrets
from datetime import date, datetime, timedelta, timezone

VERSION = "1.0.0"
ENGINE_BUILD = "2026-12-07"

# ---------------------------------------------------------------------------
# 0. 기초 상수
# ---------------------------------------------------------------------------

STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
STEM_ELEM = "木木火火土土金金水水"
BRANCH_ELEM = "水土木木土火火土金金土水"
STEM_YANG = [True, False, True, False, True, False, True, False, True, False]
ELEMS = ["木", "火", "土", "金", "水"]
ELEM_HANJA = {"木": "木", "火": "火", "土": "土", "金": "金", "水": "水"}
ELEM_COLOR = {"木": "#34D399", "火": "#F87171", "土": "#FBBF24", "金": "#E5E7EB", "水": "#60A5FA"}
ELEM_GEN = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}   # 상생
ELEM_CTL = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}   # 상극

# 지장간: 정기 → 중기 → 여기 (학파에 따라 巳의 庚·戊 순서, 午의 己 포함 여부 등 차이)
HIDDEN = {
    "子": ["癸"],
    "丑": ["己", "癸", "辛"],
    "寅": ["甲", "丙", "戊"],
    "卯": ["乙"],
    "辰": ["戊", "乙", "癸"],
    "巳": ["丙", "庚", "戊"],
    "午": ["丁", "己"],
    "未": ["己", "丁", "乙"],
    "申": ["庚", "壬", "戊"],
    "酉": ["辛"],
    "戌": ["戊", "辛", "丁"],
    "亥": ["壬", "甲"],
}

# 12운성
UNSEONG_ORDER = ["장생", "목욕", "관대", "임관", "제왕", "쇠", "병", "사", "묘", "절", "태", "양"]
JANGSAENG = {"甲": "亥", "乙": "午", "丙": "寅", "丁": "酉", "戊": "寅", "己": "酉", "庚": "巳", "辛": "子", "壬": "申", "癸": "卯"}

# 24절기: (이름, 태양 황경, 대략 월, 대략 일, 절/중기)
SOLAR_TERMS = [
    ("소한", 285, 1, 5.5, "절"),
    ("대한", 300, 1, 20.3, "중"),
    ("입춘", 315, 2, 4.0, "절"),
    ("우수", 330, 2, 19.0, "중"),
    ("경칩", 345, 3, 5.7, "절"),
    ("춘분", 0, 3, 20.7, "중"),
    ("청명", 15, 4, 5.0, "절"),
    ("곡우", 30, 4, 20.2, "중"),
    ("입하", 45, 5, 5.8, "절"),
    ("소만", 60, 5, 21.3, "중"),
    ("망종", 75, 6, 5.8, "절"),
    ("하지", 90, 6, 21.4, "중"),
    ("소서", 105, 7, 7.2, "절"),
    ("대서", 120, 7, 22.9, "중"),
    ("입추", 135, 8, 7.6, "절"),
    ("처서", 150, 8, 23.2, "중"),
    ("백로", 165, 9, 7.7, "절"),
    ("추분", 180, 9, 23.0, "중"),
    ("한로", 195, 10, 8.3, "절"),
    ("상강", 210, 10, 23.6, "중"),
    ("입동", 225, 11, 7.4, "절"),
    ("소설", 240, 11, 22.2, "중"),
    ("대설", 255, 12, 7.2, "절"),
    ("동지", 270, 12, 21.9, "중"),
]
# 월주가 바뀌는 절(節) → 월지
MONTH_START = {"소한": "丑", "입춘": "寅", "경칩": "卯", "청명": "辰", "입하": "巳", "망종": "午",
               "소서": "未", "입추": "申", "백로": "酉", "한로": "戌", "입동": "亥", "대설": "子"}

# 한국 표준시 변천: (시작일, UTC 오프셋 시간)
KST_PERIODS = [
    (date(1908, 4, 1), 8.5),
    (date(1912, 1, 1), 9.0),
    (date(1954, 3, 21), 8.5),
    (date(1961, 8, 10), 9.0),
]
# 서머타임: (시작일, 종료일) — 해당 기간 +1시간
DST_PERIODS = [
    (date(1948, 6, 1), date(1948, 9, 13)),
    (date(1949, 4, 3), date(1949, 9, 11)),
    (date(1950, 4, 2), date(1950, 9, 10)),
    (date(1951, 5, 6), date(1951, 9, 9)),
    (date(1955, 5, 5), date(1955, 9, 9)),
    (date(1956, 5, 20), date(1956, 9, 30)),
    (date(1957, 5, 5), date(1957, 9, 22)),
    (date(1958, 5, 4), date(1958, 9, 21)),
    (date(1959, 4, 5), date(1959, 9, 20)),
    (date(1960, 5, 1), date(1960, 9, 18)),
    (date(1987, 5, 10), date(1987, 10, 12)),
    (date(1988, 5, 8), date(1988, 10, 10)),
]


# ---------------------------------------------------------------------------
# 1. 천문 계산 (태양 황경·24절기·균시차)
# ---------------------------------------------------------------------------

_D2R = math.pi / 180.0
_R2D = 180.0 / math.pi

_VSOP_L0 = [(175347046, 0, 0), (3341656, 4.6692568, 6283.07585), (34894, 4.6261, 12566.1517),
            (3497, 2.7441, 5753.3849), (3418, 2.8289, 3.5231), (3136, 3.6277, 77713.7715),
            (2676, 4.4181, 7860.4194), (2343, 6.1352, 3930.2097), (1324, 0.7425, 11506.7698),
            (1273, 2.0371, 529.691), (1199, 1.1096, 1577.3435), (990, 5.233, 5884.927),
            (902, 2.045, 26.298), (857, 3.508, 398.149), (780, 1.179, 5223.694),
            (753, 2.533, 5507.553), (505, 4.583, 18849.228), (492, 4.205, 775.523),
            (357, 2.92, 0.067), (317, 5.849, 11790.629), (284, 1.899, 796.298),
            (271, 0.315, 10977.079), (243, 0.345, 5486.778), (206, 4.806, 2544.314),
            (205, 1.869, 5573.143), (202, 2.458, 6069.777), (156, 0.833, 213.299),
            (132, 3.411, 2942.463), (126, 1.083, 20.775), (115, 0.645, 0.98),
            (103, 0.636, 4694.003), (102, 0.976, 15720.839), (102, 4.267, 7.114),
            (99, 6.21, 2146.17), (98, 0.68, 155.42), (86, 5.98, 161000.69),
            (85, 1.3, 6275.96), (85, 3.67, 71430.7), (80, 1.81, 17260.15),
            (79, 3.04, 12036.46), (75, 1.76, 5088.63), (74, 3.5, 3154.69),
            (74, 4.68, 801.82), (70, 0.83, 9437.76), (62, 3.98, 8827.39),
            (61, 1.82, 7084.9), (57, 2.78, 6286.6), (56, 4.39, 14143.5),
            (56, 3.47, 6279.55), (52, 0.19, 12139.55), (52, 1.33, 1748.02),
            (51, 0.28, 5856.48), (49, 0.49, 1194.45), (41, 5.37, 8429.24),
            (41, 2.4, 19651.05), (39, 6.17, 10447.39), (37, 6.04, 10213.29),
            (37, 2.57, 1059.38), (36, 1.71, 2352.87), (36, 1.78, 6812.77),
            (33, 0.59, 17789.85), (30, 0.44, 83996.85), (30, 2.74, 1349.87),
            (25, 3.16, 4690.48)]
_VSOP_L1 = [(628331966747, 0, 0), (206059, 2.678235, 6283.07585), (4303, 2.6351, 12566.1517),
            (425, 1.59, 3.523), (119, 5.796, 26.298), (109, 2.966, 1577.344), (93, 2.59, 18849.23),
            (72, 1.14, 529.69), (68, 1.87, 398.15), (67, 4.41, 5507.55), (59, 2.89, 5223.69),
            (56, 2.17, 155.42), (45, 0.4, 796.3), (36, 0.47, 775.52), (29, 2.65, 7.11),
            (21, 5.34, 0.98), (19, 1.85, 5486.78), (19, 4.97, 213.3), (17, 2.99, 6275.96),
            (16, 0.03, 2544.31), (16, 1.43, 2146.17), (15, 1.21, 10977.08), (12, 2.83, 1748.02),
            (12, 3.26, 5088.63), (12, 5.27, 1194.45), (12, 2.08, 4694), (11, 0.77, 553.57),
            (10, 1.3, 6286.6), (10, 4.24, 1349.87), (9, 2.7, 242.73), (9, 5.64, 951.72),
            (8, 5.3, 2352.87), (6, 2.65, 9437.76), (6, 4.67, 4690.48)]
_VSOP_L2 = [(52919, 0, 0), (8720, 1.0721, 6283.0758), (309, 0.867, 12566.152), (27, 0.05, 3.52),
            (16, 5.19, 26.3), (16, 3.68, 155.42), (10, 0.76, 18849.23), (9, 2.06, 77713.77),
            (7, 0.83, 775.52), (5, 4.66, 1577.34), (4, 1.03, 7.11), (4, 3.44, 5573.14),
            (3, 5.14, 796.3), (3, 6.05, 5507.55), (3, 1.19, 242.73), (3, 6.12, 529.69),
            (3, 0.31, 398.15), (3, 2.28, 553.57), (2, 4.38, 5223.69), (2, 3.75, 0.98)]
_VSOP_L3 = [(289, 5.844, 6283.076), (35, 0, 0), (17, 5.49, 12566.15), (3, 5.2, 155.42),
            (1, 4.72, 3.52), (1, 5.3, 18849.23), (1, 5.97, 242.73)]
_VSOP_L4 = [(114, 3.142, 0), (8, 4.13, 6283.08), (1, 3.84, 12566.15)]
_VSOP_L5 = [(1, 3.14, 0)]


def _series(terms, t):
    s = 0.0
    for a, b, c in terms:
        s += a * math.cos(b + c * t)
    return s


def earth_heliocentric_longitude(jd_tt):
    t = (jd_tt - 2451545.0) / 365250.0
    return (_series(_VSOP_L0, t) + _series(_VSOP_L1, t) * t + _series(_VSOP_L2, t) * t ** 2 +
            _series(_VSOP_L3, t) * t ** 3 + _series(_VSOP_L4, t) * t ** 4 +
            _series(_VSOP_L5, t) * t ** 5) / 1e8


def nutation_longitude(jd_tt):
    """겉보기 장동(Δψ), 도. Meeus 22.2 저정밀식(최대 오차 약 0.5")."""
    T = (jd_tt - 2451545.0) / 36525.0
    om = (125.04452 - 1934.136261 * T + 0.0020708 * T * T + T ** 3 / 450000.0) % 360
    ls = (280.4665 + 36000.7698 * T) % 360
    lm = (218.3165 + 481267.8813 * T) % 360
    dpsi = (-17.20 * math.sin(om * _D2R) - 1.32 * math.sin(2 * ls * _D2R)
            - 0.23 * math.sin(2 * lm * _D2R) + 0.21 * math.sin(2 * om * _D2R))
    return dpsi / 3600.0


def delta_t_seconds(year):
    """ΔT = TT - UT (초). Espenak & Meeus (2006) 구간식."""
    y = year
    if 2005 <= y < 2050:
        t = y - 2000
        return 62.92 + 0.32217 * t + 0.005589 * t * t
    if 1986 <= y < 2005:
        t = y - 2000
        return (63.86 + 0.3345 * t - 0.060374 * t ** 2 + 0.0017275 * t ** 3 +
                0.000651814 * t ** 4 + 0.00002373599 * t ** 5)
    if 1961 <= y < 1986:
        t = y - 1975
        return 45.45 + 1.067 * t - t * t / 260 - t ** 3 / 718
    if 1941 <= y < 1961:
        t = y - 1950
        return 29.07 + 0.407 * t - t * t / 233 + t ** 3 / 2547
    if 1920 <= y < 1941:
        t = y - 1920
        return 21.20 + 0.84493 * t - 0.076100 * t * t + 0.0020936 * t ** 3
    if 1900 <= y < 1920:
        t = y - 1900
        return -2.79 + 1.494119 * t - 0.0598939 * t * t + 0.0061966 * t ** 3 - 0.000197 * t ** 4
    return 69.0 + 0.5 * (y - 2026)


def apparent_solar_longitude(jd_tt):
    """지심 겉보기 태양 황경(도, 0~360)."""
    theta = (earth_heliocentric_longitude(jd_tt) * _R2D + 180.0) % 360.0
    aberr = -20.4898 / 3600.0          # 광행차(R≈1AU 근사, 오차 < 0.1")
    return (theta + nutation_longitude(jd_tt) + aberr) % 360.0


def mean_solar_longitude(jd_tt):
    T = (jd_tt - 2451545.0) / 36525.0
    return (280.46646 + 36000.76983 * T + 0.0003032 * T * T) % 360.0


def obliquity(jd_tt):
    T = (jd_tt - 2451545.0) / 36525.0
    e0 = 23 + 26 / 60.0 + 21.448 / 3600.0 - (46.8150 * T + 0.00059 * T * T - 0.001813 * T ** 3) / 3600.0
    om = (125.04452 - 1934.136261 * T) % 360
    return e0 + 0.00256 * math.cos(om * _D2R)


def equation_of_time_minutes(jd_tt):
    """균시차(분). 진태양시 = 표준시 + 경도보정 + 균시차."""
    lam = apparent_solar_longitude(jd_tt)
    eps = obliquity(jd_tt)
    alpha = math.atan2(math.cos(eps * _D2R) * math.sin(lam * _D2R), math.cos(lam * _D2R)) * _R2D % 360
    eot = (mean_solar_longitude(jd_tt) - 0.0057183 - alpha + 180) % 360 - 180
    return eot * 4.0


def jd_from_datetime(dt):
    dt = dt.astimezone(timezone.utc)
    y, m = dt.year, dt.month
    d = dt.day + (dt.hour + dt.minute / 60 + dt.second / 3600) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    A = y // 100
    B = 2 - A + A // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + B - 1524.5


def datetime_from_jd(jd):
    jd += 0.5
    Z = int(jd)
    F = jd - Z
    if Z < 2299161:
        A = Z
    else:
        alpha = int((Z - 1867216.25) / 36524.25)
        A = Z + 1 + alpha - alpha // 4
    B = A + 1524
    C = int((B - 122.1) / 365.25)
    D = int(365.25 * C)
    E = int((B - D) / 30.6001)
    day = B - D - int(30.6001 * E) + F
    month = E - 1 if E < 14 else E - 13
    year = C - 4716 if month > 2 else C - 4715
    dd = int(math.floor(day))
    return datetime(year, month, dd, tzinfo=timezone.utc) + timedelta(days=day - dd)


def utc_offset_hours(d):
    """한국 표준시(서머타임 포함) UTC 오프셋."""
    off = 9.0
    for start, hours in KST_PERIODS:
        if d >= start:
            off = hours
    for s, e in DST_PERIODS:
        if s <= d < e:
            off += 1.0
    return off


def local_to_utc(dt_local):
    """한국 현지 시각(naive) → UTC aware."""
    d = dt_local.date()
    return dt_local.replace(tzinfo=timezone(timedelta(hours=utc_offset_hours(d)))).astimezone(timezone.utc)


def utc_to_local(dt_utc):
    """UTC aware → 한국 현지 naive (표준시 기준)."""
    dt = dt_utc.astimezone(timezone.utc)
    off = utc_offset_hours(dt.date())
    return (dt + timedelta(hours=off)).replace(tzinfo=None)


def solar_term_time_utc(year, target_lon, approx_month, approx_day):
    """태양 겉보기 황경 == target_lon 이 되는 UT 시각(aware)."""
    guess = datetime(year, int(approx_month), int(approx_day), 12, tzinfo=timezone.utc)
    jd = jd_from_datetime(guess)
    for _ in range(10):
        jd_tt = jd + delta_t_seconds(year) / 86400.0
        diff = (target_lon - apparent_solar_longitude(jd_tt) + 180) % 360 - 180
        jd += diff / 0.9856473
        if abs(diff) < 1e-9:
            break
    return datetime_from_jd(jd)


_TERM_CACHE = {}


def solar_terms_year(year):
    """해당 그레고리력 연도의 24절기 (이름 → 한국 표준시 naive datetime)."""
    if year in _TERM_CACHE:
        return _TERM_CACHE[year]
    out = {}
    for name, lon, am, ad, kind in SOLAR_TERMS:
        utc = solar_term_time_utc(year, lon, am, ad)
        out[name] = {"local": utc_to_local(utc), "utc": utc, "lon": lon, "kind": kind}
    _TERM_CACHE[year] = out
    return out


def solar_term_list(start_year, end_year):
    """연속된 절기 목록 (한국 표준시 오름차순)."""
    rows = []
    for y in range(start_year, end_year + 1):
        terms = solar_terms_year(y)
        for name, lon, am, ad, kind in SOLAR_TERMS:
            rows.append({"name": name, "time": terms[name]["local"], "kind": kind, "lon": lon})
    rows.sort(key=lambda r: r["time"])
    return rows


# ---------------------------------------------------------------------------
# 2. 음양력 (내장 KARI 테이블 1900~2050)
# ---------------------------------------------------------------------------

# 연도별 데이터(1900~2050, 151년). 한국천문연구원 음양력 자료 기반 테이블.
# 비트: 12-15 윤달 월(0=없음), 16 윤달 길이(1=30일), (12-m) m월 길이(1=30일)
_LUNAR_TABLE_HEX = (
    "830084bd 82c404ae 82c60a57 82fe554d c2c40d26 82c60d95 83014655 82c4056a "
    "c2c609ad 8300255d 82c404ae 83006a5b c2c40a4d 82c40d25 83005da9 82c60b55 "
    "c2c4056a 83002ada 82c6095d 830074bb c2c4049b 82c40a4b 83005b4b 82c406a9 "
    "c2c40ad4 83024bb5 82c402b6 82c6095b c3002537 82c40497 82fe6656 82c40e4a "
    "c2c60ea5 830156a9 82c605b5 82c402b6 c30138ae 82c4092e 83017c8d 82c40c95 "
    "c2c40d4a 83016d8a 82c60b69 82c6056d c301425b 82c4025d 82c4092d 83002d2b "
    "c2c40a95 83007d55 82c40b4a 82c60b55 c3015555 82c604db 82c4025b 83013857 "
    "c2c4052b 83008a9b 82c40695 82c406aa c3006aea 82c60ab5 82c404b6 83004aae "
    "c2c60a57 82c40527 82fe3726 82c60d95 c30076b5 82c4056a 82c609ad 830054dd "
    "c2c404ae 82c40a4e 83004d4d 82c40d25 c3008d59 82c40b54 82c60d6a 8301695a "
    "c2c6095b 82c4049b 83004a9b 82c40a4b c300ab27 82c406a5 82c406d4 83026b75 "
    "c2c402b6 82c6095b 830054b7 82c40497 c2c4064b 82fe374a 82c60ea5 830086d9 "
    "c2c605ad 82c402b6 8300596e 82c4092e c2c40c96 83004e95 82c40d4a 82c60da5 "
    "c3002755 82c4056c 83027abb 82c4025d c2c4092d 83005cab 82c40a95 82c40b4a "
    "c3013b4a 82c60b55 8300955d 82c404ba c2c60a5b 83005557 82c4052b 82c40a95 "
    "c3004b95 82c406aa 82c60ad5 830026b5 c2c404b6 83006a6e 82c60a57 82c40527 "
    "c2fe56a6 82c60d93 82c405aa 83003b6a c2c6096d 8300b4af 82c404ae 82c40a4d "
    "c3016d0d 82c40d25 82c40d52 83005dd4 c2c60b6a 82c6096d 8300255b 82c4049b "
    "c3007a57 82c40a4b 82c40b25 83015b25 c2c406d4 82c60ada 830138b6 "
)

_LUNAR_EPOCH = date(1900, 1, 31)   # 음력 1900-01-01의 양력 날짜
_LUNAR_DATA_FULL = None


def _lunar_year_data(year):
    if _LUNAR_DATA_FULL is None:
        _init_lunar_table()
    return _LUNAR_DATA_FULL[year - 1900]


def _init_lunar_table():
    """내장 테이블 로드(파일 내 _LUNAR_TABLE_HEX 문자열)."""
    global _LUNAR_DATA_FULL
    _LUNAR_DATA_FULL = [int(x, 16) for x in _LUNAR_TABLE_HEX.split()]


def lunar_leap_month(year):
    return (_lunar_year_data(year) >> 12) & 0xF


def lunar_month_len(year, month, leap=False):
    d = _lunar_year_data(year)
    if leap:
        return 30 if (d >> 16) & 1 else 29
    return 30 if (d >> (12 - month)) & 1 else 29


def lunar_months(year):
    lm = lunar_leap_month(year)
    out = []
    for m in range(1, 13):
        out.append((m, False, lunar_month_len(year, m)))
        if lm == m:
            out.append((m, True, lunar_month_len(year, m, True)))
    return out


def lunar_year_days(year):
    return sum(x[2] for x in lunar_months(year))


LUNAR_RANGE = (date(1900, 1, 31), date(2050, 12, 31))


def lunar_to_solar(year, month, day, leap=False):
    if not (1900 <= year <= 2050):
        raise ValueError("음력 변환은 1900~2050년만 지원합니다.")
    if not (1 <= month <= 12) or day < 1:
        raise ValueError("음력 날짜가 올바르지 않습니다.")
    total = sum(lunar_year_days(y) for y in range(1900, year))
    for m, lp, length in lunar_months(year):
        if m == month and lp == leap:
            if day > length:
                raise ValueError("해당 음력 달에 없는 날짜입니다.")
            return _LUNAR_EPOCH + timedelta(days=total + day - 1)
        total += length
    raise ValueError("해당 음력 달이 없습니다(윤달 여부 확인).")


def solar_to_lunar(d):
    lo, hi = LUNAR_RANGE
    if not (lo <= d <= hi):
        raise ValueError("음력 변환은 1900-01-31 ~ 2050-12-31만 지원합니다.")
    off = (d - _LUNAR_EPOCH).days
    y = 1900
    while off >= lunar_year_days(y):
        off -= lunar_year_days(y)
        y += 1
    for m, lp, length in lunar_months(y):
        if off < length:
            return {"year": y, "month": m, "day": off + 1, "leap": lp}
        off -= length
    raise ValueError("변환 실패")


# ---------------------------------------------------------------------------
# 3. 간지 기초 함수
# ---------------------------------------------------------------------------

def ganzhi(index):
    index %= 60
    return STEMS[index % 10] + BRANCHES[index % 12]


def ganzhi_index(stem, branch):
    si = STEMS.index(stem)
    bi = BRANCHES.index(branch)
    for i in range(60):
        if i % 10 == si and i % 12 == bi:
            return i
    raise ValueError("간지 조합 오류")


def year_ganzhi(year):
    return ganzhi(year - 4)


def day_ganzhi_index(d):
    """양력 날짜의 일진 인덱스 (자시 기준 아님, 00시 기준)."""
    jd0 = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    jdn = int(jd_from_datetime(jd0) + 0.5)
    return (jdn + 49) % 60


def element_of_stem(s):
    return STEM_ELEM[STEMS.index(s)]


def element_of_branch(b):
    return BRANCH_ELEM[BRANCHES.index(b)]


def is_yang_stem(s):
    return STEM_YANG[STEMS.index(s)]


def relation(day_elem, other_elem):
    """일간 오행 기준 대상 오행의 관계."""
    if day_elem == other_elem:
        return "same"
    if ELEM_GEN[day_elem] == other_elem:
        return "output"        # 내가 생함 (식상)
    if ELEM_CTL[day_elem] == other_elem:
        return "wealth"        # 내가 극함 (재성)
    if ELEM_CTL[other_elem] == day_elem:
        return "officer"       # 나를 극함 (관성)
    return "resource"          # 나를 생함 (인성)


TEN_GOD_BASE = {"same": ("비견", "겁재"), "output": ("식신", "상관"),
                "wealth": ("편재", "정재"), "officer": ("편관", "정관"),
                "resource": ("편인", "정인")}


def ten_god(day_stem, other_stem):
    rel = relation(element_of_stem(day_stem), element_of_stem(other_stem))
    same_pol = is_yang_stem(day_stem) == is_yang_stem(other_stem)
    return TEN_GOD_BASE[rel][0 if same_pol else 1]


def ten_god_of_branch(day_stem, branch):
    """지지의 정기(본기) 십성."""
    return ten_god(day_stem, HIDDEN[branch][0])


def unseong(day_stem, branch):
    start = JANGSAENG[day_stem]
    si, bi = BRANCHES.index(start), BRANCHES.index(branch)
    if is_yang_stem(day_stem):
        return UNSEONG_ORDER[(bi - si) % 12]
    return UNSEONG_ORDER[(si - bi) % 12]


# 지지 관계 표
YUKHAP = [("子", "丑"), ("寅", "亥"), ("卯", "戌"), ("辰", "酉"), ("巳", "申"), ("午", "未")]
SAMHAP = {"水": ("申", "子", "辰"), "木": ("亥", "卯", "未"), "火": ("寅", "午", "戌"), "金": ("巳", "酉", "丑")}
BANGHAP = {"木": ("寅", "卯", "辰"), "火": ("巳", "午", "未"), "金": ("申", "酉", "戌"), "水": ("亥", "子", "丑")}
CHUNG = [("子", "午"), ("丑", "未"), ("寅", "申"), ("卯", "酉"), ("辰", "戌"), ("巳", "亥")]
PA = [("子", "酉"), ("丑", "辰"), ("寅", "亥"), ("卯", "午"), ("巳", "申"), ("未", "戌")]
HAE = [("子", "未"), ("丑", "午"), ("寅", "巳"), ("卯", "辰"), ("申", "亥"), ("酉", "戌")]
HYEONG_TRI = [("寅", "巳", "申"), ("丑", "戌", "未")]
HYEONG_SANG = [("子", "卯")]
JAHYEONG = ["辰", "午", "酉", "亥"]
CHEONGAN_HAP = [("甲", "己"), ("乙", "庚"), ("丙", "辛"), ("丁", "壬"), ("戊", "癸")]
CHEONGAN_CHUNG = [("甲", "庚"), ("乙", "辛"), ("丙", "壬"), ("丁", "癸")]

# 공망: 순(旬) → 공망 지지
GONGMANG = {"甲子": ("戌", "亥"), "甲戌": ("申", "酉"), "甲申": ("午", "未"),
            "甲午": ("辰", "巳"), "甲辰": ("寅", "卯"), "甲寅": ("子", "丑")}


def gongmang_of(stem, branch):
    """해당 간지가 속한 순의 공망 지지."""
    idx = ganzhi_index(stem, branch)
    head = idx - (idx % 10)   # 순수(旬首)
    key = ganzhi(head)
    return GONGMANG[key]


# ---------------------------------------------------------------------------
# 4. 신살·귀인 (12종) — 각 항목에 산출 근거와 학파 차이를 함께 반환
# ---------------------------------------------------------------------------

CHEONEUL = {"甲": ["丑", "未"], "戊": ["丑", "未"], "庚": ["丑", "未"], "乙": ["子", "申"],
            "己": ["子", "申"], "丙": ["亥", "酉"], "丁": ["亥", "酉"], "壬": ["巳", "卯"],
            "癸": ["巳", "卯"], "辛": ["寅", "午"]}
MUNCHANG = {"甲": "巳", "乙": "午", "丙": "申", "戊": "申", "丁": "酉", "己": "酉",
            "庚": "亥", "辛": "子", "壬": "寅", "癸": "卯"}
CHEONDEOK = {"寅": "丁", "卯": "申", "辰": "壬", "巳": "辛", "午": "亥", "未": "甲",
             "申": "癸", "酉": "寅", "戌": "丙", "亥": "乙", "子": "巳", "丑": "庚"}
WOLDEOK = {"寅": "丙", "午": "丙", "戌": "丙", "申": "壬", "子": "壬", "辰": "壬",
           "亥": "甲", "卯": "甲", "未": "甲", "巳": "庚", "酉": "庚", "丑": "庚"}
YEOKMA = {"申": "寅", "子": "寅", "辰": "寅", "寅": "申", "午": "申", "戌": "申",
          "巳": "亥", "酉": "亥", "丑": "亥", "亥": "巳", "卯": "巳", "未": "巳"}
DOHWA = {"申": "酉", "子": "酉", "辰": "酉", "寅": "卯", "午": "卯", "戌": "卯",
         "巳": "午", "酉": "午", "丑": "午", "亥": "子", "卯": "子", "未": "子"}
HWAGAE = {"申": "辰", "子": "辰", "辰": "辰", "寅": "戌", "午": "戌", "戌": "戌",
          "巳": "丑", "酉": "丑", "丑": "丑", "亥": "未", "卯": "未", "未": "未"}
YANGIN = {"甲": "卯", "乙": "辰", "丙": "午", "丁": "未", "戊": "午", "己": "未",
          "庚": "酉", "辛": "戌", "壬": "子", "癸": "丑"}
GOEGANG = {("庚", "辰"), ("庚", "戌"), ("壬", "辰"), ("壬", "戌")}
GOEGANG_ALT = {("戊", "辰"), ("戊", "戌")}
BAEKHO = {("甲", "辰"), ("乙", "未"), ("丙", "戌"), ("丁", "丑"), ("戊", "辰"),
          ("己", "未"), ("庚", "辰"), ("辛", "丑"), ("壬", "戌"), ("癸", "未")}
HYEONCHIM_STEMS = set("甲辛")
HYEONCHIM_BRANCHES = set("卯午申酉")


def sinsal_analysis(day_stem, year_branch, month_branch, day_branch, hour_branch, day_branch_name=None):
    """주요 신살 12종. 각 항목: name, hit(지지/간지), basis(산출 근거), note(학파 차이·한계)."""
    branches = [("년지", year_branch), ("월지", month_branch), ("일지", day_branch)]
    if hour_branch:
        branches.append(("시지", hour_branch))
    out = []

    hits = [pos + " " + b for pos, b in branches if b in CHEONEUL.get(day_stem, [])]
    out.append({"name": "천을귀인", "hit": hits, "basis": f"일간 {day_stem} → {','.join(CHEONEUL[day_stem])}",
                "note": "가장 널리 쓰는 일간 기준표. 년간 기준으로 보는 학파도 있어 결과가 달라질 수 있음."})
    hits = [pos + " " + b for pos, b in branches if b == MUNCHANG.get(day_stem)]
    out.append({"name": "문창귀인", "hit": hits, "basis": f"일간 {day_stem} → {MUNCHANG[day_stem]}",
                "note": "일간 기준. 학업·문서·시험과 관련해 길하게 보는 신살."})
    target = CHEONDEOK.get(month_branch)
    hits = []
    for pos, b in branches:
        if b == target:
            hits.append(pos + " " + b)
    # 천덕은 천간에 있어도 성립
    out.append({"name": "천덕귀인", "hit": hits, "basis": f"월지 {month_branch} → {target}",
                "note": "월지 기준. 천간에 투출한 경우도 성립으로 보는 학파가 있음(이 엔진은 지지만 집계)."})
    target = WOLDEOK.get(month_branch)
    hits = [pos + " " + b for pos, b in branches if b == target]
    out.append({"name": "월덕귀인", "hit": hits, "basis": f"월지 {month_branch} → {target}",
                "note": "월지 삼합 기준. 천간 투출도 인정하는 학파가 있음."})
    hits = [pos + " " + b for pos, b in branches if b == YEOKMA.get(year_branch)] + \
           [pos + " " + b for pos, b in branches if b == YEOKMA.get(day_branch)]
    hits = sorted(set(hits))
    out.append({"name": "역마살", "hit": hits, "basis": f"년지 {year_branch}·일지 {day_branch} 삼합 → {YEOKMA[year_branch]}/{YEOKMA[day_branch]}",
                "note": "이동·변동. 길하게 쓰이면 활동력, 흉하게 쓰이면 분주함. 해외·이사 해석은 학파 차이가 큼."})
    hits = sorted(set([pos + " " + b for pos, b in branches if b == DOHWA.get(year_branch)] +
                      [pos + " " + b for pos, b in branches if b == DOHWA.get(day_branch)]))
    out.append({"name": "도화살", "hit": hits, "basis": f"년지 {year_branch}·일지 {day_branch} 삼합 → {DOHWA[year_branch]}/{DOHWA[day_branch]}",
                "note": "인기·매력. 현대 해석은 대인 매력·표현력으로 보며 이성 문제로 단정하지 않음."})
    hits = sorted(set([pos + " " + b for pos, b in branches if b == HWAGAE.get(year_branch)] +
                      [pos + " " + b for pos, b in branches if b == HWAGAE.get(day_branch)]))
    out.append({"name": "화개살", "hit": hits, "basis": f"년지 {year_branch}·일지 {day_branch} 삼합 → {HWAGAE[year_branch]}/{HWAGAE[day_branch]}",
                "note": "예술·종교·연구. 고독하게 단정하지 않고 집중력으로 해석."})
    hits = [pos + " " + b for pos, b in branches if b == YANGIN.get(day_stem)]
    out.append({"name": "양인살", "hit": hits, "basis": f"일간 {day_stem} → {YANGIN[day_stem]}",
                "note": "음간 양인(乙→寅 등)을 인정하지 않는 학파가 많아 이 엔진은 통용표(乙→辰 등)를 씀."})
    dz = day_stem + (day_branch_name or day_branch)
    hits = [dz] if (day_stem, day_branch) in GOEGANG else []
    alt = [dz] if (day_stem, day_branch) in GOEGANG_ALT else []
    out.append({"name": "괴강살", "hit": hits, "basis": "일주가 庚辰·庚戌·壬辰·壬戌",
                "note": "戊辰·戊戌을 포함하는 학파도 있음" + (f" (해당: {', '.join(alt)})" if alt else "") + "."})
    hits = [dz] if (day_stem, day_branch) in BAEKHO else []
    out.append({"name": "백호살", "hit": hits, "basis": "일주 기준 甲辰·乙未·丙戌·丁丑·戊辰·己未·庚辰·辛丑·壬戌·癸未",
                "note": "사고·수술 등 흉살로 보는 전통 해석이 있으나 단정하지 않음. 년·월주 기준 학파도 있음."})
    hc = []
    if day_stem in HYEONCHIM_STEMS:
        hc.append(f"일간 {day_stem}")
    if day_branch in HYEONCHIM_BRANCHES:
        hc.append(f"일지 {day_branch}")
    out.append({"name": "현침살", "hit": hc, "basis": "일주 간지에 甲·辛·卯·午·申·酉 포함",
                "note": "기준(간지 전체/일주만)이 학파별로 달라 참고만."})
    gm = gongmang_of(day_stem, day_branch)
    hits = [pos + " " + b for pos, b in branches if b in gm]
    out.append({"name": "공망", "hit": hits, "basis": f"일주 {day_stem}{day_branch}의 순 → 공망 {gm[0]}{gm[1]}",
                "note": "일주 기준 공망. 년주 기준 공망을 함께 보는 학파도 있음."})
    return out


# ---------------------------------------------------------------------------
# 5. 사주 원국 계산
# ---------------------------------------------------------------------------

def _month_branch_at(dt_local):
    """해당 시각이 속한 월지와 그 달을 시작한 절기."""
    terms = solar_term_list(dt_local.year - 1, dt_local.year + 1)
    last = None
    for t in terms:
        if t["time"] <= dt_local and t["name"] in MONTH_START:
            last = t
        if t["time"] > dt_local:
            break
    if last is None:
        raise ValueError("절기 탐색 실패")
    return MONTH_START[last["name"]], last


def _year_stem_for_month(dt_local):
    """월간 산출에 쓰는 연간(입춘 기준)."""
    ipchun = solar_terms_year(dt_local.year)["입춘"]["local"]
    y = dt_local.year if dt_local >= ipchun else dt_local.year - 1
    return STEMS[(y - 4) % 10], y


def true_solar_time(dt_local, longitude):
    """표준시 → 진태양시. 경도 보정 + 균시차."""
    utc = local_to_utc(dt_local)
    jd_tt = jd_from_datetime(utc) + delta_t_seconds(dt_local.year) / 86400.0
    std_meridian = utc_offset_hours(dt_local.date()) * 15.0
    return dt_local + timedelta(minutes=(longitude - std_meridian) * 4.0 + equation_of_time_minutes(jd_tt))


def _hour_branch(dt):
    h = dt.hour + dt.minute / 60.0
    # 자시 23:00~00:59 → 子, 이후 2시간 단위
    idx = int(((h + 1) % 24) // 2)
    return BRANCHES[idx % 12]


def _hour_pillar(day_stem, hour_branch):
    base = (STEMS.index(day_stem) % 5) * 2
    stem = STEMS[(base + BRANCHES.index(hour_branch)) % 10]
    return stem + hour_branch


def build_pillars(solar_date, time_str, time_unknown=False, longitude=127.138,
                  time_basis="true_solar", zi_rule="jo", hour_range=None, gender="F",
                  birth_place="대한민국 경기도 성남시"):
    """원국 4주 계산. hour_range=(start,end) 이면 두 시주 후보를 모두 계산."""
    notes = []
    if time_unknown or not time_str:
        dt = datetime(solar_date.year, solar_date.month, solar_date.day, 12, 0)
        hour_candidates = []
        notes.append("출생시간 미상: 시주를 계산하지 않고 일주까지만 확정(시주 잠정 없음).")
    else:
        hh, mm = [int(x) for x in time_str.split(":")]
        dt = datetime(solar_date.year, solar_date.month, solar_date.day, hh, mm)
        hour_candidates = []

    def basis_dt(d, basis):
        return true_solar_time(d, longitude) if basis == "true_solar" else d

    # 연주
    ipchun = solar_terms_year(dt.year)["입춘"]["local"]
    ynum = dt.year if dt >= ipchun else dt.year - 1
    y_stem, y_branch = STEMS[(ynum - 4) % 10], BRANCHES[(ynum - 4) % 12]

    # 월주
    eff = basis_dt(dt, time_basis)
    m_branch, start_term = _month_branch_at(dt)   # 절기 시각은 표준시 기준으로 비교
    m_stem_year_stem, _ = _year_stem_for_month(dt)
    # 인월의 천간: 甲己→丙, 乙庚→戊, 丙辛→庚, 丁壬→壬, 戊癸→甲
    base = {"甲": 2, "己": 2, "乙": 4, "庚": 4, "丙": 6, "辛": 6, "丁": 8, "壬": 8, "戊": 0, "癸": 0}[m_stem_year_stem]
    offset = (BRANCHES.index(m_branch) - BRANCHES.index("寅")) % 12
    m_stem = STEMS[(base + offset) % 10]
    month_pillar = m_stem + m_branch

    # 일주 (자시 규칙 반영)
    day_date = solar_date
    if not time_unknown and not hour_range:
        eff_for_day = basis_dt(dt, time_basis)
        if zi_rule == "jo" and eff_for_day.hour >= 23:
            day_date = solar_date + timedelta(days=1)
            notes.append("조자시설 적용: 23시 이후 출생은 다음 날 일주로 계산.")
    day_idx = day_ganzhi_index(day_date)
    d_stem, d_branch = STEMS[day_idx % 10], BRANCHES[day_idx % 12]
    day_pillar = d_stem + d_branch

    # 시주 후보
    if not time_unknown and time_str:
        times = []
        if hour_range:
            for t in hour_range:
                times.append(t)
        else:
            times.append(time_str)
        seen = set()
        for basis in [time_basis]:
            for t in times:
                hh, mm = [int(x) for x in t.split(":")]
                cand = datetime(solar_date.year, solar_date.month, solar_date.day, hh, mm)
                e = basis_dt(cand, basis)
                hb = _hour_branch(e)
                if hb in seen:
                    continue
                seen.add(hb)
                hs = _hour_pillar(d_stem, hb)
                hour_candidates.append({
                    "pillar": hs, "branch": hb, "basis": basis, "time": t,
                    "solar_time": e.strftime("%H:%M"),
                })
        # 후보 정렬: 신시 → 유시 등 지지 순서
        hour_candidates.sort(key=lambda c: BRANCHES.index(c["branch"]))
    else:
        hb = None

    hour_pillar = hour_candidates[0]["pillar"] if hour_candidates else None
    return {
        "year": {"pillar": y_stem + y_branch, "stem": y_stem, "branch": y_branch},
        "month": {"pillar": month_pillar, "stem": m_stem, "branch": m_branch,
                  "started_by": start_term["name"], "started_at": start_term["time"].strftime("%Y-%m-%d %H:%M")},
        "day": {"pillar": day_pillar, "stem": d_stem, "branch": d_branch, "date": day_date.isoformat()},
        "hour": {"pillar": hour_pillar,
                 "stem": hour_pillar[0] if hour_pillar else None,
                 "branch": hour_pillar[1] if hour_pillar else None} if hour_pillar else None,
        "hour_candidates": hour_candidates,
        "saju_year": ynum,
        "true_solar_time": true_solar_time(dt, longitude).strftime("%Y-%m-%d %H:%M") if time_str and not time_unknown else None,
        "standard_time": dt.strftime("%Y-%m-%d %H:%M") if time_str and not time_unknown else None,
        "notes": notes,
        "time_basis": time_basis,
        "zi_rule": zi_rule,
        "longitude": longitude,
        "birth_place": birth_place,
        "gender": gender,
    }


# ---------------------------------------------------------------------------
# 6. 원국 분석
# ---------------------------------------------------------------------------

# 오행 세력 가중치(규칙): 천간 1.0, 지지 정기 0.6·중기 0.3·여기 0.1, 월지 1.5배.
_HIDDEN_W = [0.6, 0.3, 0.1]
_SEASON_FACTOR = {
    # 월지 → (목,화,토,금,수) 계절 보정 (왕상휴수사)
    "寅": (1.3, 1.1, 0.8, 0.7, 0.7), "卯": (1.4, 1.0, 0.8, 0.7, 0.7),
    "辰": (1.0, 0.9, 1.3, 0.9, 0.8), "巳": (0.8, 1.4, 1.0, 0.8, 0.7),
    "午": (0.7, 1.4, 0.9, 0.8, 0.7), "未": (0.8, 1.0, 1.3, 0.9, 0.8),
    "申": (0.7, 0.8, 0.9, 1.4, 1.0), "酉": (0.7, 0.8, 0.9, 1.4, 1.0),
    "戌": (0.8, 0.9, 1.3, 1.0, 0.8), "亥": (0.9, 0.7, 0.8, 1.0, 1.4),
    "子": (0.9, 0.7, 0.8, 1.0, 1.4), "丑": (0.8, 0.8, 1.3, 0.9, 1.0),
}


def element_power(pillars, month_branch):
    power = {e: 0.0 for e in ELEMS}
    count = {e: 0 for e in ELEMS}
    detail = []
    for pos in ["year", "month", "day", "hour"]:
        p = pillars.get(pos)
        if not p or not isinstance(p, dict):
            continue
        if p.get("stem"):
            e = element_of_stem(p["stem"])
            w = 1.0 * (1.15 if pos == "month" else 1.0)
            power[e] += w
            count[e] += 1
            detail.append({"part": f"{pos}간", "char": p["stem"], "elem": e, "weight": round(w, 2), "role": "천간"})
        if p.get("branch"):
            b = p["branch"]
            wmul = 1.5 if pos == "month" else 1.0
            for i, hs in enumerate(HIDDEN[b]):
                e = element_of_stem(hs)
                w = _HIDDEN_W[min(i, 2)] * wmul
                power[e] += w
                count[e] += 1
                detail.append({"part": f"{pos}지 {b}", "char": hs, "elem": e, "weight": round(w, 2),
                               "role": ["정기", "중기", "여기"][min(i, 2)]})
    season = _SEASON_FACTOR.get(month_branch, (1, 1, 1, 1, 1))
    for i, e in enumerate(ELEMS):
        power[e] *= season[i]
    total = sum(power.values()) or 1.0
    pct = {e: round(power[e] / total * 100, 1) for e in ELEMS}
    return {"power": {e: round(power[e], 2) for e in ELEMS}, "percent": pct, "count": count,
            "detail": detail, "model": "천간1.0·지지 정기0.6/중기0.3/여기0.1·월지1.5배·계절보정 · 개수는 지장간 포함"}


def strength_analysis(day_stem, power, pct, month_branch, pillars):
    day_elem = element_of_stem(day_stem)
    res_elem = [k for k, v in ELEM_GEN.items() if v == day_elem][0]
    support = pct[day_elem] + pct[res_elem]
    deukryeong = element_of_branch(month_branch) in (day_elem, res_elem)
    deukji = element_of_branch(pillars["day"]["branch"]) in (day_elem, res_elem)
    # 득세: 천간·지지 중 아군(비겁+인성) 개수
    allies = 0
    total_slots = 0
    for pos in ["year", "month", "day", "hour"]:
        p = pillars.get(pos)
        if not p or not isinstance(p, dict) or not p.get("stem"):
            continue
        total_slots += 2
        if element_of_stem(p["stem"]) in (day_elem, res_elem):
            allies += 1
        if element_of_branch(p["branch"]) in (day_elem, res_elem):
            allies += 1
    deukse = allies >= max(2, total_slots // 2)
    score = support + (5 if deukryeong else 0) + (3 if deukji else 0) + (3 if deukse else 0)
    # 판정 규칙(문서화): 득령+득지/득세, 또는 득지+득세+세력 40% 이상이면 신강
    if support >= 55 or (deukryeong and (deukji or deukse)) or (deukji and deukse and support >= 40):
        verdict = "신강"
    elif support <= 35 and not deukryeong:
        verdict = "신약"
    elif support <= 42:
        verdict = "신약"
    else:
        verdict = "중화(경계)"
    return {
        "support_pct": round(support, 1), "score": round(score, 1), "verdict": verdict,
        "deukryeong": deukryeong, "deukji": deukji, "deukse": deukse,
        "basis": f"비겁+인성 세력 {support:.1f}% · 득령{'O' if deukryeong else 'X'} · 득지{'O' if deukji else 'X'} · 득세{'O' if deukse else 'X'}",
        "note": "세력 가중치는 이 엔진의 규칙값이며, 신강·신약 판정은 학파에 따라 달라질 수 있음.",
    }


def gyeokguk_analysis(day_stem, month_branch, pillars):
    """월지 투간 우선, 없으면 월지 정기로 격국."""
    hidden = HIDDEN[month_branch]
    stems = [pillars[p]["stem"] for p in ["year", "month", "hour"] if pillars.get(p) and pillars[p].get("stem")]
    chosen = None
    for h in hidden:
        if h in stems:
            chosen = h
            break
    if chosen is None:
        chosen = hidden[0]
    god = ten_god(day_stem, chosen)
    name_map = {"비견": "건록격", "겁재": "월겁격(양인격으로 보는 학파도 있음)", "식신": "식신격",
                "상관": "상관격", "편재": "편재격", "정재": "정재격", "편관": "편관격(칠살격)",
                "정관": "정관격", "편인": "편인격(효신격)", "정인": "정인격"}
    return {"name": name_map[god], "ten_god": god, "chosen_stem": chosen,
            "basis": f"월지 {month_branch} 지장간 {'/'.join(hidden)} 중 "
                     + (f"{chosen}이 천간에 투출" if chosen in stems else f"투출 없음 → 정기 {chosen}"),
            "note": "월지 본기 중심. 투간·회합까지 보는 학파는 격이 달라질 수 있음."}


def yongsin_analysis(day_stem, pct, verdict, month_branch, power):
    day_elem = element_of_stem(day_stem)
    res_elem = [k for k, v in ELEM_GEN.items() if v == day_elem][0]
    output_elem = ELEM_GEN[day_elem]
    wealth_elem = ELEM_CTL[day_elem]
    officer_elem = [k for k, v in ELEM_CTL.items() if v == day_elem][0]
    dominant = max(pct, key=pct.get)

    # 억부
    if verdict == "신약":
        eokbu = res_elem if pct[res_elem] <= pct[day_elem] else day_elem
        eokbu_reason = f"신약 → 일간을 생하는 {res_elem} 또는 같은 {day_elem}으로 보강"
    else:
        cands = {output_elem: pct[output_elem], wealth_elem: pct[wealth_elem], officer_elem: pct[officer_elem]}
        eokbu = min(cands, key=cands.get)
        eokbu_reason = f"신강 → 설기·극하는 {output_elem}/{wealth_elem}/{officer_elem} 중 세력이 가장 약한 {eokbu}로 균형"

    # 조후
    cold = {"亥", "子", "丑"}
    hot = {"巳", "午", "未"}
    if month_branch in cold:
        johu, johu_reason, extreme = "火", f"월지 {month_branch} 한랭 → 火로 온기 보충", True
    elif month_branch in hot:
        johu, johu_reason, extreme = "水", f"월지 {month_branch} 조열 → 水로 윤택 보충", True
    else:
        johu = min(pct, key=pct.get)
        johu_reason = f"월지 {month_branch} 온화 → 가장 적은 {johu} 보충"
        extreme = False

    # 통관
    pairs = [(day_elem, officer_elem), (wealth_elem, day_elem), (officer_elem, wealth_elem)]
    tonggwan = None
    for a, b in pairs:
        if pct[a] > 18 and pct[b] > 18:
            bridge = [k for k in ELEMS if ELEM_GEN[a] == k][0]
            if pct.get(bridge, 0) < 8:
                tonggwan = bridge
                break
    tonggwan_reason = f"{tonggwan}이 상극 사이를 이어줌" if tonggwan else "뚜렷한 통관 필요 없음"

    # 계절이 극단이고 조후 오행이 과다 오행이 아니면 조후를 1순위로
    if extreme and johu != dominant:
        primary = johu
        gen = [k for k, v in ELEM_GEN.items() if v == primary][0]
        secondary = gen if pct[gen] < 20 else eokbu
        if secondary == primary:
            alt = [e for e in (res_elem, day_elem, output_elem, wealth_elem) if e != primary]
            secondary = min(alt, key=lambda e: pct[e])
        basis = "조후 우선"
    else:
        primary = eokbu
        secondary = johu if johu != primary else (tonggwan or res_elem)
        if secondary == primary:
            alt = [e for e in (res_elem, day_elem, output_elem, wealth_elem) if e != primary]
            secondary = min(alt, key=lambda e: pct[e])
        basis = "억부 우선"
    avoid = []
    if pct[dominant] - pct[primary] > 10:
        avoid.append(dominant)
    ctl = [k for k, v in ELEM_CTL.items() if v == primary]
    if ctl and ctl[0] not in avoid:
        avoid.append(ctl[0])
    avoid = [e for e in avoid if e != primary]
    return {
        "primary": primary, "secondary": secondary, "avoid": avoid[:2],
        "johu": johu, "tonggwan": tonggwan, "eokbu": eokbu, "basis": basis,
        "reason": f"{basis} / 억부: {eokbu_reason} / 조후: {johu_reason} / 통관: {tonggwan_reason}",
        "note": "용신은 학파·해석가에 따라 달라질 수 있는 대표적 쟁점. 이 엔진은 억부·조후·통관을 병기하고 "
                "하나를 정답으로 단정하지 않습니다. 조후와 억부가 충돌하면 이 엔진은 계절 극단에서 조후를 1순위로 둡니다.",
    }


def relations_analysis(pillars):
    """천간합충, 지지 육합·삼합·방합·형·충·파·해."""
    out = []
    stems = [(p, pillars[p]["stem"]) for p in ["year", "month", "day", "hour"] if pillars.get(p) and pillars[p].get("stem")]
    branches = [(p, pillars[p]["branch"]) for p in ["year", "month", "day", "hour"] if pillars.get(p) and pillars[p].get("branch")]
    pos_kr = {"year": "년", "month": "월", "day": "일", "hour": "시"}
    for (p1, s1), (p2, s2) in [(stems[i], stems[j]) for i in range(len(stems)) for j in range(i + 1, len(stems))]:
        if (s1, s2) in CHEONGAN_HAP or (s2, s1) in CHEONGAN_HAP:
            out.append({"type": "천간합", "pair": f"{pos_kr[p1]}{s1}–{pos_kr[p2]}{s2}", "effect": "합화(묶임·의지)"})
        if (s1, s2) in CHEONGAN_CHUNG or (s2, s1) in CHEONGAN_CHUNG:
            out.append({"type": "천간충", "pair": f"{pos_kr[p1]}{s1}–{pos_kr[p2]}{s2}", "effect": "충돌·변동"})
    for (p1, b1), (p2, b2) in [(branches[i], branches[j]) for i in range(len(branches)) for j in range(i + 1, len(branches))]:
        pair = {b1, b2}
        if any(pair == set(x) for x in YUKHAP):
            out.append({"type": "육합", "pair": f"{pos_kr[p1]}{b1}–{pos_kr[p2]}{b2}", "effect": "결속·인연"})
        if any(pair == set(x) for x in CHUNG):
            out.append({"type": "충", "pair": f"{pos_kr[p1]}{b1}–{pos_kr[p2]}{b2}", "effect": "변동·이동·갈등"})
        if any(pair == set(x) for x in PA):
            out.append({"type": "파", "pair": f"{pos_kr[p1]}{b1}–{pos_kr[p2]}{b2}", "effect": "흐트러짐"})
        if any(pair == set(x) for x in HAE):
            out.append({"type": "해", "pair": f"{pos_kr[p1]}{b1}–{pos_kr[p2]}{b2}", "effect": "오해·소모"})
        for tri in HYEONG_TRI:
            if b1 in tri and b2 in tri and b1 != b2:
                out.append({"type": "형", "pair": f"{pos_kr[p1]}{b1}–{pos_kr[p2]}{b2}", "effect": "마찰·압박(삼형 일부)"})
        if {b1, b2} == {"子", "卯"}:
            out.append({"type": "형", "pair": f"{pos_kr[p1]}{b1}–{pos_kr[p2]}{b2}", "effect": "상형"})
        if b1 == b2 and b1 in JAHYEONG:
            out.append({"type": "자형", "pair": f"{pos_kr[p1]}{b1}–{pos_kr[p2]}{b2}", "effect": "자기 얽힘"})
    # 삼합·방합 (3개 이상)
    bset = {b for _, b in branches}
    for elem, tri in SAMHAP.items():
        if set(tri) <= bset:
            out.append({"type": "삼합", "pair": f"{''.join(tri)} → {elem}", "effect": f"{elem} 기운 결집"})
    for elem, tri in BANGHAP.items():
        if set(tri) <= bset:
            out.append({"type": "방합", "pair": f"{''.join(tri)} → {elem}", "effect": f"{elem} 계절 세력"})
    return out


def gongmang_analysis(day_stem, day_branch, pillars):
    gm = gongmang_of(day_stem, day_branch)
    pos_kr = {"year": "년지", "month": "월지", "day": "일지", "hour": "시지"}
    hits = []
    for p in ["year", "month", "day", "hour"]:
        if pillars.get(p) and pillars[p].get("branch") in gm:
            hits.append(pos_kr[p] + " " + pillars[p]["branch"])
    return {"gongmang": gm, "hits": hits, "basis": f"일주 {day_stem}{day_branch} 순의 공망 {gm[0]}{gm[1]}"}


STEM_DESC = {
    "甲": "큰 나무 — 곧게 뻗는 추진력, 명분과 원칙을 중시",
    "乙": "풀·넝쿨 — 유연한 적응력, 섬세함과 생존력",
    "丙": "태양 — 밝고 드러나는 열정, 존재감과 표현력",
    "丁": "촛불 — 집중된 온기, 섬세한 관찰과 헌신",
    "戊": "산 — 묵직한 신뢰, 담아내는 안정감",
    "己": "밭 — 기르고 정리하는 실무력, 현실 감각",
    "庚": "쇠·도끼 — 결단과 실행, 직선적인 추진",
    "辛": "보석 — 예리한 심미안, 정밀함과 자존심",
    "壬": "바다 — 넓은 포용과 흐름을 읽는 지혜",
    "癸": "비·샘 — 스며드는 감수성, 직관과 섬세함",
}
ELEM_DESC = {
    "木": "성장·기획·관계 확장", "火": "표현·열정·평판", "土": "안정·중재·축적",
    "金": "결단·규칙·성과", "水": "지혜·유연·정보",
}


def analyze_chart(pillars, birth_meta=None):
    day_stem = pillars["day"]["stem"]
    month_branch = pillars["month"]["branch"]
    day_elem = element_of_stem(day_stem)
    ep = element_power(pillars, month_branch)
    st = strength_analysis(day_stem, ep["power"], ep["percent"], month_branch, pillars)
    gk = gyeokguk_analysis(day_stem, month_branch, pillars)
    ys = yongsin_analysis(day_stem, ep["percent"], st["verdict"], month_branch, ep["power"])

    ten_gods = {}
    for pos in ["year", "month", "day", "hour"]:
        p = pillars.get(pos)
        if p and isinstance(p, dict) and p.get("stem"):
            tg = ten_god(day_stem, p["stem"])
            ten_gods[pos] = {"stem": p["stem"], "stem_god": "일간(나)" if pos == "day" else tg,
                             "branch": p["branch"], "branch_god": ten_god_of_branch(day_stem, p["branch"]),
                             "unseong": unseong(day_stem, p["branch"]),
                             "hidden": [{"stem": h, "god": ten_god(day_stem, h)} for h in HIDDEN[p["branch"]]]}
    hb = pillars["hour"]["branch"] if pillars.get("hour") else None
    ss = sinsal_analysis(day_stem, pillars["year"]["branch"], month_branch,
                         pillars["day"]["branch"], hb)
    return {
        "day_master": day_stem,
        "day_master_elem": day_elem,
        "day_master_desc": STEM_DESC[day_stem],
        "elements": ep,
        "strength": st,
        "gyeokguk": gk,
        "yongsin": ys,
        "ten_gods": ten_gods,
        "relations": relations_analysis(pillars),
        "gongmang": gongmang_analysis(day_stem, pillars["day"]["branch"], pillars),
        "sinsal": ss,
        "dominant_elem": max(ep["percent"], key=ep["percent"].get),
        "lacking_elem": min(ep["percent"], key=ep["percent"].get),
        "summary": (f"일간 {day_stem}({day_elem}) · {st['verdict']} · {gk['name']} · "
                    f"용신 {ys['primary']}/{ys['secondary']} · 과다 {max(ep['percent'], key=ep['percent'].get)} · "
                    f"부족 {min(ep['percent'], key=ep['percent'].get)}"),
    }


# ---------------------------------------------------------------------------
# 7. 대운·세운·월운·일진
# ---------------------------------------------------------------------------


def _dw_relations(pillars, stem, branch):
    """대운 간지와 원국 간지의 합충형해파(표시용 짧은 문자열)."""
    out = []
    pos_kr = {"year": "년", "month": "월", "day": "일", "hour": "시"}
    for p in ["year", "month", "day", "hour"]:
        row = pillars.get(p)
        if not row or not isinstance(row, dict) or not row.get("stem"):
            continue
        s, b = row["stem"], row["branch"]
        if {stem, s} in [set(x) for x in CHEONGAN_HAP]:
            out.append(f"천간합 {pos_kr[p]}{s}")
        if {stem, s} in [set(x) for x in CHEONGAN_CHUNG]:
            out.append(f"천간충 {pos_kr[p]}{s}")
        pair = {branch, b}
        if any(pair == set(x) for x in YUKHAP):
            out.append(f"육합 {pos_kr[p]}{b}")
        if any(pair == set(x) for x in CHUNG):
            out.append(f"충 {pos_kr[p]}{b}")
        if any(pair == set(x) for x in PA):
            out.append(f"파 {pos_kr[p]}{b}")
        if any(pair == set(x) for x in HAE):
            out.append(f"해 {pos_kr[p]}{b}")
        for tri in HYEONG_TRI:
            if branch in tri and b in tri and branch != b:
                out.append(f"형 {pos_kr[p]}{b}")
        if {branch, b} == {"子", "卯"}:
            out.append(f"상형 {pos_kr[p]}{b}")
        if branch == b and branch in JAHYEONG:
            out.append(f"자형 {pos_kr[p]}{b}")
    return sorted(set(out))


def daewoon_calc(pillars, birth_local, time_basis, gender, zi_rule):
    y_stem = pillars["year"]["stem"]
    yang_year = is_yang_stem(y_stem)
    forward = (yang_year and gender == "M") or ((not yang_year) and gender == "F")
    # 대운수: 순행이면 다음 절, 역행이면 직전 절까지의 일수 / 3
    terms = solar_term_list(birth_local.year - 1, birth_local.year + 1)
    marks = [t for t in terms if t["kind"] == "절"]
    if forward:
        nxt = next((t for t in marks if t["time"] > birth_local), None)
        delta = nxt["time"] - birth_local
        edge = nxt
    else:
        prv = [t for t in marks if t["time"] <= birth_local][-1]
        delta = birth_local - prv["time"]
        edge = prv
    days = delta.total_seconds() / 86400.0
    years = days / 3.0
    start_years = int(years)
    rem_days = (years - start_years) * 3.0
    months = int(round(rem_days * 4.0))
    if months >= 12:
        start_years += months // 12
        months %= 12
    start_date = birth_local + timedelta(days=start_years * 365.2422 + months * 30.4368)
    # 대운 간지: 월주에서 순/역으로 60갑자 이동
    midx = ganzhi_index(pillars["month"]["stem"], pillars["month"]["branch"])
    lst = []
    for i in range(1, 11):
        idx = (midx + i) % 60 if forward else (midx - i) % 60
        stem, branch = STEMS[idx % 10], BRANCHES[idx % 12]
        lst.append({"index": i, "pillar": stem + branch, "stem": stem, "branch": branch,
                    "start_age": start_years + (i - 1) * 10,
                    "start_date": (start_date + timedelta(days=(i - 1) * 3652.422)).strftime("%Y-%m-%d"),
                    "end_date": (start_date + timedelta(days=i * 3652.422)).strftime("%Y-%m-%d")})
    return {
        "direction": "순행" if forward else "역행",
        "basis": f"{'양' if yang_year else '음'}년({y_stem}) · {'남' if gender == 'M' else '여'} → {'순행' if forward else '역행'}",
        "years": start_years, "months": months,
        "number": start_years,
        "start_term": edge["name"],
        "start_date": start_date.strftime("%Y-%m-%d"),
        "raw_days": round(days, 3),
        "list": lst,
        "note": f"3일=1년, 1일=4개월로 환산(출생→{edge['name']} {edge['time'].strftime('%Y-%m-%d %H:%M')} {days:.2f}일). "
                f"대운수 {start_years}년 {months}개월.",
    }


def find_daewoon_at(daewoon, target_date):
    d = date.fromisoformat(target_date) if isinstance(target_date, str) else target_date
    for row in daewoon["list"]:
        if date.fromisoformat(row["start_date"]) <= d < date.fromisoformat(row["end_date"]):
            return row
    return None


def sewoon_for(year, day_stem):
    """해당 연도의 세운(입춘 기준 간지)."""
    gz = year_ganzhi(year)
    stem, branch = gz[0], gz[1]
    return {"year": year, "pillar": gz, "stem": stem, "branch": branch,
            "stem_god": ten_god(day_stem, stem), "branch_god": ten_god_of_branch(day_stem, branch),
            "unseong": unseong(day_stem, branch)}


def month_ganzhi(year, month_branch, year_stem_of_saju_year):
    base = {"甲": 2, "己": 2, "乙": 4, "庚": 4, "丙": 6, "辛": 6, "丁": 8, "壬": 8, "戊": 0, "癸": 0}[year_stem_of_saju_year]
    offset = (BRANCHES.index(month_branch) - BRANCHES.index("寅")) % 12
    return STEMS[(base + offset) % 10] + month_branch


def monthly_scores(chart, year):
    """해당 연도 12개월 월운 + 규칙 지수(해당 월 15일 기준)."""
    rows = []
    dw = find_daewoon_at(chart["daewoon_struct"], f"{year}-06-01")
    for m in monthly_for(year, chart["day_master"]):
        sc, _ = luck_score(chart, m["pillar"][0], m["branch"])
        merged = {a: round((sc[a] * 0.7 + (luck_score(chart, dw["stem"], dw["branch"])[0][a] if dw else 50) * 0.3))
                  for a in AREA_RULES}
        rows.append({**m, "scores": sc, "merged": merged})
    return {"year": year, "daewoon": dw["pillar"] if dw else None,
            "sewoon": year_ganzhi(year), "months": rows}


def monthly_for(year, day_stem):
    """해당 그레고리력 연도의 월운 12개 (절입 시각 포함)."""
    out = []
    terms = solar_term_list(year - 1, year + 1)
    # 사주 연도(입춘 기준) 연간
    for m in range(1, 13):
        # 각 달의 15일 시점이 속한 월지
        probe = datetime(year, m, 15, 12)
        from_branch, start = _month_branch_at(probe)
        ys, _ = _year_stem_for_month(probe)
        gz = month_ganzhi(year, from_branch, ys)
        out.append({"month": m, "pillar": gz, "branch": from_branch,
                    "start": start["time"].strftime("%Y-%m-%d %H:%M"), "start_term": start["name"],
                    "stem_god": ten_god(day_stem, gz[0]), "branch_god": ten_god_of_branch(day_stem, gz[1])})
    return out


def iljin(d, hour=None, time_basis="standard", longitude=127.138):
    """날짜의 일진. hour가 있으면 그 시각 기준 시주도."""
    idx = day_ganzhi_index(d)
    stem, branch = STEMS[idx % 10], BRANCHES[idx % 12]
    out = {"date": d.isoformat(), "pillar": stem + branch, "stem": stem, "branch": branch}
    if hour:
        hb = _hour_branch(datetime(d.year, d.month, d.day, hour, 0))
        out["hour_pillar"] = _hour_pillar(stem, hb)
        out["hour_branch"] = hb
    return out


# ---------------------------------------------------------------------------
# 8. 운세 지수 (전통 명리 규칙 기반 참고 지표)
# ---------------------------------------------------------------------------

AREA_RULES = {
    "재물": {"gods": ["정재", "편재"], "sub": ["식신", "상관"], "desc": "재성(수입·자산)과 식상(생재)"},
    "사업": {"gods": ["식신", "상관", "편재"], "sub": ["정관"], "desc": "식상생재 구조와 재성"},
    "직업": {"gods": ["정관", "편관"], "sub": ["정인", "편인"], "desc": "관성(직장·책임)과 인성(전문성)"},
    "승진이직": {"gods": ["정관", "편관"], "sub": ["충", "역마"], "desc": "관성 변화와 충·역마"},
    "자산관리": {"gods": ["정재", "정인"], "sub": ["편인"], "desc": "재성의 보관과 인성의 안정"},
    "연애": {"gods": ["편관", "정관", "편재", "정재"], "sub": ["도화", "합"], "desc": "배우자성(관성/재성)과 도화·합"},
    "결혼": {"gods": ["정관", "정재"], "sub": ["합", "천을귀인"], "desc": "정관·정재와 합"},
    "귀인": {"gods": ["정인", "편인"], "sub": ["천을귀인", "천덕귀인", "월덕귀인"], "desc": "인성과 귀인 신살"},
    "이사이동": {"gods": ["편관"], "sub": ["역마", "충"], "desc": "역마와 충"},
    "공부자격": {"gods": ["정인", "편인"], "sub": ["문창귀인", "식신"], "desc": "인성과 문창귀인"},
    "새프로젝트": {"gods": ["식신", "상관"], "sub": ["편재", "관성"], "desc": "식상의 시작 에너지"},
    "휴식재정비": {"gods": ["정인", "편인", "비견"], "sub": ["묘", "절"], "desc": "인성·비겁의 회복"},
}


def _god_tags(day_stem, stem, branch):
    tags = {ten_god(day_stem, stem)}
    tags.add(ten_god_of_branch(day_stem, branch))
    for h in HIDDEN[branch][:2]:
        tags.add(ten_god(day_stem, h))
    return tags


def _relation_tags(pillars, branch, stem):
    tags = set()
    day_branch = pillars["day"]["branch"]
    if {branch, day_branch} in [set(x) for x in CHUNG]:
        tags.add("충")
    if any({branch, day_branch} == set(x) for x in YUKHAP):
        tags.add("합")
    if {stem, pillars["day"]["stem"]} in [set(x) for x in CHEONGAN_HAP]:
        tags.add("합")
    if {branch, pillars["year"]["branch"]} in [set(x) for x in CHUNG]:
        tags.add("충")
    if branch in (YEOKMA.get(pillars["year"]["branch"]), YEOKMA.get(day_branch)):
        tags.add("역마")
    if branch in (DOHWA.get(pillars["year"]["branch"]), DOHWA.get(day_branch)):
        tags.add("도화")
    if branch in CHEONEUL.get(pillars["day"]["stem"], []):
        tags.add("천을귀인")
    if branch == MUNCHANG.get(pillars["day"]["stem"]):
        tags.add("문창귀인")
    if branch == CHEONDEOK.get(pillars["month"]["branch"]):
        tags.add("천덕귀인")
    if branch == WOLDEOK.get(pillars["month"]["branch"]):
        tags.add("월덕귀인")
    return tags


def luck_score(chart, stem, branch, extra_relations=None):
    """운 간지 하나에 대한 분야별 참고 지수(0~100)."""
    day_stem = chart["day_master"]
    favor = {chart["yongsin"]["primary"], chart["yongsin"]["secondary"]}
    avoid = set(chart["yongsin"]["avoid"])
    tags = _god_tags(day_stem, stem, branch)
    if extra_relations:
        tags |= extra_relations
    base = 50.0
    fav_hit = (element_of_stem(stem) in favor) + (element_of_branch(branch) in favor) + \
              sum(1 for h in HIDDEN[branch][:2] if element_of_stem(h) in favor) * 0.7
    avoid_hit = (element_of_stem(stem) in avoid) + (element_of_branch(branch) in avoid) + \
                sum(1 for h in HIDDEN[branch][:2] if element_of_stem(h) in avoid) * 0.7
    base += 7.0 * fav_hit - 6.0 * avoid_hit
    if "충" in tags:
        base -= 9
    if "합" in tags:
        base += 5
    if "역마" in tags:
        base += 1
    scores = {}
    for area, rule in AREA_RULES.items():
        s = base
        hit = sum(1 for g in tags if g in rule["gods"])
        sub = sum(1 for g in tags if g in rule["sub"])
        s += 6.5 * hit + 3.0 * sub
        if area == "연애":
            # 여성은 관성, 남성은 재성
            spouse = ["정관", "편관"] if chart.get("gender", "F") == "F" else ["정재", "편재"]
            s = base + 6.5 * sum(1 for g in tags if g in spouse) + 3.0 * sum(1 for g in tags if g in rule["sub"])
        scores[area] = max(0, min(100, round(s)))
    return scores, sorted(tags)


def life_scores(chart, daewoon, start_year=1990, end_year=2090):
    """연도별 대운·세운 기반 분야 지수."""
    rows = []
    for y in range(start_year, end_year + 1):
        dw = find_daewoon_at(daewoon, f"{y}-06-01")
        sw = sewoon_for(y, chart["day_master"])
        tags = set()
        scores_dw = {}
        if dw:
            scores_dw, tags_dw = luck_score(chart, dw["stem"], dw["branch"])
            tags |= set(tags_dw)
        scores_sw, tags_sw = luck_score(chart, sw["stem"], sw["branch"])
        tags |= set(tags_sw)
        merged = {}
        for area in AREA_RULES:
            a = scores_dw.get(area, 50)
            b = scores_sw.get(area, 50)
            merged[area] = round((a + b) / 2)
        rows.append({
            "year": y, "age": y - chart["birth_year"],
            "daewoon": dw["pillar"] if dw else None, "sewoon": sw["pillar"],
            "scores": merged, "tags": sorted(tags),
        })
    return rows


def radar_summary(chart, daewoon, life):
    """12분야 레이더: 최고 시기와 현재 지수."""
    out = []
    current_year = date.today().year
    for area in AREA_RULES:
        best = max(life, key=lambda r: r["scores"][area])
        cur = next((r for r in life if r["year"] == current_year), life[0])
        # 상위 연속 구간
        sorted_by_score = sorted(life, key=lambda r: -r["scores"][area])
        top = sorted_by_score[0]
        out.append({
            "area": area, "peak_year": top["year"], "peak_age": top["age"],
            "peak_score": top["scores"][area], "current": cur["scores"][area],
            "best_window": [top["year"], top["year"] + 1],
            "basis": f"{top['year']}년 대운 {top['daewoon']} · 세운 {top['sewoon']} · {', '.join([t for t in top['tags'] if t in ('정관','편관','정재','편재','정인','편인','식신','상관')][:3]) or '오행 균형'}",
            "desc": AREA_RULES[area]["desc"],
        })
    return out


def good_days(chart, start, end, purpose="계약", avoid_dates=None):
    """기간 내 날짜별 실제 일진 기반 길일 후보. 전통 택일 규칙이며 결과 보장 아님."""
    avoid_dates = set(avoid_dates or [])
    day_stem = chart["day_master"]
    day_branch = chart["pillars_struct"]["day"]["branch"]
    favor = {chart["yongsin"]["primary"], chart["yongsin"]["secondary"]}
    avoid = set(chart["yongsin"]["avoid"])
    purpose_gods = {
        "결혼": ["정관", "정재", "천덕귀인", "월덕귀인", "합"],
        "계약": ["정재", "정관", "천을귀인", "합"],
        "개업": ["정재", "편재", "식신", "천을귀인"],
        "창업": ["식신", "상관", "편재", "천을귀인"],
        "이사": ["역마", "합"],
        "부동산계약": ["정재", "정관", "천을귀인"],
        "여행": ["역마", "식신"],
        "시험": ["문창귀인", "정인", "편인"],
        "면접": ["정관", "천을귀인"],
        "미팅": ["합", "천을귀인", "정관"],
        "프로젝트시작": ["식신", "상관", "편재"],
    }.get(purpose, ["정재", "정관"])
    out = []
    d = start
    while d <= end:
        if d in avoid_dates:
            d += timedelta(days=1)
            continue
        idx = day_ganzhi_index(d)
        s, b = STEMS[idx % 10], BRANCHES[idx % 12]
        tags = _relation_tags(chart["pillars_struct"], b, s)
        tags |= _god_tags(day_stem, s, b)
        score = 50
        score += 7 * ((element_of_stem(s) in favor) + (element_of_branch(b) in favor))
        score -= 6 * ((element_of_stem(s) in avoid) + (element_of_branch(b) in avoid))
        score += 6 * sum(1 for g in tags if g in purpose_gods)
        if "충" in tags:
            score -= 12
        if (s, b) in BAEKHO or (s, b) in GOEGANG:
            score -= 8
        if b in gongmang_of(day_stem, day_branch):
            score -= 6
        out.append({"date": d.isoformat(), "weekday": "월화수목금토일"[d.weekday()],
                    "iljin": s + b, "score": max(0, min(100, score)),
                    "tags": sorted(tags)})
        d += timedelta(days=1)
    out.sort(key=lambda r: (-r["score"], r["date"]))
    return {"purpose": purpose, "start": start.isoformat(), "end": end.isoformat(),
            "top": out[:12], "all_count": len(out),
            "note": "전통 택일 규칙(일진·오행·원국 합충)으로 계산한 참고 결과이며, 실제 일정·계약 조건과 무관함."}


def compatibility(chart_a, chart_b):
    ea, eb = chart_a["day_master_elem"], chart_b["day_master_elem"]
    parts = []
    score = 50
    if ELEM_GEN[ea] == eb:
        score += 12; parts.append(f"A 일간 {ea} → B 일간 {eb} 상생")
    elif ELEM_GEN[eb] == ea:
        score += 12; parts.append(f"B 일간 {eb} → A 일간 {ea} 상생")
    elif ea == eb:
        score += 5; parts.append(f"일간 오행 동일({ea}) — 비슷한 결")
    else:
        score -= 8; parts.append(f"일간 {ea}·{eb} 상극 — 조율 필요")
    ba = chart_a["pillars_struct"]["day"]["branch"]
    bb = chart_b["pillars_struct"]["day"]["branch"]
    if any({ba, bb} == set(x) for x in YUKHAP):
        score += 14; parts.append(f"일지 {ba}–{bb} 육합")
    if any({ba, bb} == set(x) for x in CHUNG):
        score -= 14; parts.append(f"일지 {ba}–{bb} 충")
    if any({ba, bb} == set(x) for x in SAMHAP.values()):
        pass
    for elem, tri in SAMHAP.items():
        if ba in tri and bb in tri and ba != bb:
            score += 9; parts.append(f"일지 {ba}–{bb} 삼합({elem})")
    # 오행 보완
    lack_a = chart_a["lacking_elem"]; lack_b = chart_b["lacking_elem"]
    if chart_b["dominant_elem"] == lack_a:
        score += 8; parts.append(f"B의 {chart_b['dominant_elem']} 과다가 A의 부족 {lack_a}를 보완")
    if chart_a["dominant_elem"] == lack_b:
        score += 8; parts.append(f"A의 {chart_a['dominant_elem']} 과다가 B의 부족 {lack_b}를 보완")
    if chart_a["day_master"] == chart_b["day_master"]:
        score += 3; parts.append("일간 동일 — 같은 언어")
    return {"score": max(0, min(100, score)), "parts": parts,
            "a": {"name": chart_a.get("name"), "day": chart_a["day_pillars"]["day"], "elem": ea,
                  "dominant": chart_a["dominant_elem"], "lacking": chart_a["lacking_elem"]},
            "b": {"name": chart_b.get("name"), "day": chart_b["day_pillars"]["day"], "elem": eb,
                  "dominant": chart_b["dominant_elem"], "lacking": chart_b["lacking_elem"]},
            "note": "일간·일지·오행 보완만 반영한 참고 지수. 궁합은 관계의 노력과 현실 조건이 더 크게 작용함."}


# 팔택(八宅) 방위 — 전통 풍수 모듈
PALGWE_GUA = {1: "坎", 2: "坤", 3: "震", 4: "巽", 6: "乾", 7: "兌", 8: "艮", 9: "離"}
GUA_NAME = {"坎": "감(수)", "坤": "곤(지)", "震": "진(목)", "巽": "손(목)", "乾": "건(금)",
            "兌": "태(금)", "艮": "간(토)", "離": "이(화)"}
GUA_DIRECTIONS = {
    "坎": {"북": "본명", "동남": "생기", "동": "천의", "남": "연년"},
    "坤": {"서남": "본명", "서북": "생기", "서": "천의", "동북": "연년"},
    "震": {"동": "본명", "남": "생기", "북": "천의", "동남": "연년"},
    "巽": {"동남": "본명", "북": "생기", "남": "천의", "동": "연년"},
    "乾": {"서북": "본명", "서남": "생기", "동북": "천의", "서": "연년"},
    "兌": {"서": "본명", "동북": "생기", "서북": "천의", "서남": "연년"},
    "艮": {"동북": "본명", "서": "생기", "서남": "천의", "서북": "연년"},
    "離": {"남": "본명", "동": "생기", "동남": "천의", "북": "연년"},
}
DIRECTION_LABEL = {"북": "북(자)", "동북": "동북(간)", "동": "동(묘)", "동남": "동남(손)",
                   "남": "남(오)", "서남": "서남(곤)", "서": "서(유)", "서북": "서북(건)"}


def fengshui_module(chart, birth_year, gender):
    # 남자: (100 - 연도 뒤 2자리) % 9, 여자: (연도 뒤 2자리 - 4) % 9 → 1~9
    yy = birth_year % 100
    if gender == "M":
        n = (100 - yy) % 9
    else:
        n = (yy - 4) % 9
    n = 9 if n == 0 else n
    if n == 5:            # 5는 중궁 → 전통적으로 남자 坤(2), 여자 艮(8)으로 대체
        n = 2 if gender == "M" else 8
    gua = PALGWE_GUA[n]
    good = GUA_DIRECTIONS[gua]
    # 서사택/동사택
    east_group = {"坎", "震", "巽", "離"}
    group = "동사택" if gua in east_group else "서사택"
    return {
        "gua": gua, "gua_name": GUA_NAME[gua], "number": n, "group": group,
        "good": {DIRECTION_LABEL[k]: v for k, v in good.items()},
        "basis": f"출생년 {birth_year}년·{'남' if gender == 'M' else '여'} → 본명괘 {gua}",
        "note": "전통 팔택 풍수의 방위 분류입니다. 실제 주거 환경(채광·동선·소음·구조)과는 별개이며, "
                "집·사무실의 방향 선택은 현실 조건을 우선해야 합니다.",
        "advice": [f"이사·침실: {list(good.keys())[1]} 방향을 길방으로 봄",
                   f"업무 공간: {list(good.keys())[0]} 또는 {list(good.keys())[2]} 방향",
                   "실제 입지 판단은 교통·채광·소음·예산 등 현실 조건과 함께 보세요."],
    }


# ---------------------------------------------------------------------------
# 9. 타로·주역 (실제 난수 추첨, secrets.SystemRandom)
# ---------------------------------------------------------------------------

TAROT_MAJOR = [
    ("0", "바보", "새로운 시작, 가벼운 도약, 무모함"),
    ("I", "마법사", "의지와 기술, 자원 활용, 집중"),
    ("II", "여사제", "직관, 침묵, 숨은 지식"),
    ("III", "여황제", "풍요, 돌봄, 창조적 결실"),
    ("IV", "황제", "질서, 책임, 구조"),
    ("V", "교황", "전통, 배움, 조언자"),
    ("VI", "연인", "선택, 관계, 가치의 일치"),
    ("VII", "전차", "전진, 의지의 통제, 승리"),
    ("VIII", "힘", "내면의 힘, 인내, 부드러운 통제"),
    ("IX", "은둔자", "성찰, 고독, 내면의 빛"),
    ("X", "운명의 수레바퀴", "전환점, 주기, 흐름"),
    ("XI", "정의", "균형, 책임, 판단"),
    ("XII", "매달린 사람", "멈춤, 다른 시각, 내려놓음"),
    ("XIII", "죽음", "끝과 재생, 전환"),
    ("XIV", "절제", "조화, 절제, 치유"),
    ("XV", "악마", "집착, 욕망, 속박의 인식"),
    ("XVI", "탑", "붕괴, 각성, 급격한 변화"),
    ("XVII", "별", "희망, 회복, 영감"),
    ("XVIII", "달", "불안, 환상, 무의식"),
    ("XIX", "태양", "명료함, 성취, 활력"),
    ("XX", "심판", "부름, 재평가, 각성"),
    ("XXI", "세계", "완성, 통합, 마무리"),
]
TAROT_MINOR_SUITS = {"완드": "불·의지·행동", "컵": "물·감정·관계", "소드": "공기·사고·갈등", "펜타클": "흙·돈·현실"}
TAROT_MINOR_RANKS = ["에이스", "2", "3", "4", "5", "6", "7", "8", "9", "10", "페이지", "나이트", "퀸", "킹"]
TAROT_RANK_KEY = {"에이스": "시작·씨앗", "2": "선택·균형", "3": "협력·결실", "4": "안정·고정",
                  "5": "갈등·상실", "6": "조화·회복", "7": "평가·인내", "8": "숙련·진행",
                  "9": "성취·한계", "10": "완성·부담", "페이지": "소식·학습",
                  "나이트": "추진·모험", "퀸": "성숙·돌봄", "킹": "통제·책임"}
SPREADS = {
    3: ["과거", "현재", "미래"],
    1: ["핵심"],
    5: ["상황", "장애", "조언", "환경", "결과"],
}


def tarot_draw(count=3, question=""):
    """78장 덱에서 실제 난수(SystemRandom)로 뽑는다. 역방향은 50% 확률."""
    rng = secrets.SystemRandom()
    deck = [("메이저", f"{n}. {name}", meaning) for n, name, meaning in TAROT_MAJOR]
    for suit, meaning in TAROT_MINOR_SUITS.items():
        for rank in TAROT_MINOR_RANKS:
            deck.append(("마이너", f"{suit} {rank}", f"{meaning} · {TAROT_RANK_KEY[rank]}"))
    picked = rng.sample(deck, count)
    positions = SPREADS.get(count, [f"{i+1}번째" for i in range(count)])
    cards = []
    for i, (arc, name, meaning) in enumerate(picked):
        rev = rng.random() < 0.5
        cards.append({"position": positions[i] if i < len(positions) else f"{i+1}",
                      "card": name, "arcana": arc,
                      "orientation": "역방향" if rev else "정방향",
                      "meaning": meaning + (" (역: 지연·과잉·내면화)" if rev else "")})
    return {"kind": "tarot", "question": question, "cards": cards,
            "note": "실제 난수로 뽑은 결과입니다. 타로는 사주와 다른 상징 체계이며 미래를 확정하지 않습니다."}


ICHING_NAMES = [
    "건", "곤", "준", "몽", "수", "송", "사", "비", "소축", "이", "태", "비(否)", "동인", "대유", "겸", "예",
    "수", "고", "임", "관", "서합", "비괘", "박", "복", "무망", "대축", "이(頤)", "대과", "감", "리", "함", "항",
    "둔", "대장", "진", "명이", "가인", "규", "건(蹇)", "해", "손", "익", "쾌", "구", "췌", "승", "곤(困)", "정",
    "혁", "정(鼎)", "진(震)", "간", "점", "귀매", "풍", "려", "손(巽)", "태(兌)", "환", "절", "중부", "소과", "기제", "미제",
]


ICHING_KEYWORDS = [
    "창조·강건", "수용·순응", "시작의 어려움", "배움·미성숙", "기다림·신뢰", "분쟁·중재",
    "조직·규율", "결합·친밀", "소량 축적·견제", "예의·조심", "화합·번영", "막힘·소통 단절",
    "협력·공동체", "풍요·성취", "겸손", "준비·기쁨", "따름·순응", "교정·청산",
    "접근·성장", "관찰·모범", "결단·처벌", "꾸밈·본질", "침식·쇠퇴", "회복·재생",
    "순수·뜻밖", "억제·저축", "양육·섭취", "과부하·중대", "위험·반복", "밝음·의지",
    "감응·유대", "지속·항상", "물러남", "강성·힘", "진전·승진", "숨은 지혜",
    "가정·질서", "어긋남·소통", "장애", "해소·풀림", "덜어냄", "더함·이익",
    "결단·선언", "만남·유혹", "모임·집중", "상승·성장", "곤궁·인내", "공동 자원",
    "변화·혁신", "변혁·안정", "충격·각성", "멈춤·고요", "점진·혼례", "성급함·순서",
    "절정·풍요", "나그네·이동", "스며듦·유연", "기쁨·교류", "흩어짐·결집", "절제·규칙",
    "신의·진실", "소소함·조심", "완성·균형", "미완·전환",
]


def iching_cast(question=""):
    """3전법(3-coin)으로 6효를 실제 난수로 던진다."""
    rng = secrets.SystemRandom()
    lines = []
    for i in range(6):
        coins = [rng.choice([2, 3]) for _ in range(3)]   # 2=음, 3=양
        total = sum(coins)
        # 6 노음(변), 7 소양, 8 소음, 9 노양(변)
        yang = total in (7, 9)
        changing = total in (6, 9)
        lines.append({"line": i + 1, "value": total, "yang": yang, "changing": changing})
    # 아래에서 위로 쌓아 괘 번호: 양=1
    lower = sum((1 if lines[i]["yang"] else 0) << i for i in range(3))
    upper = sum((1 if lines[i]["yang"] else 0) << (i - 3) for i in range(3, 6))
    # 전통 배열: 乾1 兌2 離3 震4 巽5 坎6 艮7 坤8 → 3bit 값 매핑
    TRIGRAM = {7: "건", 3: "태", 5: "이", 1: "진", 6: "손", 2: "감", 4: "간", 0: "곤"}
    TRIGRAM_ORDER = ["건", "태", "이", "진", "손", "감", "간", "곤"]
    up_name, low_name = TRIGRAM[upper], TRIGRAM[lower]
    # 64괘 번호표(상괘 우선 전통 배열) — 간이 대응
    table = {
        ("건", "건"): 1, ("곤", "곤"): 2, ("감", "진"): 3, ("간", "감"): 4, ("감", "건"): 5,
        ("건", "감"): 6, ("곤", "감"): 7, ("감", "곤"): 8, ("손", "건"): 9, ("건", "태"): 10,
        ("곤", "건"): 11, ("건", "곤"): 12, ("건", "이"): 13, ("이", "건"): 14, ("곤", "간"): 15,
        ("진", "곤"): 16, ("태", "진"): 17, ("간", "손"): 18, ("곤", "태"): 19, ("손", "곤"): 20,
        ("이", "진"): 21, ("간", "이"): 22, ("간", "곤"): 23, ("곤", "진"): 24, ("건", "진"): 25,
        ("간", "건"): 26, ("간", "진"): 27, ("태", "손"): 28, ("감", "감"): 29, ("이", "이"): 30,
        ("태", "간"): 31, ("진", "손"): 32, ("건", "간"): 33, ("진", "건"): 34, ("이", "곤"): 35,
        ("곤", "이"): 36, ("손", "이"): 37, ("이", "태"): 38, ("감", "간"): 39, ("진", "감"): 40,
        ("간", "태"): 41, ("손", "진"): 42, ("태", "건"): 43, ("건", "손"): 44, ("태", "곤"): 45,
        ("곤", "손"): 46, ("태", "감"): 47, ("감", "손"): 48, ("태", "이"): 49, ("이", "손"): 50,
        ("진", "진"): 51, ("간", "간"): 52, ("손", "간"): 53, ("진", "태"): 54, ("진", "이"): 55,
        ("이", "간"): 56, ("손", "손"): 57, ("태", "태"): 58, ("손", "감"): 59, ("감", "태"): 60,
        ("손", "태"): 61, ("진", "간"): 62, ("감", "이"): 63, ("이", "감"): 64,
    }
    num = table.get((up_name, low_name))
    changing_lines = [l["line"] for l in lines if l["changing"]]
    return {"kind": "iching", "question": question,
            "lines": lines, "upper": up_name, "lower": low_name,
            "hexagram": {"number": num, "name": ICHING_NAMES[num - 1] if num else "미상",
                         "keyword": ICHING_KEYWORDS[num - 1] if num else "미상"},
            "changing_lines": changing_lines,
            "advice": (["변효가 없어 괘의 큰 흐름을 그대로 읽습니다."] if not changing_lines else
                       [f"변효 {len(changing_lines)}개: 그 효(位)의 상황 변화를 중심으로 읽습니다."]),
            "note": "3전법으로 실제 난수를 던져 산출했습니다. 주역은 사주·타로와 다른 해석 체계이며 미래를 확정하지 않습니다."}


# ---------------------------------------------------------------------------
# 10. 과거 사건 검증 (규칙 기반)
# ---------------------------------------------------------------------------

EVENT_TYPES = {
    "직장변화": {"gods": ["정관", "편관", "정인", "편인"], "tags": ["충"], "desc": "관성·인성 변화, 충"},
    "사업": {"gods": ["식신", "상관", "편재"], "tags": [], "desc": "식상·재성"},
    "재물변화": {"gods": ["정재", "편재"], "tags": [], "desc": "재성"},
    "결혼": {"gods": ["정관", "정재"], "tags": ["합"], "desc": "정관·정재·합"},
    "이별": {"gods": ["상관", "편관"], "tags": ["충"], "desc": "상관·편관·충"},
    "이사": {"gods": [], "tags": ["역마", "충"], "desc": "역마·충"},
    "인간관계": {"gods": ["비견", "겁재", "정인"], "tags": ["합"], "desc": "비겁·인성·합"},
    "가족사건": {"gods": ["정인", "편인"], "tags": [], "desc": "인성"},
    "기타": {"gods": [], "tags": [], "desc": "일반"},
}


def verify_event(chart, event_date, event_type):
    d = date.fromisoformat(event_date) if isinstance(event_date, str) else event_date
    dw = find_daewoon_at(chart["daewoon_struct"], d)
    sw = sewoon_for(d.year, chart["day_master"])
    tags = set()
    if dw:
        tags |= _god_tags(chart["day_master"], dw["stem"], dw["branch"])
        tags |= _relation_tags(chart["pillars_struct"], dw["branch"], dw["stem"])
    tags |= _god_tags(chart["day_master"], sw["stem"], sw["branch"])
    tags |= _relation_tags(chart["pillars_struct"], sw["branch"], sw["stem"])
    rule = EVENT_TYPES.get(event_type, EVENT_TYPES["기타"])
    hits = [g for g in tags if g in rule["gods"] or g in rule["tags"]]
    if not rule["gods"] and not rule["tags"]:
        result = "판단 자료 부족"
    elif len(hits) >= 2:
        result = "일치"
    elif len(hits) == 1:
        result = "부분 일치"
    elif rule["gods"] or rule["tags"]:
        result = "불일치"
    else:
        result = "판단 자료 부족"
    return {"date": d.isoformat(), "type": event_type,
            "daewoon": dw["pillar"] if dw else None, "sewoon": sw["pillar"],
            "tags": sorted(tags), "hits": hits, "result": result,
            "basis": f"{rule['desc']} 기준 · 대운 {dw['pillar'] if dw else '-'} · 세운 {sw['pillar']} · 포착 {', '.join(hits) or '없음'}",
            "note": "사건 유형별 기대 신호를 규칙으로 대조한 결과입니다. 해석은 사후 확증 편향에 빠지기 쉬우므로 "
                    "불일치 사례도 반드시 함께 저장합니다."}


# ---------------------------------------------------------------------------
# 11. 통합 차트 빌드
# ---------------------------------------------------------------------------

def _parse_birth(b):
    g = b.get("gender", "F")
    calendar = b.get("calendar", "solar")
    if calendar == "lunar":
        solar = lunar_to_solar(int(b["year"]), int(b["month"]), int(b["day"]), bool(b.get("leap")))
    else:
        solar = date(int(b["year"]), int(b["month"]), int(b["day"]))
    return solar


def build_chart(b):
    """
    b: {name, year, month, day, calendar:'solar'|'lunar', leap, time:'HH:MM'|None,
        time_unknown, time_end, gender:'F'|'M', place, longitude, time_basis, zi_rule}
    """
    solar = _parse_birth(b)
    time_unknown = bool(b.get("time_unknown")) or not b.get("time")
    hour_range = None
    if not time_unknown and b.get("time_end") and b["time_end"] != b["time"]:
        start_dt = datetime.strptime(b["time"], "%H:%M") - timedelta(minutes=1)
        end_dt = datetime.strptime(b["time_end"], "%H:%M") - timedelta(minutes=1)
        hour_range = [start_dt.strftime("%H:%M"), end_dt.strftime("%H:%M")]
    longitude = float(b.get("longitude") or 127.138)
    pillars = build_pillars(
        solar, b.get("time"), time_unknown=time_unknown, longitude=longitude,
        time_basis=b.get("time_basis", "true_solar"), zi_rule=b.get("zi_rule", "jo"),
        hour_range=hour_range, gender=b.get("gender", "F"),
        birth_place=b.get("place", "대한민국 경기도 성남시"))
    if hour_range and pillars["hour_candidates"]:
        hc = pillars["hour_candidates"]
        labels = [b["time"], b["time_end"]]
        for i, cand in enumerate(hc):
            lab = labels[0] if i == 0 else labels[-1]
            cand["time"] = lab
            hh, mm = [int(x) for x in lab.split(":")]
            cand["solar_time"] = true_solar_time(datetime(solar.year, solar.month, solar.day, hh, mm),
                                                 longitude).strftime("%H:%M")
    analysis = analyze_chart(pillars)
    birth_dt = datetime(solar.year, solar.month, solar.day,
                        *( [int(x) for x in (b.get("time") or "12:00").split(":")] if not time_unknown else (12, 0)))
    dw = daewoon_calc(pillars, birth_dt, b.get("time_basis", "true_solar"), b.get("gender", "F"), b.get("zi_rule", "jo"))
    favor = {analysis["yongsin"]["primary"], analysis["yongsin"]["secondary"]}
    avoid = set(analysis["yongsin"]["avoid"])
    for row in dw["list"]:
        row["stem_god"] = ten_god(analysis["day_master"], row["stem"])
        row["branch_god"] = ten_god_of_branch(analysis["day_master"], row["branch"])
        row["unseong"] = unseong(analysis["day_master"], row["branch"])
        el = [element_of_stem(row["stem"]), element_of_branch(row["branch"])]
        row["elements"] = el
        row["favor"] = "용신·희신 포함" if any(x in favor for x in el) else ("기신 포함" if any(x in avoid for x in el) else "중립")
        row["relations"] = _dw_relations(pillars, row["stem"], row["branch"])
    chart = {
        "name": b.get("name", "나"),
        "birth": {
            "solar": solar.isoformat(), "calendar": b.get("calendar", "solar"),
            "lunar": None, "time": b.get("time"), "time_end": b.get("time_end"),
            "time_unknown": time_unknown, "gender": b.get("gender", "F"),
            "place": b.get("place", "대한민국 경기도 성남시"), "longitude": longitude,
            "time_basis": b.get("time_basis", "true_solar"), "zi_rule": b.get("zi_rule", "jo"),
        },
        "birth_year": solar.year,
        "gender": b.get("gender", "F"),
        "pillars": {
            "year": pillars["year"]["pillar"], "month": pillars["month"]["pillar"],
            "day": pillars["day"]["pillar"],
            "hour": pillars["hour"]["pillar"] if pillars["hour"] else None,
        },
        "day_pillars": {"year": pillars["year"]["pillar"], "month": pillars["month"]["pillar"],
                        "day": pillars["day"]["pillar"],
                        "hour": pillars["hour"]["pillar"] if pillars["hour"] else None},
        "pillars_struct": pillars,
        "hour_candidates": pillars["hour_candidates"],
        "day_master": analysis["day_master"],
        "analysis": analysis,
        "daewoon_struct": dw,
        **{k: analysis[k] for k in ["day_master_elem", "elements", "strength", "gyeokguk", "yongsin",
                                     "ten_gods", "relations", "gongmang", "sinsal", "dominant_elem",
                                     "lacking_elem", "summary"]},
    }
    try:
        l = solar_to_lunar(solar)
        chart["birth"]["lunar"] = f"{l['year']}-{l['month']:02d}-{l['day']:02d}" + ("(윤달)" if l["leap"] else "")
    except ValueError:
        chart["birth"]["lunar"] = None
    return chart


def chart_json(chart, include_life=True):
    """JSON 직렬화용 요약(프론트엔드 공급)."""
    out = {
        "name": chart["name"], "birth": chart["birth"], "birth_year": chart["birth_year"],
        "gender": chart["gender"], "pillars": chart["pillars"],
        "day_master": chart["day_master"], "day_master_elem": chart["day_master_elem"],
        "summary": chart["summary"],
        "elements": chart["elements"], "strength": chart["strength"], "gyeokguk": chart["gyeokguk"],
        "yongsin": chart["yongsin"], "ten_gods": chart["ten_gods"], "relations": chart["relations"],
        "gongmang": chart["gongmang"], "sinsal": chart["sinsal"],
        "hour_candidates": chart["hour_candidates"],
        "daewoon": chart["daewoon_struct"],
        "notes": chart["pillars_struct"]["notes"],
    }
    if include_life:
        life = life_scores(chart, chart["daewoon_struct"], chart["birth_year"], chart["birth_year"] + 100)
        out["life"] = [{k: r[k] for k in ("year", "age", "daewoon", "sewoon", "scores")} for r in life]
    return out


def birthday_flags(chart, d):
    """해당 날짜가 양력/음력 생일에 해당하는지."""
    out = []
    b = chart.get("birth", {})
    s = b.get("solar") or ""
    if s and d.month == int(s[5:7]) and d.day == int(s[8:10]):
        out.append("양력 생일")
    try:
        l = solar_to_lunar(d)
        bl = b.get("lunar")
        if bl:
            bm, bd = int(bl[5:7]), int(bl[8:10])
            if l["month"] == bm and l["day"] == bd:
                out.append("음력 생일")
    except ValueError:
        pass
    return out


def today_data(chart, d=None):
    d = d or date.today()
    il = iljin(d)
    dw = find_daewoon_at(chart["daewoon_struct"], d)
    sw = sewoon_for(d.year, chart["day_master"])
    tags = _god_tags(chart["day_master"], il["stem"], il["branch"])
    tags |= _relation_tags(chart["pillars_struct"], il["branch"], il["stem"])
    scores, _ = luck_score(chart, il["stem"], il["branch"])
    # 월운
    mb, start = _month_branch_at(datetime(d.year, d.month, d.day, 12))
    ys, _ = _year_stem_for_month(datetime(d.year, d.month, d.day, 12))
    mz = month_ganzhi(d.year, mb, ys)
    m_scores, _ = luck_score(chart, mz[0], mz[1])
    merged = {a: round((scores[a] * 0.5 + m_scores[a] * 0.3 + (luck_score(chart, dw["stem"], dw["branch"])[0][a] if dw else 50) * 0.2))
              for a in AREA_RULES}
    hours = []
    for i, hb in enumerate(BRANCHES):
        hp = _hour_pillar(il["stem"], hb)
        hs, _ = luck_score(chart, hp[0], hb)
        hours.append({"branch": hb, "range": f"{'23' if i == 0 else (i*2-1):0>2}:00~{(i*2+1)%24:0>2}:00",
                      "pillar": hp, "stem_god": ten_god(chart["day_master"], hp[0]),
                      "score": round(sum(hs.values()) / len(hs))})
    overall = round(sum(merged.values()) / len(merged))
    goods = sorted(merged.items(), key=lambda kv: -kv[1])[:3]
    bads = sorted(merged.items(), key=lambda kv: kv[1])[:3]
    return {
        "date": d.isoformat(), "weekday": "월화수목금토일"[d.weekday()],
        "iljin": il, "month": mz, "month_branch": mb, "month_start": start["name"],
        "daewoon": dw, "sewoon": sw, "tags": sorted(tags), "scores": scores,
        "merged": merged, "overall": overall,
        "good": goods, "bad": bads, "hours": hours,
        "headline": f"{' · '.join(sorted(tags)) or '특이 신호 없음'}",
        "note": "일진·월운·대운을 규칙으로 점수화한 참고 지표입니다.",
    }


# ---------------------------------------------------------------------------
# 12. CLI (자동 브리핑용)
# ---------------------------------------------------------------------------

DEFAULT_BIRTH = {
    "name": "김좋은", "year": 1990, "month": 1, "day": 4, "calendar": "solar",
    "time": "18:16", "time_end": "", "gender": "F",
    "place": "대한민국 경기도 성남시", "longitude": 127.138,
    "time_basis": "true_solar", "zi_rule": "jo", "time_unknown": False,
}


def load_default_birth(profile=None):
    """기본 출생정보. 앱 DB(saju.db)의 본인 프로필이 있으면 그 값을 우선한다."""
    b = dict(DEFAULT_BIRTH)
    try:
        import os
        _pf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profile.json")
        if os.path.exists(_pf):
            with open(_pf, encoding="utf-8") as f:
                b.update(json.load(f))
    except Exception:
        pass
    try:
        import os
        import sqlite3
        data_dir = os.environ.get("DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
        db_path = os.path.join(data_dir, "saju.db")
        if os.path.exists(db_path):
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM profiles WHERE is_self=1 ORDER BY id LIMIT 1").fetchone()
            if row is not None:
                d = row["birth_date"]
                b.update({
                    "name": row["name"], "year": int(d[:4]), "month": int(d[5:7]), "day": int(d[8:10]),
                    "calendar": row["calendar"], "leap": bool(row["leap"]),
                    "time": row["birth_time"], "time_end": row["time_end"],
                    "time_unknown": bool(row["time_unknown"]), "gender": row["gender"],
                    "place": row["place"], "longitude": row["longitude"],
                    "time_basis": row["time_basis"], "zi_rule": row["zi_rule"],
                })
            conn.close()
    except Exception:
        pass
    if profile:
        b.update(profile)
    return b


def _fmt_pillars(chart):
    p = chart["pillars"]
    return f"년 {p['year']} · 월 {p['month']} · 일 {p['day']} · 시 {p['hour'] or '미상'}"


def brief_text(slot="morning", when=None, profile=None):
    b = load_default_birth(profile)
    chart = build_chart(b)
    d = when or date.today()
    if slot == "evening":
        d = d + timedelta(days=1)
    td = today_data(chart, d)
    dw = td["daewoon"]
    lines = []
    if slot == "evening":
        lines.append(f"🔮 내일({td['date']} {td['weekday']}) 운세 — 일진 {td['iljin']['pillar']}")
    else:
        lines.append(f"🔮 오늘({td['date']} {td['weekday']}) — 일진 {td['iljin']['pillar']}")
    lines.append(f"원국 {_fmt_pillars(chart)} · {chart['strength']['verdict']} · {chart['gyeokguk']['name']}")
    if dw:
        lines.append(f"대운 {dw['pillar']}({dw['start_age']}~{dw['start_age']+9}세) · 세운 {td['sewoon']['pillar']}")
    sc = td["merged"]
    order = ["재물", "직업", "연애", "귀인", "이사이동", "휴식재정비"]
    lines.append("지수: " + " · ".join(f"{a} {sc[a]}" for a in order))
    lines.append(f"강점: {', '.join(f'{a} {v}' for a, v in td['good'])} / 주의: {', '.join(f'{a} {v}' for a, v in td['bad'])}")
    lines.append(f"신호: {td['headline']}")
    if td["iljin"]["branch"] in gongmang_of(chart["day_master"], chart["pillars"]["day"][1]):
        lines.append("공망일 — 큰 결정은 미루는 편이 좋습니다.")
    if (slot == "morning" and d.weekday() == 0) or slot == "evening":
        wk = []
        for i in range(1, 7):
            dd = d + timedelta(days=i)
            t = today_data(chart, dd)
            wk.append(f"{dd.month}/{dd.day} {t['iljin']['pillar']}({t['merged']['재물']})")
        lines.append(("이번 주: " if slot == "morning" else "이후 6일: ") + " · ".join(wk))
    # 절기·대운 교체·관심 날짜
    todays_terms = [name for name, t in solar_terms_year(d.year).items() if t["local"].date() == d]
    if todays_terms:
        lines.append(f"절기: {', '.join(todays_terms)} 절입 — 월건이 바뀌는 날입니다.")
    for f in birthday_flags(chart, d):
        lines.append(f"{f}입니다.")
    near = [x for x in chart["daewoon_struct"]["list"]
            if abs((date.fromisoformat(x["start_date"]) - d).days) <= 45]
    if near:
        lines.append(f"대운 교체: {near[0]['pillar']} ({near[0]['start_date']} 시작)")
    try:
        import os as _os
        import sqlite3 as _sq
        _dir = _os.environ.get("DATA_DIR") or _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "data")
        _db = _os.path.join(_dir, "saju.db")
        if _os.path.exists(_db):
            _c = _sq.connect(_db)
            for r in _c.execute("SELECT target_date,title FROM interests WHERE target_date BETWEEN ? AND ? ORDER BY target_date",
                                (d.isoformat(), (d + timedelta(days=7)).isoformat())):
                lines.append(f"관심 날짜: {r[0]} {r[1]}")
            _c.close()
    except Exception:
        pass
    if d.day == 1:
        lines.append(f"{d.month}월 월운 {td['month']} — 월건이 {td['month_start']} 절입에 바뀝니다.")
    ipchun = solar_terms_year(d.year)["입춘"]["local"].date()
    if (d.month == 1 and d.day == 1) or d == ipchun:
        y = sewoon_for(d.year, chart["day_master"])
        lines.append(f"연간 세운 {y['pillar']} — {y['stem_god']}/{y['branch_god']} ({d.year}년 입춘 기준)")
    if (chart.get("birth") or {}).get("time_unknown") or len(chart.get("hour_candidates") or []) > 1:
        lines.append("※ 출생시간 미확정: 후보 시주를 함께 계산 중이며, 시주에 따라 일부 지수가 달라집니다.")
    lines.append("※ 전통 명리 규칙 기반 참고 지표이며 미래를 확정하지 않습니다.")
    return "\n".join(lines)


def main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="MY LIFE SAJU AI 만세력 엔진")
    sub = ap.add_subparsers(dest="cmd")
    p_chart = sub.add_parser("chart", help="원국 JSON 출력")
    p_chart.add_argument("--date", default="1990-01-04")
    p_chart.add_argument("--time", default="18:16")
    p_chart.add_argument("--time-end", default="")
    p_chart.add_argument("--gender", default="F")
    p_chart.add_argument("--no-life", action="store_true")
    p_today = sub.add_parser("today", help="오늘(또는 지정일) 운세 JSON")
    p_today.add_argument("--date", default=None)
    p_brief = sub.add_parser("brief", help="브리핑 텍스트")
    p_brief.add_argument("--slot", default="morning", choices=["morning", "evening"])
    p_brief.add_argument("--date", default=None)
    p_terms = sub.add_parser("terms", help="연도 절기표")
    p_terms.add_argument("--year", type=int, default=2026)
    sub.add_parser("verify", help="교차 검증 실행")
    args = ap.parse_args(argv)

    if args.cmd == "chart":
        y, m, dd = [int(x) for x in args.date.split("-")]
        b = load_default_birth({"year": y, "month": m, "day": dd, "time": args.time,
                                "time_end": args.time_end, "gender": args.gender})
        chart = build_chart(b)
        print(json.dumps(chart_json(chart, include_life=not args.no_life), ensure_ascii=False, indent=1))
    elif args.cmd == "today":
        d = date.fromisoformat(args.date) if args.date else date.today()
        chart = build_chart(load_default_birth())
        print(json.dumps(today_data(chart, d), ensure_ascii=False, indent=1, default=str))
    elif args.cmd == "brief":
        d = date.fromisoformat(args.date) if args.date else date.today()
        print(brief_text(args.slot, d))
    elif args.cmd == "terms":
        for name, lon, am, ad, kind in SOLAR_TERMS:
            t = solar_terms_year(args.year)[name]
            print(f"{name}\t{t['local'].strftime('%Y-%m-%d %H:%M:%S')}\t황경 {lon}°\t{kind}")
    elif args.cmd == "verify":
        import verify_manseryeok
        verify_manseryeok.main()
    else:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
