const runtimeURL = new URL("./runtime-0.27.7/", import.meta.url).href;
const main = document.querySelector("main");
const notice = document.querySelector("#notice");
let runtimePromise;
let revision = 0;
const cover = main.innerHTML;
let initialized = false;
function runtime() {
  runtimePromise ??= loadRuntime().catch(err => {runtimePromise=null;throw err});
  return runtimePromise;
}
function withTimeout(work, ms) {
  let timer;
  const timeout=new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("连接超时")),ms)});
  return Promise.race([work,timeout]).finally(()=>clearTimeout(timer));
}
function loginHelp(role) {
  const login = main.querySelector('form[action="/login"]');
  if (login) {
    if (role === "student") login.elements.num.value = "001";
    login.elements.password.value = "1234";
    login.querySelector("button").textContent = "登录体验";
  }
  const box=document.createElement("details");
  box.className="preview-help";
  const summary=document.createElement("summary");
  summary.textContent="在线预览使用说明";
  const info=document.createElement("p");
  info.textContent="请使用测试资料。账号和记录保存在此浏览器。";
  box.append(summary,info);
  if(role==="teacher"){
    const button=document.createElement("button");
    button.type="button";
    button.textContent="查看本机演示恢复码";
    button.onclick=async()=>{
      button.disabled=true;
      button.textContent="正在读取…";
      try{
        const py=await withTimeout(runtime(),30000);
        const code=document.createElement("code");
        code.textContent=py.FS.readFile("/class-data/teacher-recovery.txt",{encoding:"utf8"});
        button.replaceWith(code);
      }catch{button.textContent="读取失败，点击重试";button.disabled=false}
    };
    box.append(button);
  }
  main.append(box);
}
function showEntry(path) {
  if(path==="/"){main.innerHTML=cover;return true}
  const role=path.slice(1);
  if(!["student","teacher"].includes(role))return false;
  main.replaceChildren(document.querySelector("#entry-"+role).content.cloneNode(true));
  loginHelp(role);
  runtime().catch(()=>{}); // Prepare storage while the visitor fills the form.
  return true;
}
async function source(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("页面资源加载失败");
  return response.text();
}
function syncFS(py, read) {
  return new Promise((resolve, reject) => py.FS.syncfs(read, err => err ? reject(err) : resolve()));
}
async function loadRuntime() {
  const [{loadPyodide}, app, adapter] = await Promise.all([
    import(runtimeURL + "pyodide.mjs"), source("../app.py"), source("./adapter.py")
  ]);
  const py = await loadPyodide({indexURL: runtimeURL});
  await py.loadPackage(["sqlite3", "ssl", "hashlib"]);
  py.FS.writeFile("/home/pyodide/app.py", app);
  py.FS.mkdir("/class-data");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/class-data");
  py.runPython("import os; os.environ['VOCAL_DATA']='/class-data'");
  py.runPython(adapter);
  await navigator.locks.request("vocal-classroom-preview",async()=>{
    await syncFS(py,true);
    py.runPython("app.setup()");
    await syncFS(py,false);
    initialized=true;
  });
  return py;
}
function here() {
  const path = location.hash.slice(1);
  return path.startsWith("/") ? path : "/";
}
async function visit(path, method="GET", fields="") {
  const id = ++revision;
  if(method==="GET" && !sessionStorage.getItem("class-session") && showEntry(path)){
    notice.hidden=true;window.scrollTo(0,0);return;
  }
  notice.textContent = initialized ? "正在打开…" : "正在准备本机数据，首次使用需下载运行文件…";
  notice.hidden = false;
  try {
    const py = await withTimeout(runtime(),30000);
    await navigator.locks.request("vocal-classroom-preview", async () => {
      await syncFS(py,true);

      const render = py.globals.get("render");
      let result;
      try { result = JSON.parse(render(path, method, fields, sessionStorage.getItem("class-session") || "")); }
      finally { render.destroy(); }
      await syncFS(py,false);
      if (id !== revision) return;
      sessionStorage.setItem("class-session",result.session);
      const doc = new DOMParser().parseFromString(result.html,"text/html");
      main.replaceChildren(...doc.querySelector("main").childNodes);
      for (const a of main.querySelectorAll('a[href^="/"]')) a.setAttribute("href","#"+a.getAttribute("href"));
      if (result.path === "/teacher" || result.path === "/student") {
        loginHelp(result.path.slice(1));
      }
      history.replaceState(null,"","#"+result.path);
      notice.hidden=true;
      window.scrollTo(0,0);
    });
  } catch(error) {
    console.error(error);
    if(id===revision) notice.textContent="本机数据尚未就绪。请稍后再次提交，填写内容仍在。";
  }
}
document.addEventListener("submit",event=>{
  const form=event.target;
  event.preventDefault();
  const fields=new URLSearchParams(new FormData(form)).toString();
  if(form.method.toLowerCase()==="get") visit("/?"+fields);
  else visit(form.getAttribute("action"),"POST",fields);
});
window.addEventListener("hashchange",()=>visit(here()));
if(here()!=="/" || sessionStorage.getItem("class-session")) visit(here());
