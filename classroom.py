"""Classroom operations shared by the server and local preview."""
import hashlib
import re
import secrets


def require(condition, message):
    if not condition:
        raise ValueError(message)


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS history(
        id INTEGER PRIMARY KEY, uid INTEGER, day TEXT, task INTEGER, kind TEXT,
        title TEXT, note TEXT, url TEXT, action TEXT, stamp INTEGER DEFAULT (unixepoch()));
    CREATE INDEX IF NOT EXISTS history_day ON history(uid,day);
    CREATE INDEX IF NOT EXISTS tasks_day ON tasks(uid,day);
    CREATE TABLE IF NOT EXISTS tickets(
        purpose TEXT, num TEXT, uid INTEGER, name TEXT, cohort TEXT,
        code TEXT, expires INTEGER, PRIMARY KEY(purpose,num));
    CREATE TABLE IF NOT EXISTS cohorts(uid INTEGER PRIMARY KEY, label TEXT);
    CREATE TABLE IF NOT EXISTS failures(scope TEXT PRIMARY KEY, count INTEGER, expires INTEGER);
    CREATE TABLE IF NOT EXISTS devices(
        hash TEXT PRIMARY KEY, agent TEXT, expires INTEGER, seen INTEGER);
    CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY, actor INTEGER, action TEXT, subject INTEGER,
        stamp INTEGER DEFAULT (unixepoch()));
    CREATE TABLE IF NOT EXISTS repairs(task INTEGER PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS requests(
        uid INTEGER, day TEXT, count INTEGER, PRIMARY KEY(uid,day));
    """)


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issue(db, purpose, num, uid, name="", cohort=""):
    db.execute("delete from tickets where expires<=unixepoch()")
    if purpose in ("invite","transfer"):
        require(not db.execute("""select 1 from tickets where num=? and
             purpose in ('invite','transfer') and (purpose<>? or uid<>?)""",(num,purpose,uid)).fetchone(),
             "该学号已用于另一项待完成的注册或迁移，请先核实")
    life = 900 if purpose=="reset" else 7*86400
    code = secrets.token_hex(6)
    db.execute("insert or replace into tickets values(?,?,?,?,?,?,unixepoch()+?)",
               (purpose,num,uid,name,cohort,fingerprint(code),life))
    return code


def redeem(db, purpose, num, uid, code):
    row=db.execute("""select * from tickets where purpose=? and num=? and uid=?
                     and expires>unixepoch() and code=?""",
                   (purpose,num,uid,fingerprint(code.strip()))).fetchone()
    require(row,"验证码无效或已过期，请核对学号和教师发放的代码")
    db.execute("delete from tickets where purpose=? and num=?",(purpose,num))
    return row


def event(db, actor, action, subject):
    db.execute("insert into events(actor,action,subject) values(?,?,?)",(actor,action,subject))


def login_check(db, scope, valid):
    row=db.execute("select count from failures where scope=? and expires>unixepoch()",(scope,)).fetchone()
    count=row[0] if row else 0
    require(count<5,"尝试次数过多，请在 15 分钟后重试")
    if valid:
        db.execute("delete from failures where scope=?",(scope,))
        return
    db.execute("insert or replace into failures values(?,?,unixepoch()+900)",(scope,count+1))
    db.commit()
    raise ValueError("尝试次数过多，请在 15 分钟后重试" if count==4 else "登录信息有误")


def change_task(db, actor, uid, day, action, fields):
    undo=action=="undo"
    require((actor==uid if undo else actor==0),"无权变更此练习")
    row=db.execute("""select t.*,l.task as submitted,l.note,l.url from tasks t
        left join logs l on l.task=t.id where t.id=? and t.uid=? and t.day=?""",
        (fields["task"],uid,day)).fetchone()
    require(row,"练习已变更，请刷新")
    done=row["submitted"] is not None
    require(undo and done or not undo and done==(fields.get("submitted")=="1"),
            "打卡状态已经变化，请刷新后再操作")
    title=fields.get("title","").strip()
    if action=="revise":
        require(0<len(title)<=1000 and title!=row["title"],"请填写与原来不同的练习要求")
        require(not db.execute("select 1 from tasks where uid=? and day=? and kind=? and title=?",
                              (uid,day,row["kind"],title)).fetchone(),"已有相同练习")
    label={"revise":"已修改","withdraw-task":"已撤回","undo":"已撤销打卡"}[action]
    db.execute("""insert into history(uid,day,task,kind,title,note,url,action)
        values(?,?,?,?,?,?,?,?)""",(uid,day,row["id"],row["kind"],row["title"],row["note"],row["url"],label))
    db.execute("delete from repairs where task=?",(row["id"],))
    db.execute("delete from logs where task=?",(row["id"],))
    if not undo:
        # Keep IDs unique even when the last active task is withdrawn.
        if action=="revise":
            add_task(db,uid,day,row["kind"],title)
        db.execute("delete from tasks where id=?",(row["id"],))
    event(db,actor,label,uid)


def add_task(db,uid,day,kind,title):
    db.execute("""insert into tasks(id,uid,day,kind,title)
        select max(coalesce((select max(id) from tasks),0),
                   coalesce((select max(task) from history),0))+1,?,?,?,?
        where not exists(select 1 from tasks where uid=? and day=? and kind=? and title=?)""",
        (uid,day,kind,title)*2)


def clean(text, person):
    text=re.sub(r"(?i)(?:https?://|www\.)[^\s，。；]+","[链接]",text)
    if person:
        for key in ("num","name"):
            value=person[key]
            if value:
                text=re.sub(r"(?<![0-9A-Za-z])"+re.escape(value)+r"(?![0-9A-Za-z])" if key=="num"
                            else re.escape(value),"[已隐藏]",text)
    return re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)","[电话]",text)


def reserve(db,uid,day):
    db.execute("begin immediate")
    total=db.execute("select coalesce(sum(count),0) from requests where day=?",(day,)).fetchone()[0]
    require(total<500,"今日全班 AI 请求已达上限，请明天再试")
    updated=db.execute("""insert into requests values(?,?,1) on conflict(uid,day)
                          do update set count=count+1 where count<20""",(uid,day))
    require(updated.rowcount,"今日 AI 请求已达 20 次，请明天再试")
    db.commit()
