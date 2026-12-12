"""Adapt the classroom HTTP handler to an isolated, browser-local preview."""
import io
from pathlib import Path

import app


class PreviewRequest(app.Page):
    def __init__(self, path, data, session):
        self.path = path
        self.rfile = io.BytesIO(data.encode())
        self.wfile = io.BytesIO()
        self.headers = {"Content-Length": str(len(self.rfile.getvalue())),
                        "Cookie": "session=" + session}
        self.response_headers = {}

    def send_response(self, status, message=None):
        self.status = status

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass


def render(path, method, fields, session):
    for _ in range(4):
        request = PreviewRequest(path, fields, session)
        request.handle_page(method == "POST")
        if request.status != 303:
            return app.json.dumps({"html": request.wfile.getvalue().decode(), "session": session, "path": path})
        cookie = request.response_headers.get("Set-Cookie")
        if cookie:
            session = cookie.split(";", 1)[0].split("=", 1)[1]
        path = request.response_headers["Location"]
        method, fields = "GET", ""
    raise RuntimeError("重定向次数异常")
