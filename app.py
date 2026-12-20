"""本地声乐课试点。运行 python app.py，教师首次设置凭据见终端。"""
import classroom as room
import base64
import calendar
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import urllib.error
import urllib.request
from getpass import getpass
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("VOCAL_DATA", ROOT / "data"))
DATA.mkdir(exist_ok=True)
DB = DATA / "class.sqlite"
DIMS = "气息支持 腔体打开 咬字发音（辅音、元音） 高音发声技术 换声点发声技术 作品风格处理 歌词内容理解表达 舞台表现及表达".split()
STATES = ("未完成", "完成", "执行不到位")
BEIJING = dt.timezone(dt.timedelta(hours=8))

def grant_deadline(fields):
    today = dt.datetime.now(BEIJING).date()
    duration = fields.get("duration", "7")
    if duration == "custom":
        last = dt.date.fromisoformat(fields.get("until", ""))
        check(today <= last < dt.date.max, "截止日期不能早于今天，请重新选择")
    else:
        check(duration in ("1", "7", "30"), "请重新选择授权期限")
        last = today + dt.timedelta(days=int(duration)-1)
    return int(dt.datetime.combine(last+dt.timedelta(days=1), dt.time(), BEIJING).timestamp())

def expiry_label(expires):
    if expires is None:
        return "长期有效"
    return dt.datetime.fromtimestamp(expires-1, BEIJING).strftime("有效至 %Y-%m-%d")

TYPES = "练声 无声练习 读谱视唱 歌词朗诵 打节奏读词 台词正音训练（朗诵） 其他".split()
def digest(value, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.scrypt(value.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()

def verify(value, stored):
    return bool(stored) and hmac.compare_digest(digest(value, stored.split(":")[0]), stored)

def check(ok, why):
    if not ok:
        raise ValueError(why)

def setup():
    with sqlite3.connect(DB) as d:
        d.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, num TEXT UNIQUE, name TEXT, pass TEXT, recovery TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER, expires INTEGER);
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,uid INTEGER,day TEXT,kind TEXT,title TEXT);
        CREATE TABLE IF NOT EXISTS logs(task INTEGER PRIMARY KEY,note TEXT,url TEXT);
        CREATE TABLE IF NOT EXISTS ratings(uid INTEGER,day TEXT,kind TEXT,note TEXT,PRIMARY KEY(uid,day,kind));
        CREATE TABLE IF NOT EXISTS extra(uid INTEGER,day TEXT,note TEXT,url TEXT,PRIMARY KEY(uid,day));
        CREATE TABLE IF NOT EXISTS grants(owner INTEGER,viewer INTEGER,state TEXT,PRIMARY KEY(owner,viewer));
        CREATE TABLE IF NOT EXISTS chat_turns(id INTEGER PRIMARY KEY,owner INTEGER,student INTEGER,day TEXT,mode TEXT,question TEXT,answer TEXT);
        CREATE INDEX IF NOT EXISTS chat_scope ON chat_turns(owner,student,day,id);
        CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY,title TEXT,body TEXT,url TEXT);
        """)
        d.execute("create table if not exists avatars(uid integer primary key,image text not null)")
        if "expires" not in {r[1] for r in d.execute("pragma table_info(grants)")}:
            d.execute("alter table grants add column expires integer")
        if "status" not in {r[1] for r in d.execute("pragma table_info(ratings)")}:
            d.execute("alter table ratings add column status text")
        room.install(d)
        if not d.execute("select 1 from users where id=0").fetchone():
            code = secrets.token_urlsafe(24)
            d.execute("insert into users values(0,NULL,'教师',NULL,?)",(digest(code),))
            keyfile = DATA / "teacher-recovery.txt"
            keyfile.write_text(code, encoding="utf8")
            print("教师首次设置及找回凭据已保存于", keyfile, flush=True)

def e(x):
    return escape(str(x), quote=True)

FEEDBACK = '<a class="feedback-link" href="https://my.feishu.cn/wiki/Kfiqws7Vwi8DeskB0noctp83ncd?from=from_copylink" target="_blank" rel="noopener noreferrer">问题反馈 ↗</a>'

def credential(label,teacher=False,name="password"):
    rules = 'inputmode="numeric" pattern="[0-9]{4}" minlength="4" maxlength="4"' if teacher else 'minlength="8"'
    hint = "4 位数字" if teacher else "至少 8 个字符"
    return f'<label>{label}（{hint}）<input name="{name}" type="password" {rules} required></label>'

def field(label,name,typ="text",val="",required=True):
    return f'<label>{e(label)}<input name="{name}" type="{typ}" value="{e(val)}" {"required" if required else ""}></label>'

def form(action,body,button,hidden=None):
    h="".join(f'<input type="hidden" name="{k}" value="{e(v)}">' for k,v in (hidden or {}).items())
    return f'<form method="post" action="/{action}">{h}{body}<button>{button}</button></form>'

def select(label,name,items):
    return f'<label>{label}<select name="{name}">'+''.join(f'<option>{e(i)}</option>' for i in items)+'</select></label>'

def card(title,body):
    return f'<section><h2>{title}</h2>{body}</section>'

def details(title,body):
    return f'<details><summary>{title}</summary>{body}</details>'

def media(url):
    return f' <a href="{e(url)}" rel="noreferrer" target="_blank">打开附件 ↗</a>' if url else ''

def safeurl(s):
    check(not s or (urlsplit(s).scheme=="https" and urlsplit(s).hostname),"附件请使用完整 HTTPS 分享链接")
    return s

LINK = re.compile(r"""https://[^\s<>"'，。；、！？【】（）《》]+""",re.I)

def record_text(note,url):
    return "\n".join(part for part in (note,url) if part)

def record_field(note,url):
    value=e(record_text(note,url))
    return f'<label>练习记录<textarea name="note" rows="3" required placeholder="写下练习情况，或直接粘贴飞书链接">{value}</textarea></label>'

def inline_links(value):
    parts=[]
    start=0
    for match in LINK.finditer(value):
        url=match.group().rstrip(".,;!?)")
        try:
            host=urlsplit(url).hostname
        except ValueError:
            continue
        if not host:
            continue
        label="打开飞书" if host=="feishu.cn" or host.endswith(".feishu.cn") else host
        parts.append(e(value[start:match.start()]))
        parts.append(f'<a href="{e(url)}" rel="noreferrer" target="_blank">{e(label)}&nbsp;↗</a>')
        start=match.start()+len(url)
    parts.append(e(value[start:]))
    return "".join(parts).replace("\n","<br>")

def avatar(name,image,uid,lazy=False):
    content=f'<img src="data:image/jpeg;base64,{e(image)}" alt="">' if image else e(name.strip()[-2:])
    if image and lazy:
        version=room.fingerprint(image)[:16]
        content=f'<img loading="lazy" decoding="async" src="/photo?uid={uid}&amp;v={version}" alt="">'
    tone=f' data-tone="{uid % 6}"' if not image else ""
    return f'<span class="avatar"{tone} aria-hidden="true">{content}</span>'

def contact_line(person,status,show_number=False,lazy=False):
    photo=avatar(person["name"],person["image"],person["id"],lazy)
    number=person["num"] or ""
    suffix=f' · 尾号 {e(number[-3:])}' if len(number)>3 else ""
    if show_number and number:
        suffix=f' · {e(number)}'
    return f'<div class="contact-line">{photo}<strong>{e(person["name"])}</strong><small>{e(status)}{suffix}</small></div>'

def mobile_nav(d,uid,active,assistant="/assistant",detail=False):
    pending=d.execute("select count(*) from grants where owner=? and state='pending'",(uid,)).fetchone()[0]
    items=[("home","首页","/"),("contacts","通讯录","/contacts"),
           ("assistant","AI 助教",assistant),("library","知识库",None),("profile","我的","/profile")]
    markup=f'<nav class="dock" aria-label="主导航" data-account="{uid}" data-active="{active}"'
    markup+=(' data-detail' if detail else '')+'>'
    for key,label,url in items:
        attrs=f'href="{e(url)}"' if url else 'role="link" tabindex="0" aria-label="知识库"'
        if key==active:
            attrs+=' aria-current="page"'
        badge=f'<b class="badge" aria-label="{pending} 条待处理申请">{pending}</b>' if pending and key=="contacts" else ""
        markup+=f'<a data-tab="{key}" {attrs}><i aria-hidden="true"></i><span>{label}</span>{badge}</a>'
    return markup+'</nav>'

def lesson_calendar(target, day, panel, month, marked):
    selected=dt.date.fromisoformat(day)
    first=dt.date.fromisoformat(month+"-01") if month else selected.replace(day=1)
    def link(**params):
        return "/?"+e(urlencode({"uid":target,"panel":panel,"day":day,**params}))
    previous=(first-dt.timedelta(days=1)).replace(day=1) if first.year>1 or first.month>1 else first
    last=first.replace(day=calendar.monthrange(first.year,first.month)[1])
    following=last+dt.timedelta(days=1) if last<dt.date.max else first
    nav=f'<nav><a aria-label="上个月" href="{link(month=previous.isoformat()[:7])}">‹</a><strong>{first.year} 年 {first.month} 月</strong><a aria-label="下个月" href="{link(month=following.isoformat()[:7])}">›</a></nav>'
    cells="".join(f'<span>{w}</span>' for w in "一二三四五六日")
    cells+='<i></i>'*first.weekday()
    for number in range(1,last.day+1):
        date=first.replace(day=number).isoformat()
        flag="有记录" if date in marked else "暂无记录"
        current=' aria-current="date"' if date==day else ""
        cells+=f'<a data-mark="{flag}" aria-label="{date} {flag}"{current} href="{link(day=date)}">{number}</a>'
    return f'<details class="calendar" {"open" if month else ""}><summary>学习日期　<strong>{e(day)}</strong></summary>{nav}<div class="month-grid">{cells}</div><small>圆点表示当天有学习记录</small></details>'

class Page(BaseHTTPRequestHandler):
    def html(self,body,status=200):
        data=('''<!doctype html><html lang="zh-CN"><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><title>声乐课 · 学习手记</title><link rel=stylesheet href="/style.css"><script defer src="/lesson-ui.js"></script><header><a href="/"><i class="mark" aria-hidden="true"></i>声乐课</a><a class="library-link" role="link" tabindex="0">知识库</a>'''+FEEDBACK+'''</header><main>'''+body+'</main></html>').encode()
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    demo_chat=False
    browser_key=""

    def go(self,to,cookie=None):
        self.send_response(303)
        flags="; Path=/; HttpOnly; SameSite=Strict"+("; Secure" if os.getenv("VOCAL_HTTPS")=="1" else "")
        if self.browser_key:
            self.send_header("Set-Cookie",f"teacher_device={self.browser_key}; Max-Age=2592000"+flags)
        if cookie:
            self.send_header("Set-Cookie",f"session={cookie}"+flags)
        self.send_header("Location",to)
        self.end_headers()

    def do_GET(self): self.handle_page(False)
    def do_POST(self): self.handle_page(True)

    def handle_page(self,post):
        path=urlsplit(self.path)
        assets = {"/lesson-ui.js":"application/javascript","/style.css":"text/css; charset=utf-8", "/concert.webp":"image/webp", "/scenes.webp":"image/webp", "/score.ttf":"font/ttf"}
        if path.path in assets:
            self.send_response(200)
            self.send_header("Content-Type",assets[path.path])
            self.end_headers()
            self.wfile.write((ROOT/path.path[1:]).read_bytes())
            return
        d=sqlite3.connect(DB)
        d.row_factory=sqlite3.Row
        try:
            cookies=SimpleCookie(self.headers.get("Cookie",""))
            self.device=cookies["teacher_device"].value if "teacher_device" in cookies else ""
            token=cookies["session"].value if "session" in cookies else ""
            row=d.execute("select u.* from users u join sessions s on u.id=s.uid where token=? and expires>unixepoch()",(token,)).fetchone()
            if post:
                origin=self.headers.get("Origin")
                check(not origin or urlsplit(origin).netloc==self.headers.get("Host"),"来源无效")
                size=int(self.headers.get("Content-Length",0))
                check(0<=size<=64000 and (size or path.path=="/logout"),"表单过长或为空")
                p=dict(parse_qsl(self.rfile.read(size).decode(),keep_blank_values=True))
                self.change(d,row,path.path[1:],p,token)
            else:
                self.view(d,row,path.path,dict(parse_qsl(path.query)))
        except (ValueError,KeyError,sqlite3.IntegrityError) as ex:
            msg="学号已被使用，请核对" if isinstance(ex,sqlite3.IntegrityError) else str(ex)
            self.html(card("操作未完成",f'<p>{e(msg)}</p><a href="/">返回首页</a>'),400)
        finally: d.close()

    def change(self,d,user,act,p,token):
        num=p.get("num","").strip()
        pw=p.get("password","")
        teacher=act=="change-code" or (act in ("login","recover") and p.get("role")=="teacher")
        if teacher:
            check(re.fullmatch(r"[0-9]{4}",pw),"教师授权码须为 4 位数字")
        elif act in ("register","login","recover","migrate"):
            check(len(pw)>=8,"学生密码至少需要 8 个字符")
        if act=="register":
            check(num and len(num)<=40 and p["name"].strip(),"请填写姓名和学号")
            d.execute("begin immediate")
            ticket=room.redeem(d,"invite",num,0,p.get("activation",""))
            check(ticket["name"]==p["name"].strip(),"请填写教师登记的姓名")
            recovery=secrets.token_urlsafe(16)
            d.execute("insert into users(num,name,pass,recovery) values(?,?,?,?)",(num,p["name"].strip(),digest(pw),digest(recovery)))
            d.execute("insert into cohorts values(last_insert_rowid(),?)",(ticket["cohort"],))
            d.commit()
            return self.html(card("保存你的找回码",f'<p>忘记密码时使用，请单独保存。</p><code>{recovery}</code><p><a href="/student">去登录</a></p>'))
        if act in ("login","recover","change-code"):
            # Serialize credential verification and session creation with code changes.
            d.execute("begin immediate")
            target=d.execute("select * from users where id=0" if teacher else "select * from users where num=?",() if teacher else (num,)).fetchone()
            if act=="login":
                check(target,"登录信息有误")
            if act in ("recover","change-code"):
                if act=="change-code":
                    check(user and user["id"]==0 and d.execute(
                        "select 1 from sessions where token=? and uid=0 and expires>unixepoch()",(token,)
                    ).fetchone(),"请先登录教师端")
                    check(verify(p["current"],target["pass"]),"当前授权码不正确")
                    check(pw==p["confirm"] and pw!=p["current"],"两次输入的新授权码须一致，并且与当前授权码不同")
                else:
                    check(target,"找回码或学号有误")
                    if not verify(p["key"],target["recovery"]):
                        check(not teacher,"教师恢复码有误")
                        room.redeem(d,"reset",num,target["id"],p["key"])
                    if not teacher:
                        d.execute("delete from tickets where uid=? and purpose='reset'",(target["id"],))
                    if teacher and p.get("intent")=="setup":
                        check(not target["pass"],"已设置授权码，请使用找回授权码入口")
                d.execute("update users set pass=? where id=?",(digest(pw),target["id"]))
                d.execute("delete from sessions where uid=?",(target["id"],))
                if teacher:
                    d.execute("delete from devices")
                room.event(d,target["id"],"重设登录凭据",target["id"])
            else:
                if teacher and not self.demo_chat:
                    trusted=d.execute("select 1 from devices where hash=? and expires>unixepoch()",
                                      (room.fingerprint(self.device),)).fetchone()
                    check(trusted or verify(p.get("device_key",""),target["recovery"]),
                          "新设备请展开验证栏，输入教师恢复码")
                room.login_check(d,"teacher" if teacher else "student:"+num, target and verify(pw,target["pass"]))
            if teacher:
                d.execute("delete from failures where scope='teacher'")
                if not self.demo_chat:
                    self.browser_key=secrets.token_urlsafe(32)
                    d.execute("delete from devices where hash=? or expires<=unixepoch()",(room.fingerprint(self.device),))
                    d.execute("insert into devices values(?,?,unixepoch()+2592000,unixepoch())",
                              (room.fingerprint(self.browser_key),self.headers.get("User-Agent","")[:160]))
                room.event(d,0,"教师登录",0)
            else:
                d.execute("delete from failures where scope=?",("student:"+num,))
            d.execute("delete from sessions where expires<=unixepoch() or token=?",(token,))
            key=secrets.token_urlsafe(32)
            d.execute("insert into sessions values(?,?,unixepoch()+43200)",(key,target["id"]))
            d.commit()
            return self.go("/profile?updated=code" if act=="change-code" else "/",key)
        check(user is not None,"请先登录")
        uid=user["id"]
        if act not in ("ai","doc"):
            d.execute("begin immediate")
            check(d.execute("select 1 from sessions where uid=? and token=? and expires>unixepoch()",(uid,token)).fetchone(),"请重新登录")
        if act in ("invite","reset","transfer","cohort","revoke-devices"):
            check(uid==0,"仅限教师")
            if act=="revoke-devices":
                d.execute("delete from sessions where uid=0 and token<>?",(token,))
                d.execute("delete from devices where hash<>?",(room.fingerprint(self.device),))
                room.event(d,0,"退出其他设备",0)
                d.commit()
                return self.go("/profile")
            if act=="invite":
                lines=[line.split() for line in p["names"].splitlines() if line.strip()]
                check(1<=len(lines)<=100,"每次可导入 1 至 100 名学生")
                codes=[]
                seen=set()
                for line in lines:
                    check(len(line) in (2,3) and all(len(v)<=40 for v in line),"每行填写学号、姓名和可选分组，用空格分隔")
                    number,name=line[:2]
                    check(number not in seen and not d.execute("select 1 from users where num=?",(number,)).fetchone(),"学号重复或已注册："+number)
                    seen.add(number)
                    code=room.issue(d,act,number,0,name,line[2] if len(line)>2 else "")
                    codes.append(f'<p>{e(number)} · {e(name)}　<code>{code}</code></p>')
                room.event(d,0,"生成学生激活码",0)
                title="学生激活码 · 7 天有效"
                msg="".join(codes)
            else:
                student=d.execute("select * from users where id=? and id>0",(p["uid"],)).fetchone()
                check(student,"学生不存在")
                sid=student["id"]
                if act=="cohort":
                    label=p["label"].strip()
                    check(len(label)<=40,"分组名称过长")
                    d.execute("insert or replace into cohorts values(?,?)",(sid,label))
                    d.commit()
                    return self.go("/?uid="+str(sid))
                if act=="reset":
                    num=student["num"]
                else:
                    check(0<len(num)<=40 and not d.execute("select 1 from users where num=?",(num,)).fetchone(),"新学号不可用")
                    d.execute("delete from tickets where purpose='transfer' and uid=?",(sid,))
                title="密码重置码 · 15 分钟有效" if act=="reset" else "迁移码 · 7 天有效"
                code=room.issue(d,act,num,sid)
                msg=f'<p>{e(student["name"])} · {e(num)}　<code>{code}</code></p>'
                room.event(d,0,"生成"+title.split(" ")[0],sid)
            d.commit()
            return self.html(card(title,msg+'<small>仅显示一次。请核验身份后分别私发，重新生成会使旧码失效。</small><p><a href="/">返回我的学生</a></p>'))
        if act=="logout":
            d.execute("delete from sessions where token=?",(token,))
        elif act=="profile":
            name=p.get("name","").strip()
            check(0<len(name)<=40,"姓名须为 1 至 40 个字符")
            d.execute("update users set name=? where id=?",(name,uid))
        elif act=="avatar":
            image=p.get("image","")
            if image:
                data=base64.b64decode(image,validate=True)
                check(len(data)<=32000 and data.startswith(bytes.fromhex("ffd8ff")) and data.endswith(bytes.fromhex("ffd9")),"请选择有效照片")
                d.execute("insert or replace into avatars values(?,?)",(uid,image))
            else: d.execute("delete from avatars where uid=?",(uid,))
        elif act=="migrate":
            current=d.execute("select pass from users where id=?",(uid,)).fetchone()
            check(uid and verify(pw,current["pass"]) and num and len(num)<=40,"请核对密码及新学号")
            room.redeem(d,"transfer",num,uid,p.get("activation",""))
            d.execute("delete from tickets where uid=? or num=?",(uid,num))
            d.execute("delete from failures where scope=?",("student:"+num,))
            d.execute("delete from sessions where uid=? and token<>?",(uid,token))
            room.event(d,uid,"学号迁移",uid)
            d.execute("update users set num=? where id=?",(num,uid))
        elif act=="request":
            owner=(d.execute("select id from users where id=?",(p["owner"],)) if "owner" in p
                   else d.execute("select id from users where num=?",(num,))).fetchone()
            check(uid and owner and owner[0] not in (0,uid),"请选择其他同学")
            d.execute("""insert into grants(owner,viewer,state) values(?,?,'pending')
                         on conflict(owner,viewer) do update set state='pending',expires=null
                         where state='allowed' and expires<=unixepoch()""",(owner[0],uid))
        elif act=="withdraw":
            d.execute("delete from grants where viewer=? and owner=? and state='pending'",(uid,p["owner"]))
        elif act=="grant":
            check(uid and p["decision"] in ("yes","no","edit"),"无效的授权操作")
            if p["decision"]=="no":
                d.execute("delete from grants where owner=? and viewer=?",(uid,p["viewer"]))
            else:
                state="pending" if p["decision"]=="yes" else "allowed"
                changed=d.execute("""update grants set state='allowed',expires=?
                    where owner=? and viewer=? and state=? and (expires is null or expires>unixepoch())""",
                    (grant_deadline(p),uid,p["viewer"],state))
                check(changed.rowcount,"这条申请或授权已失效，请刷新通讯录")
        elif act in ("doc","ai"):
            target=int(p.get("uid",uid))
            day=dt.date.fromisoformat(p.get("day",dt.datetime.now(BEIJING).date().isoformat())).isoformat()
            check(uid==0 or uid==target,"无权使用该学生的学习记录")
            if target:
                check(d.execute("select 1 from users where id=?",(target,)).fetchone(),"学生不存在")
            if act=="ai":
                return self.ai(d,uid,target,day,p)
            check(uid==0,"仅教师可维护资料")
            d.execute("insert into docs(title,body,url) values(?,?,?)",(p["title"],p["body"],safeurl(p["url"])))
            d.commit()
            return self.go("/assistant?"+urlencode({"uid":target,"day":day}))
        else:
            target=int(p.get("uid",uid))
            day=dt.date.fromisoformat(p["day"]).isoformat()
            check(d.execute("select 1 from users where id=? and id>0",(target,)).fetchone(),"学生不存在")
            check(uid==0 or uid==target,"无权修改此空间")
            if act in ("revise","withdraw-task","undo"):
                room.change_task(d,uid,target,day,act,p)
            elif act=="task":
                check(uid==0 and p["kind"] in TYPES and p["title"].strip(),"请填写练习内容")
                room.add_task(d,target,day,p["kind"],p["title"])
            elif act=="mark-lesson":
                check(uid==0,"仅教师可标记评价")
                changes=json.loads(p["changes"])
                check(isinstance(changes,list) and len(changes)<=500,"标记数据无效")
                for item in changes:
                    check(isinstance(item,dict),"标记数据无效")
                    kind=item.get("name")
                    check(isinstance(kind,str) and 0<len(kind.strip())<=60,"标签名称须为 1–60 字")
                    kind=kind.strip()
                    if item.get("remove") is True:
                        d.execute("delete from ratings where uid=? and day=? and kind=?",(target,day,kind))
                        continue
                    status,note=item.get("status"),item.get("note","")
                    check(status in STATES and isinstance(note,str),"请选择有效档位")
                    d.execute("insert or replace into ratings(uid,day,kind,status,note) values(?,?,?,?,?)",(target,day,kind,status,note))
            elif act=="assign-practice":
                check(uid==0,"仅教师可布置练习")
                selected=[key[5:] for key in p if key.startswith("pick_")]
                check(0<len(selected)<=150,"请至少选一项练习，单次最多 150 项")
                recipients={target}|{int(k[5:]) for k in p if k.startswith("also_")}
                check(len(recipients)<=100 and all(d.execute("select 1 from users where id=? and id>0",(sid,)).fetchone() for sid in recipients),"请核对接收学生")
                for index in selected:
                    kind=p.get("kind_"+index,"").strip()
                    title=p.get("title_"+index,"").strip() or kind
                    check(0<len(kind)<=60 and len(title)<=1000,"请核对练习名称和要求")
                    for sid in recipients:
                        room.add_task(d,sid,day,kind,title)
                for sid in recipients:
                    room.event(d,uid,"布置练习",sid)
            elif act=="repair":
                check(uid==0,"仅教师可要求更新附件")
                item=d.execute("select note,url from tasks join logs on task=id where uid=? and day=? and id=?",(target,day,p["task"])).fetchone()
                check(item and LINK.search(record_text(*item)),"未找到已提交的附件链接")
                d.execute("insert or ignore into repairs values(?)",(p["task"],))
                room.event(d,uid,"请求更新附件",target)
            elif act=="complete-task":
                check(uid==target,"仅本人可打卡")
                check(d.execute("select 1 from tasks where id=? and uid=? and day=?",(p["task"],uid,day)).fetchone(),"练习与日期不匹配")
                d.execute("insert or ignore into logs(task,note,url) values(?,'','')",(p["task"],))
            elif act in ("rating", "remove-rating"):
                check(uid==0,"仅教师可标记评价")
                kind=p.get("custom","").strip() or p.get("kind","").strip()
                check(0<len(kind)<=60,"请选择标签或输入 1–60 字的自定义标签")
                if act=="remove-rating":
                    d.execute("delete from ratings where uid=? and day=? and kind=?",(target,day,kind))
                else:
                    check(p.get("status") in STATES,"请选择评价档位")
                    d.execute("insert or replace into ratings(uid,day,kind,status,note) values(?,?,?,?,?)",
                              (target,day,kind,p["status"],p.get("note","").strip()))
            elif act in ("log","extra"):
                check(uid==target,"仅本人可打卡")
                url=safeurl(p.get("url",""))
                check(url or p["note"].strip(),"请填写练习记录或附件链接")
                if act=="extra":
                    d.execute("insert or replace into extra values(?,?,?,?)",(uid,day,p["note"],url))
                else:
                    check(d.execute("select 1 from tasks where id=? and uid=? and day=?",(p["task"],uid,day)).fetchone(),"练习与日期不匹配")
                    if d.execute("select 1 from repairs where task=?",(p["task"],)).fetchone():
                        check(LINK.search(record_text(p["note"],url)),"请附上可访问的 HTTPS 链接")
                        d.execute("delete from repairs where task=?",(p["task"],))
                    d.execute("insert or replace into logs values(?,?,?)",(p["task"],p["note"],url))
            else: raise ValueError("未知操作")
            if act=="mark-lesson":
                room.event(d,uid,"课堂评价",target)
            d.commit()
            panel = {"mark-lesson":"review","task":"practice","rating":"review","remove-rating":"review","log":"practice","extra":"practice"}.get(act,"practice")
            return self.go("/?"+urlencode({"uid":target,"day":day,"panel":panel,"saved":act}))
        d.commit()
        if act in ("profile","avatar","migrate"):
            return self.go("/profile")
        if act=="grant":
            return self.go("/contacts?tab=access")
        if act in ("request","withdraw"):
            return self.go("/contacts")
        self.go("/")

    def assistant_page(self,d,uid,target,day,question="",error=""):
        sources=["飞书知识库"]
        if target:
            sources.append("月度总结")
        values={"uid":target,"day":day}
        person=d.execute("select name from users where id=?",(target,)).fetchone()
        check(person is not None,"学生不存在")
        back="/?"+urlencode(values)
        history=d.execute("select mode,question,answer from (select * from chat_turns where owner=? and student=? and day=? order by id desc limit 30) order by id",(uid,target,day)).fetchall()
        body=f'<div class="chat" data-account="{uid}"><div class="chat-bar"><a href="{e(back)}">‹ 学习空间</a><strong>AI 助教</strong></div>'
        if target: body+=f'<p class="chat-context">{e(person[0])} · {e(day)}</p>'
        elif uid==0: body+='<p class="chat-context">从学生详情进入助教，可生成该生的月度总结。</p>'
        body+='<div class="conversation" aria-label="对话记录">'
        if not history: body+='<div class="chat-welcome"><span aria-hidden="true">✳</span><h1>今天想练什么？</h1></div>'
        for turn in history:
            label={"课程问答":"@飞书知识库","通用对话":"通用问答","个人周报":"个人周报"}.get(turn["mode"],"@"+turn["mode"])
            body+=f'<p class="bubble user">{e(turn["question"])}</p><article class="reply"><small>助教 · {e(label)}</small><p>{e(turn["answer"])}</p></article>'
        body+='</div>'
        if error: body+=f'<p role="status">{e(error)}</p>'
        if getattr(self,"demo_chat",False): body+='<small>本机演示回复 · 尚未连接飞书和 DeepSeek</small>'
        elif not os.environ.get("DEEPSEEK_API_KEY"): body+='<small>当前服务尚未连接 DeepSeek。</small>'
        else: body+='<small>内容由 AI 生成。请勿提交个人隐私，每人每天限 20 次。</small>'
        docs=d.execute("select title,url from docs order by id desc").fetchall()
        if docs:
            body+=details("知识库","".join(f'<p>{e(t)}{media(u)}</p>' for t,u in docs))
        options="".join(f'<button type="button" data-source="{name}">@{name}</button>' for name in sources)
        composer=f"""
          <div class="sources" id="sources" hidden>{options}</div>
          <textarea aria-label="消息" name="question" rows="2" maxlength="4000" placeholder="直接提问，或输入 @ 选择来源">{e(question)}</textarea>
          <div class="source-control">
            <button type="button" data-mention aria-controls="sources" aria-expanded="false" aria-label="选择引用来源">@</button>
            <small data-mode>通用问答</small>
          </div>"""
        body+='<div class="composer">'+form("ai",composer,"发送 ↑",values)+'</div></div>'
        return self.html(body)

    def ai(self,d,uid,target,day,p):
        key=os.environ.get("DEEPSEEK_API_KEY")
        raw=p.get("question","").strip()
        def display(error):
            return self.assistant_page(d,uid,target,day,raw,error)
        check(p.get("mode")!="教师反馈草稿" and not re.search(r"[@＠]教师反馈草稿",raw),"该功能已取消")
        if len(raw)>4000: return display("问题请控制在 4000 字以内")
        mentions=list(re.finditer(r"(?<![a-zA-Z0-9_.])[@＠](飞书知识库|知识库|月度总结)",raw))
        if len(mentions)>1:
            return display("每条消息请选择一个来源。")
        mode="通用对话"
        question=raw
        if mentions:
            hit=mentions[0]
            mode=hit[1] if hit[1] not in ("知识库","飞书知识库") else "课程问答"
            question=(raw[:hit.start()]+" "+raw[hit.end():]).strip()
        if mode=="月度总结" and not target:
            return display("请先从「我的学生」进入一名学生的详情。")
        if mode in ("课程问答","通用对话") and not question:
            return display(error="请输入想问的问题。")
        if not key and not getattr(self,"demo_chat",False): return display(error="当前环境尚未连接 DeepSeek。你的问题已保留。")
        person=d.execute("select name,num from users where id=?",(target,)).fetchone() if target else None
        def clean(value):
            return room.clean(value,person)
        context=""
        if mode=="课程问答":
            docs=d.execute("select title,body,url from docs order by id desc limit 40").fetchall()
            context=json.dumps([list(x) for x in docs],ensure_ascii=False)[:18000]
        elif mode=="月度总结":
            selected=dt.date.fromisoformat(day)
            start=selected.replace(day=1).isoformat()
            end=selected.replace(day=calendar.monthrange(selected.year,selected.month)[1]).isoformat()
            ratings=d.execute("select day,kind,status,note from ratings where uid=? and day between ? and ?",(target,start,end))
            tasks=d.execute("select day,kind,title,logs.task is not null as completed,logs.note from tasks left join logs on tasks.id=logs.task where uid=? and day between ? and ?",(target,start,end))
            extra=d.execute("select day,'其他',note from extra where uid=? and day between ? and ?",(target,start,end))
            ratings_list=list(ratings)
            task_list=list(tasks)
            records=[[row[0],*(clean(v) if isinstance(v,str) else v for v in row[1:])]
                     for row in (*ratings_list,*task_list,*extra)]
            context=json.dumps({"起止日期":[start,end],"评价项数":len(ratings_list),
                                "练习总数":len(task_list),"已打卡":sum(t[3] for t in task_list),
                                "记录":records},ensure_ascii=False)[:24000]
        else: check(mode=="通用对话","未知模式")
        prompt=question or f"总结 {day[:7]} 的学习情况"
        instructions={"通用对话":"根据用户问题直接回答。",
                      "课程问答":"仅依据所给知识库资料，引用来源标题与网址；没有依据时说明。",
                      "月度总结":"仅根据所给月份的记录总结学习表现和练习完成情况，避免虚构听评。"}
        data={"model":os.getenv("DEEPSEEK_MODEL","deepseek-flash"),"messages":[
            {"role":"system","content":"你是声乐课程助教。"+instructions[mode]},
            {"role":"user","content":json.dumps([mode,context,clean(prompt)],ensure_ascii=False)}],"max_tokens":1000}
        recent=d.execute("select question,answer from chat_turns where owner=? and student=? and day=? and mode=? order by id desc limit 6",(uid,target,day,mode)).fetchall()
        turns=[]
        for item in reversed(recent):
            turns.extend([{"role":"user","content":clean(item["question"])},{"role":"assistant","content":clean(item["answer"])}])
        data["messages"][1:1]=turns
        if getattr(self,"demo_chat",False):
            if mode=="课程问答":
                titles=[doc[0] for doc in docs]
                result="知识库已收录："+ "、".join(titles) if titles else "知识库暂无可引用的资料。"
            elif mode=="月度总结":
                days=len({row[0] for row in records})
                result=f"{day[:7]} · 共 {days} 天有学习记录。课堂评价 {len(ratings_list)} 项。"
                result+=f"练习打卡 {sum(t[3] for t in task_list)}/{len(task_list)} 项。" if task_list else "本月暂无布置的练习。"
            else: result="这是对话预览。真实的声乐问答在服务器接入 DeepSeek 后启用。"
        else:
            try:
                room.reserve(d,uid,dt.datetime.now(BEIJING).date().isoformat())
            except ValueError as ex:
                return display(str(ex))
            req=urllib.request.Request("https://api.deepseek.com/chat/completions",data=json.dumps(data).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
            try:
                with urllib.request.urlopen(req,timeout=45) as response:
                    result=json.load(response)["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as ex:
                if ex.code == 402:
                    return display("DeepSeek 账户余额不足，请充值后重试。" if uid==0 else "AI 助教额度不足，请联系教师。")
                return display("AI 服务暂时不可用，请稍后重试。")
            except Exception: return display(error="AI 服务暂时不可用，请稍后重试。")
        d.execute("insert into chat_turns(owner,student,day,mode,question,answer) values(?,?,?,?,?,?)",(uid,target,day,mode,prompt,result))
        d.commit()
        return self.go("/assistant?"+urlencode({"uid":target,"day":day}))
    def profile(self,d,user,q):
        uid=user["id"]
        photo=d.execute("select image from avatars where uid=?",(uid,)).fetchone()
        body='<a href="/">‹ 返回学习空间</a><section class="profile"><h1>个人信息</h1>'
        if not uid and q.get("updated")=="code":
            body+='<p role="status">授权码已更换。其他设备需要重新登录。</p>'
        portrait=avatar(user["name"],photo[0] if photo else None,uid)
        body+=f'<form method="post" action="/avatar" data-avatar><label class="choose-photo">{portrait}更换头像<input type="file" accept="image/*" data-photo></label><span role="status"></span><input type="hidden" name="image"><button disabled>保存头像</button></form>'
        if photo:
            body+=form("avatar","","恢复姓名头像",{"image":""})
        body+=form("profile",field("姓名","name",val=user["name"]),"保存姓名")
        if uid:
            change=field("新学号","num")+field("教师发放的迁移码","activation")+credential("当前密码")
            body+=details("账号迁移 · 更换学号",'<p>用新学号登录，保留原有学习记录和授权关系。新学号须未注册。</p>'+form("migrate",change,"确认迁移"))
            body+=f'<small>当前学号　{e(user["num"])}</small>'
        else:
            fields=(credential("当前授权码",True,"current")+
                    credential("新授权码",True)+
                    credential("确认新授权码",True,"confirm"))
            body+=details("更换教师授权码","<p>保留全部课堂记录，其他设备需使用新授权码登录。</p>"+
                          form("change-code",fields,"确认更换"))
        if uid==0:
            sessions=d.execute("select count(*) from sessions where uid=0 and expires>unixepoch()").fetchone()[0]
            labels=[]
            for device in d.execute("select * from devices where expires>unixepoch() order by seen desc"):
                current="本机" if device["hash"]==room.fingerprint(self.device) else "其他设备"
                stamp=dt.datetime.fromtimestamp(device["seen"],BEIJING).strftime("%m-%d %H:%M")
                labels.append(f'<p>{current} · {stamp}<br><small>{e(device["agent"])}</small></p>')
            body+=details(f"登录管理 · {sessions} 个有效会话","".join(labels)+form("revoke-devices","","退出并移除其他设备",{"confirm":1}))
            logs=d.execute("select action,subject,stamp from events where actor=0 order by id desc limit 20")
            body+=details("最近操作","".join(f'<p>{dt.datetime.fromtimestamp(r[2],BEIJING):%m-%d %H:%M}　{e(r[0])}</p>' for r in logs))
        body+=FEEDBACK+form("logout","","退出登录")
        self.html(body+'</section>'+mobile_nav(d,uid,"profile"))

    def contacts(self,d,uid,q):
        access=uid!=0 and q.get("tab")=="access"
        incoming=d.execute("""select u.id,u.name,u.num,a.image,g.state,g.expires
            from grants g join users u on u.id=g.viewer left join avatars a on a.uid=u.id
            where g.owner=? and (g.expires is null or g.expires>unixepoch())
            order by g.state desc,u.name""",(uid,)).fetchall()
        count=sum(row["state"]=="pending" for row in incoming)
        body='<a href="/">‹ 返回</a><section class="directory"><h1>师生通讯录</h1>'
        if uid:
            body+='<nav class="auth-tabs">'
            for tab,title in [("all","全部成员"),("access",f"授权管理 · {count}" if count else "授权管理")]:
                current=' aria-current="page"' if (tab=="access")==access else ""
                body+=f'<a href="/contacts?tab={tab}"{current}>{title}</a>'
            body+='</nav>'
        if access:
            body+='<p class="scope">同意后，对方可只读查看你所有日期的评价、练习和打卡附件。到期日按北京时间计算，当天结束后失效。</p>'
            today=dt.datetime.now(BEIJING).date().isoformat()
            for person in incoming:
                pending=person["state"]=="pending"
                status="申请查看我的主页" if pending else expiry_label(person["expires"])
                body+='<article class="permission">'+contact_line(person,status)
                duration=f'<label>查看期限<select name="duration"><option value="1">仅今天</option><option value="7" selected>7 天（含今天）</option><option value="30">30 天（含今天）</option><option value="custom">指定截止日期</option></select></label><label>截止日期<input type="date" min="{today}" name="until"></label>'
                action=form("grant",duration,"同意查看" if pending else "保存期限",{"viewer":person["id"],"decision":"yes" if pending else "edit"})
                body+=action if pending else details("修改期限",action)
                body+=form("grant","","拒绝" if pending else "撤销授权",{"viewer":person["id"],"decision":"no"})+'</article>'
            if not incoming:
                body+='<p>暂无待处理的申请或生效中的授权。</p>'
        else:
            people=d.execute("""select u.id,u.name,u.num,a.image,g.state,g.expires,
                g.expires<=unixepoch() as expired from users u left join avatars a on a.uid=u.id
                left join grants g on g.owner=u.id and g.viewer=?
                order by u.id=0 desc,u.name,u.id""",(uid,)).fetchall()
            body+='<input type="search" data-filter placeholder="搜索师生姓名" aria-label="搜索师生姓名">'
            group=None
            for person in people:
                key=person["id"]
                role="教师" if key==0 else "学生"
                if role!=group:
                    if group: body+='</div>'
                    body+=f'<div class="member-group"><h3>{role}</h3>'
                    group=role
                if key==uid:
                    url,status="/profile","我 · 编辑个人信息"
                elif key==0:
                    url,status="/contact?uid=0","授课教师"
                elif uid==0:
                    url,status=f"/?uid={key}","查看学习记录"
                else:
                    active=person["state"]=="allowed" and not person["expired"]
                    url=f"/?uid={key}" if active else f"/contact?uid={key}"
                    status=expiry_label(person["expires"]) if active else "需申请"
                    if person["expired"]: status="已到期"
                    if person["state"]=="pending": status="等待同意"
                body+=f'<a class="person" href="{url}" data-entry>'+contact_line(person,status,uid==0,not self.demo_chat)+'</a>'
            body+='</div><p data-empty hidden>没有找到匹配的成员。</p>'
        self.html(body+'</section>'+mobile_nav(d,uid,"contacts"))

    def contact(self,d,uid,target):
        person=d.execute("""select u.id,u.name,u.num,a.image,g.state,g.expires,
            g.expires<=unixepoch() as expired from users u left join avatars a on a.uid=u.id
            left join grants g on g.owner=u.id and g.viewer=? where u.id=?""",(uid,target)).fetchone()
        check(person and target!=uid,"请选择其他成员")
        if target==0:
            return self.html('<a href="/contacts">‹ 师生通讯录</a><section class="contact-card">'+contact_line(person,"授课教师")+'</section>'+mobile_nav(d,uid,"contacts",detail=True))
        if uid==0:
            return self.go("/?"+urlencode({"uid":target}))
        if person["state"]=="allowed" and not person["expired"]:
            return self.go("/?"+urlencode({"uid":target}))
        pending=person["state"]=="pending"
        status="等待同意" if pending else ("授权已到期" if person["expired"] else "主页未开放")
        body='<a href="/contacts">‹ 师生通讯录</a><section class="contact-card">'+contact_line(person,status)
        body+='<p>对方同意后，你可以在授权期内查看课堂评价、练习和打卡附件。</p>'
        body+=form("withdraw" if pending else "request","","撤回申请" if pending else "申请查看主页",{"owner":target})
        self.html(body+'</section>'+mobile_nav(d,uid,"contacts",detail=True))

    def teacher_home(self,d,day):
        students=d.execute("""
            with evaluation as (
              select uid,count(*) as marks from ratings where day=? group by uid
            ), practice as (
              select t.uid,count(*) as total,count(l.task) as done
              from tasks t left join logs l on t.id=l.task where t.day=? group by t.uid
            )
            select u.id,u.name,u.num,c.label,a.image,coalesce(marks,0) as marks,
                   coalesce(total,0) as total,coalesce(done,0) as done
            from users u left join avatars a on a.uid=u.id
            left join cohorts c on c.uid=u.id
            left join evaluation r on r.uid=u.id left join practice p on p.uid=u.id
            where u.id>0 order by u.name,u.id
        """,(day,day)).fetchall()
        marked=sum(row["marks"]>0 for row in students)
        pending=sum(row["total"]>row["done"] for row in students)
        body=f'''<section class="roster">
            <div class="roster-title"><h1>我的学生</h1>
            <form method="get" action="/"><input type="date" name="day" aria-label="查看日期" value="{day}" required></form></div>
            <div class="stats" role="group" aria-label="筛选学生">
              <button data-group="all" aria-pressed="true">全部学生<strong>{len(students)}</strong></button>
              <button data-group="marked" aria-pressed="false">已评价<strong>{marked}</strong></button>
              <button data-group="pending" aria-pressed="false">待打卡<strong>{pending}</strong></button>
            </div>'''
        body+=details("邀请学生",form("invite",'<label>每行填写学号、姓名、分组（选填）<textarea name="names" rows="4" required placeholder="2026001 李明 本科一年级"></textarea></label><small>可从表格粘贴多行。重新生成后原激活码失效。</small>',"生成激活码"))
        if students:
            groups=sorted({r["label"] for r in students if r["label"]})
            options="".join(f'<option>{e(g)}</option>' for g in groups)
            body+=f'<div class="roster-tools"><select aria-label="按分组筛选" data-cohort><option value="">全部分组</option>{options}</select><button type="button" data-group="unmarked" aria-pressed="false">未评价</button><button type="button" data-group="recent" aria-pressed="false">最近查看</button></div>'
            body+='<input type="search" data-filter placeholder="搜索姓名或学号" aria-label="搜索姓名或学号">'
        for row in students:
            marks,total,done=row["marks"],row["total"],row["done"]
            text=f'评价 {marks} 项' if marks else "未评价"
            progress=f'打卡 {done}/{total}' if total else "未布置"
            groups=("marked " if marks else "unmarked ")+("pending" if total>done else "")
            link="/?"+urlencode({"uid":row["id"],"day":day})
            body+=f'''<a class="student-row" data-entry data-id="{row["id"]}" data-label="{e(row["label"] or "")}" data-groups="{groups}" href="{e(link)}">
                {avatar(row["name"],row["image"],row["id"],not self.demo_chat)}
                <span><strong>{e(row["name"])}</strong><small>{e(row["num"])} {e(row["label"] or "")}</small></span>
                <span class="summary"><small>{text}</small><small>{progress}</small></span></a>'''
        body+='<p data-empty hidden>没有符合条件的学生。</p>' if students else '<p>学生注册后会出现在这里。</p>'
        self.html(body+'</section>'+mobile_nav(d,0,"home","/assistant?uid=0&day="+day))

    def view(self,d,user,path,q):
        if path=="/photo":
            check(user is not None,"请先登录")
            image=d.execute("select image from avatars where uid=?",(int(q["uid"]),)).fetchone()
            check(image and q.get("v")==room.fingerprint(image[0])[:16],"头像已更新")
            data=base64.b64decode(image[0])
            self.send_response(200)
            self.send_header("Content-Type","image/jpeg")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Cache-Control","private, max-age=3600")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if path=="/library":
            return self.go("/")
        if user and path in ("/student","/teacher") and (path=="/teacher")==(user["id"]==0):
            return self.go("/")
        if not user or path in ("/home","/student","/teacher"):
            if path not in ("/teacher","/student"):
                return self.html("""
                    <article class="cover">
                      <div class="stage" aria-hidden="true"></div>
                      <div class="cover-copy">
                        <h1><span>声乐<i lang="en" aria-hidden="true">Vocal Journal</i></span><span>学习手记</span></h1>
                        <p>一遍一遍，唱出自己的声音。</p>
                        <nav aria-label="选择身份">
                          <a class="primary" href="/student">进入学生端 <b aria-hidden="true">↗</b></a>
                          <a class="secondary" href="/teacher">进入教师端 <b aria-hidden="true">↗</b></a>
                        </nav>
                      </div>
                    </article>
                    <section class="chapter"><h2 lang="en">Practice.</h2><p class="verse">从一句唱不稳的地方开始。</p><div class="encore" aria-hidden="true"></div><div class="chapter-card"><h3>课后练习</h3><p>按日期领取任务，完成一项，打卡一项。</p></div><div class="chapter-card"><h3>自主加练</h3><p>把额外练习和作品留在当天的学习记录里。</p></div></section>
                    <section class="chapter reprise"><h2 lang="en">Review.</h2><p class="verse">回头听，才听得见改变。</p><div class="chapter-card"><h3>课堂评价</h3><p>从气息支持到作品表达，查看教师为本节课标记的要点。</p></div><div class="chapter-card"><h3>AI 助教</h3><p>结合知识库提问，回顾本月的练习。</p></div></section>""")
            teacher=path=="/teacher"
            ident="" if teacher else field("学号","num")
            label="授权码" if teacher else "密码"
            role={"role":"teacher" if teacher else "student"}
            body=form("login",ident+credential(label,teacher),"登录",role)
            if teacher:
                mode=q.get("mode","login")
                title={"setup":"首次设置授权码","recover":"找回授权码"}.get(mode,"教师登录")
                if mode in ("setup","recover"):
                    body=form("recover",field("教师恢复码","key","password")+credential("新授权码",True),"设置并登录" if mode=="setup" else "重置并登录",{**role,"intent":mode})+'<a class="auth-help" href="/teacher">返回登录</a>'
                else:
                    if not self.demo_chat:
                        body=body.replace("<button>登录",details("新设备验证",field("教师恢复码（首次登录本设备时填写）","device_key","password",required=False))+"<button>登录")
                    body=body.replace("<button>登录",'<a class="auth-help" href="/teacher?mode=recover">忘记授权码？</a><button>登录')
                    body+='<a class="auth-help" href="/teacher?mode=setup">首次使用 · 设置授权码</a>'
            else:
                mode=q.get("mode","login")
                title={"register":"学生注册","recover":"找回密码"}.get(mode,"学生登录")
                if mode=="recover":
                    body=form("recover",ident+field("注册找回码或教师发放的重置码","key","password")+credential("新密码"),"重置并登录",role)+'<a class="auth-help" href="/student">返回登录</a>'
                else:
                    tabs='<nav class="auth-tabs" aria-label="学生账号">'
                    for key,text,url in [("login","登录","/student"),("register","注册","/student?mode=register")]:
                        current=' aria-current="page"' if mode==key else ""
                        tabs+=f'<a href="{url}"{current}>{text}</a>'
                    if mode=="register":
                        body=form("register",ident+field("姓名","name")+field("教师发放的激活码","activation")+credential("自设密码"),"注册")
                    else:
                        body=body.replace('<button>登录', '<a class="auth-help" href="/student?mode=recover">忘记密码？</a><button>登录')
                    body=tabs+"</nav>"+body
            return self.html('<a href="/">‹ 返回首页</a>'+card(title,body))
        uid=user["id"]
        teacher=uid==0
        if path=="/profile":
            return self.profile(d,user,q)
        if path in ("/contacts","/contact"):
            if path=="/contacts":
                return self.contacts(d,uid,q)
            return self.contact(d,uid,int(q["uid"]))
        target=int(q.get("uid",uid))
        allowed=teacher or target==uid or d.execute("""select expires from grants
            where owner=? and viewer=? and state='allowed' and (expires is null or expires>unixepoch())""",(target,uid)).fetchone()
        check(allowed,"请先申请查看权限")
        day=dt.date.fromisoformat(q.get("day",dt.datetime.now(BEIJING).date().isoformat())).isoformat()
        ai_target=target if teacher else uid
        if path in ("/assistant","/ai"):
            check(teacher or uid==target,"无权使用该学生的学习记录")
            return self.assistant_page(d,uid,ai_target,day)
        if teacher and not target:
            return self.teacher_home(d,day)
        assistant_url="/assistant?"+urlencode({"uid":ai_target,"day":day})
        visiting=not teacher and uid!=target
        body=""
        if visiting:
            body+=f'<a href="/contacts" class="space-back">‹ 师生通讯录</a><small class="read-only">仅可查看 · {expiry_label(allowed["expires"])}</small>'
        if teacher:
            body+=f'<a href="/?day={day}">‹ 我的学生</a>'
        if target:
            person=d.execute("select * from users where id=?",(target,)).fetchone()
            check(person is not None,"找不到该学生")
            picture=d.execute("select image from avatars where uid=?",(target,)).fetchone()
            portrait=avatar(person["name"],picture[0] if picture else None,target)
            if uid==target:
                portrait=f'<a href="/profile" aria-label="编辑个人信息">{portrait}</a>'
            body+=f'<div class="student-head">{portrait}<div><h1>{e(person["name"])}</h1>'
            if not visiting:
                body+=f'<small>学号　{e(person["num"])}</small>'
            body+='</div>'
            if teacher:
                body+=f'<a class="switch-student" href="/?day={day}">切换学生 ›</a>'
            body+='</div>'
            if teacher:
                cohort=d.execute("select label from cohorts where uid=?",(target,)).fetchone()
                admin=form("cohort",field("分组或年级","label",val=cohort[0] if cohort else "",required=False),"保存分组",{"uid":target})
                admin+=details("协助找回密码",form("reset","<small>请先核实学生身份。</small>","生成一次性重置码",{"uid":target}))
                admin+=details("协助迁移学号",form("transfer",field("已核验的新学号","num"),"生成迁移码",{"uid":target}))
                body+=details("学生管理",admin)
            if uid==target:
                fixes=d.execute("select t.day,t.title from tasks t join repairs r on t.id=r.task where uid=? order by day",(uid,)).fetchall()
                if fixes:
                    body+=details(f"附件待更新 · {len(fixes)} 项","".join(f'<p><a href="/?day={r[0]}&amp;panel=practice">{r[0]} · {e(r[1])}</a></p>' for r in fixes))
                backlog=d.execute("""select day,count(*) from tasks t where uid=? and not exists
                    (select 1 from logs where task=t.id) group by day order by day""",(target,)).fetchall()
                if backlog:
                    links="".join(f'<a href="/?day={r[0]}&amp;panel=practice">{r[0]}　{r[1]} 项</a>' for r in backlog)
                    body+=details(f"全部待办 · {sum(r[1] for r in backlog)} 项",f'<nav class="backlog">{links}</nav>')
            panels={"review":"评价体系","practice":"课后练习"}
            panel=q.get("panel","review" if teacher else "practice")
            if panel not in panels: panel="practice"
            hidden={"uid":target,"day":day}
            days=d.execute("select day from tasks where uid=? union select day from ratings where uid=? union select day from extra where uid=? union select day from history where uid=?",(target,)*4)
            body+=lesson_calendar(target,day,panel,q.get("month"),{x[0] for x in days})
            tasks=d.execute("select tasks.*,logs.task as submitted,logs.note,logs.url from tasks left join logs on tasks.id=logs.task where uid=? and day=? order by tasks.id",(target,day)).fetchall()
            ratings=d.execute("select kind,status,note from ratings where uid=? and day=? order by rowid",(target,day)).fetchall()
            navigation=""
            for key,title in panels.items():
                href="/?"+urlencode({**hidden,"panel":key})
                current=' aria-current="page"' if key==panel else ""
                navigation+=f'<a href="{e(href)}"{current}>{title}</a>'
            body+=f'<nav class="lesson-nav" aria-label="本日学习模块">{navigation}</nav><div class="cards">' 
            review=""
            for status in (*STATES,None):
                items=[r for r in ratings if r["status"]==status]
                if items:
                    badge=STATES.index(status) if status else 3
                    title=f'<span class="grade g{badge}">{e(status or "历史未分档")}</span>　{len(items)} 项'
                    review+=details(title,"".join(f'<p><b>{e(r["kind"])}</b>'+ (f'<br>{inline_links(r["note"])}' if r["note"] else "")+'</p>' for r in items))
            if not ratings: review='<p>本节课尚未标记评价标签。</p>'
            if teacher:
                tags=list(dict.fromkeys([*DIMS,*[r["kind"] for r in ratings]]))
                existing={r["kind"]:[r["status"],r["note"]] for r in ratings}
                review+=f'<button type="button" data-picker data-tags="{e(json.dumps(tags,ensure_ascii=False))}" data-values="{e(json.dumps(existing,ensure_ascii=False))}" data-uid="{target}" data-day="{day}">标记本节课</button>'
            if panel=="review": body+=card("评价体系",review)
            if panel=="practice":
                done=[t for t in tasks if t["submitted"] is not None]
                pending=[t for t in tasks if t["submitted"] is None]
                work=(f'<p class="progress">已打卡 {len(done)} / {len(tasks)}'
                      f'<progress aria-label="打卡进度" value="{len(done)}" max="{len(tasks)}"></progress></p>'
                      if tasks else '<p>当天还没有布置练习。</p>')
                if teacher:
                    previous=d.execute("""select kind,title from tasks where uid=? and day=(
                        select max(day) from tasks where uid=? and day<?) order by id""",(target,target,day)).fetchall()
                    last=[[r["kind"],r["title"]] for r in previous]
                    kinds=list(dict.fromkeys([*TYPES,*[r[0] for r in d.execute("select distinct kind from tasks order by kind")]]))
                    peers=[[r[0],r[1]+" · "+r[2]] for r in d.execute("select id,name,num from users where id>0 and id<>? order by name",(target,))]
                    work+=f'<button type="button" data-assign data-peers="{e(json.dumps(peers,ensure_ascii=False))}" data-uid="{target}" data-day="{day}" data-kinds="{e(json.dumps(kinds))}" data-last="{e(json.dumps(last,ensure_ascii=False))}">批量布置练习</button>'
                flagged={r[0] for r in d.execute("select task from repairs join tasks on id=task where uid=? and day=?",(target,day))}
                def task_row(t):
                    complete=t["submitted"] is not None
                    kind=f'<small>{e(t["kind"])}</small>' if t["kind"]!=t["title"] else ""
                    result=f'<article class="task-row">{kind}<h3>{inline_links(t["title"])}</h3>'
                    if t["note"] or t["url"]: result+=f'<p>{inline_links(record_text(t["note"],t["url"]))}</p>'
                    values={**hidden,"task":t["id"],"submitted":int(complete)}
                    if t["id"] in flagged and not visiting:
                        result+='<p>附件待更新，请检查分享权限并重新保存链接。</p>'
                    if teacher:
                        if complete and t["id"] not in flagged and LINK.search(record_text(t["note"],t["url"])):
                            result+=form("repair","","提醒学生更新链接",values)
                        warning="<small>已有打卡，原提交将保留在历史中。修改后需重新打卡。</small>" if complete else ""
                        edit=form("revise",field("练习要求","title",val=t["title"]),"保存修改",values)
                        remove=form("withdraw-task","","撤回此练习",values)
                        result+=details("管理练习",warning+edit+remove)
                    if uid==target:
                        if not complete: result+=form("complete-task","","完成并打卡",values)
                        old=None if complete else d.execute("select note,url from history where task=? and action='已撤销打卡' order by id desc limit 1",(t["id"],)).fetchone()
                        fields=record_field(*old) if old else record_field(t["note"],t["url"])
                        if complete:
                            fields_note=form("undo","","撤销打卡",values)
                            result+=details("撤销本次打卡","<small>恢复为待办，提交内容保留在历史中。</small>"+fields_note)
                        result+=details("编辑打卡记录" if complete else "附记录或作品打卡",form("log",fields,"保存打卡",values))
                    return result+"</article>"
                if pending: work+=f'<h3 class="remaining">待练习 · {len(pending)}</h3>'+"".join(task_row(t) for t in pending)
                if done:
                    submitted=details(f'已打卡 · {len(done)}',"".join(task_row(t) for t in done))
                    work+=submitted.replace("<details>","<details open>",1) if flagged and not visiting else submitted
                extra=d.execute("select note,url from extra where uid=? and day=?",(target,day)).fetchone()
                if extra or uid==target:
                    note,url=extra or ("","")
                    content=f'<p>{inline_links(record_text(note,url))}</p>' if extra else ""
                    if uid==target:
                        fields=record_field(note,url)
                        editor=form("extra",fields,"保存记录",hidden)
                        content+=details("编辑记录",editor) if extra else editor
                    work+=details("其他",content)
                if not visiting:
                    history=d.execute("select * from history where uid=? and day=? order by id desc",(target,day)).fetchall()
                    if history:
                        rows="".join(f'<article class="task-row"><small>{e(r["action"])} · {e(r["kind"])}</small><h3>{inline_links(r["title"])}</h3><p>{inline_links(record_text(r["note"] or "",r["url"] or ""))}</p></article>' for r in history)
                        work+=details(f"练习历史 · {len(history)}",rows)
                body+=card("课后练习",work)
            body+='</div>'
        message={"repair":"已在学生首页提醒","undo":"已恢复为待办","revise":"练习已更新","withdraw-task":"练习已撤回","log":"打卡已保存","complete-task":"打卡成功","extra":"已保存","assign-practice":"练习已布置","mark-lesson":"评价已保存"}.get(q.get("saved"))
        if message: body+=f'<div class="toast" role="status">{message}</div>'
        self.html(body+mobile_nav(d,uid,"contacts" if visiting else "home",assistant_url,visiting or teacher))

if __name__=="__main__":
    if os.name=="nt" and not os.getenv("DEEPSEEK_API_KEY") and (DATA/"deepseek.dpapi").exists():
        from local_key import load_key
        os.environ["DEEPSEEK_API_KEY"]=load_key(DATA/"deepseek.dpapi")
    setup()
    port=int(os.getenv("PORT",8765))
    print(f"声乐学习手记 http://127.0.0.1:{port}",flush=True)
    ThreadingHTTPServer(("127.0.0.1",port),Page).serve_forever()
