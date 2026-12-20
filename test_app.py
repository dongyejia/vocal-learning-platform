"""使用独立临时库验证教师、学生、日期和学号迁移。"""
import http.cookiejar
from contextlib import closing
import os
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.parse
import urllib.request

class ClassroomTest(unittest.TestCase):
    def test_lesson(self):
        with tempfile.TemporaryDirectory() as folder:
            os.environ["VOCAL_DATA"] = folder
            import app
            app.setup()
            server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Page)
            base = f"http://127.0.0.1:{server.server_port}"
            threading.Thread(target=server.serve_forever, daemon=True).start()
            def client():
                browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                def visit(path, **fields):
                    data = urllib.parse.urlencode(fields).encode() if fields else None
                    with browser.open(base + path, data) as response:
                        return response.read().decode()
                return visit
            try:
                student, teacher, peer = client(), client(), client()
                pw = " 密码!abcd"
                code = "0123"
                for invalid in ("123", "12345", "１２３４", "abcd"):
                    with self.assertRaises(urllib.error.HTTPError):
                        teacher("/recover",role="teacher",key=(app.DATA/"teacher-recovery.txt").read_text(),password=invalid)
                with self.assertRaises(urllib.error.HTTPError):
                    student("/register",name="短密码",num="A01",password="1234567",role="teacher")
                for path in ("/","/student","/teacher"):
                    self.assertIn(app.FEEDBACK,client()(path))
                recovery_key=(app.DATA/"teacher-recovery.txt").read_text()
                teacher("/recover",role="teacher",key=recovery_key,password=code)
                def get_code(html):
                    return html.split("<code>")[1].split("</code>")[0]
                with self.assertRaises(urllib.error.HTTPError):
                    student("/register",name="测试甲",num="A01",password=pw)
                activation=get_code(teacher("/invite",names="A01 测试甲 本科"))
                receipt=student("/register",name="测试甲",num="A01",password=pw,activation=activation)
                recovery = receipt.split("<code>")[1].split("</code>")[0]
                student("/login", num="A01", password=pw)
                teacher("/recover", role="teacher", key=(app.DATA/"teacher-recovery.txt").read_text(), password=code)
                day = dict(uid=1, day="2026-12-12")
                for user in (teacher,student):
                    self.assertIn(app.FEEDBACK,user("/profile").split("<main>")[1])
                    for page,tab in [("/","home"),("/profile","profile"),("/contacts","contacts")]:
                        html=user(page)
                        self.assertIn(f'data-active="{tab}"',html)
                        self.assertEqual(html.count('data-tab="'),5)
                    self.assertNotIn('class="dock"',user("/assistant"))
                    self.assertNotIn('class="dock"',user("/home"))
                self.assertIn('href="/assistant?uid=1&amp;day=2026-12-12"',teacher("/?uid=1&day=2026-12-12"))
                self.assertNotIn("教师反馈草稿",teacher("/assistant?uid=1&day=2026-12-12"))
                self.assertNotIn("教师反馈草稿",student("/assistant"))
                self.assertIn("@飞书知识库",teacher("/assistant?uid=0"))
                self.assertNotIn('data-source="月度总结"',teacher("/assistant?uid=0"))
                self.assertIn("我的学生",teacher("/"))
                self.assertNotIn("标记本节课",teacher("/"))
                self.assertIn("测试甲",teacher("/"))
                teacher("/doc", **day, title="练声说明",body="分句练习",url="https://example.com/lesson")
                self.assertNotIn("练声说明",client()("/library"))
                self.assertNotIn("练声说明",student("/library"))
                self.assertIn('class="library-link"',client()("/"))
                self.assertIn('class="cover"',student("/home"))
                self.assertNotIn("的个人主页",student("/"))
                self.assertNotIn("练声说明",student("/"))
                self.assertIn("账号迁移",student("/profile"))
                self.assertIn("测试甲甲",student("/profile",name="测试甲甲"))
                self.assertIn("练声说明",student("/assistant"))
                with self.assertRaises(urllib.error.HTTPError):
                    student("/ai",**day,mode="教师反馈草稿",question="")
                self.assertIn("请输入想问的问题",student("/ai",**day,mode="课程问答",question=""))
                teacher("/task", **day, kind="其他", title="朗诵第二句")
                picks=dict(pick_0="on",kind_0="练声",title_0="",pick_1="on",kind_1="读谱视唱",title_1="第八小节")
                teacher("/assign-practice", **day, **picks)
                teacher("/assign-practice", **day, **picks)
                self.assertIn("已打卡 0 / 3",student("/?day=2026-12-12"))
                with self.assertRaises(urllib.error.HTTPError):
                    student("/assign-practice", **day, **picks)
                student("/complete-task", **day, task=2)
                self.assertIn("已打卡 1 / 3",teacher("/?uid=1&day=2026-12-12&panel=practice"))
                self.assertIn("第八小节",teacher("/?uid=1&day=2026-12-13&panel=practice"))
                import json
                batch=json.dumps([{"name":"连音","status":"完成","note":"两个音连接清楚"},{"name":"节奏","status":"未完成"}])
                teacher("/mark-lesson", **day, changes=batch)
                self.assertIn("连音",teacher("/?uid=1&day=2026-12-12"))
                self.assertNotIn("连音",teacher("/?uid=1&day=2026-12-13"))
                self.assertIn('data-groups="marked pending"',teacher("/?day=2026-12-12"))
                view=student("/?day=2026-12-12&panel=review")
                self.assertIn("两个音连接清楚",view)
                self.assertIn("节奏",view)
                with self.assertRaises(urllib.error.HTTPError):
                    student("/mark-lesson", **day, changes=batch)
                import base64
                photo=base64.b64encode(bytes.fromhex("ffd8ffe0ffd9")).decode()
                student("/avatar",image=photo)
                self.assertIn("data:image/jpeg;base64,"+photo,teacher("/?uid=1"))
                student("/avatar",image="")
                self.assertNotIn("data:image/jpeg;base64,",teacher("/?uid=1"))
                month=student("/?day=2026-12-12&month=2026-12&panel=review")
                self.assertIn('aria-label="2026-12-12 有记录"',month)
                self.assertNotIn('class="history"',month)
                teacher("/rating", **day, kind="气息支持", status="完成", note="句尾稳定")
                teacher("/rating", **day, custom="连音", status="执行不到位")
                self.assertIn("连音",student("/?day=2026-12-12&panel=review"))
                with self.assertRaises(urllib.error.HTTPError):
                    student("/rating", **day, kind="连音", status="完成")
                teacher("/remove-rating", **day, kind="连音")
                self.assertNotIn("连音",student("/?day=2026-12-12&panel=review"))
                student("/log", **day, task=1, note="已练两遍", url="https://example.feishu.cn/wiki/sample")
                view=student("/?day=2026-12-12&panel=practice")
                self.assertIn("已练两遍\nhttps://example.feishu.cn/wiki/sample",view)
                self.assertNotIn('name="url"',view)
                self.assertIn("<summary>其他</summary>",view)
                student("/extra", **day, note="复习 https://a.feishu.cn/wiki/1?x=1&y=2，作业 https://b.feishu.cn/docx/2。<script>bad()</script>")
                view=teacher("/?uid=1&day=2026-12-12&panel=practice")
                self.assertIn('href="https://a.feishu.cn/wiki/1?x=1&amp;y=2"',view)
                self.assertIn('href="https://b.feishu.cn/docx/2"',view)
                self.assertNotIn("<script>bad()",view)
                student("/extra", **day, note="加练", url="")
                student("/migrate", num="B01", password=pw,activation=get_code(teacher("/transfer",uid=1,num="B01")))
                student("/logout", submit=1)
                view = student("/recover", num="B01", key=recovery, password="x"*129)
                self.assertIn("B01", view)
                self.assertIn("已练两遍", student("/?day=2026-12-12&panel=checkin"))
                self.assertNotIn("已练两遍", student("/?day=2026-12-13&panel=checkin"))
                peer("/register", name="测试乙", num="C01", password=pw,activation=get_code(teacher("/invite",names="C01 测试乙")))
                peer("/login", num="C01", password=pw)
                self.assertNotIn("节奏",teacher("/?uid=2&day=2026-12-12"))
                with patch.dict(os.environ, DEEPSEEK_API_KEY="mock"), patch.object(
                    app.urllib.request, "urlopen", side_effect=urllib.error.HTTPError("",402,"",{},None)
                ):
                    self.assertIn("请联系教师",student("/ai",**day,question="test"))
                    self.assertIn("余额不足",teacher("/ai",**day,question="test"))
                with patch.object(app.Page,"demo_chat",True,create=True):
                    self.assertIn("知识库已收录：练声说明",student("/ai",**day,question="@飞书知识库 怎样练习？"))
                    general=student("/ai",**day,question="接下来呢？")
                    self.assertIn("助教 · 通用问答",general.split("接下来呢？")[-1])
                    summary=student("/ai",**day,question="@月度总结")
                    self.assertIn("练习打卡 2/3",summary)
                    self.assertIn("本月暂无布置的练习",student("/ai",day="2026-11-30",question="@月度总结"))
                    with self.assertRaises(urllib.error.HTTPError):
                        student("/ai",**day,question="@教师反馈草稿")
                    with self.assertRaises(urllib.error.HTTPError):
                        teacher("/ai",**day,question="@教师反馈草稿")
                self.assertIn("师生通讯录",peer("/contacts"))
                self.assertIn("授课教师",peer("/contact?uid=0"))
                self.assertNotIn("申请查看主页",peer("/contact?uid=0"))
                self.assertIn("查看学习记录",teacher("/contacts"))
                with self.assertRaises(urllib.error.HTTPError): peer("/request",owner=0)
                self.assertIn("测试甲甲",peer("/contacts"))
                self.assertIn("申请查看主页",peer("/contact?uid=1"))
                self.assertNotIn("句尾稳定",peer("/contact?uid=1"))
                with self.assertRaises(urllib.error.HTTPError): peer("/?uid=1")
                peer("/request",owner=1)
                self.assertIn("等待同意",peer("/contacts"))
                peer("/withdraw",owner=1)
                with self.assertRaises(urllib.error.HTTPError):
                    student("/grant",viewer=2,decision="yes")
                peer("/request", num="B01")
                self.assertIn("申请查看我的主页",student("/contacts?tab=access"))
                with self.assertRaises(urllib.error.HTTPError):
                    student("/grant", viewer=2, decision="yes",duration="custom",until="2000-01-01")
                student("/grant", viewer=2, decision="yes")
                self.assertIn("句尾稳定",peer("/?uid=1&day=2026-12-12&panel=review"))
                self.assertIn('data-active="contacts" data-detail',peer("/?uid=1"))
                self.assertIn('href="/assistant?uid=2&amp;day=2026-12-12"',peer("/?uid=1&day=2026-12-12"))
                self.assertNotIn("B01",peer("/?uid=1"))
                student("/grant",viewer=2,decision="edit",duration="custom",until="2099-12-31")
                self.assertIn("有效至 2099-12-31",peer("/contacts"))
                with closing(app.sqlite3.connect(app.DB)) as db:
                    db.execute("update grants set expires=unixepoch() where viewer=2")
                    db.commit()
                with self.assertRaises(urllib.error.HTTPError): peer("/?uid=1")
                self.assertIn("已到期",peer("/contacts"))
                peer("/request",owner=1)
                student("/grant",viewer=2,decision="yes",duration="1")
                other_teacher=client()
                with self.assertRaises(urllib.error.HTTPError):
                    other_teacher("/login",role="teacher",password=code)
                other_teacher("/login",role="teacher",password=code,device_key=recovery_key)
                new_code="4321"
                for who,old in [(student,pw),(teacher,"incorrect")]:
                    with self.assertRaises(urllib.error.HTTPError):
                        who("/change-code",current=old,password=new_code,confirm=new_code)
                teacher("/change-code",current=code,password=new_code,confirm=new_code)
                self.assertNotIn("教师工作台",other_teacher("/"))
                with self.assertRaises(urllib.error.HTTPError):
                    other_teacher("/login",role="teacher",password=code)
                other_teacher("/login",role="teacher",password=new_code,device_key=recovery_key)
                self.assertIn("测试甲甲",other_teacher("/contacts"))
                self.assertIn("句尾稳定",other_teacher("/?uid=1&day=2026-12-12&panel=review"))
                self.assertIn("已练两遍",other_teacher("/?uid=1&day=2026-12-12&panel=practice"))
                self.assertIn("句尾稳定",peer("/?uid=1&day=2026-12-12&panel=review"))
                teacher("/recover",role="teacher",key=(app.DATA/"teacher-recovery.txt").read_text(),password="0000")
                self.assertIn("已练两遍",teacher("/?uid=1&day=2026-12-12&panel=practice"))
                student("/grant", viewer=2, decision="no")
                with self.assertRaises(urllib.error.HTTPError): peer("/?uid=1")
                teacher("/repair",**day,task=1)
                self.assertIn("附件待更新",student("/?day=2027-01-01"))
                self.assertNotIn("附件待更新",student("/log",**day,task=1,note="https://example.feishu.cn/wiki/new"))
                self.assertIn("全部待办",student("/?day=2027-01-01"))
                with self.assertRaises(urllib.error.HTTPError):
                    peer("/undo",**day,task=1)
                self.assertIn("已恢复为待办",student("/undo",**day,task=1))
                student("/log",**day,task=1,note="打卡时的作品")
                with self.assertRaises(urllib.error.HTTPError):
                    teacher("/withdraw-task",**day,task=1,submitted=0)
                edited=teacher("/revise",**day,task=1,submitted=1,title="改后要求")
                self.assertIn("打卡时的作品",edited)
                self.assertIn("改后要求",edited)
                self.assertIn("已撤回",teacher("/withdraw-task",**day,task=3,submitted=0))
                teacher("/assign-practice",**day,also_2=1,pick_1=1,kind_1="合练")
                self.assertIn("合练",peer("/?day=2026-12-12"))
                key=get_code(teacher("/reset",uid=2))
                peer("/recover",num="C01",key=key,password=pw)
                with self.assertRaises(urllib.error.HTTPError):
                    peer("/recover",num="C01",key=key,password=pw)
                self.assertNotIn("https://",app.room.clean("https://a.feishu.cn/wiki/1",None))
                import io
                def reply(req,timeout):
                    payload=json.loads(req.data)
                    mode,context,question=json.loads(payload["messages"][-1]["content"])
                    self.assertNotIn("https://",context)
                    self.assertNotIn("B01",question)
                    self.assertNotIn("测试甲甲",question)
                    self.assertGreater(json.loads(context)["练习总数"],0)
                    return io.BytesIO(b'{"choices":[{"message":{"content":"OK"}}]}')
                with patch.dict(os.environ, DEEPSEEK_API_KEY="mock"),patch.object(app.urllib.request,"urlopen",reply):
                    self.assertIn("OK",student("/ai",**day,question="@月度总结 测试甲甲 B01"))
                with closing(app.sqlite3.connect(app.DB)) as db:
                    for _ in range(20):
                        app.room.reserve(db,1,"2001-01-01")
                    with self.assertRaises(ValueError):
                        app.room.reserve(db,1,"2001-01-01")
                for i in range(5):
                    with self.assertRaises(urllib.error.HTTPError):
                        peer("/login",num="C01",password="wrong-pass")
                with self.assertRaises(urllib.error.HTTPError):
                    peer("/login",num="C01",password=pw)
                from preview.adapter import demo_students, render
                with closing(app.sqlite3.connect(app.DB)) as db:
                    demo=demo_students(db)
                    db.execute("update users set pass=? where id=?",(app.digest("1234"),demo["001"]))
                    db.commit()
                for num in demo:
                    for password,status in [("1234",400),("12345678",200)]:
                        result=app.json.loads(render("/login","POST",f"num={num}&password={password}",""))
                        self.assertEqual(result["status"],status)
                    self.assertTrue(result["session"])
                preview=(app.ROOT/"preview/index.html").read_text("utf8")
                self.assertIn(app.FEEDBACK,preview)
                self.assertEqual(preview.count('pattern="[0-9]{4}"'),3)
                self.assertEqual(preview.count('minlength="8"'),3)
            finally:
                server.shutdown()
                server.server_close()

if __name__ == "__main__":
    unittest.main()
