# -*- coding: utf-8 -*-
"""
사주 서재 테스트 — 만세력 벡터, 세 리포트, 입력 검증, 서버 응답, AI 폴백.

    python3 -m unittest discover -s tests -v
"""

import json
import os
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import engine  # noqa: E402
import interpret_public as ip  # noqa: E402
import site_api  # noqa: E402

BASE = {"topic": "marriage", "gender": "F", "calendar": "solar",
        "year": 1990, "month": 1, "day": 4, "time": "18:16", "time_unknown": False}


def payload(**kw):
    p = dict(BASE)
    p.update(kw)
    return p


class TestEngineVectors(unittest.TestCase):
    """기존 검증 엔진이 그대로 복사되어 같은 답을 내는지 확인한다."""

    def test_wonhak_1990(self):
        c = engine.build_chart({"year": 1990, "month": 1, "day": 4, "time": None,
                                "gender": "F", "calendar": "solar", "time_unknown": True})
        self.assertEqual(c["pillars"]["year"], "己巳")
        self.assertEqual(c["pillars"]["month"], "丙子")
        self.assertEqual(c["pillars"]["day"], "己巳")
        self.assertEqual(c["birth"]["lunar"], "1989-12-08")

    def test_iljin_vectors(self):
        from datetime import date
        for d, want in [("1990-01-04", "己巳"), ("1990-01-27", "壬辰"),
                        ("2026-12-07", "乙卯"), ("2026-12-09", "丁巳")]:
            y, m, dd = [int(x) for x in d.split("-")]
            self.assertEqual(engine.iljin(date(y, m, dd))["pillar"], want, d)

    def test_sewoon_2027(self):
        self.assertEqual(engine.sewoon_for(2027, "己")["pillar"], "丁未")
        self.assertEqual(engine.sewoon_for(2026, "己")["pillar"], "丙午")

    def test_lunar_leap(self):
        self.assertEqual(engine.lunar_to_solar(2020, 4, 1, True).isoformat(), "2020-05-23")

    def test_hour_standard_basis(self):
        c = engine.build_chart({"year": 1990, "month": 1, "day": 4, "time": "18:16",
                                "gender": "F", "calendar": "solar", "time_unknown": False,
                                "time_basis": "standard"})
        self.assertEqual(c["pillars"]["hour"], "癸酉")


class TestReports(unittest.TestCase):
    """규칙 기반 리포트 검증. AI 모드는 아래 TestAIFallback에서 따로 본다."""

    def setUp(self):
        self._gemini_key = os.environ.pop("GEMINI_API_KEY", None)

    def tearDown(self):
        if self._gemini_key is not None:
            os.environ["GEMINI_API_KEY"] = self._gemini_key

    CASES = [
        ("여성 양력 시간", dict(year=1990, month=1, day=4, time="18:16", gender="F")),
        ("남성 양력 시간", dict(year=1985, month=7, day=15, time="03:20", gender="M")),
        ("여성 시간 모름", dict(year=1993, month=11, day=22, time=None, gender="F", time_unknown=True)),
        ("남성 자시 경계", dict(year=1979, month=2, day=28, time="23:40", gender="M")),
        ("여성 아침", dict(year=2001, month=5, day=9, time="07:30", gender="F")),
    ]

    def test_three_topics_all_cases(self):
        for label, case in self.CASES:
            for topic in ("marriage", "newyear", "nature"):
                with self.subTest(case=label, topic=topic):
                    status, out = site_api.handle_report(payload(topic=topic, **case))
                    self.assertEqual(status, 200, out)
                    self.assertTrue(out["ok"])
                    rep = out["report"]
                    self.assertEqual(len(rep["chapters"]), 6)
                    self.assertGreaterEqual(rep["chars"], 1500, f"{label}/{topic} 분량 부족")
                    self.assertEqual(rep["mode"], "rule")
                    self.assertIn(rep["topic"], ip.TOPICS)
                    self.assertTrue(rep["basis"])
                    for ch in rep["chapters"]:
                        self.assertTrue(ch["title"])
                        self.assertGreaterEqual(len(ch["paragraphs"]), 2)
                        for p in ch["paragraphs"]:
                            self.assertNotIn("None", p)
                            self.assertNotIn("{", p)
                    self.assertIn("미래를 확정하지 않", rep["note"])

    def test_lunar_leap_case(self):
        status, out = site_api.handle_report(payload(topic="nature", calendar="lunar", leap=True,
                                                   year=2020, month=4, day=1, time="12:00"))
        self.assertEqual(status, 200, out)
        self.assertEqual(out["chart"]["birth"]["solar"], "2020-05-23")
        self.assertEqual(out["chart"]["birth"]["lunar"], "2020-04-01(윤달)")
        self.assertEqual(len(out["chart"]["pillars"]["month"]), 2)

    def test_time_unknown_chart(self):
        status, out = site_api.handle_report(payload(time=None, time_unknown=True))
        self.assertEqual(status, 200, out)
        self.assertIsNone(out["chart"]["pillars"]["hour"])
        self.assertEqual(out["report"]["mode"], "rule")
        self.assertTrue(out["chart"]["birth"]["time_unknown"])

    def test_gender_spouse_star(self):
        _, f = site_api.handle_report(payload(gender="F", topic="marriage"))
        _, m = site_api.handle_report(payload(gender="M", topic="marriage"))
        self.assertIn("관성", f["report"]["chapters"][1]["subtitle"])
        self.assertIn("재성", m["report"]["chapters"][1]["subtitle"])

    def test_newyear_has_twelve_months(self):
        _, out = site_api.handle_report(payload(topic="newyear"))
        table = next(ch for ch in out["report"]["chapters"] if ch.get("table"))["table"]
        self.assertEqual(len(table["rows"]), 12)
        self.assertIn("2027", out["report"]["title"])
        self.assertTrue(out["report"]["chapters"][0]["subtitle"].startswith("입춘 2027-02-04"))

    def test_deterministic(self):
        _, a = site_api.handle_report(payload(topic="marriage"))
        _, b = site_api.handle_report(payload(topic="marriage"))
        self.assertEqual(json.dumps(a, ensure_ascii=False), json.dumps(b, ensure_ascii=False))

    def test_series_spacing(self):
        for label, case in self.CASES:
            _, out = site_api.handle_report(payload(topic="marriage", **case))
            ch = next(c for c in out["report"]["chapters"] if c["no"] == 4)
            years = [int(p[:4]) for p in ch["paragraphs"] if p[:4].isdigit()]
            self.assertTrue(years, label)
            self.assertTrue(all(y >= time.localtime().tm_year for y in years), (label, years))
            self.assertEqual(len(years), len(set(years)))


class TestValidation(unittest.TestCase):
    def assert400(self, p, fragment=None):
        status, out = site_api.handle_report(p)
        self.assertEqual(status, 400, out)
        self.assertFalse(out["ok"])
        self.assertTrue(out["error"])
        if fragment:
            self.assertIn(fragment, out["error"])

    def test_missing_birth(self):
        p = payload()
        del p["year"]
        self.assert400(p, "출생 연도")

    def test_impossible_date(self):
        self.assert400(payload(year=2026, month=2, day=30), "달력에 없는 날짜")

    def test_bad_topic(self):
        self.assert400(payload(topic="money"), "리포트 종류")

    def test_bad_time(self):
        self.assert400(payload(time="25:00"), "출생시간")

    def test_no_time_no_flag(self):
        self.assert400(payload(time=None, time_unknown=False), "시간을 몰라요")

    def test_name_special_chars(self):
        self.assert400(payload(name="<script>"), "이름")

    def test_future_year(self):
        self.assert400(payload(year=2100), "출생 연도")

    def test_invalid_lunar_leap(self):
        self.assert400(payload(calendar="lunar", leap=True, year=1997, month=5, day=20), "윤달")

    def test_invalid_body(self):
        with self.assertRaises(site_api.BadRequest):
            site_api.read_json_body(b"{not json", "9")
        with self.assertRaises(site_api.BadRequest):
            site_api.read_json_body(b"{}", "0")
        with self.assertRaises(site_api.BadRequest):
            site_api.read_json_body(b"{}", "999999")


class TestAIFallback(unittest.TestCase):
    def test_fallback_when_gemini_fails(self):
        chart = engine.build_chart({"year": 1990, "month": 1, "day": 4, "time": "18:16",
                                    "gender": "F", "calendar": "solar", "time_unknown": False,
                                    "time_basis": "standard"})
        base = ip.build_report(chart, "marriage")
        old = os.environ.get("GEMINI_API_KEY")
        old_call = ip._gemini_call
        try:
            os.environ["GEMINI_API_KEY"] = "test-invalid-key"
            ip._gemini_call = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
            out = ip.apply_ai(chart, base)
            self.assertEqual(out["mode"], "rule")
            self.assertEqual(len(out["chapters"]), 6)
        finally:
            ip._gemini_call = old_call
            if old is None:
                os.environ.pop("GEMINI_API_KEY", None)
            else:
                os.environ["GEMINI_API_KEY"] = old

    def test_no_key_returns_base(self):
        chart = engine.build_chart({"year": 1990, "month": 1, "day": 4, "time": None,
                                    "gender": "F", "calendar": "solar", "time_unknown": True,
                                    "time_basis": "standard"})
        base = ip.build_report(chart, "nature")
        old = os.environ.pop("GEMINI_API_KEY", None)
        try:
            self.assertEqual(ip.apply_ai(chart, base)["mode"], "rule")
        finally:
            if old:
                os.environ["GEMINI_API_KEY"] = old


class TestReportDepth(unittest.TestCase):
    """규칙 모드도 챕터마다 문단이 비지 않도록 충분한 분량을 갖추는지(품질 가드)."""

    CASES = [
        dict(year=1990, month=1, day=4, time="18:16", gender="F"),
        dict(year=1985, month=7, day=15, time="03:20", gender="M"),
        dict(year=1993, month=11, day=22, time=None, gender="F", time_unknown=True),
    ]

    def test_each_chapter_has_depth(self):
        old = os.environ.pop("GEMINI_API_KEY", None)
        try:
            for case in self.CASES:
                for topic in ("marriage", "newyear", "nature"):
                    status, out = site_api.handle_report(payload(topic=topic, **case))
                    self.assertEqual(status, 200, out)
                    rep = out["report"]
                    with self.subTest(case=case, topic=topic):
                        self.assertGreaterEqual(rep["chars"], 3400)
                        lens = [sum(len(p) for p in ch["paragraphs"]) for ch in rep["chapters"]]
                        self.assertGreaterEqual(min(lens), 600, lens)
                        self.assertLessEqual(max(lens), 2200, lens)
                        for ch in rep["chapters"]:
                            self.assertGreaterEqual(len(ch["paragraphs"]), 4)
        finally:
            if old:
                os.environ["GEMINI_API_KEY"] = old


class TestQuotaFallback(unittest.TestCase):
    """무료 한도(429)가 찾을 때 20초를 끌지 않고 즉시 규칙 모드로 내려가는지."""

    def setUp(self):
        self.chart = engine.build_chart({"year": 1990, "month": 1, "day": 4, "time": "18:16",
                                         "gender": "F", "calendar": "solar", "time_unknown": False,
                                         "time_basis": "standard"})
        self.base = ip.build_report(self.chart, "marriage")
        self._old_key = os.environ.get("GEMINI_API_KEY")
        self._old_call = ip._gemini_call
        self._old_cool = ip.GEMINI_COOLDOWN
        os.environ["GEMINI_API_KEY"] = "test-key"
        ip._reset_gemini_state()
        self.calls = []

    def tearDown(self):
        ip._gemini_call = self._old_call
        ip.GEMINI_COOLDOWN = self._old_cool
        ip._reset_gemini_state()
        if self._old_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = self._old_key

    def _quota_error(self, model):
        self.calls.append(model)
        return urllib.error.HTTPError(
            "https://example.invalid", 429, "Too Many Requests", {},
            __import__("io").BytesIO(b'{"error":{"code":429,"message":"You exceeded your current quota"}}'))

    def test_quota_exhausted_falls_back_immediately(self):
        def fake_call(prompt, api_key, timeout=None, model=None):
            raise self._quota_error(model)
        ip._gemini_call = fake_call
        t0 = time.monotonic()
        out = ip.apply_ai(self.chart, self.base)
        elapsed = time.monotonic() - t0
        self.assertEqual(out["mode"], "rule")
        self.assertEqual(out["ai_reason"], "quota")
        self.assertLess(elapsed, 2.0, f"429 폴백이 {elapsed:.2f}초 걸렸습니다")
        self.assertEqual(len(out["chapters"]), 6)

    def test_cooled_models_are_skipped_on_next_request(self):
        def fake_call(prompt, api_key, timeout=None, model=None):
            raise self._quota_error(model)
        ip._gemini_call = fake_call
        ip.apply_ai(self.chart, self.base)
        self.assertTrue(self.calls, "첫 요청은 모델을 확인해야 합니다")
        first_round = len(self.calls)
        self.calls.clear()
        t0 = time.monotonic()
        out = ip.apply_ai(self.chart, self.base)
        elapsed = time.monotonic() - t0
        self.assertEqual(out["mode"], "rule")
        self.assertEqual(out["ai_reason"], "cooling")
        self.assertEqual(self.calls, [], "쿨다운된 모델을 다시 호출했습니다")
        self.assertLess(elapsed, 0.5, f"쿨다운 폴백이 {elapsed:.2f}초 걸렸습니다")
        self.assertGreaterEqual(first_round, 3)

    def test_retired_models_not_in_chain(self):
        models = ip._gemini_models()
        for dead in ("gemini-2.0-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"):
            self.assertNotIn(dead, models)
        self.assertIn("gemini-3.5-flash-lite", models)


class TestServer(unittest.TestCase):
    PORT = 8799
    proc = None

    @classmethod
    def setUpClass(cls):
        env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
        env.update(PORT=str(cls.PORT), HOST="127.0.0.1")
        cls.proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py")],
                                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cls.PORT}/api/health", timeout=1):
                    return
            except Exception:
                time.sleep(0.25)

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except Exception:
                cls.proc.kill()

    def test_home_page(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.PORT}/", timeout=5) as r:
            html = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
            self.assertIn("사주 서재", html)
            self.assertIn("Content-Security-Policy", r.headers)

    def test_static_assets(self):
        for path, needle in [("/styles.css", "--gold"), ("/app.js", "fetch(")]:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.PORT}{path}", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn(needle, r.read().decode("utf-8"))

    def test_report_endpoint(self):
        data = json.dumps(payload(topic="newyear")).encode("utf-8")
        req = urllib.request.Request(f"http://127.0.0.1:{self.PORT}/api/report", data=data,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out = json.loads(r.read().decode("utf-8"))
        self.assertTrue(out["ok"])
        self.assertEqual(len(out["report"]["chapters"]), 6)

    def test_bad_request_endpoint(self):
        data = json.dumps(payload(year=1800)).encode("utf-8")
        req = urllib.request.Request(f"http://127.0.0.1:{self.PORT}/api/report", data=data,
                                     headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 400)

    def test_traversal_blocked(self):
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"http://127.0.0.1:{self.PORT}/../server.py", timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
