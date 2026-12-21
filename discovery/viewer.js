"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const data = JSON.parse($("state").textContent);
  const tasks = {
    peg: ["Штифт","Вставить штифт в боковое отверстие","Нужно развернуть штифт оранжевым концом к отверстию. Зазор с каждой стороны всего 3 мм. У робота 100 действий."],
    kits: ["Фигуры","Найти выемку и уложить деталь","Робот должен найти одну свободную фигурку, выбрать нужное углубление из трёх и совместить форму и угол. Лимит составляет 200 действий."],
    assembly: ["Сборка","Собрать три деревянные детали","Сначала нужно посадить вставку в рамку, затем надеть на неё крышку с пазом. Положения и углы трёх деталей меняются. Всего доступно 1 000 действий."],
    hang: ["Инструмент","Установить крюк и повесить ключ","Сначала робот вставляет стойку с крюком в основание, затем должен зацепить ключ большим кольцом и отпустить его. Обе части должны одновременно остаться на месте. Лимит составляет 1 000 действий."]
  };
  const labels = {initial:"Две независимые попытки",prefix:"Первые пять запросов",local:"Своя история",transfer:"С переносом",local_v0:"Своя история · только V=0",transfer_v0:"С переносом · только V=0"};
  const colors = {local:"#36449e",transfer:"#006451"};
  const events = {
    near:"Рука приблизилась к предмету",grasped:"Захват",lifted:"Подъём",
    entered:"Конец штифта у отверстия",at_slot:"Деталь над нужным местом",aligned:"Положение и угол совпали",
    first_piece_assembled:"Вставка установлена",lost_insert:"Вставка сместилась после установки",
    assembled:"Стойка установлена",lost_assembly:"Стойка сместилась после установки",
    hanging:"Ключ подвешен"
  };
  for(const [object,title] of Object.entries({piece_1:"Вставка",piece_2:"Крышка",frame:"Стойка",tool:"Ключ"})){
    events[object+"_near"]=title+" · приближение";
    events[object+"_grasped"]=title+" · захват";
    events[object+"_lifted"]=title+" · подъём";
  }
  const outcome = {S:["✓","yes","Успех"],M:["−","miss","Задача не завершена"],E:["×","bad","Ошибка"],I:["?","bad","Прервано"]};
  const query = new URLSearchParams(location.search);
  const from = (k,f,lo,hi) => {
    const n = parseInt(query.get(k),10);
    return Number.isInteger(n) && lo<=n && n<=hi?n:f;
  };
  let key = Object.hasOwn(tasks,query.get("task")) ? query.get("task") : "peg";
  let arm = query.get("arm")==="local"?"local":"transfer";
  let turn = from("turn",1,1,10);
  let variant = from("v",0,0,2);
  let sample = from("i",0,0,5);
  let scene = from("scene",-1,0,127);
  let panel = query.get("panel")==="train"?"train":"test";
  let videos=[], running=false, raf=0;
  function item(tag,text,cls) {
    const el = document.createElement(tag);
    if(text!==undefined) el.textContent = text;
    if(cls) el.className=cls;
    return el;
  }
  function button(text,action,active) {
    const btn=item("button",text);
    if(action) btn.addEventListener("click",action);
    else btn.disabled=true;
    if(active!==undefined)btn.setAttribute("aria-pressed",active?"true":"false");
    return btn;
  }
  const pad = n => String(n).padStart(2,"0");
  const signed = n => (n>0?"+":"") + n.toFixed(2).replace(".",",");
  const score = (a,k=key)=>data.scores.find(r=>r.task===k && r.arm===a);
  const effect = k=>data.effects.find(r=>r.task===k && r.a==="transfer" && r.b==="local");
  const current = (t=turn)=> data.rows[`${key}-${t<=5?"prefix":arm}-${pad(t)}`];
  function updateUrl(target) {
    const url=new URL(location.href);
    url.search=new URLSearchParams({task:key,arm,turn,v:variant,i:sample,scene,panel}).toString();
    if(target)url.hash=target;
    try{history.replaceState(null,"",url);}catch{/* Some file viewers block URL replacement. */}
    if(target)$(target).scrollIntoView();
  }
  function go(id,target="loop",whichSample=0) {
    const [name,v]=id.split(".");
    const r=data.rows[name];
    const switched=key!==r.task;
    key=r.task;
    if(r.arm!=="prefix")arm=r.arm;
    turn=r.turn;
    variant=Number(v||0);
    sample=whichSample;
    if(switched){scene=-1;results();showMovies();}
    experiment();
    updateUrl(target);
  }
  function rate(title,details,value,shade,click){
    const row=button("",click);
    row.className="rate";
    const line=item("span");
    line.append(item("span",title),item("b",details));
    const bar=item("i");
    bar.style.setProperty("--amount",value+"%");
    bar.style.setProperty("--color",shade);
    row.append(line,bar);
    $("rates").append(row);
    return row;
  }
  function results() {
    $("tasks").replaceChildren(...Object.entries(tasks).map(([id,t])=>{
      return button(t[0],()=>{
        key=id;turn=1;variant=sample=0;scene=-1;
        results();experiment();showMovies();updateUrl("result");
      },id===key);
    }));
    $("taskTitle").textContent=tasks[key][1];
    $("goal").textContent=tasks[key][2];
    $("rates").replaceChildren();
    for(const a of Object.keys(labels)){
      const s=score(a);
      function choose() {
        if(a.startsWith("local"))arm="local";
        if(a.startsWith("transfer"))arm="transfer";
        go(s.selected,"source");
      }
      const count = s.selected ? `${s.success} / ${s.n}` : "Нет программы";
      const node=rate(labels[a],count,s.pct,colors[a]||"#829197",s.selected?choose:null);
      node.title=s.selected?`${s.pct.toFixed(1)}% · интервал 95% от ${s.low.toFixed(1)} до ${s.high.toFixed(1)}%`:
        "В этом наборе не было допущенных программ. Все 128 позиций засчитаны как неудачи.";
    }
    $("ref").textContent="";
    if(key==="peg"){
      const ref=data.reference;
      rate("Инженерный ориентир",`${ref.wins} / ${ref.n}`,100*ref.wins/ref.n,"#99521b",null);
      $("ref").textContent="Прежний контроллер проверен на этих 128 стартах после завершения основного теста. Ранее он выполнил 1 982 из 2 048 вставок на другой выборке.";
    }
    const e=effect(key);
    $("effect").replaceChildren(
      item("strong",signed(e.difference_pp)+" п.п."),
      item("p",`Только с переносом удалось завершить ${e.gains} из 128 сцен. Только со своей историей — ${e.losses}.`),
      item("p",e.gains+e.losses?`Парный интервал 95% от ${signed(e.low)} до ${signed(e.high)} п.п.`:"На этих сценах исходы совпали. Один поиск не позволяет установить равенство методов.","fine")
    );
    $("events").replaceChildren();
    for(const [name,counts] of Object.entries(data.posthoc.events[key])){
      const tr=item("tr");
      for(const field of [events[name]||name,counts.local,counts.transfer])tr.append(item("td",field));
      $("events").append(tr);
    }
    $("free").hidden=key!=="assembly";
    if(key==="assembly")stability();
    chart();
  }
  function stability(){
    const {summary:s,trials}=data.settling;
    $("freeSummary").textContent=`Уникальных успешных эпизодов на всех этапах — ${s.replays}. Через секунду условие выполнялось в ${s.after_1s}, при каждой из 20 проверок — в ${s.every_sample}.`;
    const phase={prefix:"Общий этап",fork:"Продолжение",validation:"Отбор",test:"Тест"};
    const angle=x=>Number(x).toLocaleString("ru-RU",{maximumFractionDigits:1})+"°";
    $("freeRows").replaceChildren(...trials.map(r=>{
      const tr=item("tr"), name=item("td");
      name.append(button(r.version,()=>go(r.version,"source",["fork","prefix"].includes(r.stage)?+r.index:0)));
      tr.append(
        item("td",phase[r.stage]+" · "+(+r.index+1)),name,
        item("td",r.first_loss_ms?r.first_loss_ms+" мс":"—"),
        item("td",r.after_1s==="True"?"Собрано":"Условие нарушено"),
        item("td",angle(r.angle_deg_start)+" → "+angle(r.angle_deg_end))
      );
      return tr;
    }));
  }
  function chart(){
    const root=$("chart");
    root.replaceChildren(item("h4","Лучший результат на учебных сценах"));
    const ns="http://www.w3.org/2000/svg";
    function svg(tag,attrs,parent,txt){
      const el=document.createElementNS(ns,tag);
      for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
      if(txt!==undefined)el.textContent=txt;
      parent.append(el);return el;
    }
    const graph=svg("svg",{viewBox:"0 0 448 202",role:"img","aria-label":"Успехи на шести учебных сценах по номеру запроса"},root);
    const x=t=>25+44*(t-1),y=w=>148-21*w;
    svg("rect",{x:25,y:14,width:198,height:134,fill:"#f1f5f4"},graph);
    for(let i=0;i<=6;i+=2){
      svg("line",{x1:25,y1:y(i),x2:421,y2:y(i),stroke:"#d5dfdf"},graph);
      svg("text",{x:7,y:y(i)+5},graph,i);
    }
    for(let i=1;i<=10;i++)svg("text",{x:x(i),y:169,"text-anchor":"middle"},graph,i);
    for(const a of ["transfer","local"]){
      const vals=data.learning.filter(r=>r.task===key&&r.arm===a);
      const points=vals.map((r,i)=>(i?"H":"M")+x(r.call)+(i?" V":" ")+y(r.best_training)).join(" ");
      const isLocal=a==="local",left=isLocal?24:227;
      const style={stroke:colors[a],"stroke-width":isLocal?2.8:4.5,fill:"none","stroke-dasharray":isLocal?"5 5":"none"};
      svg("path",{...style,d:points},graph);
      svg("path",{...style,d:`M${left} 191h26`},graph);
      svg("text",{x:left+32,y:196},graph,labels[a]);
    }
  }
  function overall(){
    const rows=Object.values(data.rows);
    for(const [qty,text] of [[rows.length,"запросов"],[rows.filter(r=>r.versions.length).length,"программ допущено"],[rows.reduce((n,r)=>n+r.versions.length,0),"вариантов"],[4,"задачи"]]){
      const cell=item("div");cell.append(item("strong",qty),text);$("totals").append(cell);
    }
    for(const k of [...Object.keys(tasks),"mean"]){
      const e=effect(k);
      const label=a=>k==="mean"?(data.scores.filter(r=>r.arm===a).reduce((n,r)=>n+r.success,0)+" / 512"):(score(a,k).success+" / 128");
      const tr=item("tr");
      for(const v of [k==="mean"?"Все задачи":tasks[k][0],label("local"),label("transfer"),signed(e.difference_pp),e.gains+e.losses?`[${signed(e.low)}, ${signed(e.high)}]`:"—"])tr.append(item("td",v));
      $("all").append(tr);
    }
  }
  function experiment(){
    const row=current();
    $("branches").replaceChildren(...["local","transfer"].map(a=>button(labels[a],()=>{
      arm=a;sample=variant=0;experiment();
    },a===arm)));
    $("turns").replaceChildren();
    for(let i=1;i<=10;i++){
      const r=current(i);
      const best=r.status.length?Math.max(...r.status.map(s=>s.split("S").length-1))+"/6":"×";
      const card=button(String(i),()=>jump(i),i===turn);
      card.append(item("small",best));card.title=r.name;
      $("turns").append(card);
    }
    $("prev").disabled=turn===1;
    $("next").disabled=turn===10;
    $("which").textContent=`${tasks[key][0]} · ${row.name}`;
    $("family").textContent=turn<=2?"Независимая программа":turn<=5?"Общая история":labels[arm];
    $("notes").replaceChildren();
    for(const [field,title] of Object.entries({hypothesis:"Гипотеза",expect:"Предсказание",variants:"Варианты",signals:"Измерения",learned:"Что выяснилось",transfer:"Откуда взята идея"})){
      if(row.claims[field])$("notes").append(item("dt",title),item("dd",row.claims[field]));
    }
    if(!$("notes").children.length)$("notes").append(item("p","В ответе нет разметки гипотезы."));
    $("reject").textContent=row.problem?`Испытаний не было. ${row.problem}`:"";
    $("reject").className="bad";
    $("measured").hidden=!row.versions.length;
    $("reject").hidden=!!row.versions.length;
    if(variant>=row.versions.length)variant=0;
    const donor=data.reuse[row.name];
    const share=$("sharing");
    share.replaceChildren();
    if(donor?.reports_shown){
      share.append(item("strong","Опыт, доступный в этом запросе"));
      const links=item("div");
      for(const src of donor.reports_shown.split(" ")){
        links.append(button(src+(donor.reference_example===src?" · с кодом":""),()=>go(src)));
      }
      share.append(links);
      if(donor.lines){
        share.append(item("p",`В строках ${donor.new_start}–${donor.new_end} найдена новая для этой ветки последовательность из ${donor.lines} строк примера. Это совпадение исходников, его эффект нужно проверять отдельно.`));
      }else{
        share.append(item("p","Длинного дословного совпадения с показанным примером не найдено. Модель могла выразить идею иначе."));
      }
    } else if(turn>5) {
      share.append(item("span","В этом запросе нет программ других задач."));
    }
    $("prompt").textContent=data.requests[row.name].map(m=>m.role.toUpperCase()+"\n\n"+m.content).join("\n\n");
    $("oldText").hidden=!row.leader;
    $("peerText").hidden=!donor?.example_shown;
    $("download").disabled=!row.versions.length;
    $("revision").textContent=row.leader?
      `Модель получила учебного лидера ${row.leader}. Зелёным отмечены новые или заменённые строки по сравнению с ним. Среди них могут быть комментарии и изменения форматирования.`:
      "У этого запроса нет учебного лидера. Приведён исходный ответ модели с удалённым внешним блоком Markdown.";
    showSource("newText");
    measurements();
  }
  function jump(i){
    turn=Math.max(1,Math.min(10,i));sample=variant=0;experiment();
  }
  function measurements(){
    const r=current();
    updateUrl();
    if(!r.versions.length)return;
    const m=$("matrix");
    m.replaceChildren(item("span","Сцена"));
    for(let i=0;i<6;i++)m.append(item("span",i+1));
    for(const v of r.versions){
      m.append(item("b","V="+v.v));
      for(const [i,t] of v.train.entries()){
        const [mark,style,label]=outcome[r.status[v.v][i]];
        const b=button(mark,()=>{
          sample=i;variant=v.v;measurements();showSource("newText");
        },v.v===variant && i===sample);
        b.title=`Вариант ${v.v}, сцена ${i+1}. ${label}. Выполнено действий — ${t.steps}.`;
        b.setAttribute("aria-label",b.title);
        b.className=style;m.append(b);
      }
    }
    const version=r.versions[variant], v=version.train[sample];
    $("verdict").textContent=`V=${variant} · сцена ${sample+1}. ${outcome[r.status[variant][sample]][2]}. Выполнено действий — ${v.steps}.`+
       (v.error?` ${v.error}${v.line?", строка "+v.line:""}.`:"");
    const timing=$("timing");
    timing.replaceChildren();
    if(v.line){
      timing.append(button("Показать строку "+v.line,()=>{
        showSource("newText");updateUrl("source");highlight(v.line,"ошибка в строке");
      }));
    }
    if(variant>0){
      const diff=r.first_move_diff[variant-1][sample];
      const interrupted=[v.result, r.versions[0].train[sample].result].includes("interrupted");
      const sentence=interrupted?"Сравнение прервано.":diff==null?"Команды и длина движения совпали с V=0.":`Первое отличие от V=0 на действии ${diff+1}.`;
      timing.append(item("p",sentence));
    }
    timing.append(item("p",`После поиска этот вариант выполнил ${version.validation.success} из 16 отборочных сцен. Модель не видела эти результаты.`,"fine"));
    const hidden=$("private");
    const trail=Object.entries(data.posthoc.steps[version.name][sample]);
    hidden.replaceChildren(item("p","События симулятора не участвовали в отборе и не попадали к модели.","fine"));
    if(!trail.length)hidden.append(item("p","В этой попытке ни одно событие не зафиксировано."));
    for(const [id,n] of trail)hidden.append(item("p",`Действие ${n} · ${events[id]||id}`));
    const cost=data.posthoc.runtime?.[version.name]?.[sample];
    if(cost){
      const secs=cost.seconds.toLocaleString("ru-RU",{minimumFractionDigits:2,maximumFractionDigits:2});
      hidden.append(item("p",`Все вызовы программы заняли ${secs} с, включая обмен данными с процессом. Процессорное время отдельно не измерялось.`));
      if(cost.worker)hidden.append(item("p",cost.worker+(cost.worker==="CandidateExited"?
        " · процесс не вернул полный ответ. Причина завершения не установлена.":"")));
    }
    const pair=data.posthoc.tied[version.name];
    if(pair){
      hidden.append(item("p",`Этот вариант и лидер ${pair.leader} не решили ни одну из шести учебных сцен. Оба выполнились без ошибок. Сравним, удалось ли поднять первый предмет.`));
      hidden.append(item("p",`Из 6 учебных сцен подъём только у нового варианта в ${pair.train_lifted_gains}, только у лидера в ${pair.train_lifted_losses}. Из 16 отборочных сцен соответственно в ${pair.validation_lifted_gains} и ${pair.validation_lifted_losses}.`));
    }
    const camera=$("camera");camera.replaceChildren();
    const measured=version.camera;
    if(measured){
      const seen=measured.calls;
      const note=measured.status!=="matched"?"Копия не подтвердила последовательность команд.":!seen.length?"Обращений к шести отслеживаемым функциям зрения не обнаружено.":seen.slice(0,7).map(([time,api,ok])=>`${time+1} · ${api}${ok?"":" (нет оценки)"}`).join(", ")+(seen.length>7?` и ещё ${seen.length-7}`:"");
      camera.append(item("strong",`Проверка зрения на учебной сцене ${measured.index+1}`),item("p",note),item("div","Указаны номера действий. Этот список не учитывает прямое чтение пикселей.","fine"));
    }
    const raw=$("raw");raw.replaceChildren();
    raw.append(item("p","Рука. Номер шага с нуля, координаты XYZ и ширина захвата в мм, знак следующей команды пальцев. Последний null отмечает конец попытки.","fine"));
    raw.append(item("pre",(v.hand||[]).map(h=>JSON.stringify(h)).join("\n")||"Нет данных"));
    raw.append(item("p","Измерения модели. Номер шага с нуля, метка и значения из trace. Нули в конце строки опущены.","fine"));
    const readings=Array.isArray(v.readings)?v.readings.map(h=>JSON.stringify(h)).join("\n"):"";
    raw.append(item("pre",readings||"Нет подтверждённых измерений."));
    signalTable(raw,r,data.posthoc.tags?.[version.name]?.[sample]);
    $("download").textContent=`Сохранить V=${variant} · .py.txt`;
  }
  function signalTable(raw,row,counts){
    if(!row.tag_sites?.length)return;
    raw.append(item("h4","Откуда взялись метки"));
    raw.append(item("p","В таблице показаны прямые вызовы trace в тексте. Нажмите номер строки, чтобы перейти к ней. Одинаковая метка может встречаться в нескольких местах. Вычисляемые метки помечены знаком вопроса.","fine"));
    const scroll=item("div",undefined,"scroll"), table=item("table"), head=item("tr");
    for(const text of ["Метка","Сохранено","Строки Python"])head.append(item("th",text));
    table.append(head);
    const calls=new Map();
    for(const [n,t] of row.tag_sites){
      if(!calls.has(t))calls.set(t,new Set());
      calls.get(t).add(n);
    }
    for(const id of Object.keys(counts||{}))if(!calls.has(+id))calls.set(+id,new Set());
    for(const [tag,lines] of calls){
      const tr=item("tr"), links=item("td");
      for(const line of lines){
        links.append(button(String(line),()=>{
          showSource("newText");updateUrl("source");highlight(line,"вызов trace в строке");
        }));
      }
      if(!lines.size)links.textContent="—";
      tr.append(item("td",tag??"?"),item("td",tag==null||!counts?"—":counts[tag]||0),links);
      table.append(tr);
    }
    scroll.append(table);
    raw.append(scroll,item("p","Числа относятся ко всем шагам этой попытки до сокращения выборки. На каждом шаге сохраняется только последний вызов. Ноль может означать, что более поздний вызов перезаписал показание. Прочерк означает, что измерение нельзя сопоставить.","fine"));
  }
  function showSource(mode){
    const row=current();
    const ref=mode==="oldText"?row.leader?.split(".")[0]:mode==="peerText"?data.reuse[row.name]?.reference_example:row.name;
    const shown=data.rows[ref]||row;
    const main=shown.name===row.name;
    const changed=new Set(main?row.changed:[]);
    for(const id of ["newText","oldText","peerText"])$(id).setAttribute("aria-pressed",id===mode?"true":"false");
    $("origin").textContent=shown.name+(shown.problem?" · отклонено":"")+(main&&row.leader?` · добавлено или заменено строк — ${changed.size}`:"");
    $("download").disabled=!main||!row.versions.length;
    const pre=$("code");
    pre.replaceChildren();
    for(const [i,line] of (shown.text||"# Ответ не сохранился").trimEnd().split("\n").entries()){
      const span=item("span",line||" ",changed.has(i+1)?"changed":"");
      span.dataset.line=i+1;pre.append(span);
    }
    pre.scrollTop=0;pre.scrollLeft=0;
  }
  function highlight(n,reason){
    if(!Number.isInteger(n))return;
    const line=$("code").querySelector('[data-line="'+n+'"]');
    if(line){
      line.classList.add("issuing");
      line.scrollIntoView({block:"center",inline:"nearest"});
      $("origin").textContent+=` · ${reason} ${n}`;
    }
  }
  function download(){
    const r=current();
    if(!r.versions[variant])return;
    const prefix=data.prefix.replace("{v}",String(variant)).replace("{{}}","{}");
    const blob=new Blob([prefix+r.text],{type:"text/plain;charset=utf-8"});
    const url=URL.createObjectURL(blob);
    const link=item("a");
    link.href=url;link.download=r.versions[variant].name+".py.txt";link.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function stop(){
    running=false;
    cancelAnimationFrame(raf);
    videos.forEach(v=>v.el.pause());
    $("play").textContent=videos.length===1?"Пуск ▶":"Вместе ▶";
  }
  function showMovies(){
    stop();videos=[];
    $("panels").replaceChildren(...[["test","Итоговый тест"],["train","До и после правки"]].map(([value,label])=>
      button(label,()=>{panel=value;scene=-1;showMovies();updateUrl();},panel===value)));
    const training=panel==="train";
    const clips=training?data.revisions[key]:data.clips[key];
    const tags={gain:"Выигрыш с переносом",loss:"Потеря с переносом",both:"Общий успех",neither:"Обе ветки не справились",
      counter:"Ограничение времени подъёма",win:"Новый успех",lift:"Новый подъём",runs:"Выполнение без ошибки",motion:"Разные движения"};
    $("methodClip").textContent=training?
      "Учебный пример. Сравниваем с лидером на момент запроса. Пример подобран для разбора поведения и не оценивает частоту успеха.":
      "Здесь две ветки проверены на новой сцене. Если они выбрали одну и ту же программу, показана одна запись.";
    const ids=[...new Set(clips.map(c=>c.index))];
    if(!ids.includes(scene))scene=ids[0]??-1;
    $("movies").replaceChildren();
    $("transport").hidden=!ids.length;
    $("examples").replaceChildren(...ids.map(i=>button(
      `Сцена ${i+1} · ${tags[clips.find(c=>c.index===i).case]}`,()=>{
        scene=i;showMovies();updateUrl();
      },i===scene)));
    if(!ids.length){
      $("movies").append(item("p",training?"Не нашлось двух разных движений у лидера и новой версии.":"Нет завершённых записей."));
      return;
    }
    const selected=clips.filter(c=>c.index===scene);
    for(const c of selected){
      if(videos.some(v=>v.file===c.file))continue;
      const column=item("article",undefined,"card");
      const title=training?(c.arm==="leader"?"Предыдущий лидер":"Новая версия"):
        selected.filter(m=>m.file===c.file).length===2?"Обе ветки выбрали одну программу":labels[c.arm];
      column.append(item("h3",title));
      const el=item("video");
      el.muted=true;el.playsInline=true;el.controls=true;el.preload="metadata";
      el.setAttribute("aria-label",title+" · "+c.version);
      el.src=(training?"movies/revisions/":"movies/")+c.file;
      const state=item("p",undefined,"fine");
      const direct=item("a","Открыть MP4");
      direct.href=el.src;
      const buttons=item("div",undefined,"chips");
      const sourceBtn=button("Код "+c.version,()=>{
        const n=c.return_lines?.[Number(sourceBtn.dataset.frame)-1];
        stop();
        if(!training)arm=c.arm;
        else if(selected[1])arm=data.rows[selected[1].version.split(".")[0]].arm==="local"?"local":"transfer";
        go(c.version,"source",training?c.index:0);
        highlight(n,"команда из строки");
      });
      buttons.append(sourceBtn,direct);
      const marks=item("div",undefined,"chips marks");
      for(const [id,n] of Object.entries(c.milestones).sort((a,b)=>a[1]-b[1])){
        marks.append(button(n+" · "+(events[id]||id),()=>manual(n)));
      }
      const hand=item("p",undefined,"pose");
      const outcomeLabel=c.outcome==="success"?"Успех":(["invalid_action","policy_timeout","policy_error"].includes(c.outcome)?"Ошибка исполнения":"Задача не завершена");
      column.append(el,item("p",`${outcomeLabel} · ${c.commands} действий · seed ${c.seed}`),hand,state,marks,buttons);
      $("movies").append(column);
      const clip={el,detail:c,state,hand,file:c.file,sourceBtn};
      videos.push(clip);
      el.addEventListener("loadedmetadata",()=>{
        if(!running&&videos.includes(clip))el.currentTime=Math.min(Number($("step").value),c.commands)/20;
      });
      el.addEventListener("timeupdate",()=>{
        if(!running&&videos.includes(clip))describeFrame(clip,Math.floor(el.currentTime*20+0.001));
      });
    }
    $("step").max=Math.max(...videos.map(v=>v.detail.commands));
    $("play").disabled=Number($("step").max)===0;
    $("play").textContent=videos.length===1?"Пуск ▶":"Вместе ▶";
    showFrame(0,true);
  }
  function describeFrame({detail,state,hand,sourceBtn},number){
    const f=Math.max(0,Math.min(number,detail.commands));
    const latest=detail.camera.calls.findLast(c=>c[0]<f);
    const note=latest?`Последний вызов зрения на действии ${latest[0]+1} · ${latest[1]}${latest[2]?"":" без оценки"}`:
      detail.camera.status==="matched"?"Вызовов функций зрения пока не видно.":"Измерения не подтверждены.";
    const [x,y,z,gap]=detail.hand[f];
    hand.textContent=`Высота ${z} мм · захват ${gap} мм · X ${x} · Y ${y}`;
    state.textContent=`Кадр ${f}. ${note}`;
    sourceBtn.dataset.frame=f;
    const n=detail.return_lines?.[f-1];
    if(detail.return_lines)sourceBtn.textContent=`Код ${detail.version}`+(n?` · строка ${n}`:"");
  }
  function showFrame(number,seek){
    const t=Math.max(0,Math.min(Number($("step").max),number));
    $("step").value=t;
    $("frame").textContent=t+" / "+$("step").max;
    for(const clip of videos){
      if(seek && clip.el.readyState>=1)clip.el.currentTime=Math.min(t,clip.detail.commands)/20;
      describeFrame(clip,t);
    }
  }
  async function play(){
    if(running){stop();return;}
    if(!$("step").max||!videos.length)return;
    const start=Number($("step").value)>=Number($("step").max)?0:Number($("step").value);
    showFrame(start,true);
    running=true;$("play").textContent="Пауза Ⅱ";
    try{
      await Promise.all(videos.map(v=>v.detail.commands>start?v.el.play():null));
    } catch {stop();$("frame").textContent="Откройте MP4";return;}
    const lead=videos.reduce((x,y)=>x.detail.commands>y.detail.commands?x:y);
    function tick(){
      if(!running)return;
      const sec=lead.el.currentTime;
      showFrame(Math.floor(sec*20+0.001),false);
      for(const v of videos){
        if(v!==lead&&sec<v.detail.commands/20&&Math.abs(v.el.currentTime-sec)>.10)v.el.currentTime=sec;
      }
      if(lead.el.ended||lead.el.paused){stop();return;}
      raf=requestAnimationFrame(tick);
    }
    tick();
  }
  function manual(number){stop();showFrame(number,true);}
  $("step").addEventListener("input",e=>manual(Number(e.target.value)));
  $("back").onclick=()=>manual(Number($("step").value)-1);
  $("forward").onclick=()=>manual(Number($("step").value)+1);
  $("play").onclick=play;
  $("prev").onclick=()=>jump(turn-1);
  $("next").onclick=()=>jump(turn+1);
  $("download").onclick=download;
  for(const id of ["newText","oldText","peerText"])$(id).onclick=()=>showSource(id);
  overall();results();showMovies();experiment();
})();
