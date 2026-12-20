const runtimeURL = new URL("./runtime-0.27.7/", import.meta.url).href;
// Only immutable engine files are cached. Private records stay in IndexedDB.
async function prepareCache() {
  if (!navigator.serviceWorker || !window.isSecureContext) return;
  await navigator.serviceWorker.register("./runtime-cache.js");
  await navigator.serviceWorker.ready;
}
const cacheReady = prepareCache().catch(()=>{});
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
let persistent = true;
let stage = "正在下载预览组件";
let busy = false;
let submitting;
let currentSession = "";
try { currentSession = sessionStorage.getItem("class-session") || ""; } catch {}
const locked = work => navigator.locks?.request
  ? navigator.locks.request("vocal-classroom-preview", work) : work();
function remember(value) {
  currentSession=value;
  try {sessionStorage.setItem("class-session", value)} catch {}
}
function loginHelp(role) {
  const login = main.querySelector('form[action="/login"]');
  if (login) {
    if (role === "student") login.elements.num.value = "001";
    let defaultCode = true;
    try { defaultCode = role !== "teacher" || !localStorage.getItem("teacher-code-set"); } catch {}
    if (defaultCode) login.elements.password.value = role === "student" ? "12345678" : "1234";
    login.querySelector("button").textContent = "登录体验";
  }
  const box=document.createElement("details");
  box.className="preview-help";
  const summary=document.createElement("summary");
  summary.textContent="在线预览使用说明";
  const info=document.createElement("p");
  info.textContent="请使用测试资料。账号和记录保存在此浏览器。";
  if(role==="student") info.textContent+=" 切换学号 001 和 002 可体验双方授权，密码均为 12345678。";
  box.append(summary,info);
  if(role==="teacher"){
    const button=document.createElement("button");
    button.type="button";
    button.textContent="查看本机演示恢复码";
    button.onclick=async()=>{
      button.disabled=true;
      button.textContent="正在读取…";
      try{
        const py=await runtime();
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
  if(path==="/" || path==="/home"){main.innerHTML=cover;return true}
  const role=({"/teacher?mode=setup":"teacher-setup","/teacher?mode=recover":"teacher-recover","/student?mode=register":"register","/student?mode=recover":"recover"})[path] || path.slice(1);
  if(!["student","teacher","teacher-setup","teacher-recover","register","recover"].includes(role))return false;
  main.replaceChildren(document.querySelector("#entry-"+role).content.cloneNode(true));
  if(role==="student" || role.startsWith("teacher"))loginHelp(role.startsWith("teacher")?"teacher":role);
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
  if(typeof WebAssembly==="undefined") throw Error("当前浏览器不支持运行组件，请用系统浏览器打开。");
  stage="正在下载预览组件";
  const [py, app, adapter, classroom] = await Promise.all([
    (async()=>{
      await Promise.race([cacheReady,new Promise(resolve=>setTimeout(resolve,450))]);
      const {loadPyodide}=await import(runtimeURL+"pyodide.mjs");
      return loadPyodide({indexURL:runtimeURL,packages:["sqlite3","ssl","hashlib"]});
    })(),
    source("../app.py?v=core-1"), source("./adapter.py?v=core-1"), source("../classroom.py?v=core-1")
  ]);
  stage="正在加载数据库组件";
  py.FS.writeFile("/home/pyodide/app.py", app);
  py.FS.writeFile("/home/pyodide/classroom.py", classroom);
  py.FS.mkdir("/class-data");
  stage="正在打开本机数据";
  // Without cross-tab locking, keep this tab isolated instead of racing writes.
  persistent=Boolean(navigator.locks?.request && globalThis.indexedDB);
  try {
    if(persistent) py.FS.mount(py.FS.filesystems.IDBFS, {}, "/class-data");
  } catch {persistent=false}
  py.runPython("import os; os.environ['VOCAL_DATA']='/class-data'");
  py.runPython(adapter);
  await locked(async()=>{
    if(persistent){
      try {await syncFS(py,true)}
      catch {py.FS.unmount("/class-data");persistent=false}
    }
    py.runPython("app.setup()");
    if(persistent) await syncFS(py,false);
    initialized=true;
  });
  return py;
}
function here() {
  const path = location.hash.slice(1);
  return path.startsWith("/") ? path : "/";
}
// For an in-app return, pop the matching entry instead of pushing the parent again.
let pendingNavigation;
document.addEventListener("click", event => {
  const link=event.target.closest('a[href^="#/"]');
  if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const target=link.hash.slice(1);
  if (link.classList.contains("back-link")) {
    event.preventDefault();
    if (history.state?.parent === target) history.back();
    else location.replace("#"+target);
  } else if (target!==here()) {
    pendingNavigation={parent:here(),target};
  }
});
async function visit(path, method="GET", fields="") {
  if(busy && method==="POST")return;
  const keepPlace = main.querySelector(".lesson-nav") &&
    (path.startsWith("/?") || ["/complete-task","/log","/extra","/assign-practice","/mark-lesson"].includes(path));
  const previousY = window.scrollY;
  const id = ++revision;
  if(method==="GET" && !currentSession && showEntry(path)){
    notice.hidden=true;window.scrollTo(0,0);return;
  }
  notice.textContent = initialized ? "正在打开…" : "正在准备本机数据，首次使用需下载运行文件…";
  notice.hidden = false;
  busy=true;
  const started=Date.now();
  const meter=setInterval(()=>{
    if(id===revision && !initialized) notice.textContent=stage+"（"+Math.floor((Date.now()-started)/1000)+" 秒），完成后自动继续。";
  },1000);
  try {
    const py = await runtime();
    if(id!==revision)return;
    await locked(async () => {
      if(persistent) await syncFS(py,true);

      const render = py.globals.get("render");
      let result;
      try { result = JSON.parse(render(path, method, fields, currentSession)); }
      finally { render.destroy(); }
      if(persistent) await syncFS(py,false);
      if (id !== revision) return;
      remember(result.session);
      const doc = new DOMParser().parseFromString(result.html,"text/html");
      if (method==="POST" && result.status===400) {
        const form=submitting?.isConnected ? submitting : null;
        if (form) {
          const message=form.querySelector("[role=alert]") || document.createElement("p");
          message.setAttribute("role","alert");
          message.textContent=doc.querySelector("main p").textContent;
          form.prepend(message);
          notice.hidden=true;
          message.scrollIntoView({block:"center"});
          return;
        }
      }
      if (result.status===200 && (path==="/change-code" ||
          (path==="/recover" && new URLSearchParams(fields).get("role")==="teacher"))) {
        try { localStorage.setItem("teacher-code-set","1"); } catch {}
      }
      document.querySelector("dialog[open]")?.close();
      main.replaceChildren(...doc.querySelector("main").childNodes);
      for (const a of main.querySelectorAll('a[href^="/"]')) a.setAttribute("href","#"+a.getAttribute("href"));
      const route = result.path.split("?")[0];
      if ((route === "/teacher" || route === "/student") && main.querySelector('form[action="/login"]')) {
        loginHelp(route.slice(1));
      }
      history.replaceState(history.state,"","#"+result.path);
      notice.hidden=persistent;
      if(!persistent) notice.textContent="临时预览：当前浏览器限制本机存储，关闭页面后记录会清空。";
      window.scrollTo(0, keepPlace && main.querySelector(".lesson-nav") ? previousY : 0);
    });
  } catch(error) {
    main.querySelectorAll(".pending,.waiting").forEach(node=>node.remove());
    console.error(error);
    if(id===revision) notice.textContent=(navigator.onLine===false?"网络已断开。":stage+"失败。")+"请使用系统浏览器或恢复网络后再提交。";
  } finally {
    clearInterval(meter);
    busy=false;
    if(submitting)delete submitting.dataset.sending;
  }
}
document.addEventListener("submit",event=>{
  const form=event.target;
  event.preventDefault();
  if(busy && form.method==="post")return;
  submitting=form;
  if(form.method==="post")form.dataset.sending="1";
  const fields=new URLSearchParams(new FormData(form)).toString();
  if(form.method.toLowerCase()==="get") visit("/?"+fields);
  else visit(form.getAttribute("action"),"POST",fields);
});
window.addEventListener("hashchange",()=>{
  if (pendingNavigation?.target===here()) {
    history.replaceState({parent:pendingNavigation.parent},"");
  }
  pendingNavigation=null;
  visit(here());
});
if(here()!=="/" || currentSession) visit(here());
else requestAnimationFrame(()=>requestAnimationFrame(()=>runtime().catch(()=>{})));
