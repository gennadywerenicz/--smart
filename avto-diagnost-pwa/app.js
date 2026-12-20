"use strict";
/* АвтоДиагност PWA. Данные — data.js, собирается из тех же файлов,
   что и терминальная версия (methods/*.md + data/catalog.json),
   поэтому версии не расходятся. Журнал — localStorage телефона. */
const CAT = window.DATA.catalog;
const METHODS = window.DATA.methods;
const app = document.getElementById("app");
let vehicle = null;   // выбранный тип машины
let symptom = null;   // выбранный симптом

const esc = s => s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
const symTitle = id => (CAT.symptoms.find(s=>s.id===id)||{}).title || id;
const vehTitle = id => (CAT.vehicle_types.find(v=>v.id===id)||{}).title || id;

/* ---------- минимальный markdown ---------- */
function inline(s){
  return esc(s)
    .replace(/`([^`]+)`/g,"<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g,"$1<em>$2</em>");
}
function md(text){
  const lines = text.split("\n"); let html="", i=0, list=null;
  const closeList=()=>{ if(list){html+="</"+list+">"; list=null;} };
  while(i<lines.length){
    const line=lines[i];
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
      const n=Math.min(m[1].length,3); html+=`<h${n}>${inline(m[2])}</h${n}>`; i++; continue; }
    if(line.startsWith("> ")){ closeList(); let buf=[];
      while(i<lines.length && lines[i].startsWith(">")) buf.push(lines[i++].replace(/^>\s?/,""));
      html+="<blockquote>"+inline(buf.join(" "))+"</blockquote>"; continue; }
    if(m=line.match(/^\s*[-*]\s+(.*)/)){ if(list!=="ul"){closeList();html+="<ul>";list="ul";}
      html+="<li>"+inline(m[1])+"</li>"; i++; continue; }
    if(m=line.match(/^\s*\d+[.)]\s+(.*)/)){ if(list!=="ol"){closeList();html+="<ol>";list="ol";}
      html+="<li>"+inline(m[1])+"</li>"; i++; continue; }
    if(!line.trim()){ closeList(); i++; continue; }
    closeList(); let buf=[line.trim()]; i++;
    while(i<lines.length && lines[i].trim() && !/^(#{1,4}\s|>\s|\s*[-*]\s|\s*\d+[.)]\s|```|\s*\|)/.test(lines[i]))
      buf.push(lines[i++].trim());
    html+="<p>"+inline(buf.join(" "))+"</p>";
  }
  closeList(); return html;
}

/* ---------- чек-лист: та же логика, что extract_checklist в core.py ---------- */
function extractChecklist(text){
  const lines=text.split("\n");
  const seen=lines.some(l=>l.startsWith("#")&&l.toLowerCase().includes("чек"));
  let inCheck=false; const steps=[];
  const re=/^\s*(?:[-*]\s*\[[ xX]\]\s*|\d+[.)]\s+)(.+)$/;
  for(const line of lines){
    if(line.startsWith("## ")){ inCheck=line.toLowerCase().includes("чек"); continue; }
    if(line.startsWith("#")) continue;
    if(seen && !inCheck) continue;
    const m=line.match(re);
    if(m) steps.push(m[1].trim());
    else if(steps.length && line.trim() && (line.startsWith("  ")||line.startsWith("\t")))
      steps[steps.length-1]+=" "+line.trim();
  }
  return steps;
}

/* ---------- экраны ---------- */
function methodButton(file, extra){
  const meta=CAT.methods[file];
  return `<button data-method="${file}">${esc(METHODS[file].title)}
    <span class="meta">${meta.hv?'<span class="hv">высокое напряжение</span> · ':''}${meta.vehicles.map(vehTitle).join(", ")}</span>${extra||""}</button>`;
}
function bindMethods(){
  app.querySelectorAll("[data-method]").forEach(b=>b.onclick=()=>showMethod(b.dataset.method));
}
function showHome(){
  setTab("home");
  let h="<h2>Тип машины</h2><div class='chips'>";
  h+=`<button class="chip ${!vehicle?"on":""}" data-veh="">Все</button>`;
  for(const v of CAT.vehicle_types)
    h+=`<button class="chip ${vehicle===v.id?"on":""}" data-veh="${v.id}">${v.title}</button>`;
  h+="</div><h2>Жалоба / тема</h2><div class='list'>";
  for(const s of CAT.symptoms)
    h+=`<button data-sym="${s.id}">${s.title}</button>`;
  h+="</div><h2>Все методики (44)</h2><div class='list'>";
  for(const f of Object.keys(METHODS).sort((a,b)=>METHODS[a].title.localeCompare(METHODS[b].title,"ru")))
    h+=methodButton(f);
  app.innerHTML=h+"</div>"; window.scrollTo(0,0);
  app.querySelectorAll("[data-veh]").forEach(b=>b.onclick=()=>{vehicle=b.dataset.veh||null;showHome();});
  app.querySelectorAll("[data-sym]").forEach(b=>b.onclick=()=>{symptom=b.dataset.sym;showFiltered();});
  bindMethods();
}
function showFiltered(){
  setTab("home");
  const files=Object.keys(METHODS).filter(f=>{
    const m=CAT.methods[f];
    return m.symptoms.includes(symptom) && (!vehicle||m.vehicles.includes(vehicle));
  });
  let h=`<button class="back" id="back">← Назад</button>
    <h2>${symTitle(symptom)}${vehicle?" · "+vehTitle(vehicle):""}</h2>`;
  if(vehicle && ["gibrid48","hev","phev","erev","ev"].includes(vehicle))
    h+=`<div class="card"><span class="hv">Высокое напряжение.</span> Сначала методика безопасности HV, оранжевые провода руками не трогаем.</div>`;
  h+=files.length? "<div class='list'>"+files.map(f=>methodButton(f)).join("")+"</div>"
                 : "<p class='muted'>Для этого типа машины методик по жалобе нет. Попробуй «Все» типы.</p>";
  app.innerHTML=h; window.scrollTo(0,0);
  document.getElementById("back").onclick=showHome; bindMethods();
}
function showMethod(file){
  const m=METHODS[file];
  app.innerHTML=`<button class="back" id="back">← Назад</button>
    <div class="row"><button class="btn-accent" id="check">Чек-лист по шагам</button></div>
    <div class="md">${md(m.text)}</div>`;
  window.scrollTo(0,0);
  document.getElementById("back").onclick=()=> symptom?showFiltered():showHome();
  document.getElementById("check").onclick=()=>showChecklist(file);
}
function showChecklist(file){
  const steps=extractChecklist(METHODS[file].text);
  const state=steps.map(()=>({done:false,res:"",note:""}));
  let h=`<button class="back" id="back">← К методике</button><h2>${esc(METHODS[file].title)}</h2>
    <label>Машина (марка, модель, год)<input type="text" id="car" placeholder="например Opel Astra G 2001"></label>
    <label>Жалоба<input type="text" id="complaint"></label>`;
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
  document.getElementById("back").onclick=()=>showMethod(file);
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
    const entry={date:new Date().toISOString(), method:METHODS[file].title,
      car:document.getElementById("car").value, complaint:document.getElementById("complaint").value,
      conclusion:document.getElementById("conclusion").value,
      steps:steps.map((s,i)=>({step:s,...state[i]}))};
    const j=loadJournal(); j.unshift(entry); localStorage.setItem("avdiag-journal",JSON.stringify(j));
    document.getElementById("saved").innerHTML='<div class="result">Сохранено в журнал на этом телефоне.</div>';
  };
}

/* ---------- поиск по симптому: слова, счёт вхождений, заголовок весомее ---------- */
function showSearch(){
  setTab("search");
  app.innerHTML=`<h2>Поиск по симптому и тексту</h2>
    <input type="search" id="q" placeholder="например: не заводится, щелчки, VP44, утечка">
    <div class="list" id="hits"></div>`;
  const q=document.getElementById("q"); q.focus();
  q.oninput=()=>{
    const words=q.value.toLowerCase().split(/[^a-zа-яё0-9]+/i).filter(w=>w.length>2);
    const box=document.getElementById("hits");
    if(!words.length){box.innerHTML="";return;}
    const scored=[];
    for(const f of Object.keys(METHODS)){
      const title=METHODS[f].title.toLowerCase(), text=METHODS[f].text.toLowerCase();
      let score=0, firstPos=-1;
      for(const w of words){
        const stem=w.slice(0,Math.max(4,w.length-2));
        if(title.includes(stem)) score+=10;
        let pos=text.indexOf(stem), cnt=0;
        while(pos>=0 && cnt<20){ cnt++; if(firstPos<0)firstPos=pos; pos=text.indexOf(stem,pos+1); }
        score+=cnt;
      }
      if(score>0){
        const raw=METHODS[f].text;
        const snip=firstPos>=0? raw.slice(Math.max(0,firstPos-60),firstPos+120).replace(/\s+/g," ") : "";
        scored.push({f,score,snip});
      }
    }
    scored.sort((a,b)=>b.score-a.score);
    box.innerHTML=scored.slice(0,15).map(x=>
      methodButton(x.f,`<span class="snippet">…${esc(x.snip)}…</span>`)).join("")
      || "<p class='muted'>Ничего не нашлось. Попробуй другое слово.</p>";
    bindMethods();
  };
}

/* ---------- калькуляторы: формулы те же, что в core.py ---------- */
function showCalc(){
  setTab("calc");
  app.innerHTML=`<h2>Падение напряжения на проводе</h2>
    <label>Ток, А<input type="number" id="cur" value="40" inputmode="decimal"></label>
    <label>Длина провода в одну сторону, м<input type="number" id="len" value="2.5" inputmode="decimal"></label>
    <label>Сечение, мм²<input type="number" id="sec" value="16" inputmode="decimal"></label>
    <label>Материал</label><div class="chips">
      <button class="chip on" data-mat="0.0175">Медь</button>
      <button class="chip" data-mat="0.028">Алюминий</button></div>
    <p class="muted">Считается туда и обратно, система 12 В.</p>
    <button class="btn-accent" id="go1">Посчитать</button><div id="r1"></div>
    <h2>Утечка тока на стоянке</h2>
    <label>Утечка, мА<input type="number" id="ma" value="85" inputmode="decimal"></label>
    <label>Ёмкость батареи, А·ч<input type="number" id="ah" value="60" inputmode="decimal"></label>
    <button class="btn-accent" id="go2">Посчитать</button><div id="r2"></div>`;
  let rho=0.0175;
  app.querySelectorAll("[data-mat]").forEach(b=>b.onclick=()=>{
    rho=parseFloat(b.dataset.mat);
    app.querySelectorAll("[data-mat]").forEach(x=>x.classList.toggle("on",x===b));});
  const num=id=>parseFloat(document.getElementById(id).value.replace(",","."));
  document.getElementById("go1").onclick=()=>{
    const cur=num("cur"), len=num("len"), sec=num("sec");
    const box=document.getElementById("r1");
    if(!(cur>0&&len>0&&sec>0)){box.innerHTML='<div class="result">Заполни ток, длину и сечение числами больше нуля.</div>';return;}
    const r=rho*len*2/sec, drop=cur*r, pct=drop/12*100, power=drop*cur;
    const verdict=drop<=0.1?"норма для большинства силовых цепей"
      :drop<=0.3?"допустимо только если мануал разрешает; искать запас"
      :drop<=0.5?"много: потребитель недополучает питание"
      :"аварийно много: цепь, масса или сечение не годятся";
    box.innerHTML=`<div class="result">Ток: ${cur} А
Сопротивление цепи: ${r.toFixed(4)} Ом
Падение напряжения: ${drop.toFixed(3)} В (${pct.toFixed(1)}% от системы)
Тепло на плохом участке: ${power.toFixed(1)} Вт
Вывод: ${verdict}</div>`;};
  document.getElementById("go2").onclick=()=>{
    const ma=num("ma"), ah=num("ah");
    const box=document.getElementById("r2");
    if(!(ma>0&&ah>0)){box.innerHTML='<div class="result">Заполни утечку и ёмкость числами больше нуля.</div>';return;}
    const perDay=ma/1000*24, toReserve=ah*0.5/perDay, toEmpty=ah/perDay;
    const verdict=ma<=30?"обычно норма для спящей машины"
      :ma<=50?"верхняя граница, смотреть комплектацию и сон блоков"
      :ma<=100?"много: батарея будет садиться на стоянке"
      :"авария: потребитель не спит или цепь замкнута";
    box.innerHTML=`<div class="result">Утечка: ${ma} мА
Съедает: ${perDay.toFixed(2)} А·ч в сутки
До резервного уровня батареи: ${toReserve.toFixed(1)} суток
До полного разряда по расчёту: ${toEmpty.toFixed(1)} суток
Вывод: ${verdict}</div>`;};
}

/* ---------- журнал ---------- */
function loadJournal(){
  try{ return JSON.parse(localStorage.getItem("avdiag-journal")||"[]"); }catch(e){ return []; }
}
function showJournal(){
  setTab("journal");
  const j=loadJournal();
  let h="<h2>Журнал на этом телефоне</h2>";
  if(!j.length) h+="<p class='muted'>Пусто. Открой методику, пройди чек-лист и сохрани.</p>";
  j.forEach((e,i)=>{
    const d=new Date(e.date).toLocaleString("ru-RU");
    h+=`<div class="card"><strong>${esc(e.car||"Машина не указана")}</strong>
      <div class="muted">${d} · ${esc(e.method)}</div>
      ${e.complaint?`<div>Жалоба: ${esc(e.complaint)}</div>`:""}
      ${e.conclusion?`<div>Вывод: ${esc(e.conclusion)}</div>`:""}
      <div class="row" style="margin-top:10px">
        <button data-view="${i}">Открыть</button><button data-del="${i}">Удалить</button></div></div>`;
  });
  if(j.length) h+=`<p><button class="btn-accent" id="export">Скачать журнал файлом (.txt)</button></p>`;
  app.innerHTML=h; window.scrollTo(0,0);
  app.querySelectorAll("[data-del]").forEach(b=>b.onclick=()=>{
    const jj=loadJournal(); jj.splice(+b.dataset.del,1);
    localStorage.setItem("avdiag-journal",JSON.stringify(jj)); showJournal();});
  app.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>{
    const e=loadJournal()[+b.dataset.view];
    app.innerHTML=`<button class="back" id="back">← Журнал</button>
      <h2>${esc(e.car||"Машина не указана")}</h2>
      <p class="muted">${new Date(e.date).toLocaleString("ru-RU")} · ${esc(e.method)}</p>
      ${e.complaint?`<p>Жалоба: ${esc(e.complaint)}</p>`:""}
      ${e.steps.map((s,i)=>`<div class="card">${i+1}. ${inline(s.step)}
        <div class="muted">${s.res||(s.done?"отмечено":"не отмечено")}${s.note?" · "+esc(s.note):""}</div></div>`).join("")}
      ${e.conclusion?`<p>Вывод: ${esc(e.conclusion)}</p>`:""}`;
    document.getElementById("back").onclick=showJournal; window.scrollTo(0,0);});
  const ex=document.getElementById("export");
  if(ex) ex.onclick=()=>{
    const txt=loadJournal().map(e=>
      `${new Date(e.date).toLocaleString("ru-RU")} | ${e.car} | ${e.method}\nЖалоба: ${e.complaint}\n`+
      e.steps.map((s,i)=>`${i+1}. [${s.res||(s.done?"x":" ")}] ${s.step}${s.note?" — "+s.note:""}`).join("\n")+
      `\nВывод: ${e.conclusion}\n`).join("\n---\n\n");
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([txt],{type:"text/plain;charset=utf-8"}));
    a.download="avdiag-zhurnal.txt"; a.click(); URL.revokeObjectURL(a.href);};
}

/* ---------- навигация и офлайн ---------- */
function setTab(tab){
  document.querySelectorAll("#nav button").forEach(b=>b.classList.toggle("on",b.dataset.tab===tab));
}
document.querySelectorAll("#nav button").forEach(b=>b.onclick=()=>{
  ({home:showHome,search:showSearch,calc:showCalc,journal:showJournal})[b.dataset.tab]();
});
showHome();
if("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(()=>{});
