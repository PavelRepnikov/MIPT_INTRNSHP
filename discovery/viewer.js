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
  const labels = {initial:"Две независимые попытки",prefix:"Первые пять запросов",local:"Своя история",transfer:"С архивом",local_v0:"Своя история · только V=0",transfer_v0:"С архивом · только V=0"};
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
  const delayedWin=data.delayed.kits.find(c=>c.index===117&&c.arm==="transfer");
  // Sample, scene and the query string use zero-based indices. The reader counts from 1.
  const examples = {
    peg:[
      ["Ограничение подъёма","peg-prefix-03.0",0,"train",0,43],
      ["Сравнить финалы","peg-prefix-03.0",0,"train",0,100]
    ],
    kits:[
      ["Первый успех","kits-prefix-03.0",2,"train",2,57],
      ["Повторный захват","kits-local-10.1",0,"retry",53,30],
      ["Повторный поиск выемки",delayedWin.version,0,"remeasure",117,delayedWin.first_target||1]
    ],
    assembly:[
      ["Повторное измерение","assembly-transfer-09.0",3,"train",3,89],
      ["Первая сборка","assembly-transfer-09.0",3,"train",3,791],
      ["Новая сцена","assembly-transfer-09.1",3,"test",26,941]
    ],
    hang:[
      ["Обрыв программы","hang-prefix-04.0",0,"train",0,518],
      ["Новая сцена","hang-transfer-10.1",0,"test",0,1000]
    ]
  };
  const opening = {
    peg:[3,0,0],kits:[3,0,2],assembly:[9,1,3],hang:[4,0,0]
  };
  const query = new URLSearchParams(location.search);
  const from = (k,f,lo,hi) => {
    const n = parseInt(query.get(k),10);
    return Number.isInteger(n) && lo<=n && n<=hi?n:f;
  };
  let key = Object.hasOwn(tasks,query.get("task")) ? query.get("task") : "assembly";
  let arm = query.get("arm")==="local"?"local":"transfer";
  const first=key==="assembly"&&arm==="local"?[6,2,0]:opening[key];
  let turn = from("turn",first[0],1,10);
  let variant = from("v",query.has("turn")?0:first[1],0,2);
  let sample = from("i",query.has("turn")?0:first[2],0,5);
  let scene = from("scene",-1,0,127);
  let panel = ["train","retry","remeasure"].includes(query.get("panel"))?query.get("panel"):"test";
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
    url.search=new URLSearchParams({task:key,arm,turn,v:variant,i:sample,scene,panel,frame:$("step").value}).toString();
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
  function showAudit(){
    $("signals").open=true;
    go("peg-prefix-05.0","signals",0);
  }
  function results() {
    $("tasks").replaceChildren(...Object.entries(tasks).map(([id,t])=>{
      return button(t[0],()=>{
        key=id;[turn,variant,sample]=opening[id];arm="transfer";scene=-1;panel="test";
        results();experiment();showMovies();updateUrl("result");
      },id===key);
    }));
    $("taskTitle").textContent=tasks[key][1];
    $("goal").textContent=tasks[key][2];
    const observed=data.posthoc.events[key];
    $("finding").textContent={
      peg:"После первых пяти запросов робот поднимал штифт в 113 сценах и подводил его к отверстию в 59. После ещё пяти запросов ни одна из выбранных программ не достигла отверстия.",
      kits:"Ветка с архивом вернулась к четвёртой программе общего этапа. Все шесть её успехов дала программа, написанная до знакомства с чужими задачами.",
      assembly:"Модель сама сравнила захваты за ребро и за основание вставки. Вариант V=1 девятой программы в ветке с архивом собрал детали в 14 новых сценах.",
      hang:"Обе программы дошли до конца без ошибок исполнения. Ни одна не захватила стойку. У основных версий V=0 в этих ветках выполнение оборвалось в 255 из 256 эпизодов."
    }[key];
    $("walk").replaceChildren(...examples[key].map(([label,id,i,p,s,f])=>button(label+" →",()=>{
      panel=p;scene=s;
      showMovies();showFrame(f,true);
      go(id,"replay",i);
    })));
    if(key==="peg")$("walk").append(button("Куда пропало измерение? →",showAudit));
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
      item("p",`Только ветка с архивом справилась в ${e.gains} сценах из 128, только со своей историей — в ${e.losses}.`),
      item("p",e.gains+e.losses?`Парный интервал 95% от ${signed(e.low)} до ${signed(e.high)} п.п.`:"На этих сценах исходы совпали. Один поиск не позволяет установить равенство методов.","fine")
    );
    $("events").replaceChildren();
    for(const [name,counts] of Object.entries(observed)){
      const tr=item("tr");
      for(const field of [events[name]||name,counts.prefix,counts.local,counts.transfer])tr.append(item("td",field));
      $("events").append(tr);
    }
    $("free").hidden=key!=="assembly";
    $("limits").hidden=key!=="hang";
    geometry();
    if(key==="assembly")stability();
    chart();
  }
  function showMissing(i){
    const switched=key!=="kits";
    key="kits";panel="remeasure";scene=i;arm="transfer";
    if(switched)results();
    showMovies();showFrame(i===117?delayedWin.first_target||1:1,true);
    go(delayedWin.version,"replay");
  }
  function geometry(){
    const [main,partner,goal]={
      peg:["Штифт",null,"Отверстие"],kits:["Фигура",null,"Выемка"],
      assembly:["Вставка","Крышка","Основание"],hang:["Стойка","Ключ","Гнездо"]
    }[key];
    $("geometry").textContent="Считаем сцены, где удалось оценить положение каждого предмета и цели."+
      (key==="assembly"?" Для основания принимаем оценку из любого из двух измерений.":"");
    const head=item("tr");
    for(const text of ["Данные","Поиск","Отбор","Тест"])head.append(item("th",text));
    $("geometryHead").replaceChildren(head);
    $("geometryBody").replaceChildren();
    for(const [field,name] of [["n","Всего сцен"],["pose",main],["pose_2",partner],["target",goal],["complete","Всё сразу"]]){
      if(!name)continue;
      const tr=item("tr");
      tr.append(item("th",name));
      for(const phase of ["train","validation","test"])tr.append(item("td",data.estimates[key+"/"+phase][field]));
      $("geometryBody").append(tr);
    }
    const {present:full,incomplete:part}=data.estimates[key+"/test"];
    $("geometryResults").textContent=
      `На ${full.n} стартах со всеми оценками число успехов составило ${full.local.wins} со своей историей и ${full.transfer.wins} с архивом. `+
      `На стартах с пропусками (${part.n}) — ${part.local.wins} и ${part.transfer.wins} соответственно.`;
    $("missingClips").replaceChildren();
    if(key==="kits"){
      for(const [i,title] of [[117,"Выемка найдена позже"],[96,"Две остановки"]]){
        $("missingClips").append(button(title+" →",()=>showMissing(i)));
      }
    }
  }
  function stability(){
    const {summary:s,trials}=data.settling;
    $("freeSummary").textContent=`Уникальных успешных эпизодов на всех этапах — ${s.replays}. Через секунду условие выполнялось в ${s.after_1s}, при каждой из 20 проверок — в ${s.every_sample}.`;
    $("freeSummary").textContent+=" Сохранились все 14 тестовых побед ветки с архивом. Погрешность высоты крышки была близка к предельным 20 мм. Даже устойчивая сборка по правилам симулятора не гарантирует, что ребро вошло в паз.";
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
  function plan(choice="reuse",repeat=1){
    const text={
      reuse:["Парный опыт","Обе ветки видят программы DeepSeek с учебными успехами на других задачах пилота. Только во второй ветке модель получает просьбу назвать заимствованную идею и сравнить свою программу с этой идеей и без неё. Она может отказаться."],
      peers:["Доступ к архиву","Первая ветка получает только собственные результаты. Вторая видит также программы для сборки и фигур, которые DeepSeek создала в пилоте. Проверяем, поможет ли это на двух задачах, которые ей пока не удались."],
      signals:["Потерянные данные","Обе ветки видят опыт других задач текущего поиска и номера строк, выдававших команды. Вторая дополнительно получает затёртые показания и сводку результатов обращений к камере."],
      fields:["Предмет и цель","Обе ветки видят опыт других задач и сводку обращений к камере. Вторая узнаёт отдельно, когда удалось оценить положение предмета и когда удалось найти цель. В обеих ветках две изолированные копии программы наблюдают за одним и тем же повтором."],
      library:["Функции из примера","Обе ветки видят один и тот же пример из другой задачи. Вторая может попросить включить в программу выбранные функции из него. DeepSeek сама решает, где их вызвать. Для обеих веток проверяем вызовы совпадающих функций на одной учебной сцене каждой программы."]
    };
    const version=data.plans[choice][repeat-1];
    $("questions").replaceChildren(...Object.keys(text).map(k=>
      button(text[k][0],()=>plan(k,Math.min(repeat,data.plans[k].length)),k===choice)));
    $("design").textContent=text[choice][1];
    $("planTasks").textContent="Задачи — "+version.tasks.map(k=>tasks[k][0].toLowerCase()).join(", ")+". По 96 тестовых сцен в каждой.";
    $("repeatCount").replaceChildren(...data.plans[choice].map((p,i)=>
      button(String(i+1),()=>plan(choice,i+1),repeat===i+1)));
    const costs=item("table");
    for(const [key,label] of [["requests","Новых запросов DeepSeek"],["training","Учебных попыток"],["validation","Попыток для отбора"],["test","Итоговых проверок"],["replays","Повторов для диагностики"]]){
      const tr=item("tr");
      tr.append(item("td",label),item("td",Number(version[key]).toLocaleString("ru-RU")));
      costs.append(tr);
    }
    $("maxCosts").replaceChildren(costs);
    $("previewCommand").textContent=version.command;
    $("selectPreview").onclick=()=>{
      const range=document.createRange(),selection=window.getSelection();
      range.selectNodeContents($("previewCommand"));
      selection.removeAllRanges();
      selection.addRange(range);
    };
  }
  function replayReport(){
    const {recorded, programs, wins, primary, changes, tasks:coverage}=data.replay_checks;
    const count=x=>Number(x).toLocaleString("ru-RU");
    const fraction=(p,n)=>count(p)+" / "+count(n);
    $("stateChecks").textContent=`Симулятор повторил ${count(recorded.actions)} команд в ${count(recorded.records)} эпизодах. Совпали все ${count(recorded.states)} состояний, включая начальные.`;
    $("controllerChecks").textContent=`Повторили ${count(primary.records)} испытания двух основных веток и все успехи пилота. Из ${count(programs.records)} разных эпизодов полностью совпали ${count(programs.matched)}. Итог совпал в ${count(programs.same_success)} из ${count(programs.records)} случаев.`;
    const headings=Array.from($("verification").tHead.rows[0].cells,cell=>cell.textContent);
    for(const k of Object.keys(tasks)){
      const {recorded:a,standalone:b}=coverage[k],tr=item("tr");
      const task=item("th",tasks[k][0]);
      task.scope="row";tr.append(task);
      for(const v of [count(a.records),count(a.states),fraction(b.matched,b.records),fraction(b.same_success,b.records)]){
        const cell=item("td",v);
        cell.dataset.label=headings[tr.cells.length];
        tr.append(cell);
      }
      $("replication").append(tr);
    }
    $("winChecks").textContent=`Для ${count(wins.records)} успешных эпизодов заново сверили ${count(wins.commands)} команд. Полностью совпали ${count(wins.matched)} из ${count(wins.records)} эпизодов.`;
    const notes=$("changeChecks");
    if(changes.length)notes.append(item("h3","Где запись отличается"));
    for(const r of changes){
      const text=item("p"), step=Math.min(+r.steps,+r.repeat_steps);
      const shorter=r.first_action_difference!=="" && +r.first_action_difference===step && +r.first_state_difference===step+1;
      text.append(item("code",r.version),` · ${tasks[r.task][0]}, сцена ${+r.index+1}. Команд в пилоте — ${r.steps}, при повторе — ${r.repeat_steps}. `);
      if(shorter)text.append("Вся общая часть движения совпала. ");
      if(r.outcome==="policy_error" && r.repeat_outcome==="policy_error")text.append("Оба запуска завершились ошибкой программы.");
      notes.append(text);
    }
    if(changes.some(r=>r.task==="kits" && +r.index===96)){
      notes.append(button("Посмотреть исходные записи этой сцены →",()=>showMissing(96)));
    }
  }
  function overall(){
    const rows=Object.values(data.rows);
    replayReport();
    plan();
    const audit=data.signal_stats;
    const sent=data.delivery_stats, wins=data.winning_stats;
    $("deliveryStats").textContent=`Мы сверили ${sent.trials} учебные попытки с текстами запросов. В следующих запросах были исходы ${sent.outcome} попыток, для ${sent.details} из них передали и подробности. Для последних ${sent.trials-sent.outcome} продолжения уже не было. В запросах других задач встретились подробные записи ${sent.peer_details} разных попыток. Среди них одна успешная. Её показали ${wins.peer_details_appearances} раз.`;
    $("sharedWin").onclick=()=>{
      $("feedback").open=true;
      go("kits-prefix-05.1","feedback",2);
    };
    $("signalStats").textContent=`Если за один шаг программа записывала несколько показаний, журнал сохранял последнее. После поиска мы повторили ${audit.sample} выбранных попыток. Для ${audit.usable} удалось сопоставить команды и журнал. В ${audit.lost_tag} из них хотя бы одна метка исчезла целиком за всю попытку. Модель не видела эту проверку.`;
    $("showAudit").onclick=showAudit;
    for(const r of data.cpu){
      const tr=item("tr"), name=item("td");
      name.append(button(r.version,()=>go(r.version,"source")));
      tr.append(name,item("td",r.original),item("td",r.matched),
        item("td",r.cpu.toFixed(2).replace(".",",")+" с"),
        item("td",r.status==="exit"?"Обрыв":"Все команды"));
      $("cpuRows").append(tr);
    }
    for(const [name,id] of [["local","globalLocal"],["transfer","globalPeer"]]){
      const entries=data.scores.filter(r=>r.arm===name);
      const sum=field=>entries.reduce((n,r)=>n+r[field],0);
      $(id).textContent=`${sum("success")} из ${sum("n")}`;
    }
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
      if(row.comments[field])$("notes").append(item("dt",title),item("dd",row.comments[field]));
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
      const note=measured.status!=="matched"?"Копия не подтвердила последовательность команд.":!seen.length?"Обращений к шести отслеживаемым функциям зрения не обнаружено.":seen.slice(0,8).map(([time,api,ok])=>`${time+1} · ${api}${ok?"":" (нет оценки)"}`).join(", ")+(seen.length>8?` и ещё ${seen.length-8}`:"");
      camera.append(item("strong",`Проверка зрения на учебной сцене ${measured.index+1}`));
      if(sample!==measured.index)camera.append(item("p","Для этой программы мы проверили зрение на другой сцене. Ниже её результаты.","fine"));
      camera.append(item("p",note),item("div","Указаны номера действий. Этот список не учитывает прямое чтение пикселей.","fine"));
    }
    const raw=$("raw");raw.replaceChildren();
    raw.append(item("p","Рука. Номер шага с нуля, координаты XYZ и ширина захвата в мм, знак следующей команды пальцев. Последний null отмечает конец попытки.","fine"));
    raw.append(item("pre",(v.hand||[]).map(h=>JSON.stringify(h)).join("\n")||"Нет данных"));
    raw.append(item("p","Измерения модели. Номер шага с нуля, метка и значения из trace. Нули в конце строки опущены.","fine"));
    const readings=Array.isArray(v.readings)?v.readings.map(h=>JSON.stringify(h)).join("\n"):"";
    raw.append(item("pre",readings||"Нет подтверждённых измерений."));
    signalTable(raw,r,data.posthoc.tags?.[version.name]?.[sample]);
    feedbackTable(r,version,v);
    auditTable(version);
    $("download").textContent=`Сохранить V=${variant} · .py.txt`;
  }
  function feedbackTable(row,version,trial){
    const box=$("delivered"), targets=data.destinations[version.name][sample];
    const names=Object.keys(targets);
    const detail=names.filter(name=>targets[name]).length;
    box.replaceChildren();
    box.append(item("p",`${row.name} · V=${variant} · сцена ${sample+1}`,"fine"));
    if(!names.length){
      box.append(item("p","Это последняя программа ветки. Результат остался в журнале, следующих запросов по её истории не было."));
      return;
    }
    box.append(item("p",`Число запросов с исходом этой попытки — ${names.length}. Из них с подробной записью — ${detail}. Одну попытку могли показать несколько раз.`));
    const select=item("select"), info=item("div");
    select.setAttribute("aria-label","Какой запрос посмотреть");
    for(const extended of [true,false]){
      const group=item("optgroup");
      group.label=extended?"Исход и подробная запись":"Исход без подробной записи";
      for(const name of names.filter(n=>targets[n]===extended)){
        const opt=item("option",name+(data.rows[name].task===row.task?" · своя задача":" · другая задача"));
        opt.value=name;group.append(opt);
      }
      if(group.children.length)select.append(group);
    }
    function show(){
      const dest=select.value, rich=targets[dest];
      const seq=row.status[variant], outcomeRow=item("p","Исходы этой версии в запросе — ");
      const code=item("code");
      code.append(seq.slice(0,sample),item("mark",seq[sample]),seq.slice(sample+1));
      outcomeRow.append(code);
      info.replaceChildren(outcomeRow);
      info.append(item("p","Буква соответствует сцене. S означает успех, M — незавершённую задачу, E — ошибку исполнения.","fine"));
      if(rich){
        info.append(item("p","В запрос попала и эта запись. Нумерация шагов в ней начинается с нуля."));
        info.append(item("pre",JSON.stringify(trial),"plain"));
      }else{
        info.append(item("p","Подробности этой сцены в сообщение не вошли. Модель могла видеть код и измерения других попыток."));
      }
      const links=item("div",undefined,"chips");
      links.append(button("Весь запрос",()=>{
        $("request").open=true;
        go(dest,"request");
        $("prompt").scrollTop=0;
      }),button("Ответ DeepSeek →",()=>go(dest)));
      info.append(links);
    }
    select.onchange=show;
    box.append(select,info);show();
  }
  function auditTable(version){
    const box=$("audit"), record=version.audit;
    box.replaceChildren();
    box.append(item("p",`Повтор после поиска на учебной сцене ${record.index+1}. Данные ниже не попадали к модели в пилоте.`,"fine"));
    if(sample!==record.index)box.append(button("Выбрать сцену "+(record.index+1),()=>{
      sample=record.index;measurements();updateUrl("signals");
    }));
    if(!record.usable){
      box.append(item("p",record.steps?"Надёжно сопоставить обе записи не удалось. Показания исключены.":"Программа не успела выдать команду."));
      return;
    }
    const {counts,report}=record;
    if(!counts.written){
      box.append(item("p","В проверенной попытке не зарегистрировано вызовов trace."));
      return;
    }
    box.append(item("p",`Записей при повторе — ${counts.written}. На том же шаге перезаписано — ${counts.replaced}.`));
    if(counts.missing.length)box.append(item("p","Метки, от которых за всю попытку не осталось ни одной записи в исходном журнале, выделены цветом. Это "+counts.missing.join(", ")+"."));
    if(version.name==="peg-prefix-05.0"){
      box.append(item("p","Строка 65 записывала положение штифта из памяти, а строка 66 сразу заменяла его координатами отверстия. Шесть обращений к камере на запястье не дали новой оценки штифта. Робот всё же поднял штифт на действии 47.","notice"));
    }
    box.append(item("p","Номер строки открывает код модели. «Осталось» показывает, сколько записей пережило перезапись. Затем для запроса выбирали короткую выборку.","fine"));
    const scroll=item("div",undefined,"scroll"), table=item("table"), head=item("tr");
    for(const text of ["Строка","Метка","Вызовы","Осталось","Действия"])head.append(item("th",text));
    table.append(head);
    const values=item("details");
    values.append(item("summary","Первые и последние значения"));
    for(const [line,tag,total,kept,first,last,a,b] of report.writes){
      const tr=item("tr"), place=item("td");
      if(counts.missing.includes(tag))tr.className="cleared";
      if(line)place.append(button(String(line),()=>{
        showSource("newText");updateUrl("source");highlight(line,"вызов trace в строке");
      }));
      else place.textContent="—";
      tr.append(place,item("td",tag),item("td",total),item("td",kept),item("td",first===last?String(first+1):`${first+1}–${last+1}`));
      table.append(tr);
      values.append(item("p",`Метка ${tag} · строка ${line||"—"}`),item("code",JSON.stringify(a)+(total>1?" → "+JSON.stringify(b):"")));
    }
    scroll.append(table);
    box.append(scroll,values,item("p","Диапазон показывает первое и последнее действие, на которых писали эту метку в данной строке. Нули в конце списка чисел опущены. Равные края не гарантируют постоянство между ними.","fine"));
    if(report.clipped_steps)box.append(item("p",`Когда записей больше четырёх, берём первые три и последнюю. Шагов с таким ограничением — ${report.clipped_steps}. Число перезаписей может быть больше.`,"fine"));
    if(report.omitted_groups)box.append(item("p","Групп за пределами таблицы — "+report.omitted_groups+".","fine"));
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
    const panels=[["test","Итоговый тест"],["train","До и после правки"]];
    if(key==="kits")panels.push(["retry","Повторный захват"],["remeasure","Поиск выемки"]);
    else if(panel==="retry"||panel==="remeasure")panel="test";
    $("panels").replaceChildren(...panels.map(([value,label])=>
      button(label,()=>{panel=value;scene=-1;showMovies();updateUrl();},panel===value)));
    const training=panel==="train", retry=panel==="retry", delayed=panel==="remeasure";
    const clips=training?data.revisions[key]:retry?data.retries[key]:delayed?data.delayed[key]:data.clips[key];
    const tags={gain:"Успех только с архивом",loss:"Успех только со своей историей",both:"Общий успех",neither:"Обе ветки не справились",
      retry:"Второе смыкание пальцев",counter:"Ограничение времени подъёма",win:"Новый успех",lift:"Новый подъём",runs:"Выполнение без ошибки",motion:"Разные движения"};
    const stats=data.remeasure;
    $("methodClip").textContent=delayed?
      `Выемка не определялась в первом кадре на ${stats.local.n} из 128 тестовых сцен. Мы сверили вызовы зрения и строки программы с оригинальными командами. `+
      `Подтверждённых записей — ${stats.local.verified} со своей историей и ${stats.transfer.verified} с архивом. `+
      `После повторного измерения к захвату перешли соответственно ${stats.local.approach} и ${stats.transfer.approach} раз. `+
      `Затем подняли фигуру ${stats.local.then_lifted} и ${stats.transfer.then_lifted} раз. Успешных укладок — ${stats.local.then_succeeded} и ${stats.transfer.then_succeeded}. `+
      "Эти сцены выбраны после получения результатов. Влияние движения руки на видимость цели отдельно не проверяли.":retry?
      "DeepSeek сама добавила повторный захват на 8 мм ниже при раскрытии пальцев от 60 мм. Из 128 тестовых сцен выбраны все, где хотя бы одна из двух версий закрыла пальцы дважды. Обе версии могут повторить попытку. Сравнение не измеряет отдельный эффект повтора.":training?
      "Учебный пример. Сравниваем с лидером на момент запроса. Пример подобран для разбора поведения и не оценивает частоту успеха.":
      "Здесь две ветки проверены на новой сцене. Если они выбрали одну и ту же программу, показана одна запись.";
    const ids=[...new Set(clips.map(c=>c.index))];
    if(!ids.includes(scene))scene=delayed?delayedWin.index:clips.find(c=>c.case==="gain")?.index??ids[0]??-1;
    $("movies").replaceChildren();
    $("transport").hidden=!ids.length;
    $("examples").replaceChildren(...ids.map(i=>button(
      `Сцена ${i+1} · ${delayed?(i===117?"Выемка найдена позже":"Две остановки"):tags[clips.find(c=>c.index===i).case]}`,()=>{
        scene=i;showMovies();updateUrl();
      },i===scene)));
    if(!ids.length){
      $("movies").append(item("p",training?"Не нашлось двух разных движений у лидера и новой версии.":"Нет завершённых записей."));
      return;
    }
    const selected=clips.filter(c=>c.index===scene);
    $("sceneNote").textContent=delayed?(scene===117?
      "Первые два измерения не дали положения выемки. На третьем обе программы перешли к захвату. В записи «С архивом» строка 77 сменилась строкой 104. Эта программа появилась до знакомства с чужими задачами и завершила укладку на шаге 128.":
      "При независимой проверке положение фигуры определялось на каждом кадре. Выемку найти не удалось. Первые 155 команд совпали у обеих программ. Рабочие процессы остановились на разных шагах. Их вызовы камеры и строки кода подтвердить не удалось."):retry?
      "Программа V=1 проверяет, удержала ли деталь. Нажмите «открыть для повтора», а затем кнопку кода под записью. Строка 147 открывает пальцы. Позже робот поднимает деталь, но промахивается при укладке.":training?{
        peg:"У лидера цель подъёма всё время уходит вверх вместе с рукой. В новой версии на действии 43 срабатывает переход к измерению с запястья. Пять вызовов не дали оценки. Обе попытки завершились без вставки.",
        kits:"Раньше робот поднимал деталь и оставался вдали от выемки. Новая версия дошла до выемки, выровняла фигуру и на действии 57 завершила задачу.",
        assembly:"Модель считала, что прежняя программа не взяла вставку. По записи она подняла вставку на действии 215. Новая версия на действиях 83–89 запрашивает повторные измерения. Все они без оценки. На действии 791 симулятор засчитал сборку.",
        hang:"Новая программа перестала отвечать после 518 команд. В отдельной проверке та же программа исчерпала почти 10 секунд процессорного времени. Лидер выдал все команды, но робот не захватил стойку."
      }[key]:"";
    for(const c of selected){
      if(videos.some(v=>v.file===c.file))continue;
      const column=item("article",undefined,"card");
      const title=retry?(c.arm==="local_v0"?"V=0 · исходная высота":"V=1 · старт на 8 мм ниже"):training?(c.arm==="leader"?"Предыдущий лидер":"Новая версия"):
        selected.filter(m=>m.file===c.file).length===2?"Обе ветки выбрали одну программу":labels[c.arm];
      column.append(item("h3",title));
      const el=item("video");
      el.muted=true;el.playsInline=true;el.controls=true;el.preload="metadata";
      el.setAttribute("aria-label",title+" · "+c.version);
      el.src=(training?"movies/revisions/":retry?"movies/retries/":delayed?"movies/remeasure/":"movies/")+c.file;
      const state=item("p",undefined,"fine");
      const direct=item("a","Открыть MP4");
      direct.href=el.src;
      const buttons=item("div",undefined,"chips");
      const sourceBtn=button("Код "+c.version,()=>{
        const n=c.return_lines?.[Number(sourceBtn.dataset.frame)-1];
        stop();
        if(!training)arm=retry?"local":c.arm;
        else if(selected[1])arm=data.rows[selected[1].version.split(".")[0]].arm==="local"?"local":"transfer";
        go(c.version,"source",training?c.index:0);
        highlight(n,"команда из строки");
      });
      buttons.append(sourceBtn,direct);
      const marks=item("div",undefined,"chips marks");
      if(delayed && c.initial_missing){
        marks.append(button("1 · выемка не найдена",()=>manual(1)));
        if(c.first_target){
          if(c.first_target>2)marks.append(button((c.first_target-1)+" · перед оценкой",()=>manual(c.first_target-1)));
          marks.append(button(c.first_target+" · выемка найдена",()=>manual(c.first_target)));
        }
        if(c.outcome==="success")marks.append(button(c.commands+" · успех",()=>manual(c.commands)));
      }
      if(retry){
        const release=c.return_lines?.indexOf(147)??-1;
        if(release>=0)marks.append(button((release+1)+" · открыть для повтора",()=>manual(release+1)));
        for(const [i,t] of c.close_at.entries())marks.append(button((t+1)+" · смыкание №"+(i+1),()=>manual(t+1)));
      }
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
    const reading=detail.estimates?.findLast(c=>c[0]<f);
    const note=reading?`Последняя проверка на действии ${reading[0]+1} · ${reading[1]?"фигура найдена":"фигура не найдена"} · ${reading[2]?"выемка найдена":"выемка не найдена"}`:
      latest?`Последний вызов зрения на действии ${latest[0]+1} · ${latest[1]}${latest[2]?"":" без оценки"}`:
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
  function manual(number){stop();showFrame(number,true);updateUrl();}
  $("step").addEventListener("input",e=>manual(Number(e.target.value)));
  $("back").onclick=()=>manual(Number($("step").value)-1);
  $("forward").onclick=()=>manual(Number($("step").value)+1);
  $("play").onclick=play;
  $("prev").onclick=()=>jump(turn-1);
  $("next").onclick=()=>jump(turn+1);
  $("download").onclick=download;
  for(const id of ["newText","oldText","peerText"])$(id).onclick=()=>showSource(id);
  overall();results();showMovies();experiment();
  if(location.hash==="#estimates")$("estimates").open=true;
  if(query.has("frame")&&videos.length)manual(from("frame",0,0,Number($("step").max)));
  for(const id of ["signals","feedback","samples","request"]){
    if(location.hash==="#"+id&&(current().versions.length||id==="request"))$(id).open=true;
  }
})();
