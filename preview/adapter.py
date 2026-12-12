"""Adapt the classroom HTTP handler to an isolated, browser-local preview."""
import io
from urllib.parse import parse_qs

import app


class PreviewRequest(app.Page):
    demo_chat = True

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
    # Public demo shortcuts are confined to the browser-local preview adapter.
    if method == "POST" and path == "/login":
        values = parse_qs(fields)
        teacher = values.get("role") == ["teacher"]
        demo = values.get("password") == ["1234"] and (teacher or values.get("num") == ["001"])
        if demo:
            with app.sqlite3.connect(app.DB) as db:
                uid = 0
                if not teacher:
                    db.execute("create table if not exists preview_student(uid integer primary key)")
                    row = db.execute("select uid from preview_student").fetchone()
                    if row:
                        uid = row[0]
                    else:
                        number = "001"
                        if db.execute("select 1 from users where num=?", (number,)).fetchone():
                            number = "DEMO-" + app.secrets.token_hex(6)
                        uid = db.execute("insert into users(num,name) values(?,?)", (number,"体验学生")).lastrowid
                        db.execute("insert into preview_student values(?)", (uid,))
                session = app.secrets.token_urlsafe(32)
                db.execute("insert into sessions values(?,?,unixepoch()+43200)", (session, uid))
            path, method, fields = "/", "GET", ""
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
