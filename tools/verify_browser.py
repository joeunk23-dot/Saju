#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
실제 브라우저 검증 — 로컬 서버를 띄우고 모바일(390x844)·데스크톱(1280x800)에서
입력 → 제출 → 결과 화면까지 확인하고 screens/ 에 스크린샷을 남긴다.

    python3 tools/verify_browser.py
"""

import json
import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WS = os.path.dirname(ROOT)
SCREENS = os.path.join(ROOT, "screens")
PORT = int(os.environ.get("VERIFY_PORT", "8788"))
BASE = f"http://127.0.0.1:{PORT}"
CHROME = os.path.join(WS, ".cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell")
LIBS = os.path.join(WS, "local-libs")

BIRTH = {"name": "지우", "gender": "F", "calendar": "solar", "year": 1990, "month": 1, "day": 4,
         "hour": "18", "minute": "16"}


def wait_server(timeout=15):
    for _ in range(timeout * 4):
        try:
            with urllib.request.urlopen(BASE + "/api/health", timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def fill_form(page):
    page.fill("#name", BIRTH["name"])
    page.check('input[name="gender"][value="F"]')
    page.check('input[name="calendar"][value="solar"]')
    page.select_option("#year", str(BIRTH["year"]))
    page.select_option("#month", str(BIRTH["month"]))
    page.select_option("#day", str(BIRTH["day"]))
    page.uncheck("#time-unknown")
    page.select_option("#hour", BIRTH["hour"])
    page.select_option("#minute", BIRTH["minute"])


def collect_errors(page, bag):
    page.on("console", lambda m: bag.append(f"console:{m.type}:{m.text}") if m.type in ("error",) else None)
    page.on("pageerror", lambda e: bag.append(f"pageerror:{e}"))
    page.on("requestfailed", lambda r: bag.append(f"requestfailed:{r.url}:{r.failure}"))


def overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")


def run():
    os.makedirs(SCREENS, exist_ok=True)
    env = dict(os.environ, LD_LIBRARY_PATH=LIBS, PYTHONUNBUFFERED="1")
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py")],
                           env=dict(env, PORT=str(PORT), HOST="127.0.0.1"),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = {"ok": False, "errors": [], "checks": [], "shots": []}
    try:
        if not wait_server():
            report["errors"].append("server:not-running")
            return report
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME, env=env,
                                        args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"])
            # ---------- mobile ----------
            bag = []
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      locale="ko-KR", timezone_id="Asia/Seoul", is_mobile=True,
                                      has_touch=True, user_agent=("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                                                                  "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"))
            page = ctx.new_page()
            collect_errors(page, bag)
            page.goto(BASE + "/", wait_until="networkidle")
            page.screenshot(path=os.path.join(SCREENS, "home-mobile.png"), full_page=True)
            report["checks"].append(("mobile.home.overflow", overflow(page)))
            report["checks"].append(("mobile.home.title", page.title()))

            fill_form(page)
            page.click("#submit-btn")
            page.wait_for_selector("#view-result:not([hidden])", timeout=20000)
            page.wait_for_function("() => document.querySelectorAll('.chapter').length === 6", timeout=20000)
            page.wait_for_timeout(700)
            report["checks"].append(("mobile.result.overflow", overflow(page)))
            report["checks"].append(("mobile.result.pillars", page.locator(".pillar").count()))
            report["checks"].append(("mobile.result.bars", page.locator(".bar-row").count()))
            report["checks"].append(("mobile.result.chapters", page.locator(".chapter").count()))
            report["checks"].append(("mobile.result.toc", page.locator("#toc-list a").count()))
            report["checks"].append(("mobile.result.title", page.title()))
            page.screenshot(path=os.path.join(SCREENS, "result-marriage.png"), full_page=True)
            report["shots"].append("result-marriage.png")
            # 인쇄(PDF 저장) 서식 확인
            page.pdf(path=os.path.join(SCREENS, "result-marriage-print.pdf"), format="A4",
                     print_background=True, margin={"top": "14mm", "bottom": "14mm", "left": "12mm", "right": "12mm"})
            report["shots"].append("result-marriage-print.pdf")

            # 다른 주제 이어보기
            page.click('#switch-topics .topic-card[data-topic="newyear"]')
            page.wait_for_function("() => document.querySelector('#result-title').textContent.includes('2027')", timeout=20000)
            page.wait_for_timeout(800)
            report["checks"].append(("mobile.result.newyear.chapters", page.locator(".chapter").count()))
            report["checks"].append(("mobile.result.newyear.table", page.locator(".data-table tr").count()))
            page.screenshot(path=os.path.join(SCREENS, "result-newyear.png"), full_page=True)
            report["shots"].append("result-newyear.png")

            page.click('#switch-topics .topic-card[data-topic="nature"]')
            page.wait_for_function("() => document.querySelector('#result-title').textContent.includes('기질')", timeout=20000)
            page.wait_for_timeout(800)
            report["checks"].append(("mobile.result.nature.chapters", page.locator(".chapter").count()))
            page.screenshot(path=os.path.join(SCREENS, "result-nature.png"), full_page=True)
            report["shots"].append("result-nature.png")
            ctx.close()
            report["errors"] += bag

            # ---------- desktop ----------
            bag2 = []
            ctx2 = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1,
                                       locale="ko-KR", timezone_id="Asia/Seoul")
            page2 = ctx2.new_page()
            collect_errors(page2, bag2)
            page2.goto(BASE + "/", wait_until="networkidle")
            page2.screenshot(path=os.path.join(SCREENS, "home-desktop.png"), full_page=True)
            report["checks"].append(("desktop.home.overflow", overflow(page2)))

            fill_form(page2)
            page2.click("#submit-btn")
            page2.wait_for_selector("#view-result:not([hidden])", timeout=20000)
            page2.wait_for_function("() => document.querySelectorAll('.chapter').length === 6", timeout=20000)
            page2.wait_for_timeout(700)
            report["checks"].append(("desktop.result.overflow", overflow(page2)))
            report["checks"].append(("desktop.result.pillars", page2.locator(".pillar").count()))
            report["checks"].append(("desktop.result.chapters", page2.locator(".chapter").count()))
            page2.screenshot(path=os.path.join(SCREENS, "result-marriage-desktop.png"), full_page=True)
            report["shots"].append("result-marriage-desktop.png")

            # 시간 모름 경로도 실제 화면에서 확인
            page2.click("#home-btn")
            page2.wait_for_timeout(300)
            page2.check("#time-unknown")
            page2.click("#submit-btn")
            page2.wait_for_selector("#view-result:not([hidden])", timeout=20000)
            page2.wait_for_function("() => document.querySelectorAll('.chapter').length === 6", timeout=20000)
            page2.wait_for_timeout(500)
            report["checks"].append(("desktop.unknown.pillars", page2.locator(".pillar").count()))
            report["checks"].append(("desktop.unknown.note", page2.locator("#chart-note").inner_text()))
            page2.screenshot(path=os.path.join(SCREENS, "result-time-unknown.png"), full_page=True)
            report["shots"].append("result-time-unknown.png")
            ctx2.close()
            report["errors"] += bag2

            # ---------- 작은 화면(360px) 가로 넘침 확인 ----------
            bag3 = []
            ctx3 = browser.new_context(viewport={"width": 360, "height": 780}, device_scale_factor=2,
                                       locale="ko-KR", timezone_id="Asia/Seoul", is_mobile=True)
            page3 = ctx3.new_page()
            collect_errors(page3, bag3)
            page3.goto(BASE + "/", wait_until="networkidle")
            report["checks"].append(("small.home.overflow", overflow(page3)))
            fill_form(page3)
            page3.click("#submit-btn")
            page3.wait_for_selector("#view-result:not([hidden])", timeout=20000)
            page3.wait_for_function("() => document.querySelectorAll('.chapter').length === 6", timeout=20000)
            page3.wait_for_timeout(500)
            report["checks"].append(("small.result.overflow", overflow(page3)))
            ctx3.close()
            report["errors"] += bag3
            browser.close()
        report["ok"] = True
        return report
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()
        with open(os.path.join(ROOT, "screens", "verify-report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    rep = run()
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if rep["errors"]:
        sys.exit(1)
