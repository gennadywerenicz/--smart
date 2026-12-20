
"use strict";
/* МК-Навигатор PWA. Данные — data.js, собирается из тех же файлов,
   что и терминальная версия, поэтому версии не расходятся.
   Журнал — localStorage телефона. */
const D = window.DATA, ITEMS = D.items;
const byId = {}; ITEMS.forEach(it => byId[it.id] = it);
const app = document.getElementById("app");
const JKEY = "mknav-journal";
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
    <label>Проект / плата<input type="text" id="subject" placeholder="например Nucleo-G474RE"></label>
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
    <input type="search" id="q" placeholder="например: JTAG, кольцевой буфер, hard fault, CAN">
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
    a.download="mknav-zhurnal.txt"; a.click(); URL.revokeObjectURL(a.href);};
}


/* ---------- главный экран: методики по разделам и учебник ---------- */
function showHome(){
  setTab("home"); backFn=showHome;
  const methods=ITEMS.filter(it=>it.group==="methods");
  const textbook=ITEMS.filter(it=>it.group==="textbook");
  let h=`<p><button class="btn-accent" id="wizard">Мастер нового проекта: выбор архитектуры</button></p>`;
  h+="<h2>Методики ("+methods.length+")</h2>";
  for(const sec of D.sections){
    const inSec=methods.filter(it=>it.category===sec);
    if(!inSec.length) continue;
    h+=`<h2>${esc(sec)}</h2><div class='list'>`+inSec.map(it=>itemButton(it)).join("")+"</div>";
  }
  h+=`<h2>Учебник STM32G474 (${textbook.length} файлов)</h2><div class='list'>`;
  const cats=[...new Set(textbook.map(it=>it.category))].sort();
  for(const c of cats){
    const n=textbook.filter(it=>it.category===c).length;
    h+=`<button data-tbcat="${esc(c)}">${esc(c)}<span class="meta">${n} файлов</span></button>`;
  }
  app.innerHTML=h+"</div>"; window.scrollTo(0,0);
  document.getElementById("wizard").onclick=showWizard;
  app.querySelectorAll("[data-tbcat]").forEach(b=>b.onclick=()=>showTextbookCat(b.dataset.tbcat));
  bindItems();
}
function showTextbookCat(cat){
  setTab("home"); backFn=()=>showTextbookCat(cat);
  const items=ITEMS.filter(it=>it.group==="textbook"&&it.category===cat);
  app.innerHTML=`<button class="back" id="back">← Назад</button><h2>${esc(cat)}</h2>
    <div class='list'>${items.map(it=>itemButton(it)).join("")}</div>`;
  window.scrollTo(0,0);
  document.getElementById("back").onclick=showHome; bindItems();
}
/* Мастер: та же логика decide_architecture, что в mknav/core.py */
const WIZ=[
 ["radio","Нужно радио (Wi-Fi/BLE) в самом устройстве?",
  [["wifi","Wi-Fi"],["ble","BLE"],["both","Wi-Fi и BLE"],["none","Не нужно"]]],
 ["determinism","Есть жёсткие сроки реакции (двигатель, защита, захват импульсов точнее ~10 мкс)?",
  [["hard","Да, жёсткие"],["soft","Мягкие"],["none","Нет"]]],
 ["analog","Аналоговая часть: сколько каналов и какая точность?",
  [["precise","Точная"],["ordinary","Обычная"],["none","Нет"]]],
 ["power","Питание и потребление?",
  [["battery_years","Батарея на годы"],["battery_months","Батарея на месяцы"],
   ["mains","Сеть"],["auto","Автомобиль"]]],
 ["interfaces","Главные интерфейсы к внешнему миру?",
  [["can","CAN"],["rs485","RS485"],["uart_i2c_spi","UART/I2C/SPI"],
   ["usb","USB"],["ethernet","Ethernet"],["mixed","Смешанные"]]],
 ["environment","Среда работы?",
  [["auto","Автомобиль"],["industrial","Промышленность"],["home","Дом"],["outdoor","Улица"]]],
 ["complexity","Сложность логики?",
  [["simple","Простая"],["medium","Средняя"],["complex","Сложная"]]],
 ["update","Обновление прошивки после установки?",
  [["ota","OTA по воздуху"],["wired","Проводом"],["none","Не нужно"]]],
 ["safety","Цена отказа устройства?",
  [["danger","Опасность"],["money","Деньги"],["comfort","Комфорт"]]],
];
function showWizard(){
  setTab("home"); backFn=showWizard;
  const answers={};
  let h=`<button class="back" id="back">← Назад</button><h2>Мастер нового проекта</h2>
    <label>Название проекта<input type="text" id="wname" placeholder="например: контроллер теплицы"></label>`;
  WIZ.forEach(([key,q,opts],qi)=>{
    h+=`<h2>${qi+1}. ${esc(q)}</h2><div class="chips">`+
      opts.map(([v,t])=>`<button class="chip" data-wq="${key}" data-wv="${v}">${t}</button>`).join("")+"</div>";
  });
  h+=`<p><button class="btn-accent" id="wgo">Получить архитектуру</button></p><div id="wres"></div>`;
  app.innerHTML=h; window.scrollTo(0,0);
  document.getElementById("back").onclick=showHome;
  app.querySelectorAll("[data-wq]").forEach(b=>b.onclick=()=>{
    answers[b.dataset.wq]=b.dataset.wv;
    app.querySelectorAll(`[data-wq="${b.dataset.wq}"]`).forEach(x=>x.classList.toggle("on",x===b));});
  document.getElementById("wgo").onclick=()=>{
    const a=answers, reasons=[], needInfo=[], needManual=[], nxt=[];
    const radio=a.radio||"none", hard=a.determinism==="hard", precise=a.analog==="precise";
    let platform;
    if((radio==="wifi"||radio==="both")&&hard){
      platform="Связка: ESP32-S3 (радио, интерфейс, хранение) + STM32G4 (быстрая детерминированная часть)";
      reasons.push("Wi-Fi и жёсткие сроки в одном кристалле ESP32 конфликтуют: стек Wi-Fi даёт задержки прерываний, которые двигатель/защита не прощают.");
      nxt.push("vybor-stm32-esp32","preryvaniya-prioritety");
    } else if(radio==="wifi"||radio==="both"||radio==="ble"){
      platform="ESP32 (S3 — с запасом и USB, C3/C6 — дешевле и меньше)";
      reasons.push("Радио встроено, ESP-IDF даёт стек Wi-Fi/BLE, OTA и файловую систему из коробки.");
      nxt.push("vybor-esp32","wifi-ble-espnow","interface-pc-telefon","mqtt-mosquitto","bootloader-ota");
      if(precise){ reasons.push("Точная аналоговая часть на ESP32 слабая: внешний ADC по SPI/I2C или отдельный STM32."); nxt.push("adc-dac-datchiki"); }
    } else if(hard||precise){
      platform="STM32 (G4 — моторы/аналог/быстрые таймеры, F4/H7 — запас производительности, G0/F0 — дёшево)";
      reasons.push("Детерминированные прерывания, сильные таймеры и ADC, предсказуемое поведение без радиостека.");
      nxt.push("vybor-semeystva-stm32","preryvaniya-prioritety","dma");
    } else {
      platform="STM32G0/G4 или ESP32-C3 — решает цена, наличие и знакомство; радио не нужно, жёстких сроков нет";
      reasons.push("Задача не требует ни радио, ни жёсткой детерминированности: бери то, что есть на складе и чем умеешь отлаживать.");
      nxt.push("vybor-stm32-esp32");
    }
    if(a.power==="battery_years"){
      reasons.push("Годы от батареи: глубокий сон, потребление считается в микроамперах, радио — короткими сеансами; STM32L/G0 или ESP32-C3/H2 с дисциплиной сна.");
      needInfo.push("need_info: ёмкость батареи, допустимый средний ток, частота пробуждений — без цифр срок жизни не считается.");
      nxt.push("pitanie");
    }
    if(a.power==="auto"||a.environment==="auto"){
      reasons.push("Автомобильная сеть: load dump, обратная полярность, просадки при стартере — защита питания обязательна, не опция.");
      nxt.push("pitanie","zashita-vhodov-vyhodov");
    }
    if(a.interfaces==="can"){ nxt.push("can");
      needManual.push("need_manual: datasheet трансивера CAN и reference manual МК, раздел FDCAN/BxCAN — битрейт и sample point считать по формулам оттуда, не по памяти."); }
    if(a.interfaces==="rs485") nxt.push("rs485-modbus");
    if(a.interfaces==="ethernet"){
      reasons.push("Ethernet: STM32F4/H7 с MAC+PHY или ESP32 с внешним PHY; стек LwIP, память под буферы закладывать сразу.");
      needInfo.push("need_info: нужен ли веб-интерфейс, Modbus TCP, скорость 10/100 — от этого объём стека.");
      nxt.push("interface-pc-telefon","mqtt-mosquitto");
    }
    if(a.update==="ota"){
      reasons.push("OTA: два банка/раздела, откат при неудаче, CRC или подпись образа; обновление без отката — кирпич по расписанию.");
      nxt.push("bootloader-ota");
    }
    if(a.safety==="danger"){
      reasons.push("Цена отказа — опасность: fail-safe состояния, watchdog с окном, независимая аппаратная защита там, где софт не успевает.");
      nxt.push("trebovaniya-bezopasnost","watchdog-brownout-failsafe");
    }
    let structure;
    if(a.complexity==="simple"){
      structure="Без ОС: суперцикл + конечные автоматы + неблокирующие таймеры (millis-паттерн). Прерывания только фиксируют события.";
      nxt.push("millis-neblokiruyushie","sostoyaniya-avtomat");
    } else if(a.complexity==="complex"){
      structure="FreeRTOS: задачи по подсистемам, приоритеты по срокам, очереди вместо общих переменных, стек каждой задачи измерен, а не угадан.";
      nxt.push("freertos-zadachi","ocheredi-steki-kucha");
    } else {
      structure="Без ОС или лёгкая кооперативная схема: автоматы по подсистемам, кольцевые буферы между ISR и логикой. FreeRTOS — только если появились блокирующие ожидания нескольких независимых потоков.";
      nxt.push("sostoyaniya-avtomat","bufery-kolcevye");
    }
    needInfo.push("need_info: список входов/выходов с уровнями и скоростями, бюджет тока, габариты и разъёмы — без таблицы пинов выбор корпуса не делается.");
    nxt.push("periferiya-piny");
    const uniq=[...new Set(nxt)].filter(id=>byId[id]);
    const name=document.getElementById("wname").value||"Проект без названия";
    const text=`${name}\nПлатформа: ${platform}\n\nПочему:\n`+reasons.map(r=>"- "+r).join("\n")+
      `\n\nСтруктура программы: ${structure}\n`+
      (needInfo.length?"\n"+needInfo.join("\n")+"\n":"")+
      (needManual.length?"\n"+needManual.join("\n")+"\n":"");
    document.getElementById("wres").innerHTML=
      `<div class="result">${esc(text)}</div>
       <h2>Следующие методики</h2><div class='list'>`+
       uniq.map(id=>itemButton(byId[id])).join("")+
       `</div><p><button class="btn-accent" id="wsave">Сохранить в журнал</button></p><div id="wsaved"></div>`;
    bindItems();
    document.getElementById("wsave").onclick=()=>{
      const j=loadJournal();
      j.unshift({date:new Date().toISOString(),kind:"мастер проекта",title:name,
                 subject:name,complaint:"",conclusion:platform,text,steps:[]});
      localStorage.setItem(JKEY,JSON.stringify(j));
      document.getElementById("wsaved").innerHTML='<div class="result">Сохранено в журнал на этом телефоне.</div>';
    };
    document.getElementById("wres").scrollIntoView({behavior:"smooth"});
  };
}


/* ---------- калькуляторы: формулы те же, что в mknav/core.py ---------- */
function showCalc(){
  setTab("calc");
  app.innerHTML=`
    <h2>Делитель напряжения</h2>
    <label>Vin, В<input type="number" id="d_vin" value="24" inputmode="decimal"></label>
    <label>R1 сверху, Ом<input type="number" id="d_r1" value="47000" inputmode="decimal"></label>
    <label>R2 к земле, Ом<input type="number" id="d_r2" value="10000" inputmode="decimal"></label>
    <button class="btn-accent" id="go_d">Посчитать</button><div id="r_d"></div>
    <h2>Ошибка скорости UART</h2>
    <label>Частота шины периферии, Гц<input type="number" id="u_fck" value="170000000" inputmode="decimal"></label>
    <label>Скорость, бод<input type="number" id="u_baud" value="115200" inputmode="decimal"></label>
    <button class="btn-accent" id="go_u">Посчитать</button><div id="r_u"></div>
    <h2>Размер кольцевого буфера</h2>
    <label>Поток, байт/с<input type="number" id="b_bps" value="11520" inputmode="decimal"></label>
    <label>Худшая задержка обработки, мс<input type="number" id="b_lat" value="50" inputmode="decimal"></label>
    <button class="btn-accent" id="go_b">Посчитать</button><div id="r_b"></div>
    <h2>Срок жизни от батареи</h2>
    <label>Ёмкость батареи, мА·ч<input type="number" id="bat_cap" value="2400" inputmode="decimal"></label>
    <label>Ток сна, мкА<input type="number" id="bat_sleep" value="5" inputmode="decimal"></label>
    <label>Ток бодрствования, мА<input type="number" id="bat_wake" value="40" inputmode="decimal"></label>
    <label>Время бодрствования, мс<input type="number" id="bat_wms" value="200" inputmode="decimal"></label>
    <label>Период пробуждений, с<input type="number" id="bat_per" value="300" inputmode="decimal"></label>
    <button class="btn-accent" id="go_bat">Посчитать</button><div id="r_bat"></div>
    <h2>PID по Ziegler-Nichols</h2>
    <label>Ku — усиление на границе колебаний<input type="number" id="p_ku" value="8" inputmode="decimal"></label>
    <label>Tu — период колебаний, с<input type="number" id="p_tu" value="12" inputmode="decimal"></label>
    <button class="btn-accent" id="go_p">Посчитать</button><div id="r_p"></div>
    <h2>Сопротивление NTC по делителю</h2>
    <label>R фиксированный сверху, Ом<input type="number" id="n_rf" value="10000" inputmode="decimal"></label>
    <label>Vcc делителя, В<input type="number" id="n_vcc" value="3.3" inputmode="decimal"></label>
    <label>Напряжение на NTC, В<input type="number" id="n_vadc" value="1.65" inputmode="decimal"></label>
    <button class="btn-accent" id="go_n">Посчитать</button><div id="r_n"></div>
    <h2>Оценка стека</h2>
    <label>Локальные переменные глубокого вызова, байт<input type="number" id="s_local" value="256" inputmode="decimal"></label>
    <label>Глубина вложенности вызовов<input type="number" id="s_depth" value="6" inputmode="decimal"></label>
    <button class="btn-accent" id="go_s">Посчитать</button><div id="r_s"></div>`;
  const num=id=>parseFloat(document.getElementById(id).value.replace(",","."));
  const put=(id,t)=>document.getElementById(id).innerHTML='<div class="result">'+esc(t)+"</div>";
  document.getElementById("go_d").onclick=()=>{
    const vin=num("d_vin"),r1=num("d_r1"),r2=num("d_r2");
    if(!(r1+r2>0)) return put("r_d","Сопротивления должны быть больше нуля.");
    put("r_d",`Vout = ${(vin*r2/(r1+r2)).toFixed(3)} В, ток делителя ${(vin/(r1+r2)*1000).toFixed(3)} мА.\nПроверь: Vout при максимальном Vin не выше питания МК + 0,3 В, а импеданс делителя не мешает ADC (время выборки!).`);};
  document.getElementById("go_u").onclick=()=>{
    const fck=num("u_fck"),baud=num("u_baud");
    if(!(baud>0&&fck>0)) return put("r_u","Частота и скорость должны быть больше нуля.");
    const brr=Math.round(fck/baud);
    if(brr<1) return put("r_u","Скорость слишком велика для этой частоты.");
    const actual=fck/brr, err=(actual-baud)/baud*100;
    const verdict=Math.abs(err)<1?"норма":Math.abs(err)<2?"граница":"СТОП, слишком много";
    put("r_u",`Фактически ${actual.toFixed(0)} бод, ошибка ${err>=0?"+":""}${err.toFixed(2)}% — ${verdict}. Суммарно с партнёром держи < 2%.`);};
  document.getElementById("go_b").onclick=()=>{
    const bps=num("b_bps"),lat=num("b_lat");
    if(!(bps>0&&lat>0)) return put("r_b","Поток и задержка должны быть больше нуля.");
    const need=bps*lat/1000*2; let size=16; while(size<need) size*=2;
    put("r_b",`Буфер ${size} байт (поток × задержка × запас 2, степень двойки). Переполнение должно считаться счётчиком, а не молчать.`);};
  document.getElementById("go_bat").onclick=()=>{
    const cap=num("bat_cap"),sleep=num("bat_sleep"),wake=num("bat_wake"),
          wms=num("bat_wms"),per=num("bat_per");
    if(!(per>0)) return put("r_bat","Период должен быть больше нуля.");
    const duty=(wms/1000)/per;
    if(duty>1) return put("r_bat","Пробуждение длиннее периода.");
    const avg=sleep/1000*(1-duty)+wake*duty;
    if(!(avg>0)) return put("r_bat","Средний ток должен быть больше нуля.");
    const days=cap/avg/24;
    put("r_bat",`Средний ток ${(avg*1000).toFixed(1)} мкА, срок ${days.toFixed(0)} дней (${(days/365).toFixed(1)} года). Саморазряд и холод съедят ещё 20–40%, закладывай честно.`);};
  document.getElementById("go_p").onclick=()=>{
    const ku=num("p_ku"),tu=num("p_tu");
    if(!(ku>0&&tu>0)) return put("r_p","Ku и Tu должны быть больше нуля.");
    const rows=[["P",0.5*ku,null,null],["PI",0.45*ku,tu/1.2,null],["PID",0.6*ku,tu/2,tu/8]];
    put("r_p",rows.map(([n,kp,ti,td])=>`${n}: Kp=${kp.toPrecision(3)}`+
      (ti?`, Ti=${ti.toPrecision(3)} с (Ki=Kp/Ti=${(kp/ti).toPrecision(3)})`:"")+
      (td?`, Td=${td.toPrecision(3)} с (Kd=Kp*Td=${(kp*td).toPrecision(3)})`:"")).join("\n")+
      "\nЭто агрессивная стартовая точка. Начинай с Kp в 2–3 раза меньше и доводи по переходной характеристике, методика pid-naladka.");};
  document.getElementById("go_n").onclick=()=>{
    const rf=num("n_rf"),vcc=num("n_vcc"),vadc=num("n_vadc");
    if(!(vadc>0&&vadc<vcc)) return put("r_n","V_adc вне диапазона делителя (обрыв или КЗ?).");
    put("r_n",`R_NTC = ${(rf*vadc/(vcc-vadc)).toFixed(0)} Ом. Температуру бери по таблице производителя конкретного NTC или формуле Стейнхарта с его коэффициентами (need_manual: datasheet датчика).`);};
  document.getElementById("go_s").onclick=()=>{
    const local=num("s_local"),depth=Math.trunc(num("s_depth"));
    put("r_s",`Оценка стека ~${Math.trunc((local*depth+256)*1.5)} байт с запасом 1,5. Проверяй измерением: заполни стек паттерном 0xA5 и посмотри водяной знак после худшего сценария.`);};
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
