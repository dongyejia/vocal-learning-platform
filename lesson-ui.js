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
  sheet.innerHTML='<div class="sheet-head"><h2>标记本节课</h2><button type="button" class="quiet" data-close>取消</button></div><div class="sheet-body"><div class="picker-head"><label>选择标签<input type="search" placeholder="搜索标签"></label><button type="button" aria-label="新建标签" data-plus>＋</button></div><form class="new-tag" hidden><label>标签名称<input maxlength="60" required></label><button>添加并选中</button></form><div class="chips"></div><h3 class="count"></h3><div class="bulk"></div><div class="rows"></div></div><form class="sheet-save" method="post" action="/mark-lesson"><button>保存本节评价</button></form>';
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
    const bulk=find(".bulk");bulk.replaceChildren();
    if(draft.size){bulk.append("全部设为");for(const grade of grades)bulk.append(button(grade,()=>{for(const row of draft.values())row[0]=grade;paint()}))}
    const rows=find(".rows");rows.replaceChildren();
    for(const [name,row] of draft){
      const label=document.createElement("label");label.textContent=name;
      const select=document.createElement("select");
      for(const g of ["请选择档位",...grades])select.add(new Option(g,grades.includes(g)?g:""));
      select.value=row[0]||"";select.onchange=()=>{row[0]=select.value};
      label.append(select);const memo=document.createElement("details");const summary=document.createElement("summary");summary.textContent=row[1]?"查看或编辑备注":"添加备注";
      const note=document.createElement("input");note.setAttribute("aria-label",name+"的备注");note.value=row[1]||"";note.oninput=()=>{row[1]=note.value};
      memo.append(summary,note);rows.append(label,memo);
    }
  }
  const fresh=find(".new-tag");
  find("[data-plus]").onclick=()=>{fresh.hidden=!fresh.hidden;if(!fresh.hidden){fresh.querySelector("input").value=find("[type=search]").value;fresh.querySelector("input").focus()}};
  fresh.onsubmit=e=>{e.preventDefault();e.stopPropagation();const name=fresh.querySelector("input").value.trim();if(!name)return;if(!tags.includes(name))tags.push(name);if(!draft.has(name))draft.set(name,[null,""]);fresh.hidden=true;find("[type=search]").value="";paint()};
  find("[type=search]").oninput=chips;
  find("[data-close]").onclick=()=>sheet.close();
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
    for(const [k,v] of Object.entries({changes:JSON.stringify(changes),day:trigger.dataset.day,uid:trigger.dataset.uid})){
      const input=document.createElement("input");input.type="hidden";input.name=k;input.value=v;f.append(input);
    }
    if(location.pathname.includes("/preview/"))queueMicrotask(()=>sheet.close());
  });
  paint();sheet.showModal();
});
document.addEventListener("change",async event=>{
  const input=event.target.closest("[data-photo]");
  if(!input)return;
  const form=input.form,save=form.querySelector("button"),info=form.querySelector("[role=status]");
  save.disabled=true;form.elements.image.value="";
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
    const thumb=new Image();thumb.src=jpeg;thumb.alt="头像预览";thumb.width=thumb.height=56;
    info.replaceChildren(thumb);save.disabled=false;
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
  find("[data-cancel]").onclick=()=>sheet.close();sheet.onclose=()=>{sheet.remove();trigger.focus()};
  form.onsubmit=()=>{if(location.pathname.includes("/preview/"))queueMicrotask(()=>sheet.close())};
  sheet.showModal();
});
/* Schedule each editorial beat once; no continuous scroll callback. */
(()=>{
 const reduce=matchMedia("(prefers-reduced-motion: reduce)");
 const main=document.querySelector("main");
 if(!main)return;
 let observer;
 function setup(){
   observer?.disconnect();
   for(const section of main.querySelectorAll(".cards > section")){
     if(section.querySelector(".module-word"))continue;
     const word=document.createElement("span");word.className="module-word";word.lang="en";word.setAttribute("aria-hidden","true");
     word.textContent=section.querySelector("h2")?.textContent==="评价体系"?"Review.":"Practice.";
     section.prepend(word);
   }
   if(reduce.matches || !("IntersectionObserver" in window))return;
   observer=new IntersectionObserver(entries=>{for(const entry of entries){
     if(!entry.isIntersecting)continue;
     observer.unobserve(entry.target);
     const head=entry.target.querySelector(".module-word,h2");
     head?.animate([{clipPath:"inset(0 0 100%)",transform:"translateY(36px) scaleY(.72)"},{clipPath:"inset(0)",transform:"none"}],{duration:1350,easing:"cubic-bezier(.16,1,.3,1)"});
     [...entry.target.children].filter(el=>el!==head).slice(0,12).forEach((el,i)=>el.animate([{transform:"translateY(25px)",clipPath:"inset(0 0 92%)"},{transform:"none",clipPath:"inset(0)"}],{duration:1000,delay:160+i*85,easing:"cubic-bezier(.16,1,.3,1)",fill:"backwards"}));
   }},{threshold:0});
   main.querySelectorAll(".chapter,.cards > section").forEach(s=>observer.observe(s));
 }
 setup();new MutationObserver(setup).observe(main,{childList:true});
 document.addEventListener("submit",event=>{
   if(event.target.getAttribute("action")!=="/ai")return;
   const log=document.querySelector(".conversation");
   const msg=document.createElement("p");msg.className="bubble user";msg.textContent=event.target.elements.question.value.trim()||event.target.elements.mode.value;
   const wait=document.createElement("small");wait.setAttribute("role","status");wait.textContent="助教正在回复…";
   log?.append(msg,wait);
 });
})();
