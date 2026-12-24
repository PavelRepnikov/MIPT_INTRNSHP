"use strict";
(() => {
  const by = id => document.getElementById(id);
  const D = JSON.parse(by("data").textContent);
  const S=D.summary;
  const args=new URL(location.href).searchParams;
  const f=(v,d=2)=>Number(v).toLocaleString("ru-RU",{maximumFractionDigits:d});
  const signed=(x,d=3)=> x==="" || x==null?"—":(Number(x)>0?"+":"")+f(x,d);
  const arms=["record","audit"], tasks=["peg","assembly"];
  const labels={record:"Сводка",audit:"С проверкой",prefix:"Общий старт"};
  const taskName=k=>k==="peg"?"Штифт":"Сборка";
  const title=k=>labels[k];
  const split=n=>n.split(".")[0];
  const qty={
    close_step:["Первое закрытие","шаг."],
    close_x_mm:["Координата X при закрытии","мм"],
    close_y_mm:["Координата Y при закрытии","мм"],
    close_z_mm:["Высота при закрытии","мм"],
    gap5_mm:["Зазор через пять шагов","мм"],
    min_z_mm:["Минимальная высота руки","мм"],
    arm_steps:["Команды руке","шаг."],
    turn_steps:["Команды поворота","шаг."],
    close_runs:["Серии закрытия","серий"]
  };
  const names={
    met:"Порог достигнут",short:"Меньше прогноза",opposite:"В другую сторону",
    flat:"Средний сдвиг равен нулю",unknown:"Нет пар измерений",
    missing_or_malformed:"Нет численного прогноза",no_comparison:"Нет двух версий"
  };
  const states={
    success:"Успех",policy_error:"Сбой исполнения",policy_timeout:"Остановка по времени",
    invalid_action:"Недопустимая команда",interrupted:"Нет записи",
    truncated:"Лимит шагов",step_limit:"Лимит шагов",terminated:"Завершено без успеха"
  };
  const events={
    near:"Рука у штифта",grasped:"Захват штифта",lifted:"Подъём штифта",entered:"Конец у отверстия",
    piece_1_near:"Рука у вставки",piece_1_grasped:"Захват вставки",piece_1_lifted:"Подъём вставки",
    first_piece_assembled:"Вставка установлена",lost_insert:"Смещение вставки",
    piece_2_near:"Рука у крышки",piece_2_grasped:"Захват крышки",piece_2_lifted:"Подъём крышки"
  };
  const fault=r=>["policy_error","policy_timeout","invalid_action","interrupted"].includes(r);
  const outcome=r=>states[r] || r;
  const yes=x=>x==="True" || x===true;
  const sum=(arr,key)=>arr.reduce((s,v)=>s+Number(v[key]||0),0);
  const count=(arr,test)=>arr.filter(test).length;
  const tone=v=>v==="met"?"good":v==="opposite"?"bad":v==="short"?"blue":"";
  const deltaGoal=v=>Number(v.minimum)*(v.direction==="up"?1:-1);
  function forecastText(v) {
    if (!v.metric) return names[v.verdict]+".";
    const [label,unit]=qty[v.metric];
    return label+". Прогноз "+signed(deltaGoal(v))+" "+unit+
      (v.delta!==""?", средняя разница "+signed(v.delta)+" "+unit+".":". "+names[v.verdict]+".");
  }
  function param(name,min,max,defaultValue) {
    const v=Number(args.get(name));
    return args.has(name) && Number.isInteger(v) && v>=min && v<=max?v:defaultValue;
  }
  function txt(tag,text="",cls="") {
    const n=document.createElement(tag); n.textContent=text;
    if(cls) n.className=cls; return n;
  }
  function box(cls,...contents) {
    const n=txt("div","",cls);
    n.append(...contents); return n;
  }
  function note(text,cls="small") {return txt("p",text,cls);}
  function tag(label,cls="") {return txt("span",label,"tag "+cls);}
  function button(label,fn,cls="") {
    const n=txt("button",label,cls); n.onclick=fn; n.type="button"; return n;
  }
  function option(value,label) {const n=txt("option",label);n.value=value;return n;}
  function disclosure(label,...children) {
    const d=txt("details");d.append(txt("summary",label),...children);return d;
  }
  function table(headers,rows,active=-1) {
    const t=txt("table");
    const tr=t.createTHead().insertRow();
    for(const word of headers){const th=txt("th",word);th.scope="col";tr.append(th);}
    const body=t.createTBody();
    rows.forEach((cols,i)=>{
      const r=body.insertRow();
      if(i===active)r.className="current";
      for(const value of cols)r.insertCell().append(value==null?"—":value);
    });
    const holder=box("scroll",t);holder.tabIndex=0;return holder;
  }
  // A single interaction may update the clip, the program and the scroll target together.
  let pendingURL=null;
  function url(data={},anchor=null) {
    if(!pendingURL){
      pendingURL=new URL(location.href);
      queueMicrotask(()=>{
        const next=pendingURL;
        pendingURL=null;
        if(next.href===location.href)return;
        try{window.history.replaceState(null,"",next.href);}
        catch(e){if(next.hash)location.hash=next.hash;}
      });
    }
    for(const [k,v] of Object.entries(data))pendingURL.searchParams.set(k,v);
    if(anchor){pendingURL.hash=anchor;by(anchor).scrollIntoView();}
  }
  const state={
    task:tasks.includes(args.get("task"))?args.get("task"):"peg",
    repeat:param("repeat",1,3,1),arm:arms.includes(args.get("arm"))?args.get("arm"):"audit",
    turn:param("turn",1,6,4),panel:args.get("panel")==="validation"?"validation":"train"
  };
  function id(turn=state.turn,arm=state.arm) {
    return state.repeat+"/"+state.task+"-"+(turn<=2?"prefix":arm)+"-"+String(turn).padStart(2,"0");
  }
  function selected(){return D.programs[id()];}
  function segment(key,current,fn) {
    const btns=by(key).querySelectorAll("button");
    for(const b of btns){
      b.setAttribute("aria-pressed",String(b.value===current));
      b.onclick=()=>fn(b.value);
    }
  }
  function quote(name,text) {
    const block=txt("blockquote","","claim");
    block.append(txt("span",name),text || "—");return block;
  }
  function mover(prog){
    const show=[txt("h3","Идея DeepSeek")];
    const c=prog.claims;
    if(c.hypothesis)show.push(quote("Гипотеза",c.hypothesis));
    if(c.variants)show.push(quote("Различия версий",c.variants));
    if(c.expect)show.push(quote("Прогноз модели",c.expect));
    if(prog.problem)show.push(tag("Программа не допущена","bad"),txt("pre",prog.problem));
    if(c.learned||c.transfer)show.push(disclosure("Выводы и заимствования модели",
      quote("Что модель вынесла из опыта",c.learned),quote("Перенос",c.transfer)));
    const extras=D.schedule.map((g,i)=>[g,i]).filter(([g])=>g.clips.some(c=>
      c.repeat+"/"+split(c.version)===id() && c.stage!=="test"));
    extras.forEach(([g,i])=>show.push(button("Посмотреть движения · пара "+(i+1),()=>{
      player.load(i);url({},"watch");
    })));
    const counter=D.schedule.findIndex(g=>g.kind==="counterexample" &&
      g.clips[0].repeat+"/"+split(g.clips[0].version)===id(state.turn-1));
    if(counter>=0)show.push(button("Проверить вывод о прошлом ходе на двух сценах",()=>{
      player.load(counter);url({},"watch");
    }));
    by("idea").replaceChildren(...show);
  }
  function plot(prog) {
    const v=prog.forecast[state.panel],mode=state.panel==="train";
    const blocks=[box("row apart",txt("h3",v.metric?qty[v.metric][0]:"Прогноз"),tag(names[v.verdict],tone(v.verdict)))];
    by("distribution").replaceChildren();
    if(v.metric){
      const unit=qty[v.metric][1];
      blocks.push(box("values",
        box("",txt("span","Цель · V=1 − V=0","small"),txt("b",signed(deltaGoal(v))+" "+unit)),
        box("",txt("span","Средняя разница","small"),txt("b",v.delta===""?"—":signed(v.delta)+" "+unit))));
    }
    const n=mode?6:16;
    if(!v.metric || !v.n) {
      blocks.push(note(!v.metric?"В начале ответа не найден единственный прогноз в заданном формате. Обычная оценка задачи сохраняется.":
        "Для проверки нужны две исполненные версии. Этот ответ их не дал."));
    }else{
      const data=prog.versions[0][state.panel].map((t,j)=>{
        const b=prog.versions[1][state.panel][j];
        return t.value===null || b.value===null ? null : b.value-t.value;
      });
      const limit=deltaGoal(v),max=Math.max(1,Math.abs(limit),...data.map(x=>Math.abs(x||0)))*1.08;
      const chart=box("distribution");
      data.forEach((x,i)=>{
        const track=box("track"+(x==null?" no":""));
        const l=box("limit");l.style.left=(50+limit*50/max)+"%";track.append(l);
        if(x!==null){
          const bar=box("bar"+(x*limit<0?" contra":""));
          bar.style.left=(50+Math.min(0,x)*50/max)+"%";
          bar.style.width=Math.abs(x)*50/max+"%";
          track.append(bar);
        }
        chart.append(box("barline",txt("span","№"+i),track,txt("strong",signed(x))));
      });
      by("distribution").append(chart,note("Коричневая отметка — цель. Отрицательные разницы слева от нуля. Штриховка — нет пары."));
      const reached=count(data,x=>x!==null && (limit>0?x>=limit:x<=limit));
      blocks.push(note("Доступно пар "+v.eligible+" из "+n+". Порог достигнут на "+reached+" из "+n+" стартов. Вердикт зависит от среднего по доступным парам без ошибок. Пустое измерение не равно нулю."));
    }
    if(!mode)blocks.push(note("Отбор состоялся после поиска. Эту оценку модель не видела."));
    by("prediction").replaceChildren(...blocks);
    const rerun=prog.rerun[state.panel];
    if(rerun && v.metric && v.n) {
      const match=rerun.verdict===v.verdict && rerun.delta===v.delta && rerun.eligible===v.eligible;
      by("distribution").append(disclosure(match?"Повтор дал тот же вывод и среднее":"На повторе есть расхождение",
        note("Повтор программы · "+names[rerun.verdict]+" · пар "+rerun.eligible+
          (rerun.delta!==""?" · среднее "+signed(rerun.delta):"")),
        table(["Старт","V=0","V=1","Разность"],rerun.values.map(([a,b],j)=>[j,a,b,a!=null && b!=null?signed(b-a):"—"]))));
    }
  }
  function shortResult(t){
    if (!t) return "—";
    const s=t.r==="success"?"Успех":fault(t.r)?"Ошибка":"Промах";
    const label=tag(s,s==="Успех"?"good":fault(t.r)?"bad":"");
    label.title=outcome(t.r)+" · "+t.steps+" команд";return label;
  }
  function breakdown(prog) {
    const container=by("measurements");
    container.replaceChildren(txt("h3","Что произошло на каждом старте"));
    const v=prog.forecast[state.panel];
    const versions=prog.versions;
    if (!versions.length) {
      const why=prog.audit.reserved_names || [];
      container.append(note("Симуляций для этой программы нет. Запрос учтён в общем бюджете."));
      why.forEach(s=>container.append(button("Строка "+s.line+" · "+s.symbol,()=>openProgram(id(),s.line))));
      return;
    }
    const label=t=>{
      if(!t)return "—";
      return t.change==="changed"?"Шаг "+t.start:t.change==="length_only"?"Только длина":
             t.change==="same"?"Совпали":"—";
    };
    const number=t=>!t || t.value===null?"—":f(t.value);
    const original=versions[0][state.panel];
    const values=original.map((a,i)=>{
      const b=versions[1]?.[state.panel][i],c=versions[2]?.[state.panel][i];
      const delta=a.value==null || b?.value==null?"—":signed(b.value-a.value);
      return ["№ "+i,number(a),number(b),delta,label(b),shortResult(a),shortResult(b),shortResult(c)];
    });
    container.append(table(["Старт","V=0","V=1","V=1 − V=0","Отличие команд","Итог V=0","Итог V=1","Итог V=2"],values));
    const wins=versions.map((r,j)=>"V="+j+" · "+count(r[state.panel],t=>t.r==="success")+"/"+original.length);
    container.append(note("Полные успехи     "+wins.join("   /   ")));
    container.append(note("Время и номера шагов начинаются с нуля. Первое отличие учитывается при разнице команд больше 0,00001. Одна дополнительная команда в конце меняет только длину."));
    const effect=D.diagnostics.effects.find(r=>Number(r.repeat)===state.repeat && r.id===prog.name && r.panel===state.panel);
    if(effect){
      const metric={grasped:"Захват",lifted:"Подъём",success:"Решение"};
      const rows=Object.entries(metric).map(([key,label])=>[label,effect[key+"_gains"],effect[key+"_losses"],signed(effect[key+"_delta"])]);
      container.append(disclosure("Как изменился результат с предметом",
        table(["Событие","Только V=1","Только V=0","Разница"],rows),
        note("Счёт по всем стартам. Оценщик проверяет захват и подъём "+(state.task==="peg"?"штифта":"первой вставки")+". Модель эти отметки не видит.")));
    }
    if(prog.audit.commands?.length){
      const c=prog.audit.commands;
      const info=table(["Версия","Без команд руке","Было закрытие","Пусто","Пропуск","Команды руке","Всего команд"],
        c.map(x=>["V="+x.v,x.zero_arm,x.starts_with_close,x.empty,x.missing,f(x.arm_steps),f(x.steps)]));
      container.append(disclosure("Что измерено по всем учебным командам",info,
        note("В первом столбце с числами учтены непустые эпизоды, где первые шесть каналов равнялись нулю во всех командах. Закрытие означает отрицательный сигнал пальцам.")));
    }
  }
  function response(prog) {
    const holder=by("feedback");
    holder.replaceChildren(txt("h3","Что DeepSeek получила дальше"));
    if(state.turn===1 || state.turn===6) {
      holder.append(note(state.turn===1?"Вторая программа создавалась независимо. Оба результата становятся доступны при разделении на третьем ходу.":"Последний ход. Его измерения сохранены в журнале. Следующего запроса не было."));
      return;
    }
    const next=D.programs[id(state.turn+1)];
    const ctx=next.record,actual=ctx.arm,other=actual==="audit"?"record":"audit";
    const actualText=state.turn===2?"Обе версии переданы в соответствующие ветки.":"Вторая вкладка показывает расчёт для той же истории. Вторая ветка к этому моменту уже имеет собственную историю.";
    holder.append(note(actualText));
    const switcher=box("segment");
    switcher.id="feedbackChoice"; switcher.setAttribute("role","group");
    switcher.setAttribute("aria-label","Вариант обратной связи");
    const cap=note(""),pre=txt("pre","");
    function change(k){
      for(const b of switcher.children)b.setAttribute("aria-pressed",String(k===b.value));
      pre.textContent=ctx.text[k];
      cap.textContent=(k===actual?"Отправлено в запросе "+next.name:state.turn===2?
        "Отправлено в запросе "+D.programs[id(3,k)].name:"Альтернативный текст, не отправлялся")+" · "+ctx.tokens+" токенов";
    }
    for (const k of [actual,other]){
      const b=button(title(k),()=>change(k));b.value=k;switcher.append(b);
    }
    holder.append(switcher,cap,pre);
    change(actual);
    if(next.claims.learned)holder.append(quote("Следующий комментарий модели",next.claims.learned));
    const example=D.schedule.findIndex(g=>g.kind==="counterexample" &&
      g.clips[0].repeat+"/"+split(g.clips[0].version)===id());
    if(example>=0){
      const rows=prog.versions.map((v,k)=>{
        const tally=ts=>count(ts,t=>t.close!=null);
        const lifts=count(v.train,t=>t.events.split(" ").some(s=>s.startsWith("lifted=")));
        return ["V="+k,v.train[0].close??"—",tally(v.train)+" / "+v.train.length,lifts+" / "+v.train.length,
          tally(v.validation)+" / "+v.validation.length];
      });
      holder.append(txt("h3","Что скрывает одна сцена"),
        note("Слова модели о прошлом ходе можно сопоставить с результатом каждого варианта. В подробной записи фигурирует учебная сцена 0. Ниже указан шаг первого сигнала на ней и частоты событий по всем сценам. Отметки подъёма и отборочные старты известны только оценщику."),
        table(["Версия","Шаг на сцене 0","Закрытие на обучении","Подъём на обучении","Закрытие при отборе"],rows),
        button("Увидеть контрпример для V=0",()=>{player.load(example);url({},"watch");}));
    }
    holder.append(box("row",button("Следующий ход →",()=>goTo(state.turn+1)),
      button("Полный запрос",()=>openProgram(id(state.turn+1),null,"prompt"))));
  }

  const keyOf=c=>c.repeat+"/"+c.name;
  const callById=new Map(D.calls.map(c=>[keyOf(c),c]));
  let mode=["prompt","system"].includes(args.get("mode"))?args.get("mode"):"code";
  let line=param("line",1,100000,null);
  function source(prog) {return mode==="system"?D.system:mode==="prompt"?prog.prompt:prog.text;}
  function showSource() {
    const p=selected(),req=callById.get(id()),code=by("code");
    const timing=req.seconds?f(req.input_tokens)+" + "+f(req.output_tokens)+" токенов · "+f(req.seconds,1)+" c":"Нет сохранённого ответа";
    by("programInfo").textContent=timing+(p.leader?" · Лидером до хода была "+p.leader:"")+
      (yes(req.abridged)?" · Сокращённая история":"")+(yes(req.without_replay)?" · Без подробных данных выполнения":"");
    by("proposal").value=id();
    by("copyNote").textContent="";
    segment("sourceMode",mode,v=>{mode=v;line=null;showSource();url({mode,line:""});});
    code.replaceChildren();
    by("lines").disabled=mode!=="code" || !/^\s*#\s*EXPECT\s*:/im.test(p.text);
    by("copy").disabled=!source(p);
    if(mode==="code" && p.text){
      const frag=document.createDocumentFragment();
      p.text.split("\n").forEach((s,i)=>{
        const el=box("line"+(/^\s*#/.test(s)?" comment":"")+(line===i+1?" highlight":""),txt("span",i+1),s);
        frag.append(el);
      });
      code.append(frag);
    }else code.append(txt("pre",source(p)||"Ответ не сохранён."));
    const hilite=code.querySelector(".highlight");
    code.scrollTop=hilite?hilite.getBoundingClientRect().top-code.getBoundingClientRect().top+code.scrollTop-80:0;
    code.scrollLeft=0;
    const nav=by("stepNav");nav.replaceChildren();
    const jump=n=>openProgram(id(n),null,mode);
    if(state.turn>1) nav.append(button("← Ход "+(state.turn-1),()=>jump(state.turn-1)));
    if(state.turn<6) nav.append(button("Ход "+(state.turn+1)+" →",()=>jump(state.turn+1)));
    if(state.turn>2) {
      const arm=state.arm==="audit"?"record":"audit";
      nav.append(button("Вторая ветка · "+title(arm),()=>openProgram(id(state.turn,arm),null,mode)));
    }
    if(p.leader) nav.append(button("Код лидера",()=>openProgram(p.repeat+"/"+split(p.leader))));
  }
  function showTurns() {
    by("turns").replaceChildren(...Array.from({length:6},(_,k)=>{
      const p=D.programs[id(k+1)],n=p.versions.length,v=p.forecast[state.panel];
      const label={met:"Есть сдвиг",opposite:"Наоборот",unknown:"Нет пары",flat:"Нет сдвига",short:"Ниже цели"};
      const b=button("",()=>goTo(k+1));
      b.setAttribute("aria-pressed",String(k+1===state.turn));
      b.append(txt("small",k<2?"Общий":title(state.arm)),txt("span","Ход "+(k+1),"label"),
        txt("span",!n?"Отклонено":label[v.verdict]||"Нет оценки"));
      b.title=p.name+" · "+names[v.verdict];return b;
    }));
    const current=selected();
    by("badge").textContent="Запрос "+callById.get(id()).slot+" из 60 · "+current.name+" · Версий "+current.versions.length;
  }
  function renderAll(save=true) {
    for(const [k,v] of Object.entries(state))if(k!=="turn")by(k==="repeat"?"run":k).value=String(v);
    const p=selected();
    showTurns();mover(p);plot(p);breakdown(p);response(p);showSource();
    if(save)url({...state,mode,line:line||""});
  }
  function goTo(turn) {
    state.turn=turn;line=null;mode="code";
    renderAll();by("turns").scrollIntoView({block:"start"});
  }
  function openProgram(key,number=null,newMode="code",arm=state.arm) {
    const p=D.programs[key];
    Object.assign(state,{repeat:p.repeat,task:p.task,turn:p.turn,arm:p.arm==="prefix"?arm:p.arm});
    line=number;mode=newMode;
    renderAll();url({},"program");
  }
  by("proposal").replaceChildren(...D.calls.map(c=>option(keyOf(c),
    c.slot.padStart(2,"0")+" · Повтор "+c.repeat+" · "+c.name)));
  by("proposal").onchange=e=>openProgram(e.target.value,null,mode);
  by("openForecast").onclick=()=>url({},"forecast");
  by("openSource").onclick=()=>{mode="code";line=null;showSource();url({mode,line:""});};
  by("lines").onclick=()=>{
    line=selected().text.split("\n").findIndex(s=>/^\s*#\s*EXPECT\s*:/i.test(s))+1;
    showSource();url({line});
  };
  by("copy").onclick=async()=>{
    try {
      await navigator.clipboard.writeText(source(selected()));
      by("copyNote").textContent="Скопировано.";
    }catch(e){
      const area=document.createElement("textarea");area.value=source(selected());
      area.setAttribute("readonly","");area.style.position="fixed";area.style.top="0";
      document.body.append(area);area.select();
      let done=false;try{done=document.execCommand("copy");}catch(err){}
      area.remove();
      by("copyNote").textContent=done?"Скопировано.":"Браузер ограничил доступ к буферу. Выделите текст вручную.";
    }
  };
  for(const name of ["task","arm","run","panel"])by(name).onchange=e=>{
    state[name==="run"?"repeat":name]=name==="run"?Number(e.target.value):e.target.value;
    line=null;renderAll();
  };

  let pair=param("pair",0,D.pairs.length-1,0),scene=param("scene",0,127,0);
  function pairedResults() {
    const rows=D.pairs.map((r,j)=>{
      const select=button(taskName(r.task)+" · "+r.repeat,()=>{
        pair=j;scene=0;by("filter").value="all";pairedResults();drawMap(true);
        by("gridTitle").scrollIntoView({block:"start"});
      });
      select.setAttribute("aria-pressed",String(j===pair));
      return [select,r.record_wins,r.audit_wins,r.both,r.gains,r.losses,r.neither,signed(r.difference_pp,2)];
    });
    by("pairs").replaceChildren(table(["Задача · повтор","Сводка","Проверка","Обе","+ Проверка","+ Сводка","Ни одна","Δ, п. п."],rows,pair),
      note("Первые два счётчика включают все победы ветки. Столбцы с плюсом учитывают победы, которых нет у второй ветки. Δ — разница долей успеха в процентных пунктах."));
    const effects=by("effects");
    effects.replaceChildren(txt("h3","Три повтора поиска"),table(["Результат, п. п.","Повтор 1","Повтор 2","Повтор 3","Среднее","Станд. отклонение"],
      [...tasks,"mean"].map(k=>{
        const row=S.primary[k];
        return [k==="mean"?"Поровну по задачам":taskName(k),...row.difference_pp.map(x=>signed(x,2)),signed(row.mean_pp,2),f(row.sd_pp,2)];
      })), note("Положительная разница означает больше побед у ветки с проверкой. Разброс посчитан между тремя повторами. Такого пилота мало для уверенного вывода о других задачах или новых запусках."));
  }
  const termLabel={
    depth:"Глубина",y:"Ось Y",z:"Ось Z",insert_xy:"Вставка у основания",free_insert:"Вставка отпущена",
    cap_xy:"Крышка над вставкой",cap_z:"Высота крышки",free_cap:"Крышка отпущена"
  };
  const mm=value=>value==null?"—":value>0&&value<.01?"<0,01":f(value);
  function distancePlot(task,part) {
    const cap=task==="assembly", key=cap?"cap_xy":"depth";
    const field=part==="after"?"after":"isolated";
    const columns=arms.map(arm=>D.pairs.flatMap((r,j)=>{
      if(r.task!==task)return [];
      return D.test[[r.repeat,task,arm].join("/")].flatMap((t,i)=>{
        const value=t[field]?.[key];
        return value?[{arm,j,i,run:r.repeat,step:value[0],distance:value[1],outcome:t.r}]:[];
      });
    }).sort((a,b)=>a.distance-b.distance));
    const max=Math.ceil(Math.max(1,...columns.flat().map(x=>x.distance))/100)*100;
    const plot=box("miss-plot");
    const content=box("miss-body");
    plot.append(txt("h3",cap?"Как далеко крышка оставалась от вставки?":"Сколько не хватало до нужной глубины?"),
      note((cap?"Горизонтальное расстояние сверх допуска 20 мм. ":"Расстояние вдоль оси отверстия до требуемой глубины. ")+
        "Точка обозначает наименьший промах за эпизод на шагах, где все остальные условия выполнены. Строки соответствуют трём повторам поиска. Ноль на шкале — граница допуска."),content);
    if(!columns[0].length||!columns[1].length)content.classList.add("single");
    columns.forEach((rows,pos)=>{
      if(!rows.length)return;
      const arm=arms[pos],color=pos?"#086956":"#a74520";
      const graph=svgEl("svg",{viewBox:"0 0 360 112",role:"img","font-size":12,fill:"#52636b"});
      graph.setAttribute("aria-label",title(arm)+". Число эпизодов "+rows.length+". Наименьший промах "+mm(rows[0].distance)+" мм.");
      const x=d=>27+305*d/max, y=r=>24+25*(r-1);
      const n=max<=200?4:5;
      for(let j=0;j<=n;j++){
        const d=max*j/n;
        graph.append(svgEl("line",{x1:x(d),x2:x(d),y1:9,y2:88,stroke:d?"#d3d9d4":"#52636b"}),
          svgEl("text",{x:x(d),y:105,"text-anchor":"middle"},d+(j===n?" мм":"")));
      }
      for(let r=1;r<=3;r++){
        graph.append(svgEl("line",{x1:x(0),x2:x(max),y1:y(r),y2:y(r),stroke:"#d3d9d4"}),
          svgEl("text",{x:5,y:y(r)+4},r));
      }
      const opt=txt("select"),mark=svgEl("circle",{r:7,fill:"none",stroke:"#132936","stroke-width":2,"pointer-events":"none"});
      const detail=note(""),show=button("Сравнить две программы",()=>{
        const item=rows[opt.selectedIndex];
        pair=item.j;scene=item.i;by("filter").value="all";pairedResults();drawMap(true);url({},"sceneDetail");
      });
      const choose=idx=>{
        opt.selectedIndex=idx;
        const entry=rows[idx];
        mark.setAttribute("cx",x(entry.distance));
        mark.setAttribute("cy",y(entry.run));
        detail.textContent="Шаг "+entry.step+" · "+(cap?"Между центрами "+mm(entry.distance+20)+" мм":"До нужной глубины "+mm(entry.distance)+" мм")+
          ". "+outcome(entry.outcome)+".";
      };
      rows.forEach((v,i)=>{
        const name=mm(v.distance)+" мм · Повтор "+v.run+" · Старт "+v.i;
        opt.append(option(i,name));
        const dot=svgEl("circle",{cx:x(v.distance),cy:y(v.run),r:3.3,fill:color,opacity:.66});
        dot.append(svgEl("title",{},name));dot.onclick=()=>choose(i);
        graph.append(dot);
      });
      graph.append(mark);
      opt.onchange=()=>choose(opt.selectedIndex);
      const label=txt("label","Промах по возрастанию");label.append(opt);
      const stack=box("miss-list",txt("b",title(arm)+" · "+rows.length),graph,label,detail,show);
      detail.setAttribute("aria-live","polite");choose(0);content.append(stack);
    });
    if(!columns.some(c=>c.length))plot.hidden=true;
    return plot;
  }
  function goals() {
    if (!D.conditions) {by("conditions").hidden=true;return;}
    const task=by("nativeTask"),scope=by("nativeScope");
    if (tasks.includes(args.get("condition"))) task.value=args.get("condition");
    if (args.get("portion")==="all") scope.value="all";
    function draw(save=true) {
      const t=task.value,part=scope.value,assembly=t==="assembly";
      const [a,b]=arms.map(k=>D.conditions.counts[[t,k,part].join("/")]);
      const rows=Object.keys(a.only).map(k=>[termLabel[k],a.n?a.only[k]:"—",mm(a.median_mm[k]),b.n?b.only[k]:"—",mm(b.median_mm[k])]);
      const noteText=part==="all"?"Проверяем все записанные шаги.":
        assembly?"Проверяем шаги с первого подъёма крышки, если он произошёл после первой установки вставки и до первого нарушения этого условия. Дальнейшие смещения тоже попадают в разбор.":
        "Проверяем шаги с первого подъёма штифта, включая момент подъёма.";
      const names=assembly?{
        insert:"Первая вставка у основания и отпущена",
        insert_xy_cap:"Также совпали центры по горизонтали",
        insert_z_cap:"Также подходит высота крышки",
        insert_free_cap:"Также отпущена крышка",
        insert_cap_position:"Также совпадают оба положения крышки",
        insert_xy_free:"Также совпадают горизонталь и отпускание",
        insert_z_free:"Также совпадают высота и отпускание",
        success:"Все пять условий"
      }:{lateral:"Обе поперечные координаты",deep:"Достаточная глубина",success:"Все три условия"};
      const matrix=Object.entries(names).map(([k,name])=>[name,a.n?a[k]:"—",b.n?b[k]:"—"]);
      const items=box("row");
      D.schedule.forEach((g,i)=>{
        if(g.task===t && ["opening","cap"].includes(g.kind)){
          items.append(button("Посмотреть "+(assembly?"подъём крышки":"подход к отверстию")+" · кадр "+g.frame,()=>{
            player.load(i,g.frame);url({},"watch");
          }));
        }
      });
      const n=k=>k.n?"эпизодов "+k.n+", с ошибкой "+k.faults:"подходящих эпизодов нет, сравнение недоступно";
      by("nativeTerms").replaceChildren(
        note(noteText+" Каждый эпизод заканчивается последним записанным действием."),
        items,
        note("Сводка — "+n(a)+". С проверкой — "+n(b)+"."),
        table(["Не выполнено только","Сводка","Медиана, мм","С проверкой","Медиана, мм"],rows),
        note("Разные шаги одного эпизода могут попасть в разные строки. Прочерк означает, что измерений нет или условие логическое. Даже один отсутствующий признак может означать большой промах."),
        distancePlot(t,part),
        disclosure("Какие условия выполнялись одновременно",
          note(assembly?"В каждой строке основание и вставку должно разделять меньше 20 мм по горизонтали, а вставка должна быть отпущена. Для крышки проверяем расстояние до вставки по горизонтали и отклонение от высоты 80 мм над центром основания. Допуск в обоих случаях меньше 20 мм. Все названные условия нужны на одном шаге.":"Две поперечные координаты могут попасть в допуск далеко от отверстия. Для глубины конец штифта должен достичь отметки −15 мм вдоль оси отверстия."),
          table(["Условие","Сводка","С проверкой"],matrix),
          note("В подгруппах после промежуточного события состав сцен и программ различается. Эти числа не меняют первоначальную оценку.")
        )
      );
      if(save)url({condition:t,portion:part});
    }
    task.onchange=scope.onchange=()=>draw();
    draw(false);
  }

  function describeScene(r,arm,t) {
    const version=r[arm+"_version"],headline=txt("h3",title(arm));
    const details=box("",headline,box("row",shortResult(t),txt("span",f(t.steps)+" команд")));
    if(version) details.append(button(version,()=>openProgram(r.repeat+"/"+split(version),t.line,"code",arm)));
    if(t.issue) details.append(note(t.issue));
    else details.append(note(outcome(t.r)+(t.close==null?" · Закрытие не зарегистрировано":" · Первое закрытие на шаге "+t.close)));
    const flags=t.events.split(" ").filter(Boolean).map(s=>s.split("=")).sort((a,b)=>a[1]-b[1]);
    details.append(note(flags.length?flags.map(([n,s])=>(events[n]||n)+" · "+s).join(" / "):"Нет промежуточных отметок."));
    if(t.isolated){
      const samples=Object.entries(t.isolated).map(([key,[at,v]])=>[termLabel[key],at,mm(v)]);
      if(samples.length)details.append(disclosure("На шаге не хватало одного условия",
        note("Для геометрических условий взят шаг с наименьшим отклонением, для отпускания — первый подходящий. Учитывается весь эпизод."),
        table(["Условие","Шаг","Отклонение, мм"],samples)));
      else details.append(note("Не было шага, на котором не выполнено только одно условие."));
    }
    if(t.checkpoint && r.task==="assembly"){
      const entry=t.after?.cap_xy;
      details.append(note("После подъёма крышки на шаге "+t.checkpoint+
        (entry?" наилучший шаг с четырьмя остальными условиями — "+entry[0]+". Промах по горизонтали "+mm(entry[1])+" мм.":" не было шага, когда не хватало только горизонтального совмещения.")));
    }
    const x=t.changed;
    if(x) details.append(note("Повтор кода · "+outcome(x.repeat_outcome)+" · "+x.repeat_steps+" команд. "+
        (x.first_action_difference!==""?"Первое отличие команды на шаге "+x.first_action_difference+". ":"")+
        (x.first_state_difference!==""?"Первое отличие состояния "+x.first_state_difference+". ":"")+x.differences));
    else if(t.r!=="interrupted") details.append(note("Повтор кода совпал."));
    return details;
  }
  function drawMap(save=false) {
    const r=D.pairs[pair],filter=by("filter").value;
    const [left,right]=arms.map(a=>D.test[[r.repeat,r.task,a].join("/")]);
    const grid=by("scenes"),detail=by("sceneDetail"),visible=[];
    by("gridTitle").textContent=taskName(r.task)+" · Повтор "+r.repeat;
    grid.replaceChildren();detail.replaceChildren();
    function show(i,remember=true){
      scene=i;
      for(const b of grid.children){
        const found=Number(b.value)===scene;
        b.classList.toggle("active",found);b.setAttribute("aria-pressed",String(found));
      }
      const top=box("row apart",txt("b","Старт "+scene+" · seed "+left[i].seed));
      const clip=D.schedule.findIndex(g=>g.task===r.task && g.clips[0].stage==="test" &&
        Number(g.clips[0].repeat)===Number(r.repeat) && Number(g.clips[0].index)===scene);
      if(clip>=0)top.append(button("К этой записи",()=>{player.load(clip);url({},"watch");}));
      detail.replaceChildren(top,box("twin",describeScene(r,"record",left[i]),describeScene(r,"audit",right[i])),
        note("Отметки симулятора приведены для разбора. Модель их не получала."+
          (yes(r.same_policy)?" Выбрана одна и та же программа.":"")));
      if(remember)url({scene,pair,filter});
    }
    left.forEach((a,i)=>{
      const b=right[i],x=a.r==="success",y=b.r==="success",issue=fault(a.r)||fault(b.r);
      const kind=x?(y?"both":"loss"):y?"win":"miss";
      const changed=a.changed||b.changed;
      if(filter!=="all" && filter!==kind && !(filter==="success" && (x||y)) &&
        !(filter==="error" && issue) && !(filter==="difference" && changed))return;
      const btn=button(String(i),()=>show(i),kind+(issue?" fail":""));
      btn.title="Старт "+i+". Сводка · "+outcome(a.r)+". С проверкой · "+outcome(b.r);
      btn.setAttribute("aria-label",btn.title);btn.value=String(i);
      grid.append(btn);visible.push(i);
    });
    if(visible.length)show(visible.includes(scene)?scene:visible[0],save);
    else{
      detail.append(note("Для выбранного повтора таких сцен нет."));
      if(save)url({pair,scene,filter});
    }
  }
  if([...by("filter").options].some(o=>o.value===args.get("filter")))by("filter").value=args.get("filter");
  by("filter").onchange=()=>drawMap(true);

  let scope="all",timeframe="all";
  function sources() {
    const {cards,citations}=D.diagnostics;
    const host=by("sources");
    const rows=citations.filter(r=>(scope==="all"||scope===r.task)&&(timeframe==="all"||r.turn==="3"));
    const picked=rows.filter(r=>r.source_ids);
    const tallies=arms.map(a=>{
      const group=picked.filter(r=>r.arm===a);
      return [title(a),count(rows,r=>r.arm===a),group.length,count(group,r=>Number(r.versions)>0),
        sum(group,"measurable"),sum(group,"closed"),sum(group,"multiple_close_runs"),sum(group,"wins")];
    });
    host.replaceChildren(txt("h3","Какие примеры из Kits упоминала модель"),
      note("Разбор после знакомства с ответами. Учитываем точные имена трёх доступных исходных программ в комментарии TRANSFER. Прямое упоминание не доказывает, что модель перенесла алгоритм. Фильтры над таблицей попыток применяются и здесь."),
      table(["Ветка","Запросы","Упоминали","Допущено","Запуски","Закрытие","Две серии и более","Победы"],tallies),
      note("Последние четыре столбца относятся к программам с упоминанием Kits. Считаем непустые учебные запуски без ошибок по всем версиям. Отдельные серии отрицательных команд могут относиться к разным деталям."));
    for(const [name,card] of Object.entries(cards)) {
      const group=picked.filter(r=>r.source_ids.split(" ").includes(name));
      const link=txt("a","Открыть исходный опыт в первом пилоте ↗");
      link.href="../discovery/index.html?task=kits&arm=local&turn="+Number(name.split("-")[2])+"&v="+card.on+"&i="+card.witness+"#loop";
      const item=disclosure(name+" · Упоминаний "+group.length,
        quote("Исходные варианты модели",card.variants),note("На старте "+card.witness+" выиграла версия V="+card.on+
          ", версия V="+card.off+" не справилась. На старте "+card.limit+" прежний победитель проиграл."),link);
      if(group.length){
        item.append(table(["Повтор","Программа","Прогноз","Запуски","Закрытие","Победы"],group.map(r=>{
          const key=r.repeat+"/"+r.id;
          return [r.repeat,button(r.id,()=>openProgram(key)),names[D.programs[key].forecast.train.verdict],r.measurable,r.closed,r.wins];
        })));
      }
      host.append(item);
    }
  }
  function cohort() {
    sources();
    segment("scope",scope,v=>{scope=v;cohort();});
    segment("timeframe",timeframe,v=>{timeframe=v;cohort();});
    const rows=[["Запросы"],["Допущено"],["Была команда руке"],["V=1 изменила команду"],
      ["Удалось проверить прогноз"],["Порог достигнут"],["Выросло число побед V=1"],
      ["Достигнут порог и стало больше побед"],["Достигнут порог на отборе"],
      ["Попытки после ошибки с именем"],["Из них допущено"],["Повторено то же имя"],
      ["После нулевых команд руке"],["Из них вернулась команда руке"],
      ["Выбраны прежние метрика и знак"],["Из них достигнут прежний порог"]];
    const allMetrics=Object.keys(qty).map(k=>[qty[k][0]]);
    const verdicts=Object.keys(names).map(k=>[names[k]]);
    arms.forEach(arm=>{
      const include=p=>p.arm===arm && (scope==="all" || p.task===scope) &&
        (timeframe==="all" || Number(p.turn)===3);
      const group=D.calls.filter(include).map(c=>D.programs[keyOf(c)]);
      const follow=D.responses.filter(include);
      const train=group.map(p=>p.forecast.train);
      const win=t=>Number(t.gains)>Number(t.losses);
      const met=t=>t.verdict==="met";
      const values=[group.length,count(group,p=>p.versions.length),
        count(follow,p=>yes(p.current_issued_arm)),count(train,t=>Number(t.changed)>0),
        count(train,t=>Number(t.eligible)>0),count(train,met),count(train,win),count(train,t=>met(t)&&win(t)),
        count(group,p=>met(p.forecast.validation)),count(follow,x=>x.previous_reserved),
        count(follow,x=>x.previous_reserved && yes(x.current_admitted)),count(follow,x=>yes(x.same_reserved)),
        count(follow,x=>yes(x.previous_finger_only)),
        count(follow,x=>yes(x.previous_finger_only) && yes(x.current_issued_arm)),
        count(follow,x=>x.against_original_minimum),count(follow,x=>x.against_original_minimum==="met")];
      rows.forEach((r,j)=>r.push(values[j]));
      Object.keys(qty).forEach((m,j)=>allMetrics[j].push(count(train,t=>t.metric===m)));
      Object.keys(names).forEach((m,j)=>verdicts[j].push(count(train,t=>t.verdict===m)));
    });
    const hdr=["После разделения",...arms.map(title)];
    by("cohort").replaceChildren(txt("h3","Сколько программ прошло каждую проверку"),
      table(hdr,rows.slice(0,9)),note("Считаем ответы, включая отклонённые. Проверка команд и побед относится к V=1 по сравнению с V=0 на учебных сценах. Порог может быть выполнен при нуле побед."),
      disclosure("По каким величинам были прогнозы",table(["Величина",...arms.map(title)],allMetrics),
        table(["Что получилось на обучении",...arms.map(title)],verdicts)),
      disclosure("Что сделала модель в следующей попытке", table(hdr,rows.slice(9)),
        note("Состав проблем менялся вместе с программами. До первого хода после разделения обе ветки видели одни и те же программы. При повторном выборе направления и метрики проверяем цель старого прогноза.")));
  }
  function svgEl(tag,attrs={},word=null){
    const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
    for(const [key,value] of Object.entries(attrs))el.setAttribute(key,String(value));
    if(word!=null)el.textContent=word;
    return el;
  }
  const axes={call:"Номер запроса",training_steps:"Команды",training_assignments:"Эпизоды"};
  function liftHistory() {
    const task=by("liftTask"),repeat=by("liftRun");
    if(tasks.includes(args.get("liftTask")))task.value=args.get("liftTask");
    repeat.value=String(param("liftRun",1,3,2));
    function draw(save=true) {
      const t=task.value,i=repeat.value;
      const signal=t==="peg"?"lifted=":"piece_1_lifted=";
      const current=D.calls.filter(r=>r.task===t&&r.repeat===i);
      const decision=D.pairs.find(r=>r.repeat===i&&r.task===t);
      const picks=arms.map(arm=>decision[arm+"_version"]);
      const rows=[];
      for(const arm of ["prefix",...arms]){
        for(const row of current.filter(c=>c.arm===arm)){
          const key=i+"/"+row.name, p=D.programs[key];
          const label=(arm==="prefix"?"Общий":arm==="record"?"Сводка":"Проверка")+" · "+row.turn;
          const link=button(label,()=>openProgram(key));
          const values=(panel,n)=>{
            const triplet=box("lift-counts");
            if(!p.versions.length)return txt("span","Отклонено","faded");
            for(let v=0;v<3;v++){
              const trials=p.versions[v]?.[panel];
              const hits=trials?count(trials,x=>x.events.split(" ").some(s=>s.startsWith(signal))):null;
              const cell=txt("span",hits==null?"—":String(hits));
              cell.title="V="+v+" · "+(hits==null?"нет версии":hits+" из "+n);
              const chosen=trials&&panel==="validation"?picks.indexOf(p.versions[v].name):-1;
              if(chosen>=0){
                cell.classList.add("test-pick");
                cell.title+=" · На тесте в ветке «"+title(arms[chosen])+"»";
              }
              cell.setAttribute("aria-label",cell.title);
              if(hits!==null){
                const rate=hits/n;
                const rgb=[240-233*rate,244-202*rate,244-168*rate].map(Math.round);
                cell.style.backgroundColor="rgb("+rgb.join(",")+")";
                cell.style.color=rate>=.6?"white":"#071829";
              }
              triplet.append(cell);
            }
            return triplet;
          };
          rows.push([link,values("train",6),values("validation",16)]);
        }
      }
      by("liftTable").replaceChildren(table(["Ветка · ход","Из 6","Из 16"],rows));
      const choices=picks.map((name,k)=>{
        const id=split(name),v=name.split(".")[1],p=D.programs[i+"/"+id];
        return button(title(arms[k])+" · "+(p.arm==="prefix"?"общий ":"")+"ход "+p.turn+" · V="+v,
          ()=>openProgram(i+"/"+id,null,"code",arms[k]));
      });
      by("liftChoice").replaceChildren(note("На закрытом тесте"),box("row",...choices));
      const story=by("liftObservation");
      story.hidden=t!=="peg"||i!=="2";
      story.textContent="Все варианты первой программы подняли штифт на каждом отборочном старте. Дальше ни одного подъёма.";
      if(save)url({liftTask:t,liftRun:i});
    }
    task.onchange=repeat.onchange=()=>draw();draw(false);
  }

  function curves() {
    const axis=by("axis").value,metric=by("metricPanel").value,key="best_"+metric;
    const container=by("curves");
    const high=metric==="training"?6:16;
    container.replaceChildren();
    for(const task of tasks){
      const rows=D.learning.filter(r=>r.task===task);
      const xhi=Math.max(1,...rows.map(r=>Number(r[axis])));
      const X=x=>30+Number(x)*252/xhi,Y=y=>144-Number(y)*123/high;
      for(let repeat=1;repeat<=3;repeat++){
        const fig=txt("figure"),caption=txt("figcaption",taskName(task)+" · повтор "+repeat);
        const svg=svgEl("svg",{viewBox:"0 0 310 195",role:"img","font-size":"12",fill:"#4e616b"});
        const description=[];
        for(const y of [0,high/2,high]){
          svg.append(svgEl("line",{x1:30,y1:Y(y),x2:282,y2:Y(y),stroke:"#c2cecc"}),
            svgEl("text",{x:20,y:Y(y)+4,"text-anchor":"end"},y));
        }
        const horizontal=axis==="call"?[0,1,2,3,4,5,6]:[...new Set([0,Math.round(xhi/2),xhi])];
        for(const x of horizontal){
          svg.append(svgEl("text",{x:X(x),y:166,"text-anchor":"middle"},f(x,0)));
        }
        svg.append(svgEl("text",{x:156,y:188,"text-anchor":"middle"},axes[axis]));
        const final=[];
        for(const a of arms){
          const record=a==="record";
          const points=rows.filter(r=>r.arm===a && Number(r.repeat)===repeat && r[key]!=="");
          description.push(title(a)+" · "+(points.map(p=>p[axis]+" → "+p[key]).join(", ")||"нет результатов"));
          final.push(title(a)+" "+(points.at(-1)?.[key]??"—"));
          if(!points.length)continue;
          const color=record?"#ab5526":"#086956";
          const d=points.map((p,i)=>(i?"H":"M")+X(p[axis])+(i?" V":" ")+Y(p[key])).join(" ");
          svg.append(svgEl("path",{d,fill:"none",stroke:color,"stroke-width":record?3:2,"stroke-dasharray":record?"none":"6 3"}));
          for(const p of points){
            const o=svgEl("circle",{cx:X(p[axis]),cy:Y(p[key]),r:record?5.4:2.9,
              fill:record?"white":color,stroke:color,"stroke-width":record?2:1});
            o.append(svgEl("title",{},title(a)+" · "+p.id+" · "+p[key]+" из "+high+" · "+axes[axis]+" "+p[axis]));
            svg.append(o);
          }
        }
        svg.setAttribute("aria-label",caption.textContent+". "+axes[axis]+", успехи из "+high+". "+description.join(". "));
        fig.append(caption,svg,note(final.join("  /  ")));
        container.append(fig);
      }
    }
  }
  by("metricPanel").onchange=curves;by("axis").onchange=curves;
  function diagnostics() {
    const d=D.diagnostics;
    const label={native:"Свежее решение",close:"Команда закрытия",rise:"Подъём руки",hold:"Устойчивое раскрытие"};
    const compare=d.summary.forecast_progress;
    const outcomes=Object.entries({all:"Все",command:"Команды",hand:"Измерения руки"}).map(([k,desc])=>{
      const a=compare[k].train,b=compare[k].validation;
      return [desc,a.paired,a.met_on_training,b.also_met,b.grasped,b.lifted,b.success];
    });
    by("effectsBySignal").replaceChildren(txt("h3","Прогнозы, которые сбылись на обучении"),
      table(["Величина","Есть пара версий","Достигли цели","Повторили","Больше захватов","Больше подъёмов","Больше побед"],outcomes),
      note("Четыре последних столбца относятся только к программам с выполненным учебным прогнозом. На отборочных сценах отдельно проверяем прежний прогноз и сравниваем V=1 с V=0 по каждому событию. Нужен чистый выигрыш на всех 16 сценах в сумме. Программа без измеримой цели входит только в общий счётчик пар."),
      note("Прогноз времени команды можно выполнить с помощью таймера. Измерение положения руки уже зависит от физики. Метрику выбирает сама модель."));
    function accuracy() {
      const t=by("signalTask").value,p=by("signalPanel").value;
      const chosen=d.accuracy.filter(r=>r.task===t && r.panel===p);
      const rate=(a,b)=>a+b?f(100*a/(a+b),1)+"%":"—";
      const measured=chosen.map(row=>{
        const [tp,fp,fn,tn]=["tp","fp","fn","tn"].map(k=>Number(row[k]));
        return [label[row.marker],tp,fp,fn,tn,rate(tp,fp),rate(tp,fn)];
      });
      const first=chosen[0];
      by("signalAccuracy").replaceChildren(
        note("Симулятор подтвердил подъём "+(t==="peg"?"штифта":"первой вставки")+" в "+
          f(Number(first.tp)+Number(first.fn))+" из "+f(first.seen)+" непустых записей. "+
          "Пустых записей "+first.empty+", прерываний до записи "+first.missing+"."),
        table(["Признак","Попадания","Ложная тревога","Пропуск","Верное отсутствие","Точность","Полнота"],measured),
        note("Точность — доля настоящих подъёмов среди срабатываний. Полнота — доля обнаруженных подъёмов среди всех настоящих. Прочерк означает пустой знаменатель. Проверяем, были ли события хотя бы раз в эпизоде. Момент подъёма может различаться."));
    }
    by("signalTask").onchange=accuracy;by("signalPanel").onchange=accuracy;
    accuracy();
    const rows=Object.entries(d.summary.training_ties).map(([key,r])=>[
      label[key],r.changed,r.lifts,r.lifted_gains,r.lifted_losses,r.wins,r.proposal_faults]);
    const choices=d.choices.filter(r=>r.rule!=="native"&&yes(r.changed)).map(r=>{
      const handle=n=>button(n,()=>openProgram(r.repeat+"/"+split(n),null,"code",r.arm));
      return [taskName(r.task)+" · "+r.repeat,title(r.arm),label[r.rule],handle(r.ordinary),
        handle(r.candidate),signed(r.lifted_delta),signed(r.success_delta)];
    });
    laterSteps(label);
    const holder=by("auxChoices");
    holder.replaceChildren(txt("h3","Если учебные баллы равны"),
      note("В конце поиска выбирали одну программу по числу успехов и минимуму ошибок на обучении. При ничьей обычное правило оставляло более свежий вариант. Для сравнения зафиксировали ещё два выбора с учётом показаний руки. Все три правила проверили на 16 отборочных стартах в каждом из 12 случаев."),
      table(["Правило","Замен из 12","Подъёмы","+ Подъём","− Подъём","Победы","Ошибки"],rows),
      note("Плюсы и минусы — приобретения и потери относительно обычного выбора на тех же стартах. Две ветки могут использовать одну версию. Здесь учитываются все 192 назначения. В основном опыте программы для теста выбирали после оценки на отборочных сценах."));
    if(choices.length)holder.append(disclosure("Какие программы поменялись",
        table(["Повтор","Ветка","Правило","Исходная","Альтернатива","Δ подъёмов","Δ побед"],choices)));
  }

  function laterSteps(label){
    const mount=by("afterLift"),stats=D.selection_events;
    if(!stats) {mount.hidden=true;return;}
    const tableRows=[];
    for (const task of tasks) {
      for (const [k,v] of Object.entries(stats)) {
        const d=v[task];
        tableRows.push([taskName(task),label[k],d.records,d.distinct,d.lifts,d.after_lift,
          task==="peg"?"—":d.later_lost,task==="peg"?"—":d.then_cap]);
      }
    }
    const clips=box("row");
    const jumps={
      founder:["Штифт · сохранили подъём",1,"entered"],
      lost_lift:["Штифт · потеряли подъём",0,"lifted"],
      seat:["Сборка · первая вставка",1,"first_piece_assembled"],
      displaced:["Сборка · вставка сместилась",1,"lost_insert"]
    };
    D.schedule.forEach((g,i)=>{
      if(g.clips[0].stage!=="validation"||!jumps[g.kind])return;
      const [text,side,target]=jumps[g.kind];
      const frame=D.videos[g.clips[side].record].milestones[target];
      clips.append(button(text,()=>{player.load(i,frame);url({},"watch");}));
    });
    const peg=stats.hold.peg;
    mount.replaceChildren(txt("h3","Что получилось после подъёма"),
      note("Дополнительный разбор после отбора. Мы оставили те же решения и посмотрели, что ещё произошло с деталью. Слева в видео робот использует более новую программу. Справа он действует по программе, выбранной с учётом зазора пальцев."),
      clips,
      note("Следующий этап для штифта — его конец впервые оказался у отверстия после подъёма. Для сборки — первое срабатывание условия установки вставки после её подъёма. Критерий близости штифта мягче условия полной вставки."),
      table(["Задача","Правило","Назначения","Разных записей","Подъём","Следующий этап","Смещение","Подъём крышки"],tableRows),
      note("Последние четыре столбца учитывают все назначения. При сборке указываем, сколько раз после первой установки условие нарушалось хотя бы раз и сколько раз после неё впервые подняли крышку. Эти события могут встретиться вместе."),
      note("При стабильном зазоре на штифте обе ветки второго повтора выбрали одну начальную программу. Если учесть каждую траекторию только один раз, останется "+peg.distinct+" записей, "+peg.distinct_lifts+" подъёмов и "+peg.distinct_after_lift+" случаев приближения к отверстию. Видеопримеры подобраны после просмотра результатов.")
    );
  }

  function historical(){
    const a=D.archives;
    const groups={discovery:"Первый",lessons:"Второй",intent:"Третий"};
    const titles={peg:"Штифт",assembly:"Сборка",kits:"Kits",hang:"ToolHang"};
    const rate=(hits,total)=>total?f(100*hits/total,1)+"%":"—";
    function select(){
      const marker=by("oldMarker").value,panel=by("oldPanel").value;
      const data=[...a.accuracy,...D.diagnostics.accuracy.map(x=>({...x,study:"intent"}))];
      const filtered=data.filter(x=>x.panel===panel && x.marker===marker);
      const rows=Object.entries(titles).flatMap(([task,name])=>filtered.filter(x=>x.task===task).map(t=>{
        const hit=Number(t.tp),wrong=Number(t.fp),miss=Number(t.fn);
        return [name,groups[t.study],f(t.seen),hit,wrong,miss,rate(hit,hit+wrong),rate(hit,hit+miss)];
      }));
      by("priorAccuracy").replaceChildren(
        table(["Задача","Пилот","Записи","Попадания","Ложная тревога","Пропуск","Точность","Полнота"],rows),
        note("Считаем непустые записи, включая команды до ошибки. В этой таблице пропущено пустых записей "+sum(filtered,"empty")+", без записи "+sum(filtered,"missing")+". Прочерк означает, что знаменатель равен нулю."));
    }
    by("oldMarker").onchange=select;
    by("oldPanel").onchange=select;
    select();
    const label={native:"Обычное правило",rise:"Подъём руки",hold:"Стабильный зазор"};
    const rows=Object.entries(a.summary).map(([key,r])=>[
      label[key],r.changed,r.lifts,r.lifted_gains,r.lifted_losses,r.wins,r.proposal_faults]);
    const changes=a.choices.filter(x=>yes(x.changed)).map(x=>[groups[x.study],x.repeat,x.ordinary,x.candidate,signed(x.lifted_delta),signed(x.success_delta)]);
    by("priorChoices").replaceChildren(disclosure("Как изменился выбор в 20 историях первых двух пилотов",
      note("Только архивные программы первых двух поисков. Выбираем программу по шести учебным стартам, затем сравниваем по 16 отборочным. Обе ветки могут использовать одну версию. Всего 320 назначений по каждому правилу."),
      table(["Правило","Замен из 20","Подъёмы","+ Подъём","− Подъём","Победы","Ошибки"],rows),
      table(["Пилот","Повтор","Исходная","Альтернатива","Δ подъёмов","Δ побед"],changes),
      note("Результат описывает сохранённые программы. Запросы к модели с этим правилом не проводились.")));
  }

  const workerStatus={finished:"Завершение",exit:"Выход",one_more_reply:"Ещё одна команда",
      invalid:"Ошибка ответа",diverged:"Другое действие",timeout:"Превышено время",forced_stop:"Остановлен"};

  function cpuTable(){
    const {attempts,lost,limit,rows}=D.cpu;
    const data=rows.map(c=>{
      const key=c.repeat+"/"+split(c.version);
      return [c.repeat,button(c.version,()=>openProgram(key)),c.index,c.group==="lost"?"Выход":"Завершение",
        f(c.matched)+" / "+f(c.steps),workerStatus[c.status],f(c.cpu,3)];
    });
    const removed=rows.filter(c=>c.group==="lost");
    const again=count(removed,c=>c.status==="exit"),extra=count(removed,c=>c.status==="one_more_reply");
    return disclosure("Остановки программ сборки и время CPU",
      note("В "+lost+" из "+attempts+" учебных запусков процесс контроллера неожиданно завершился. Для каждой версии до отбора взяли первый такой эпизод и первый эпизод без ошибки, если они были."),
      note("Из "+removed.length+" выбранных остановок при повторе процесс снова вышел в "+again+" случаях, а в "+extra+" успел выдать ещё одну команду. Исходная оценка сохранена."),
      table(["Повтор","Программа","Старт","Исходно","Совпало команд","При повторе","CPU, с"],data),
      note("После каждой совпавшей команды до исходной остановки мы считывали счётчик CPU процесса. В таблице приведено последнее доступное измерение, в том числе после одной дополнительной команды. Близость к пределу в "+limit+" с сама по себе не доказывает причину выхода. Нажмите на имя программы, чтобы увидеть код."));
  }

  function reelections(){
    const a=D.sensitivity, r=a.replay;
    const rows=D.reelections.map(d=>{
      const program=name=>button(name,()=>openProgram(d.repeat+"/"+split(name),null,"code",d.arm));
      const faults=key=>d[key+"_first_validation_faults"]+" → "+d[key+"_again_validation_faults"];
      const changed=yes(d.changed);
      return [taskName(d.task),d.repeat,title(d.arm),program(d.original),faults("chosen"),
        changed?program(d.repeat_choice):"Та же",changed?faults("alternative"):"—"];
    });
    return disclosure("Изменился бы выбор программы на повторных запусках?",
      note("Все "+f(r.common_actions)+" пар команд совпали до конца более короткой записи. В "+r.earlier+" случаях программа остановилась раньше, в "+r.later+" позже. Все такие случаи относятся к сборке. Промежуточные события различались в "+r.changed_milestones+" записях."),
      note("Оставляем те же программы и подставляем результаты повторного исполнения на обучении и отборе. Из "+a.choices+" решений изменилось "+a.changed+". Стрелка показывает число ошибок на 16 отборочных сценах до и после повтора. Нажмите на программу, чтобы открыть код."),
      table(["Задача","Повтор","Ветка","Первый выбор","Ошибки","Новый выбор","Ошибки"],rows),
      note("В этом пересчёте не используются тестовые результаты или измерения на отдельных ядрах. Новый кандидат на закрытом тесте не испытан. При других ответах в ходе поиска набор программ мог бы измениться."));
  }

  function processors(){
    const {passes,pairs}=D.sensitivity;
    const runs=Object.values(passes).map((p,i)=>{
      const x=p.completed,y=p.lost;
      return [i+1,p.cpu,x.status.finished||0,y.status.one_more_reply||0,
        (x.status.exit||0)+(y.status.exit||0),x.exits_near_limit+y.exits_near_limit];
    });
    const data=Object.entries(pairs).flatMap(([key,r])=>{
      const [pair,kind]=key.split("/");
      return ["full","partial"].filter(k=>r[k].n).map(k=>[
        pair,kind==="lost"?"Выход":"Завершение",k==="full"?"Вся запись":"Часть",r[k].n,
        r[k].b_slower,r[k].a_slower,signed(r[k].median_delta_s)]);
    });
    const examples=D.cpu_changes.map(r=>{
      const key=r.repeat+"/"+split(r.version);
      const reading=tag=>workerStatus[r[tag+"_status"]]+" · "+f(r[tag+"_matched"])+" · "+f(r[tag+"_last_s"])+" с";
      return [r.pair,r.repeat,button(r.version,()=>openProgram(key)),r.index,reading("a"),reading("b")];
    });
    return disclosure("Что меняет привязка процесса к одному ядру",
      note("После теста повторили те же 77 учебных эпизодов на двух логических процессорах. В каждом проходе один исполнитель. Проверили 60 обычных завершений и 17 остановок. Дополнительную команду в симулятор не передаём. В последнем столбце считаем выходы с последним показанием в пределах 0,1 с от лимита 10 с."),
      table(["Проход","CPU","До конца из 60","Ещё ответ из 17","Всего выходов","У лимита"],runs),
      note("В каждой паре сравниваем время CPU по одному и тому же числу совпавших ответов. Дополнительный ответ исключён. Положительная разница показывает, на сколько дольше работал CPU 16. Неполные записи сравниваем отдельно."),
      table(["Пара","Исходно","Охват","Сцен","Дольше на 16","Дольше на 14","Медиана 16 − 14, с"],data),
      note("Ниже приведены все пары с разным исходом или числом ответов. Для каждой стороны указаны исход, число совпавших команд и последнее показание CPU с учётом дополнительного ответа. Выберите программу, чтобы увидеть код."),
      table(["Пара","Повтор","Программа","Старт","CPU 14","CPU 16"],examples),
      note("Привязка действовала на симулятор и контроллер. Загрузка компьютера могла меняться. Измерений CPU в момент исходных остановок нет."));
  }

  function coverage(){
    const n=D.single_layout;
    const label="Одна запись и все шесть стартов";
    const line=note("В "+n.shown+" из 48 запросов после разделения модель видела подробные сведения по одной сцене предыдущей программы для всех её версий. В "+n.no_close_on_layout+" случаях ни одна версия не подавала сигнал закрытия на этой сцене. В "+n.no_close_here_close_elsewhere+" из этих запросов на других стартах команда встретилась. Один общий предшественник может попасть в два запроса.");
    const examples=box("row");
    D.schedule.forEach((g,i)=>{
      if(g.kind==="counterexample")examples.append(button("Повтор "+g.clips[0].repeat+" · "+title(g.clips[0].arm),()=>{
        player.load(i);url({},"watch");
      }));
    });
    return disclosure(label,line,note("Здесь посчитаны сигналы закрытия, включая команды до ошибки. Мы не знаем, как модель интерпретировала каждую запись. Два примера выбраны после просмотра её ответов."),examples);
  }

  function checks(){
    const {policy:p,physics:x,settling:s,forecasts:t}=D.replays;
    const same=t.train.same_verdict+t.validation.same_verdict;
    const h=(n,lower=false)=>lower?"не менее "+f(Math.floor(n/36)/100,2)+" ч":f(n/3600,2)+" ч";
    const timing=k=>h(D.durations[k].active_s,D.durations[k].partial);
    const cpu=D.cpu;
    const tests=[
      ["Повтор команд",f(x.episodes)+" записей",f(x.states)+" состояний совпало",timing("physics")],
      ["Повтор программ",f(p.records)+" записей",f(p.matched)+" точных совпадений",timing("policy")],
      ["Устойчивость сборки",f(s.replays)+" побед",s.replays?f(s.every_sample)+" сохранились всю секунду":"Нет побед для проверки",h(D.settling_elapsed)],
      ["Время CPU",cpu.rows.length+" записей",count(cpu.rows,c=>c.status==="exit")+" выходов процесса при проверке",h(cpu.timing.active_s,cpu.timing.partial)],
      ["Видеозапись",f(Object.keys(D.videos).length)+" роликов",D.schedule.length+" пар",h(D.movies_elapsed)]
    ];
    if(D.conditions)tests.splice(2,0,["Условия успеха","1 536 тестовых записей",f(D.conditions.steps)+" шагов",h(D.conditions.timing.active_s,D.conditions.timing.partial)]);
    const passes=Object.values(D.sensitivity.passes);
    tests.push(["Привязка к ядру",passes.length+" × "+cpu.rows.length+" записей","Два порядка запуска",
      h(sum(passes,"active_s"),passes.some(p=>p.partial))]);
    by("repeatStats").replaceChildren(box("card",
      txt("h3","Что получилось при повторном исполнении программ"),
      note("Критерий успеха совпал в "+f(p.same_success)+" из "+f(p.records)+" записей. Полный тип исхода совпал в "+f(p.same_outcome)+". Вердикт по прогнозу совпал в "+same+" из 120 случаев, включая пропуски."),
      table(["Проверка","Объём","Результат","Длительность"],tests),
      note("Мы повторяли каждую отличающуюся запись один раз. Время операций измерено по отдельности. Часть повтора команд шла одновременно с проверкой условий, а затем со съёмкой. Повтор кода стартовал с сохранённого первого наблюдения, затем программа видела новые кадры. Расхождения не меняют первоначальный результат."),
      coverage(),
      cpuTable(),
      processors(),
      reelections(),
      disclosure("Повтор измерений по панелям",table(["Панель","Строки","Тот же вердикт","То же число пар","То же среднее"],
        ["train","validation"].map(k=>[k==="train"?"Обучение":"Отбор",t[k].all,t[k].same_verdict,t[k].same_reading_count,t[k].same_mean])),
        note("Если оба средних отсутствуют, это тоже совпадение. Исходные и повторные значения приведены на странице прогноза."))));
    const u=S.usage,panels=Object.values(S.panels),stages={prefix:"Общий старт",fork:"Поиск по веткам",validation:"Отбор",test:"Закрытый тест"};
    const amounts=Object.entries(stages).map(([k,label])=>{
      const a=S.accounting[k],part=Object.keys(S.panels).filter(id=>id.endsWith("/"+k)).map(id=>S.panels[id]);
      return [label,f(a.assignments),f(a.distinct),f(a.commands),f(sum(part,"probes")),h(sum(part,"active_seconds"),part.some(r=>r.partial))];
    });
    by("budget").replaceChildren(txt("h3","Сколько стоил поиск"),
      note("Зарезервировано "+u.reserved+" запросов, сохранено ответов "+u.replies+". По данным сервиса получено "+f(u.input_tokens)+" входных и "+f(u.output_tokens)+" выходных токенов. Суммарное время запросов с ответом "+f(u.model_seconds/60,1)+" мин."),
      table(["Этап","Назначения","Записи","Команды","Диагностики","Время"],amounts),
      note("Сумма длительностей этапов "+h(sum(panels,"active_seconds"),panels.some(r=>r.partial))+
        (panels.some(r=>r.partial)?". Длительность известна не полностью из-за прерывания процесса сбора":"")+
        ". Общие программы входят в расчёт один раз. Отдельные диагностические запуски не входят в число записей и команд. Стоимость в токенах зависит от длины ответов и истории."));
  }

  const player=pairedPlayer(D,{by,box,txt,button,option,taskName,outcome,title,openProgram,url,param,f,events,forecastText,termLabel,mm});
  renderAll(false);pairedResults();drawMap();goals();cohort();curves();liftHistory();diagnostics();historical();checks();
  if(!player){
    by("startVideo").hidden=true;
    document.querySelector("nav a[href='#watch']").hidden=true;
  }else{
    for (const [k,name,at] of [
      ["counterexample","Один код на двух сценах",20],["short","Закрытие раньше на 6 шагов",8],
      ["retry","Повторный захват",45],["cap","Подъём крышки",186],["displaced","Потеря вставки",153]
    ]){
      const idx=D.schedule.findIndex(g=>g.kind===k);
      if(idx<0)continue;
      const show=()=>{player.load(idx,at);url({},"watch");};
      if(k==="counterexample")by("startVideo").onclick=event=>{event.preventDefault();show();};
      by("examples").append(button(name,show));
    }
  }
  const nav=[...document.querySelectorAll("nav a")].filter(a=>!a.hidden);
  let queued=false;
  function mark(){
    queued=false;
    const link=nav.filter(a=>by(a.hash.slice(1)).getBoundingClientRect().top<=112).at(-1);
    for(const a of nav){
      a.classList.toggle("active",a===link);
      if(a===link)a.setAttribute("aria-current","location");
      else a.removeAttribute("aria-current");
    }
  }
  addEventListener("scroll",()=>{if(!queued){queued=true;requestAnimationFrame(mark);}},{passive:true});
  if(location.hash && by(location.hash.slice(1)))by(location.hash.slice(1)).scrollIntoView();
  mark();
})();
