
"use strict";
/* НоутбукДиагност PWA. Данные — data.js, собирается из тех же файлов,
   что и терминальная версия, поэтому версии не расходятся.
   Журнал — localStorage телефона. */
const D = window.DATA, ITEMS = D.items;
const byId = {}; ITEMS.forEach(it => byId[it.id] = it);
const app = document.getElementById("app");
const JKEY = "nbdiag-journal";
let backFn = null;

const esc = s => String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");

/* ---------- минимальный markdown ---------- */
function inline(s){
  return esc(s)
    .replace(/!\[([^\]]*)\]\([^)]*\)/g,"$1")
    .replace(/\[([^\]]+)\]\([^)]*\)/g,"$1")
    .replace(/`([^`]+)`/g,"<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g,"$1<em>$2</em>");
}
function md(text){
  const lines = text.split("\n"); let html="", i=0, list=null, h2n=0;
  const closeList=()=>{ if(list){html+="</"+list+">"; list=null;} };
  while(i<lines.length){
    const line=lines[i];
    if(line.startsWith("<!--")){ while(i<lines.length && !lines[i].includes("-->")) i++; i++; continue; }
    if(line.startsWith("```")){ closeList(); let buf=[]; i++;
      while(i<lines.length && !lines[i].startsWith("```")) buf.push(lines[i++]);
      i++; html+="<pre>"+esc(buf.join("\n"))+"</pre>"; continue; }
    if(/^\s*\|.*\|\s*$/.test(line) && i+1<lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i+1])){
      closeList();
      const cells=r=>r.trim().replace(/^\||\|$/g,"").split("|").map(c=>c.trim());
      html+='<div class="tblwrap"><table><tr>'+cells(line).map(c=>"<th>"+inline(c)+"</th>").join("")+"</tr>";
      i+=2;
      while(i<lines.length && /^\s*\|.*\|\s*$/.test(lines[i])){
        html+="<tr>"+cells(lines[i]).map(c=>"<td>"+inline(c)+"</td>").join("")+"</tr>"; i++; }
      html+="</table></div>"; continue; }
    let m;
    if(m=line.match(/^(#{1,4})\s+(.*)/)){ closeList();
      const n=Math.min(m[1].length,3);
      const id = n===2 ? ` id="sec${h2n++}"` : "";
      html+=`<h${n}${id}>${inline(m[2])}</h${n}>`; i++; continue; }
    if(/^\s*(-{3,}|\*{3,})\s*$/.test(line)){ closeList(); html+="<hr>"; i++; continue; }
    if(line.startsWith("> ")){ closeList(); let buf=[];
      while(i<lines.length && lines[i].startsWith(">")) buf.push(lines[i++].replace(/^>\s?/,""));
      html+="<blockquote>"+inline(buf.join(" "))+"</blockquote>"; continue; }
    if(m=line.match(/^\s*[-*]\s+(?:\[[ xX]\]\s*)?(.*)/)){ if(list!=="ul"){closeList();html+="<ul>";list="ul";}
      html+="<li>"+inline(m[1])+"</li>"; i++; continue; }
    if(m=line.match(/^\s*\d+[.)]\s+(.*)/)){ if(list!=="ol"){closeList();html+="<ol>";list="ol";}
      html+="<li>"+inline(m[1])+"</li>"; i++; continue; }
    if(!line.trim()){ closeList(); i++; continue; }
    closeList(); let buf=[line.trim()]; i++;
    while(i<lines.length && lines[i].trim() && !/^(#{1,4}\s|>\s|\s*[-*]\s|\s*\d+[.)]\s|```|\s*\||<!--)/.test(lines[i]))
      buf.push(lines[i++].trim());
    html+="<p>"+inline(buf.join(" "))+"</p>";
  }
  closeList(); return html;
}
function sectionsOf(text){
  return text.split("\n").filter(l=>l.startsWith("## ")).map(l=>l.slice(3).trim());
}

/* ---------- общие экраны ---------- */
function itemButton(it, extra){
  return `<button data-item="${esc(it.id)}">${esc(it.title)}` +
    (it.meta?`<span class="meta">${esc(it.meta)}</span>`:"") + (extra||"") + "</button>";
}
function bindItems(){
  app.querySelectorAll("[data-item]").forEach(b=>b.onclick=()=>showItem(b.dataset.item));
}
function showItem(id){
  const it=byId[id]; if(!it) return;
  const secs=sectionsOf(it.text);
  let h=`<button class="back" id="back">← Назад</button>`;
  if(it.steps && it.steps.length)
    h+=`<div class="row"><button class="btn-accent" id="check">Чек-лист по шагам (${it.steps.length})</button></div>`;
  h+=`<p><button id="note">Заметка в журнал</button></p><div id="notebox"></div>`;
  if(secs.length>1){
    h+=`<div class="chips">`+secs.map((s,i)=>`<button class="chip" data-sec="${i}">${esc(s)}</button>`).join("")+"</div>";
  }
  h+=`<div class="md">${md(it.text)}</div>`;
  app.innerHTML=h; window.scrollTo(0,0);
  document.getElementById("back").onclick=()=> backFn ? backFn() : showHome();
  const chk=document.getElementById("check");
  if(chk) chk.onclick=()=>showChecklist(it);
  app.querySelectorAll("[data-sec]").forEach(b=>b.onclick=()=>{
    const el=document.getElementById("sec"+b.dataset.sec);
    if(el) el.scrollIntoView({behavior:"smooth"});});
  document.getElementById("note").onclick=()=>{
    document.getElementById("notebox").innerHTML=
      `<label>Заметка: ${esc(it.title)}<textarea id="notetext" rows="3"></textarea></label>
       <p><button class="btn-accent" id="notesave">Сохранить в журнал</button></p><div id="notesaved"></div>`;
    document.getElementById("notesave").onclick=()=>{
      const t=document.getElementById("notetext").value.trim(); if(!t) return;
      const j=loadJournal();
      j.unshift({date:new Date().toISOString(), kind:"заметка", title:it.title,
                 subject:"", complaint:"", conclusion:"", text:t, steps:[]});
      localStorage.setItem(JKEY, JSON.stringify(j));
      document.getElementById("notesaved").innerHTML='<div class="result">Сохранено в журнал на этом телефоне.</div>';
    };
  };
}
function showChecklist(it){
  const steps=it.steps;
  const state=steps.map(()=>({done:false,res:"",note:""}));
  let h=`<button class="back" id="back">← К тексту</button><h2>${esc(it.title)}</h2>
    <label>Ноутбук (марка, модель)<input type="text" id="subject" placeholder="например ASUS K53SD"></label>
    <label>Жалоба / задача<input type="text" id="complaint"></label>`;
  steps.forEach((s,i)=>{
    h+=`<div class="card step" id="step${i}"><input type="checkbox" data-i="${i}">
      <div class="body"><div class="txt">${i+1}. ${inline(s)}</div>
      <div class="resrow">
        <button data-res="норма" data-i="${i}">Норма</button>
        <button data-res="не норма" data-i="${i}">Не норма</button>
        <button data-res="пропуск" data-i="${i}">Пропуск</button>
      </div>
      <input type="text" placeholder="Замер / заметка" data-note="${i}"></div></div>`;
  });
  h+=`<label>Вывод<textarea id="conclusion" rows="3"></textarea></label>
      <p><button class="btn-accent" id="save">Сохранить в журнал</button></p><div id="saved"></div>`;
  app.innerHTML=h; window.scrollTo(0,0);
  document.getElementById("back").onclick=()=>showItem(it.id);
  app.querySelectorAll("input[type=checkbox]").forEach(c=>c.onchange=()=>{
    state[c.dataset.i].done=c.checked;
    document.getElementById("step"+c.dataset.i).classList.toggle("done",c.checked);});
  app.querySelectorAll("[data-res]").forEach(b=>b.onclick=()=>{
    const i=b.dataset.i; state[i].res=b.dataset.res; state[i].done=true;
    const card=document.getElementById("step"+i);
    card.querySelector("input[type=checkbox]").checked=true; card.classList.add("done");
    card.querySelectorAll("[data-res]").forEach(x=>x.className=
      x===b ? (b.dataset.res==="норма"?"sel-ok":b.dataset.res==="не норма"?"sel-bad":"sel-skip") : "");});
  app.querySelectorAll("[data-note]").forEach(n=>n.oninput=()=>state[n.dataset.note].note=n.value);
  document.getElementById("save").onclick=()=>{
    const j=loadJournal();
    j.unshift({date:new Date().toISOString(), kind:"чек-лист", title:it.title,
      subject:document.getElementById("subject").value,
      complaint:document.getElementById("complaint").value,
      conclusion:document.getElementById("conclusion").value, text:"",
      steps:steps.map((s,i)=>({step:s,...state[i]}))});
    localStorage.setItem(JKEY, JSON.stringify(j));
    document.getElementById("saved").innerHTML='<div class="result">Сохранено в журнал на этом телефоне.</div>';
  };
}

/* ---------- поиск: нормализация и основа слова, как в терминале ---------- */
const HOMO={"a":"а","b":"в","c":"с","e":"е","h":"н","k":"к","m":"м","o":"о","p":"р","t":"т","x":"х","y":"у"};
function normalize(t){
  return t.toLowerCase().replace(/ё/g,"е").split(/(\s+)/).map(w=>
    /[а-я]/.test(w) ? w.replace(/[abcehkmop txy]/g,c=>HOMO[c]||c) : w).join("");
}
function stem(w){ return w.length>6 ? w.slice(0,-2) : w.length>4 ? w.slice(0,-1) : w; }
let searchIndex=null;
function showSearch(){
  setTab("search");
  app.innerHTML=`<h2>Поиск</h2>
    <input type="search" id="q" placeholder="например: не включается, нет подсветки, K53SD, залитие">
    <div class="list" id="hits"></div>`;
  const q=document.getElementById("q"); q.focus();
  if(!searchIndex) searchIndex=ITEMS.map(it=>({it,
    title:normalize(it.title), kw:normalize(it.keywords||""),
    text:normalize(it.text)}));
  let timer=null;
  q.oninput=()=>{ clearTimeout(timer); timer=setTimeout(run,150); };
  function run(){
    const words=normalize(q.value).split(/[^0-9a-zа-я]+/).filter(w=>w.length>2).map(stem);
    const box=document.getElementById("hits");
    if(!words.length){box.innerHTML="";return;}
    const scored=[];
    for(const e of searchIndex){
      let score=0, firstPos=-1;
      for(const w of words){
        if(e.title.includes(w)) score+=10;
        if(e.kw.includes(w)) score+=6;
        let pos=e.text.indexOf(w), cnt=0;
        while(pos>=0 && cnt<5){ cnt++; if(firstPos<0)firstPos=pos; pos=e.text.indexOf(w,pos+1); }
        score+=cnt;
      }
      if(score>0){
        const raw=e.it.text;
        const snip=firstPos>=0? raw.slice(Math.max(0,firstPos-60),firstPos+120).replace(/\s+/g," ") : "";
        scored.push({it:e.it,score,snip});
      }
    }
    scored.sort((a,b)=>b.score-a.score);
    backFn=showSearch;
    box.innerHTML=scored.slice(0,20).map(x=>
      itemButton(x.it,`<span class="snippet">…${esc(x.snip)}…</span>`)).join("")
      || "<p class='muted'>Ничего не нашлось. Попробуй другое слово.</p>";
    bindItems();
  }
}

/* ---------- журнал ---------- */
function loadJournal(){
  try{ return JSON.parse(localStorage.getItem(JKEY)||"[]"); }catch(e){ return []; }
}
function showJournal(){
  setTab("journal");
  const j=loadJournal();
  let h="<h2>Журнал на этом телефоне</h2>";
  if(!j.length) h+="<p class='muted'>Пусто. Пройди чек-лист или добавь заметку из методики.</p>";
  j.forEach((e,i)=>{
    const d=new Date(e.date).toLocaleString("ru-RU");
    h+=`<div class="card"><strong>${esc(e.subject||e.title)}</strong>
      <div class="muted">${d} · ${esc(e.kind||"")} · ${esc(e.title)}</div>
      ${e.complaint?`<div>Жалоба / задача: ${esc(e.complaint)}</div>`:""}
      ${e.text?`<div>${esc(e.text)}</div>`:""}
      ${e.conclusion?`<div>Вывод: ${esc(e.conclusion)}</div>`:""}
      <div class="row" style="margin-top:10px">
        <button data-view="${i}">Открыть</button><button data-del="${i}">Удалить</button></div></div>`;
  });
  if(j.length) h+=`<p><button class="btn-accent" id="export">Скачать журнал файлом (.txt)</button></p>`;
  app.innerHTML=h; window.scrollTo(0,0);
  app.querySelectorAll("[data-del]").forEach(b=>b.onclick=()=>{
    const jj=loadJournal(); jj.splice(+b.dataset.del,1);
    localStorage.setItem(JKEY,JSON.stringify(jj)); showJournal();});
  app.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>{
    const e=loadJournal()[+b.dataset.view];
    app.innerHTML=`<button class="back" id="back">← Журнал</button>
      <h2>${esc(e.subject||e.title)}</h2>
      <p class="muted">${new Date(e.date).toLocaleString("ru-RU")} · ${esc(e.kind||"")} · ${esc(e.title)}</p>
      ${e.complaint?`<p>Жалоба / задача: ${esc(e.complaint)}</p>`:""}
      ${e.text?`<div class="card">${esc(e.text)}</div>`:""}
      ${(e.steps||[]).map((s,i)=>`<div class="card">${i+1}. ${inline(s.step)}
        <div class="muted">${s.res||(s.done?"отмечено":"не отмечено")}${s.note?" · "+esc(s.note):""}</div></div>`).join("")}
      ${e.conclusion?`<p>Вывод: ${esc(e.conclusion)}</p>`:""}`;
    document.getElementById("back").onclick=showJournal; window.scrollTo(0,0);});
  const ex=document.getElementById("export");
  if(ex) ex.onclick=()=>{
    const txt=loadJournal().map(e=>
      `${new Date(e.date).toLocaleString("ru-RU")} | ${e.subject||""} | ${e.title}\n`+
      (e.complaint?`Жалоба / задача: ${e.complaint}\n`:"")+
      (e.text?e.text+"\n":"")+
      (e.steps||[]).map((s,i)=>`${i+1}. [${s.res||(s.done?"x":" ")}] ${s.step}${s.note?" — "+s.note:""}`).join("\n")+
      (e.conclusion?`\nВывод: ${e.conclusion}\n`:"")).join("\n---\n\n");
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([txt],{type:"text/plain;charset=utf-8"}));
    a.download="nbdiag-zhurnal.txt"; a.click(); URL.revokeObjectURL(a.href);};
}


/* ---------- главный экран: тип ноутбука и жалоба ---------- */
let nbType=null, nbSym=null;
const typeTitle=id=>(D.types.find(t=>t.id===id)||{}).title||id;
const symTitle=id=>(D.symptoms.find(s=>s.id===id)||{}).title||id;
function showHome(){
  setTab("home"); backFn=showHome;
  let h="<h2>Тип ноутбука</h2><div class='chips'>";
  h+=`<button class="chip ${!nbType?"on":""}" data-type="">Все</button>`;
  for(const t of D.types)
    h+=`<button class="chip ${nbType===t.id?"on":""}" data-type="${t.id}">${t.title}</button>`;
  h+="</div><h2>Что случилось</h2><div class='list'>";
  for(const s of D.symptoms) h+=`<button data-sym="${s.id}">${s.title}</button>`;
  h+="</div><h2>Все методики ("+ITEMS.length+")</h2><div class='list'>";
  for(const it of [...ITEMS].sort((a,b)=>a.title.localeCompare(b.title,"ru")))
    h+=itemButton(it);
  app.innerHTML=h+"</div>"; window.scrollTo(0,0);
  app.querySelectorAll("[data-type]").forEach(b=>b.onclick=()=>{nbType=b.dataset.type||null;showHome();});
  app.querySelectorAll("[data-sym]").forEach(b=>b.onclick=()=>{nbSym=b.dataset.sym;showFiltered();});
  bindItems();
}
function showFiltered(){
  setTab("home"); backFn=showFiltered;
  const items=ITEMS.filter(it=>it.symptoms.includes(nbSym) &&
    (!nbType || !it.types.length || it.types.includes(nbType)));
  let h=`<button class="back" id="back">← Назад</button>
    <h2>${symTitle(nbSym)}${nbType?" · "+typeTitle(nbType):""}</h2>`;
  h+=items.length? "<div class='list'>"+items.map(it=>itemButton(it)).join("")+"</div>"
                 : "<p class='muted'>Для этого типа методик по жалобе нет. Попробуй «Все» типы.</p>";
  app.innerHTML=h; window.scrollTo(0,0);
  document.getElementById("back").onclick=showHome; bindItems();
}
function showCalc(){ showHome(); }



/* ---------- навигация и офлайн ---------- */
function setTab(tab){
  document.querySelectorAll("#nav button").forEach(b=>b.classList.toggle("on",b.dataset.tab===tab));
}
document.querySelectorAll("#nav button").forEach(b=>b.onclick=()=>{
  ({home:showHome,search:showSearch,calc:showCalc,journal:showJournal})[b.dataset.tab]();
});
showHome();
if("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(()=>{});
