// Desktop uses an actual mobile viewport. Only the inner page boots the app.
const desktop = window === window.top && matchMedia("(min-width: 700px) and (min-height: 440px) and (not (pointer: coarse))").matches;
const systemMotion = matchMedia("(prefers-reduced-motion: reduce)");

function allowMotion() {
  try { return sessionStorage.getItem("preview-motion") === "on"; }
  catch { return false; }
}

if (!desktop) {
  if (window !== window.top) {
    document.documentElement.classList.add("device-screen");
    document.documentElement.classList.toggle("motion-on",allowMotion());
  }
  await import("../lesson-ui.js?v=credentials-1");
  await import("./client.js?v=credentials-1");
} else {
  const style = document.createElement("link");
  style.rel = "stylesheet";
  style.href = "./frame.css?v=credentials-1";
  document.head.append(style);
  document.documentElement.className = "desktop-preview";
  document.body.innerHTML = `
    <div class="device">
      <div class="screen">
        <div class="status" aria-hidden="true">
          <time></time><i class="island"></i>
          <div class="radios"><i class="cell"></i><i class="wifi"></i><i class="battery"></i></div>
        </div>
        <iframe title="声乐课手机预览" allow="clipboard-write"></iframe>
        <div class="gesture" aria-hidden="true"></div>
      </div>
    </div>
    <aside aria-label="预览控制">
      <button type="button" id="replay">重播开场</button>
      <button type="button" id="motion">开启动效</button>
    </aside>`;
  const frame = document.querySelector("iframe");
  const device = document.querySelector(".device");
  const motion = document.querySelector("#motion");
  function scalePhone() {
    device.style.setProperty("--scale",Math.min(1,(innerHeight-34)/872,(innerWidth-272)/418));
  }
  function clock() {
    document.querySelector("time").textContent = new Date().toLocaleTimeString("zh-CN",{hour:"2-digit",minute:"2-digit",hour12:false});
  }
  function refreshMotion() {
    motion.hidden = !systemMotion.matches;
    motion.textContent = allowMotion() ? "跟随系统" : "开启动效";
  }
  function replay() {
    const phone = frame.contentWindow;
    if (!phone.document.querySelector(".cover")) {
      phone.location.hash="/home";
      return;
    }
    phone.scrollTo(0,0);
    for (const animation of phone.document.querySelector(".cover").getAnimations({subtree:true})) {
      animation.currentTime=0;
      animation.play();
    }
  }
  function setMotion(on) {
    try {sessionStorage.setItem("preview-motion",on ? "on" : "system");} catch {}
    const phone = frame.contentWindow;
    phone.document.documentElement.classList.toggle("motion-on",on);
    phone.dispatchEvent(new phone.Event("preview-motion"));
    refreshMotion();
  }
  document.querySelector("#replay").onclick = () => {
    if (systemMotion.matches) setMotion(true);
    replay();
  };
  motion.onclick = () => setMotion(!allowMotion());
  systemMotion.addEventListener("change",refreshMotion);
  window.addEventListener("resize",scalePhone);
  scalePhone();
  clock();
  setInterval(clock,15000);
  refreshMotion();
  frame.src = "./" + location.hash;
}
