# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from urllib.parse import urlencode

from sanic import Sanic, response

from http_core import boot, handle

PORT = int(os.environ.get("NESTPACK_PORT") or "15500")


def create_app() -> Sanic:
    boot()
    app = Sanic("nestpack")

    async def _dispatch(request, path: str = ""):
        full = "/" + (path or "").lstrip("/")
        if request.args:
            q = urlencode({k: v[0] if isinstance(v, list) else v for k, v in request.args.items()})
            if q:
                full += "?" + q
        body = None
        if request.method == "POST":
            try:
                body = request.json or {}
            except Exception:
                body = {}
        cookies = {}
        for k, v in request.cookies.items():
            cookies[k] = v[0] if isinstance(v, (list, tuple)) else v
        headers = {k: v for k, v in request.headers.items()}
        st, b, ct, set_c, del_c, redir = handle(request.method, full, body, cookies, headers)
        if redir:
            return response.redirect(redir)
        resp = response.raw(b, status=st, content_type=ct)
        if set_c:
            resp.add_cookie(
                set_c[0],
                set_c[1],
                httponly=True,
                path="/",
                max_age=12 * 3600,
                secure=False,
                samesite="Lax",
            )
        if del_c:
            resp.delete_cookie(del_c, path="/")
        return resp

    app.add_route(_dispatch, "/", methods=["GET", "POST"], name="root")
    app.add_route(_dispatch, "/<path:path>", methods=["GET", "POST"], name="path")
    return app


def main() -> None:
    app = create_app()
    app.run(host="0.0.0.0", port=PORT, access_log=False, single_process=True)


if __name__ == "__main__":
    main()
