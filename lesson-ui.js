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
