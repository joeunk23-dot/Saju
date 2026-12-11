#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
사주 서재 — 로컬 실행 서버 (표준 라이브러리만 사용)

    python3 server.py            # http://127.0.0.1:8000
    PORT=3000 python3 server.py  # 포트 변경

의존성 설치 없이 바로 실행된다. 배포는 DEPLOY.md 참고.
"""

import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import site_api  # noqa: E402

PUBLIC_DIR = os.path.realpath(site_api.PUBLIC_DIR)
PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get("HOST", "127.0.0.1")

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/manifest+json", ".webmanifest")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "SAMEORIGIN",
    "Content-Security-Policy": ("default-src 'self'; img-src 'self' data:; "
                                "style-src 'self' 'unsafe-inline'; script-src 'self'; "
                                "base-uri 'none'; form-action 'self'; frame-ancestors 'self'"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "SajuSeojae/1.0"

    # --- helpers -------------------------------------------------------
    def _send(self, status, body, ctype, cache="no-store", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj, ensure_ascii=False),
                   "application/json; charset=utf-8")

    def log_message(self, fmt, *args):  # 조용한 로그
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # --- routes --------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        # Vercel은 /api/* 를 모두 /api/index 로 rewrite하므로, GET 계열은 경로와 무관하게 상태를 돌려준다.
        if path.startswith("/api"):
            self._json(200, site_api.meta())
            return
        self._serve_static(path)

    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        if path not in ("/api/report", "/api/index", "/api"):
            self._json(404, {"ok": False, "error": "없는 API 주소입니다."})
            return
        try:
            length = self.headers.get("Content-Length")
            payload = site_api.read_json_body(self.rfile.read(int(length or 0)), length)
        except site_api.BadRequest as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        status, obj = site_api.handle_report(payload)
        self._json(status, obj)

    def _serve_static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        rel = path.lstrip("/")
        target = os.path.realpath(os.path.join(PUBLIC_DIR, rel))
        if not (target == PUBLIC_DIR or target.startswith(PUBLIC_DIR + os.sep)):
            self._json(403, {"ok": False, "error": "접근할 수 없는 경로입니다."})
            return
        if os.path.isdir(target):
            target = os.path.join(target, "index.html")
        if not os.path.isfile(target):
            # 확장자 없는 경로는 홈으로 (한 페이지 사이트)
            if "." not in os.path.basename(rel):
                target = os.path.join(PUBLIC_DIR, "index.html")
            else:
                self._json(404, {"ok": False, "error": "파일을 찾을 수 없습니다."})
                return
        with open(target, "rb") as f:
            body = f.read()
        ctype = mimetypes.guess_type(target)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        cache = "no-cache" if ctype.startswith("text/html") else "public, max-age=300"
        self._send(200, body, ctype, cache=cache)


def main():
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"사주 서재가 열렸습니다 → http://{HOST}:{PORT}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료합니다.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
