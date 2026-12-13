"""Adapt the classroom HTTP handler to an isolated, browser-local preview."""
import io
from contextlib import closing
from urllib.parse import parse_qs, urlencode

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


def demo_students(db):
    students = {}
    db.execute("create table if not exists preview_student(uid integer primary key)")
    db.execute("create table if not exists preview_peer(uid integer primary key)")
    for login, name, table in [("001","体验学生","preview_student"), ("002","体验同学","preview_peer")]:
        row = db.execute(f"select uid from {table}").fetchone()
        if row:
            student = row[0]
        else:
            free = not db.execute("select 1 from users where num=?", (login,)).fetchone()
            actual = login if free else "DEMO-" + app.secrets.token_hex(6)
            student = db.execute("insert into users(num,name) values(?,?)",(actual,name)).lastrowid
            db.execute(f"insert into {table} values(?)",(student,))
        students[login] = student
    return students


def render(path, method, fields, session):
    # Public demo shortcuts are confined to the browser-local preview adapter.
    values = parse_qs(fields) if method=="POST" else {}
    teacher = values.get("role") == ["teacher"]
    if method == "POST" and (path=="/change-code" or
                             (path=="/login" and teacher and values.get("password")==["1234"])):
        # Existing demo sessions can predate the stored teacher credential.
        with closing(app.sqlite3.connect(app.DB)) as db, db:
            if db.execute("select 1 from users where id=0 and pass is null").fetchone():
                db.execute("update users set pass=? where id=0 and pass is null",(app.digest("1234"),))
    if method == "POST" and path == "/login":
        number = values.get("num", [""])[0]
        if values.get("password") == ["12345678"] and not teacher and number in ("001", "002"):
            with closing(app.sqlite3.connect(app.DB)) as db, db:
                uid = demo_students(db)[number]
                actual, stored = db.execute("select num,pass from users where id=?",(uid,)).fetchone()
                if not stored or app.verify("1234",stored):
                    db.execute("update users set pass=? where id=?",(app.digest("12345678"),uid))
                fields = urlencode({"num":actual,"password":"12345678"})
    for _ in range(4):
        request = PreviewRequest(path, fields, session)
        request.handle_page(method == "POST")
        if request.status != 303:
            return app.json.dumps({"status": request.status, "html": request.wfile.getvalue().decode(), "session": session, "path": path})
        if teacher and path in ("/login","/recover"):
            with closing(app.sqlite3.connect(app.DB)) as db, db:
                demo_students(db)
        cookie = request.response_headers.get("Set-Cookie")
        if cookie:
            session = cookie.split(";", 1)[0].split("=", 1)[1]
        path = request.response_headers["Location"]
        method, fields = "GET", ""
    raise RuntimeError("重定向次数异常")
