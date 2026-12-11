# -*- coding: utf-8 -*-
"""
Vercel 서버리스 엔트리포인트.

Vercel의 Python 런타임은 이 파일의 `handler` 클래스(http.server.BaseHTTPRequestHandler)를
그대로 호출한다. vercel.json의 rewrite가 /api/* 를 이 함수로 보낸다.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from server import Handler  # noqa: E402  (로컬 서버와 같은 핸들러를 재사용)


class handler(Handler):
    """Vercel이 찾는 이름은 소문자 handler 여야 한다."""
