// The native link works in both the static preview and the server app.
const courseLibraryUrl = "https://my.feishu.cn/wiki/NKlWwQv1visOaVkJWwTc2tTZnUg?from=from_copylink";
const motionPreference = matchMedia("(prefers-reduced-motion: reduce)");
const reduced = {
  get matches() {
    return motionPreference.matches && !document.documentElement.classList.contains("motion-on");
  }
};
const libraryLink = document.querySelector(".library-link");
function configureLibrary(link) {
  if (courseLibraryUrl) {
    link.href = courseLibraryUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return;
  }
  link.onclick = () => {
    const info = document.querySelector(".library-info");
    info.textContent = "飞书知识库链接待设置";
    clearTimeout(info.timeout);
    info.timeout = setTimeout(() => { info.textContent = ""; }, 2800);
  };
  link.onkeydown = event => {
    if (event.key === "Enter") link.click();
  };
}
const libraryInfo = document.createElement("span");
libraryInfo.className = "library-info";
libraryInfo.setAttribute("role","status");
libraryLink.after(libraryInfo);
configureLibrary(libraryLink);
function dismissSheet(sheet) {
  if (!sheet.animate || reduced.matches) {
    sheet.close();
    return;
  }
  const exit = sheet.animate([{transform:"translateY(0)"}, {transform:"translateY(100%)"}],
    {duration:210, easing:"cubic-bezier(.4,0,1,1)"});
  exit.onfinish = () => sheet.close();
}

/* One working copy per sheet. Only changed labels are sent on save. */
document.addEventListener("click", event => {
  const trigger=event.target.closest("[data-picker]");
  if(!trigger)return;
  const tags=JSON.parse(trigger.dataset.tags);
  const original=new Map(Object.entries(JSON.parse(trigger.dataset.values)));
  const draft=new Map([...original].map(([k,v])=>[k,[...v]]));
  const grades=["未完成","完成","执行不到位"];
  const sheet=document.createElement("dialog");
  sheet.className="tag-sheet";
  sheet.innerHTML=`
    <div class="sheet-head"><h2>标记本节课</h2><button type="button" class="quiet" data-close>取消</button></div>
    <div class="sheet-body">
      <div class="picker-head">
        <label>选择标签<input type="search" placeholder="搜索标签"></label>
        <button type="button" aria-label="新建标签" data-plus>＋</button>
      </div>
      <form class="new-tag" hidden>
        <label>本节标签名称<input maxlength="60" required></label>
        <div><button type="submit">添加并选中</button><button type="button" class="quiet" data-abort>取消</button></div>
      </form>
      <div class="chips"></div>
      <h3 class="count"></h3>
      <small>点击已选标签名称可改名。新增和修改仅用于本节课。</small>
      <div class="rows"></div>
    </div>
    <form class="sheet-save" method="post" action="/mark-lesson"><button>保存本节评价</button></form>`;
  document.body.append(sheet);
  const find=s=>sheet.querySelector(s);
  const button=(text,fn)=>{const b=document.createElement("button");b.type="button";b.textContent=text;b.onclick=fn;return b};
  function chips(){
    const list=find(".chips");list.replaceChildren();
    for(const name of tags.filter(n=>n.includes(find("[type=search]").value.trim()))){
      const b=button(name,()=>{if(draft.has(name))draft.delete(name);else draft.set(name,[null,""]);paint()});
      b.setAttribute("aria-pressed",draft.has(name));list.append(b);
    }
    if(!list.childElementCount)list.textContent="没有匹配项，可用 ＋ 新建。";
  }
  function paint(){
    chips();find(".count").textContent="已选 "+draft.size+" 项";
    const rows=find(".rows");rows.replaceChildren();
    for(const [name,row] of draft){
      const label=document.createElement("div");
      label.className="tag-row";
      const edit=button(name,()=>openEditor(name));
      edit.setAttribute("aria-label","编辑标签 "+name);
      label.append(edit);
      const select=document.createElement("select");
      select.setAttribute("aria-label",name+"的档位");
      for(const g of ["请选择档位",...grades])select.add(new Option(g,grades.includes(g)?g:""));
      select.value=row[0]||"";select.onchange=()=>{row[0]=select.value};
      label.append(select);const memo=document.createElement("details");const summary=document.createElement("summary");summary.textContent=row[1]?"查看或编辑备注":"添加备注";
      const note=document.createElement("input");note.setAttribute("aria-label",name+"的备注");note.value=row[1]||"";note.oninput=()=>{row[1]=note.value};
      memo.append(summary,note);rows.append(label,memo);
    }
  }
  const fresh=find(".new-tag");
  const nameInput=fresh.querySelector("input");
  let editing;
  function openEditor(name) {
    editing=name;
    fresh.hidden=false;
    nameInput.value=name || find("[type=search]").value;
    nameInput.setCustomValidity("");
    fresh.querySelector("button").textContent=name ? "确认改名" : "添加并选中";
    find(".sheet-save button").disabled=true;
    find(".chips").inert=true;
    nameInput.focus();
    nameInput.select();
    fresh.scrollIntoView({block:"nearest"});
  }
  function closeEditor() {
    fresh.hidden=true;
    find(".sheet-save button").disabled=false;
    find(".chips").inert=false;
  }
  find("[data-plus]").onclick=()=>openEditor();
  find("[data-abort]").onclick=closeEditor;
  nameInput.oninput=()=>nameInput.setCustomValidity("");
  fresh.onsubmit=event=>{
    event.preventDefault();
    event.stopPropagation();
    const name=nameInput.value.trim();
    if(!name || (name!==editing && tags.includes(name))) {
      nameInput.setCustomValidity(name ? "已有同名标签，请换一个名称" : "请填写标签名称");
      nameInput.reportValidity();
      return;
    }
    if(editing) {
      tags[tags.indexOf(editing)]=name;
      const row=draft.get(editing);
      draft.delete(editing);
      draft.set(name,row);
    } else {
      tags.push(name);
      draft.set(name,[null,""]);
    }
    closeEditor();
    find("[type=search]").value="";
    paint();
    find(".rows .tag-row:last-of-type").scrollIntoView({block:"nearest"});
  };
  find("[type=search]").oninput=chips;
  find("[data-close]").onclick=()=>dismissSheet(sheet);
  sheet.onclose=()=>{sheet.remove();trigger.focus()};
  find(".sheet-save").addEventListener("submit",e=>{
    const changes=[];
    for(const [name,row] of draft){
      if(JSON.stringify(original.get(name))===JSON.stringify(row))continue;
      if(!grades.includes(row[0])){e.preventDefault();e.stopPropagation();const sel=[...sheet.querySelectorAll("select")][[...draft.keys()].indexOf(name)];sel.focus();sel.setCustomValidity("请选择档位");sel.reportValidity();sel.setCustomValidity("");return}
      changes.push({name,status:row[0],note:row[1]});
    }
    for(const name of original.keys())if(!draft.has(name))changes.push({name,remove:true});
    const f=e.currentTarget;
    f.querySelectorAll("input[type=hidden]").forEach(node=>node.remove());
    for(const [k,v] of Object.entries({changes:JSON.stringify(changes),day:trigger.dataset.day,uid:trigger.dataset.uid})){
      const input=document.createElement("input");input.type="hidden";input.name=k;input.value=v;f.append(input);
    }

  });
  paint();sheet.showModal();
});
document.addEventListener("change",async event=>{
  const input=event.target.closest("[data-photo]");
  if(!input)return;
  const form=input.form,save=form.querySelector("button"),info=form.querySelector("[role=status]");
  const portrait=form.querySelector(".avatar");
  if (!input.originalPortrait) input.originalPortrait=portrait.cloneNode(true);
  portrait.replaceChildren(...input.originalPortrait.cloneNode(true).childNodes);
  save.disabled=true;form.elements.image.value="";info.replaceChildren();
  const file=input.files[0];if(!file)return;
  const url=URL.createObjectURL(file);
  try{
    const photo=new Image();photo.src=url;await photo.decode();
    if(input.files[0]!==file)return;
    const canvas=document.createElement("canvas");canvas.width=canvas.height=160;
    const size=Math.min(photo.width,photo.height);
    const ctx=canvas.getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,160,160);
    ctx.drawImage(photo,(photo.width-size)/2,(photo.height-size)/2,size,size,0,0,160,160);
    const jpeg=canvas.toDataURL("image/jpeg",.76);
    form.elements.image.value=jpeg.split(",")[1];
    const thumb=new Image();thumb.src=jpeg;thumb.alt="头像预览";
    portrait.replaceChildren(thumb);
    save.disabled=false;
  }catch{info.textContent="照片未能读取，请选择 JPG 或 PNG 图片。"}
  finally{URL.revokeObjectURL(url)}
});
document.addEventListener("click",event=>{
  const trigger=event.target.closest("[data-assign]");
  if(!trigger)return;
  const sheet=document.createElement("dialog");sheet.className="tag-sheet";
  sheet.innerHTML='<div class="sheet-head"><h2>布置课后练习</h2><button class="quiet" type="button" data-cancel>取消</button></div><form class="assign-form" method="post" action="/assign-practice"><div class="sheet-body"><div class="assign-tools"><button type="button" data-last>沿用上次练习</button><button type="button" data-new>＋ 自定义</button></div><div data-list></div><label hidden data-custom>练习名称<input maxlength="60"><button type="button">加入本次</button></label></div><div class="sheet-save"><button disabled>布置所选练习</button></div></form>';
  document.body.append(sheet);
  const find=s=>sheet.querySelector(s), form=find("form"), list=find("[data-list]"),save=find(".sheet-save button");
  const peers=JSON.parse(trigger.dataset.peers || "[]");
  const audience=document.createElement("details");
  const summary=document.createElement("summary");
  const person=document.querySelector(".student-head h1")?.textContent || "当前学生";
  audience.className="audience";
  audience.append(summary);
  const update=()=>{
    const count=audience.querySelectorAll(":checked").length;
    summary.textContent=count ? "布置给 "+person+" 等 "+(count+1)+" 人" : "仅 "+person+" · 添加同学";
  };
  for(const [id,name] of peers){
    const label=document.createElement("label"),check=document.createElement("input");
    check.type="checkbox";check.name="also_"+id;
    label.append(check,name);audience.append(label);
  }
  audience.onchange=update;update();
  if(peers.length)find(".sheet-body").prepend(audience);
  const entries=[];
  const refresh=()=>{const n=entries.filter(x=>x.check.checked).length;save.disabled=!n;save.textContent=n?'布置 '+n+' 项练习':'请选择练习'};
  function add(kind,title="",selected=false){
    const i=entries.length,wrap=document.createElement("div");wrap.className="assignment";
    const label=document.createElement("label"),check=document.createElement("input");
    check.type="checkbox";check.name="pick_"+i;check.checked=selected;label.append(check,kind);
    const type=document.createElement("input");type.type="hidden";type.name="kind_"+i;type.value=kind;
    const note=document.createElement("input");note.name="title_"+i;note.value=title;note.maxLength=1000;note.placeholder="补充要求（选填）";note.setAttribute("aria-label",kind+"的练习要求");
    note.hidden=!selected;check.onchange=()=>{note.hidden=!check.checked;refresh()};
    wrap.append(label,type,note);list.append(wrap);entries.push({kind,check,note});refresh();
  }
  for(const [name,value] of Object.entries({uid:trigger.dataset.uid,day:trigger.dataset.day})){
    const input=document.createElement("input");input.type="hidden";input.name=name;input.value=value;form.append(input)
  }
  JSON.parse(trigger.dataset.kinds).forEach(k=>add(k));
  const last=JSON.parse(trigger.dataset.last);find("[data-last]").hidden=!last.length;
  find("[data-last]").onclick=()=>{for(const [k,t] of last){
    const value=t===k?"":t;
    if(entries.some(x=>x.kind===k&&x.check.checked&&x.note.value===value))continue;
    const row=entries.find(x=>x.kind===k&&!x.check.checked&&!x.note.value);
    if(row){row.check.checked=true;row.note.hidden=false;row.note.value=value}else add(k,value,true);
  }refresh()};
  const custom=find("[data-custom]"),input=custom.querySelector("input");
  find("[data-new]").onclick=()=>{custom.hidden=false;input.focus()};
  function create(){if(!input.value.trim())return;add(input.value.trim(),"",true);input.value="";custom.hidden=true;entries.at(-1).note.focus()}
  custom.querySelector("button").onclick=create;input.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();create()}};
  find("[data-cancel]").onclick=()=>dismissSheet(sheet);sheet.onclose=()=>{sheet.remove();trigger.focus()};

  sheet.showModal();
});
/* A preview navigation replaces main's children. The server renders the same markup. */
(() => {
  const main = document.querySelector("main");
  const easing = "cubic-bezier(.16,1,.3,1)";
  let observer;
  let previous = "";
  let previousPanel;

  const preview = location.pathname.includes("/preview/");
  const brand = document.querySelector("header a");
  const back = document.createElement("a");
  back.className = "back-link";
  back.textContent = "‹ 返回";
  brand.before(back);
  const prefix = preview ? "#" : "";
  const currentPath = () => preview ? location.hash.slice(1) || "/" : location.pathname + location.search;

  const accountLabel = document.createElement("span");
  brand.after(accountLabel);
  const memory = new Map();
  let displayed;
  let lastScroll = 0;

  function readState(account) {
    try { return JSON.parse(sessionStorage.getItem("navigation:" + account)) || {}; }
    catch { return memory.get(account) || {}; }
  }

  function saveState(account, state) {
    memory.set(account, state);
    try { sessionStorage.setItem("navigation:" + account, JSON.stringify(state)); } catch {}
  }

  function savePosition() {
    if (!displayed?.tab) return;
    const {account, tab, path} = displayed;
    const state = readState(account);
    state[tab] = {
      path:tab === "profile" ? "/profile" : path, scroll:window.scrollY,
      open:[...main.querySelectorAll("details")].map(item => item.open),
      cohort:main.querySelector("[data-cohort]")?.value,
      filter:main.querySelector("[data-filter]")?.value,
      group:main.querySelector('[data-group][aria-pressed="true"]')?.dataset.group
    };
    saveState(account, state);
  }

  function safePath(path, fallback) {
    return /^\/(?:contacts|contact|profile)?(?:\?|$)/.test(path) ? path : fallback;
  }

  main.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!link || !displayed || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const tab = link.dataset.tab;
    if (tab === "library") return;
    if (link.matches(".student-row")) {
      const state=readState(displayed.account);
      state.recent=[link.dataset.id,...(state.recent||[]).filter(id=>id!==link.dataset.id)].slice(0,8);
      saveState(displayed.account,state);
    }
    if (tab && tab === displayed.tab && tab !== "assistant") {
      event.preventDefault();
      window.scrollTo({top:0, behavior:reduced.matches ? "instant" : "smooth"});
      return;
    }
    if (tab || link.matches(".person,.student-row,.switch-student,.student-head a")) savePosition();
    if (tab === "assistant") {
      const state = readState(displayed.account);
      state.returnTo = displayed.tab === "profile" ? "/profile" : displayed.path;
      saveState(displayed.account, state);
    }
  });
  window.addEventListener("pagehide", savePosition);

  function restorePosition(saved) {
    if (!saved || saved.path !== currentPath()) return;
    main.querySelectorAll("details").forEach((item,i) => {
      if (saved.open?.[i] !== undefined) item.open = saved.open[i];
    });
    const search = main.querySelector("[data-filter]");
    const cohort=main.querySelector("[data-cohort]");
    if(cohort && saved.cohort)cohort.value=saved.cohort;
    if (saved.group) main.querySelector('[data-group="'+saved.group+'"]')?.click();
    if (search && saved.filter) {
      search.value = saved.filter;
      search.dispatchEvent(new Event("input", { bubbles:true }));
    }
    window.scrollTo(0, saved.scroll || 0);
  }

  function updateNavigation() {
    const oldScreen = displayed;
    libraryInfo.textContent = "";
    const dock = main.querySelector(".dock");
    const chat = main.querySelector(".chat");
    const account = (dock || chat)?.dataset.account;
    const state = account ? readState(account) : {};
    const primary = dock && !dock.hasAttribute("data-detail");
    const cover = main.querySelector(".cover");
    const path = currentPath();
    const old = main.querySelector(":scope > a:first-child,.chat-bar a");
    if (old) old.hidden = true;
    brand.hidden = !(primary || cover);
    brand.href = prefix + "/home";
    back.hidden = Boolean(primary || cover);
    libraryLink.hidden = !cover;
    document.querySelector("header .feedback-link").hidden = Boolean(dock || chat);
    accountLabel.textContent = primary ? (account === "0" ? "教师工作台" : "学生空间") : "";
    accountLabel.hidden = !primary;
    let parent = old?.getAttribute("href").replace(/^#/, "") || "/";
    if (chat) parent = safePath(state.returnTo, parent);
    if (dock && !primary) {
      parent = dock.dataset.active==="home" ? parent : safePath(state.contacts?.path, "/contacts");
    }
    if (main.querySelector("form[action='/recover'],form[action='/register']")) parent = path.split("?")[0];
    if (main.querySelector("form[action='/login']")) parent = "/home";
    back.href = prefix + parent;
    displayed = account ? {account, path, tab:primary ? dock.dataset.active : null} : null;
    if (!dock) return;

    const active = dock.dataset.active;
    for (const tab of ["home","contacts","profile"]) {
      const item = dock.querySelector('[data-tab="'+tab+'"]');
      const fallback = tab === "home" ? "/" : "/" + tab;
      item.href = prefix + safePath(state[tab]?.path, fallback);
    }
    const ai = dock.querySelector('[data-tab="assistant"]');
    if (active === "home") {
      state.assistant = ai.getAttribute("href").replace(/^#/,"");
      if (account==="0" && primary) state.roster=path;
    } else if (/^\/assistant\?/.test(state.assistant)) {
      ai.href = prefix + state.assistant;
    }
    configureLibrary(dock.querySelector('[data-tab="library"]'));
    if (account==="0") {
      const home = dock.querySelector('[data-tab="home"]');
      const roster = /^\/(?:\?day=[0-9-]+)?$/.test(state.roster) ? state.roster : "/";
      home.href=prefix+roster;
      if (!primary && active==="home") {
        back.href=prefix+roster;
        main.querySelector(".switch-student").href=back.href;
      }
    }
    const index = ["home","contacts","assistant","library","profile"].indexOf(active);
    dock.style.setProperty("--slot", index);
    const marker = document.createElement("span");
    marker.className = "dock-marker";
    dock.prepend(marker);
    if (!reduced.matches && Number.isInteger(state.slot) && state.slot !== index) {
      marker.animate([{transform:"translateX(" + state.slot * 100 + "%)"},
        {transform:"translateX(" + index * 100 + "%)"}],{duration:360,easing});
    }
    state.slot = index;
    saveState(account, state);
    if (primary && oldScreen?.tab !== active) {
      requestAnimationFrame(() => restorePosition(state[active]));
    }
    lastScroll = window.scrollY;
  }

  window.addEventListener("scroll", () => {
    const y = Math.max(0, window.scrollY);
    if (Math.abs(y-lastScroll) < 18 && y > 0) return;
    main.querySelector(".dock")?.classList.toggle("compact", y > 80 && y > lastScroll);
    lastScroll = y;
  }, {passive:true});

  function syncDuration(select) {
    const until = select.form.elements.until;
    const custom = select.value === "custom";
    until.closest("label").hidden = !custom;
    until.disabled = !custom;
    until.required = custom;
  }

  function setupMentions(form) {
    const input = form.elements.question;
    const menu = form.querySelector(".sources");
    const toggle = form.querySelector("[data-mention]");
    const status = form.querySelector("[data-mode]");
    const options = [...menu.querySelectorAll("[data-source]")];
    const sourcePattern = /(^|[^a-zA-Z0-9_.])[@＠](飞书知识库|知识库|月度总结)/;
    function show(open) {
      menu.hidden = !open;
      toggle.setAttribute("aria-expanded",String(open));
    }
    function update(typing) {
      const source = input.value.match(sourcePattern)?.[2];
      status.textContent = source || "通用问答";
      const prefix = input.value.slice(0,input.selectionStart);
      const partial = prefix.match(/(?:^|[^a-zA-Z0-9_.])[@＠]([^\s@＠]*)$/);
      for (const option of options) {
        option.hidden = Boolean(typing && partial && !option.dataset.source.includes(partial[1]));
      }
      show(typing && !source && partial && options.some(option=>!option.hidden));
    }
    toggle.onclick = () => {
      const open = menu.hidden;
      update(false);
      show(open);
      if (open) options[0].focus({preventScroll:true});
    };
    for (const option of options) {
      option.onclick = () => {
        const before = input.value.slice(0,input.selectionStart);
        const partial = before.match(/(?:^|[^a-zA-Z0-9_.])([@＠][^\s@＠]*)$/);
        let text = input.value;
        if (partial && !sourcePattern.test(text)) {
          text = before.slice(0,-partial[1].length) + text.slice(input.selectionStart);
        }
        const prompt = text.replace(sourcePattern,"$1").trimStart();
        input.value = "@" + option.dataset.source + " " + prompt;
        input.focus();
        input.setSelectionRange(input.value.length,input.value.length);
        update(false);
      };
    }
    input.oninput = event => { if (!event.isComposing) update(true); };
    input.oncompositionend = () => update(true);
    form.onkeydown = event => {
      if (menu.hidden || event.isComposing) return;
      if (event.key === "Escape") { show(false); input.focus(); }
      if (event.key === "ArrowDown" && event.target===input) {
        event.preventDefault();
        options.find(option=>!option.hidden)?.focus();
      }
    };
    form.onfocusout = () => requestAnimationFrame(() => {
      if (!form.contains(document.activeElement)) show(false);
    });
    update(false);
  }

  main.addEventListener("change", event => {
    if (event.target.matches('select[name="duration"]')) syncDuration(event.target);
    if(event.target.matches("[data-cohort]"))main.querySelector("[data-filter]").dispatchEvent(new Event("input",{bubbles:true}));
    if (event.target.matches('.roster input[type=date]') && event.target.value) event.target.form.requestSubmit();
  });
  main.addEventListener("click", event => {
    const button=event.target.closest("[data-group]");
    if(!button) return;
    const active=button.getAttribute("aria-pressed")==="true" ? main.querySelector("[data-group=all]") : button;
    main.querySelectorAll("[data-group]").forEach(item=>item.setAttribute("aria-pressed",item===active));
    main.querySelector("[data-filter]")?.dispatchEvent(new Event("input",{bubbles:true}));
  });
  main.addEventListener("input", event => {
    if (!event.target.matches("[data-filter]")) return;
    const query = event.target.value.trim().toLowerCase();
    const section = event.target.closest("section");
    const group=section.querySelector('[data-group][aria-pressed="true"]')?.dataset.group;
    const cohort=section.querySelector("[data-cohort]")?.value;
    const recent=readState("0").recent || [];
    let found = false;
    for (const row of section.querySelectorAll("[data-entry]")) {
      const matches=!group || group==="all" || (group==="recent" ? recent.includes(row.dataset.id) : row.dataset.groups.split(" ").includes(group));
      row.hidden = !matches || Boolean(cohort && cohort!==row.dataset.label) || !row.textContent.toLowerCase().includes(query);
      if (!row.hidden) found = true;
    }
    section.querySelector("[data-empty]").hidden = found;
  });

  function enter(element, from, duration = 420, delay = 0) {
    if (!element?.animate || reduced.matches) return;
    element.animate([from, { transform:"none", clipPath:"inset(0)" }],
      { duration, delay, easing, fill:"backwards" });
  }

  function revealRows(elements, start = 0) {
    [...elements].slice(0, 7).forEach((element, index) => {
      enter(element, { transform:"translateY(16px)", clipPath:"inset(0 0 75%)" },
        400, start + index * 48);
    });
  }

  function chapters() {
    if (!("IntersectionObserver" in window) || reduced.matches) return;
    observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        observer.unobserve(entry.target);
        enter(entry.target.querySelector("h2"), {
          clipPath:"inset(0 0 100%)", transform:"translateY(54px) scaleY(.7)"
        }, 1300);
        const image = entry.target.querySelector(".encore");
        if (image) enter(image, {clipPath:"inset(0 100% 0 0)", transform:"translateY(12px)"}, 1400, 160);
        entry.target.querySelectorAll(".chapter-card").forEach((card, i) => {
          enter(card, { transform:"translateY(36px)", clipPath:"inset(0 0 100%)" },
            950, 280 + i * 140);
        });
      }
    });
    main.querySelectorAll(".chapter").forEach(section => observer.observe(section));
  }

  function lesson(section) {
    const review = section.querySelector("h2").textContent === "评价体系";
    section.dataset.panel = review ? "review" : "practice";
    const word = document.createElement("span");
    word.className = "module-word";
    word.lang = "en";
    word.setAttribute("aria-hidden", "true");
    word.textContent = review ? "Review." : "Practice.";
    const heading = document.createElement("div");
    heading.className = "module-heading";
    heading.append(word, section.querySelector("h2"));
    section.prepend(heading);
    const active = main.querySelector(".lesson-nav [aria-current]");
    if (previous === "space" && active && previousPanel !== section.dataset.panel) {
      enter(active, {transform:review ? "translateX(100%)" : "translateX(-100%)"}, 340);
    }
    previousPanel = section.dataset.panel;
    enter(word, {transform:"translateY(20px) scaleY(.76)", clipPath:"inset(0 0 100%)"}, 520);
    enter(heading,{clipPath:"inset(0 90% 0 0)"},650);
    revealRows(section.querySelectorAll(":scope > :not(.module-heading)"), 65);
    enter(section.querySelector("progress"), {clipPath:"inset(0 100% 0 0)"}, 580);
  }

  function render(changes = []) {
    observer?.disconnect();
    const outgoingScroll = lastScroll;
    updateNavigation();
    const toast=main.querySelector(".toast");
    if(toast && !toast.hidden){
      if(!reduced.matches && toast.animate){
        toast.animate([{opacity:0,translate:"0 12px"},{opacity:1,translate:"0 0"}],{duration:340,easing});
        const box=toast.getBoundingClientRect();
        scatter(box.left+box.width/2,box.top,18);
      }
      setTimeout(()=>toast.hidden=true,2400);
      const url=new URL(location.href);
      if(preview)url.hash=url.hash.replace(/&saved=[a-z-]+/,"");
      else url.searchParams.delete("saved");
      history.replaceState(history.state,"",url);
    }
    if (previous === "chat" && main.querySelector(".dock") && !reduced.matches && main.animate) {
      const outgoing = changes.flatMap(change => [...change.removedNodes]).find(node => node.classList?.contains("chat"));
      if (outgoing) {
        const veil = document.createElement("div");
        veil.className = "chat-veil";
        veil.inert = true;
        veil.append(outgoing);
        document.body.append(veil);
        veil.scrollTop = outgoingScroll;
        const close = veil.animate([{clipPath:"circle(120vmax at 50% 94%)"},{clipPath:"circle(0 at 50% 94%)"}],
          {duration:360,easing:"cubic-bezier(.45,0,.8,.45)"});
        close.onfinish = () => veil.remove();
      }
    }
    main.querySelectorAll('select[name="duration"]').forEach(syncDuration);
    const section = main.querySelector(".cards > section");
    if (main.querySelector(".cover")) {
      chapters();
      previous = "home";
    } else if (main.querySelector(".chat")) {
      setupMentions(main.querySelector(".composer form"));
      if (previous !== "chat") {
        enter(main.querySelector(".chat-bar"), {transform:"translateX(24px)"});
        enter(main.querySelector(".chat-welcome"), {transform:"translateY(30px) scale(.95)"}, 550);
        enter(main.querySelector(".composer"), {transform:"translateY(48px)"}, 400);
      }
      const last = main.querySelector(".reply:last-child");
      if (last) {
        last.scrollIntoView({block:"start"});
        enter(last, {transform:"translateY(14px)", clipPath:"inset(0 0 90%)"}, 440);
      }
      if (previous !== "chat" && !reduced.matches && main.animate) {
        const origin = "50% " + (window.scrollY + window.innerHeight - 130) + "px";
        main.animate([{clipPath:"circle(26px at "+origin+")"},{clipPath:"circle(120vmax at "+origin+")"}],
          {duration:540,easing});
      }
      previous = "chat";
    } else if (main.querySelector(".roster")) {
      enter(main.querySelector(".stats"),{transform:"translateY(18px)"});
      revealRows(main.querySelectorAll(".student-row"),65);
      previous="roster";
    } else if (main.querySelector(".student-head")) {
      if (previous !== "space") {
        revealRows(main.querySelectorAll(":scope > .student-head, :scope > .calendar, .lesson-nav"));
      }
      if (section && !section.querySelector(".module-word")) lesson(section);
      previous = "space";
    } else if (main.querySelector(".directory,.profile,.contact-card")) {
      enter(main.querySelector("section"), {transform:"translateX(22px)"}, 320);
      revealRows(main.querySelectorAll(".person,.permission,.profile > form"));
      previous = "directory";
    } else {
      enter(main.querySelector("section"), {transform:"translateX(24px)", clipPath:"inset(0 0 0 12%)"});
      revealRows(main.querySelectorAll("section > form > :not([type=hidden])"), 70);
      previous = "entry";
    }
  }

  render();
  window.addEventListener("preview-motion", () => {
    observer?.disconnect();
    if (main.querySelector(".cover")) chapters();
  });
  function adjustKeyboard() {
    const screen = window.visualViewport;
    const gap = screen && main.querySelector(".chat textarea:focus")
      ? Math.max(0, window.innerHeight - screen.height - screen.offsetTop) : 0;
    document.body.style.setProperty("--keyboard",gap+"px");
  }
  window.visualViewport?.addEventListener("resize", adjustKeyboard);
  window.visualViewport?.addEventListener("scroll", adjustKeyboard);
  main.addEventListener("focusout", () => requestAnimationFrame(adjustKeyboard));
  new MutationObserver(render).observe(main, {childList:true});
  document.addEventListener("submit", event => {
    const form = event.target;
    if (form.getAttribute("action") !== "/ai") return;
    const log = main.querySelector(".conversation");
    if (!log || log.querySelector(".waiting")) return;
    const msg = document.createElement("p");
    msg.className = "bubble user pending";
    msg.textContent = form.elements.question.value.trim();
    const wait = document.createElement("small");
    wait.className = "waiting";
    wait.setAttribute("role","status");
    wait.textContent = "助教正在回复…";
    log.append(msg, wait);
    wait.scrollIntoView({block:"center"});
  });
})();

// Keep destructive actions separate from one-tap completion.
document.addEventListener("submit",event=>{
  const form=event.target;
  const message={
    "/withdraw-task":"撤回这项练习？已提交内容会留在练习历史。",
    "/revoke-devices":"其他设备将退出，下次登录需重新验证。",
    "/migrate":"确认更换学号？其他设备将退出登录。"
  }[form.getAttribute("action")];
  if(form.dataset.sending || (message && !confirm(message))){
    event.preventDefault();event.stopImmediatePropagation();return;
  }
  if(form.method!=="post" || location.pathname.includes("/preview/"))return;
  queueMicrotask(()=>{
    if(!form.isConnected || event.defaultPrevented)return;
    form.dataset.sending="1";
  });
},true);
window.addEventListener("pageshow",()=>document.querySelectorAll("[data-sending]").forEach(f=>delete f.dataset.sending));

// Short-lived brass flecks, with no idle animation loop.
function scatter(x,y,count){
  if(reduced.matches || !Element.prototype.animate || document.hidden)return;
  const parent=document.querySelector("dialog[open]") || document.body;
  if(parent.querySelector(".glint") && count<10)return;
  for(let i=0;i<count;i++){
    const dot=document.createElement("i");
    dot.className="glint";dot.setAttribute("aria-hidden","true");
    const size=1.6+Math.random()*2.1;
    const dx=(Math.random()-.5)*(count>10?195:95),dy=-(12+Math.random()*(count>10?66:37));
    Object.assign(dot.style,{left:x+"px",top:y+"px",width:size+"px",height:size+"px",
      backgroundColor:["#d28c41","#f6cd86","#ad6e34"][i%3]});
    parent.append(dot);
    const effect=dot.animate([
      {transform:"translate(0,0) scale(.4)",opacity:0},
      {transform:"translate("+dx*.45+"px,"+dy*.7+"px)",opacity:.95,offset:.32},
      {transform:"translate("+dx+"px,"+dy+"px) scale(.2)",opacity:0}
    ],{duration:620+Math.random()*340,delay:Math.random()*65,easing:"cubic-bezier(.2,.65,.38,1)",fill:"both"});
    effect.onfinish=effect.oncancel=()=>dot.remove();
  }
}
function illuminate(event){
  if(reduced.matches)return;
  const target=event.target.closest("button:enabled,.cover nav a,.dock a");
  if(!target)return;
  const rect=target.getBoundingClientRect();
  target.style.setProperty("--light-x",event.clientX-rect.left+"px");
  target.style.setProperty("--light-y",event.clientY-rect.top+"px");
  if(event.type==="pointerdown" && target.matches(".cover nav a,[data-picker],[data-assign],.dock [data-tab=assistant]"))
    scatter(event.clientX,event.clientY,8);
}
document.addEventListener("pointerdown",illuminate,{passive:true});
document.addEventListener("pointermove",event=>{
  if(event.pointerType==="mouse")illuminate(event);
},{passive:true});

// Retain in-progress lesson edits if a server request fails.
if(!location.pathname.includes("/preview/")) document.addEventListener("submit",async event=>{
  const form=event.target;
  if(event.defaultPrevented || !/^\/(mark-lesson|assign-practice|revise|undo|withdraw-task|repair|complete-task|extra|log)$/.test(form.getAttribute("action")))return;
  event.preventDefault();
  form.dataset.sending="1";
  try {
    const response=await fetch(form.action,{method:"POST",body:new URLSearchParams(new FormData(form))});
    if(response.ok && response.redirected){
      location.assign(response.url);
      return;
    }
    const page=new DOMParser().parseFromString(await response.text(),"text/html");
    throw new Error(page.querySelector("main p")?.textContent || "提交未完成，请检查登录状态。");
  } catch(error){
    delete form.dataset.sending;
    const alert=form.querySelector("[role=alert]")||document.createElement("p");
    alert.setAttribute("role","alert");
    alert.textContent=error instanceof TypeError?"网络异常，输入内容已保留。请核对提交结果后重试。":error.message;
    form.prepend(alert);
    alert.scrollIntoView({block:"center"});
  }
});
