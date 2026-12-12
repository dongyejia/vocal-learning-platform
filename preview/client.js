const runtimeURL = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
const main = document.querySelector("main");
const notice = document.querySelector("#notice");
let runtimePromise;
let revision = 0;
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
  return py;
}
function here() {
  const path = location.hash.slice(1);
  return path.startsWith("/") ? path : "/";
}
async function visit(path, method="GET", fields="") {
  const id = ++revision;
  notice.textContent = runtimePromise ? "正在打开…" : "首次打开正在加载本地预览环境…";
  notice.hidden = false;
  try {
    runtimePromise ??= loadRuntime().catch(err => {runtimePromise = null; throw err});
    const py = await runtimePromise;
    await navigator.locks.request("vocal-classroom-preview", async () => {
      await syncFS(py,true);
      py.runPython("app.setup()");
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
        const help = document.createElement("details");
        help.className="preview-help";
        const summary=document.createElement("summary");
        summary.textContent="在线预览使用说明";
        const info=document.createElement("p");
        info.textContent="这里使用与电脑版相同的页面和业务代码。请用测试资料；账号和课堂记录保存在此浏览器，跨设备不共享。";
        help.append(summary,info);
        if(result.path === "/teacher"){
          const code=document.createElement("code");
          code.textContent=py.FS.readFile("/class-data/teacher-recovery.txt",{encoding:"utf8"});
          help.append("本浏览器的演示教师恢复码：",code);
        }
        main.append(help);
      }
      history.replaceState(null,"","#"+result.path);
      notice.hidden=true;
      window.scrollTo(0,0);
    });
  } catch(error) {
    console.error(error);
    notice.textContent="预览加载失败，请检查网络并刷新，或用系统浏览器打开。";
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
