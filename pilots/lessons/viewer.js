"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const D = JSON.parse($("data").textContent);
  const S = D.summary;
  const query = new URLSearchParams(location.search);
  const taskNames = {peg:"Штифт",assembly:"Сборка"};
  const armNames = {prefix:"Общая часть",report:"Сводка",lesson:"Гипотеза"};
  const stages = {prefix:"Обучение", fork:"Обучение", validation:"Отбор",test:"Тест"};
  const colors = {report:"#345faf",lesson:"#007660",prefix:"#152d34"};
  const tasks = Object.keys(taskNames), arms = ["report","lesson"];
  const fault = outcome => ["interrupted","policy_timeout","policy_error","invalid_action"].includes(outcome);
  const marks = {
    near:"Рядом",grasped:"Захват",lifted:"Подъём",entered:"Конец штифта у входа",
    piece_1_near:"Рядом с деталью 1",piece_1_grasped:"Захват 1",piece_1_lifted:"Подъём 1",
    first_piece_assembled:"Первая деталь на месте",lost_insert:"Условие установки перестало выполняться",
    piece_2_near:"Рядом с деталью 2",piece_2_grasped:"Захват 2",piece_2_lifted:"Подъём 2"
  };
  const names = {both:"Обе ветки",lesson:"Только гипотеза",report:"Только сводка",neither:"Обе не справились"};
  const claimNames = {paired:"Есть пара",declined:"Отказ от переноса",rejected:"Код отклонён",
    unformatted:"Нет разметки",invalid_source:"Ошибка ссылки",no_alternative:"Нет второй версии"};
  const acts = {success:"Успех",policy_error:"Ошибка программы",policy_timeout:"Превышено время",
    interrupted:"Нет записи",invalid_action:"Некорректная команда",terminated:"Промах",truncated:"Лимит шагов",step_limit:"Исчерпаны действия"};
  const format = (v,places=2) => Number(v).toLocaleString("ru-RU",{maximumFractionDigits:places});
  const signed = n => (n>0?"+":n<0?"−":"")+format(Math.abs(n));
  const pct = (n,d) => d ? format(100*n/d)+" %" : "—";
  const sum = (arr,key) => arr.reduce((s,x)=>s+Number(x[key]||0),0);
  const title = task => taskNames[task];
  const arm = a => armNames[a];
  const win = a => a==="success";
  const clamp = (v,n) => Math.min(n,Math.max(0,Number.isInteger(Number(v)) ? Number(v):0));
  const el = (tag, cls, ...children) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.append(...children.map(v=>v==null?"":v));
    return node;
  };
  const div = (cls,...args)=>el("div",cls,...args);
  const p = (...args)=>el("p","",...args);
  const small = (...a)=>el("p","hint",...a);
  const span = (cls,...args)=>el("span",cls,...args);
  const strong = text=>el("strong","",text);
  const mono = text=>el("code","id",text);
  const heading = (...args)=>el("h3","",...args);
  const button = (text, fn, cls) => {
    const b = el("button",cls,text);
    b.type = "button";
    b.onclick = fn;
    return b;
  };
  const aTag = (text,url)=>{
    const a=el("a","",text);
    a.href=url;
    return a;
  };
  function details(label,...nodes) {
    return el("details","",el("summary","",label),...nodes);
  }
  function options(id, choices, selected, onChange){
    const select=$(id);
    select.replaceChildren(...choices.map(([value,name])=>new Option(name, String(value))));
    if (choices.some(([v])=>String(v)===String(selected))) select.value=String(selected);
    select.onchange=onChange;
  }
  function table(titles,rows,numbers=[]) {
    const row=(tag,values)=>el("tr","",...values.map((v,i)=>el(tag,numbers.includes(i)?"n":"",v)));
    const pane = div("tablewrap",el("table","",el("thead","",row("th",titles)),el("tbody","",...rows.map(v=>row("td",v)))));
    pane.tabIndex=0;
    pane.setAttribute("role","region");
    pane.setAttribute("aria-label",titles.join(", "));
    return pane;
  }
  function toSection(id) {
    $(id).scrollIntoView({block:"start"});
  }
  function codeLink(repeat,version,from,label) {
    if (!version) return span("muted","Выбор пуст");
    const [family] = version.split("."), [task,branch,turn] = family.split("-");
    return button(label||version,()=>{
      if(playing)freeze();
      $("codeTask").value=task;
      $("codeRepeat").value=String(repeat);
      $("codeArm").value=branch==="prefix"?from:branch;
      currentTurn=+turn;
      showProgram();
      toSection("program");
    },"compact");
  }
  function stamps(outcomes, prefix){
    const wrap=div("stamps",span("id",prefix));
    outcomes.forEach((v,i)=>{
      const result=v==="S"||win(v)?"win":v==="E"||v==="I"||fault(v)?"fault":"neither";
      const token=span("square "+result, result==="win"?"✓":result==="fault"?"!":i);
      token.title=`Сцена ${i} · ${result==="win"?"успех":result==="fault"?"ошибка":"промах"}`;
      token.setAttribute("aria-label",token.title);
      wrap.append(token);
    });
    return wrap;
  }
  function overview(){
    const avg=S.primary.mean, r=S.arms.report, h=S.arms.lesson;
    $("resultbox").append(div("label","Гипотеза минус сводка"),
      div("big",signed(avg.mean_pp),span(""," п. п.")),
      div("label","Разница в доле полных успехов"),
      div("scores",...[h,r].map((x,i)=>div("",span("",i?"Сводка фактов":"Гипотеза"),
        el("b","",x.wins),el("small",""," / "+x.n),span("",pct(x.wins,x.n))))),
      small("2 задачи · 3 повтора · 256 разных сцен"));
    $("key").replaceChildren(...["lesson","report","both","neither"].map(k=>span("",el("i",k),names[k])),
      span("",el("i","fault"),"Нет успеха, есть ошибка"));
    $("spread").textContent=`Средние разницы в повторах — ${avg.difference_pp.map(signed).join(" / ")} п. п. Выборочное стандартное отклонение трёх средних — ${format(avg.sd_pp)} п. п.`;
    const differences=tasks.map(t=>title(t)+" "+signed(S.primary[t].mean_pp)+" п. п.");
    const note=h.wins+r.wins===0?"На тесте ни один из двух способов представления опыта не привёл к полному решению.":avg.mean_pp===0?
      "По среднему результату ветки сравнялись.":"На этих сценах больше побед у ветки "+(avg.mean_pp>0?"с гипотезами.":"со сводками.");
    const successful=new Set();
    for(const pair of D.pairs)for(const a of arms){
      if(pair.tests[a].some(t=>win(t[0])))successful.add(pair.repeat+"/"+pair.choices[a]);
    }
    const limit=successful.size===1?" Все тестовые успехи дала одна программа в одном повторе. Для вывода о преимуществе формата этого мало.":"";
    $("conclusion").replaceChildren(p(strong(note)," ",differences.join(" · "),". Обе ветки видели опыт Kits.",limit));
    for (const t of tasks){
      const block=div("group",heading(t==="assembly"?"Сборка из трёх деталей D2":"Боковая вставка штифта"));
      block.append(div("pair labels",span("","Повтор"),span("report","Сводка"),span("lesson","Гипотеза"),span("","Δ, п. п.")));
      D.pairs.forEach((pair,i)=>{
        if(pair.task!==t)return;
        const c=pair.counts;
        const b=button("",()=>selectPair(i),"pair");
        b.dataset.pair=String(i);
        b.append(span("","№ "+pair.repeat),span("report",String(c.both+c.losses)),span("lesson",String(c.both+c.gains)),span("",signed(c.difference_pp)));
        b.setAttribute("aria-label",`${title(t)}, повтор ${pair.repeat}. Сводка ${c.both+c.losses}, гипотеза ${c.both+c.gains} из ${c.n}`);
        block.append(b);
      });
      block.append(small("Побед из 128 в каждом повторе"));
      $("pairs").append(block);
    }
  }
  function progressRows(pair){
    const keys=pair.task==="peg"?
      ["near","grasped","lifted","entered"]:
      ["piece_1_near","piece_1_grasped","piece_1_lifted","first_piece_assembled","lost_insert","piece_2_near","piece_2_grasped","piece_2_lifted"];
    const count=f=>arms.map(a=>pair.tests[a].filter(f).length);
    const rows=keys.map(k=>[marks[k],...count(x=>x[2].split(" ").some(t=>t.startsWith(k+"=")))]);
    rows.push(["Ошибки исполнения",...count(x=>fault(x[0]))],["Полный успех",...count(x=>win(x[0]))]);
    $("progressRows").replaceChildren(table(["Событие","Сводка","Гипотеза"],rows,[1,2]));
  }
  function selectPair(index,show){
    const pair=D.pairs[index], c=pair.counts;
    progressRows(pair);
    document.querySelectorAll("button.pair").forEach(b=>b.setAttribute("aria-pressed", String(+b.dataset.pair===index)));
    $("sceneTitle").textContent=`${title(pair.task)} · Повтор ${pair.repeat}`;
    $("pairInfo").textContent=`Только гипотеза ${c.gains} · Только сводка ${c.losses} · Обе ${c.both} · Ни одна ${c.neither}`;
    const kinds=pair.tests.report.map(([r],i)=>{
      const l=pair.tests.lesson[i][0];
      return win(r)&&win(l)?"both":win(r)?"report":win(l)?"lesson":"neither";
    });
    const broken=i=>arms.some(a=>fault(pair.tests[a][i][0]));
    const changed=D.changed_tests?.filter(x=>x.repeat===pair.repeat && x.task===pair.task)||[];
    const different=[...new Set(changed.map(x=>x.index))].sort((a,b)=>a-b);
    const links=$("rerunLinks");
    links.hidden=!different.length;
    links.replaceChildren();
    if(different.length){
      links.append(small("Сцен с отличиями при повторном исполнении кода — "+different.length+". На карте сохранён исходный результат."),
        button("К следующему отличию",()=>set(different.find(x=>x>choice)??different[0]),"compact"));
    }
    const first=[kinds.findIndex(k=>["report","lesson"].includes(k)),kinds.indexOf("both"),kinds.findIndex((k,i)=>broken(i)),0].find(i=>i>=0);
    let choice=show==null?first:clamp(show,c.n-1);
    const cells = kinds.map((k,i)=>{
      const error=k==="neither"&&broken(i);
      const text=`Сцена ${i}. ${names[k]}`+(error?". Ошибка исполнения":"");
      const b=button(error?"!":k==="neither"?"":k==="lesson"?"◆":k==="report"?"●":"✓",()=>set(i),"cell "+(error?"fault":k));
      b.title=text; b.setAttribute("aria-label",text);
      b.onkeydown=e=>{
        const vertical=getComputedStyle($("layout")).gridTemplateColumns.split(" ").length;
        const n={ArrowLeft:-1,ArrowRight:1,ArrowUp:-vertical,ArrowDown:vertical}[e.key];
        if(n){e.preventDefault(); set(clamp(i+n,c.n-1)); cells[choice].focus()}
      };
      return b;
    });
    function set(i){
      choice=i;
      $("testIndex").value=String(i);
      cells.forEach((b,j)=>{b.setAttribute("aria-pressed",String(i===j));b.tabIndex=i===j?0:-1});
      const seed=D.panels[pair.task].test[i];
      const results=arms.map(a=>{
        const [result,length,flags,error]=pair.tests[a][i], version=pair.choices[a];
        const meta=D.choices.find(x=>x.repeat===pair.repeat && x.task===pair.task && x.arm===a);
        const status=error==="CandidateExited"?"Прервано":acts[result];
        const box=div("",el("b",a,arm(a)+" · "+status),span("muted"," · "+format(length)+" действий"));
        if(error)box.append(small(error==="CandidateExited"?"Потеря связи с процессом контроллера.":error));
        const list=flags.split(" ").filter(Boolean).map(tag=>{
          const [k,n]=tag.split("=");return [marks[k]||k,n].join(" · ");
        });
        box.append(small(list.join("  /  ")||"Отметок оценщика нет."));
        if(meta.validation)box.append(small(`Отбор ${meta.validation.success}/16 · обучение ${meta.train.success}/6`));
        if(D.changed_tests && version){
          const change=changed.find(x=>x.index===i&&x.arms.includes(a));
          if(!change)box.append(small("Повторное исполнение кода подтвердило запись."));
          else{
            const s=change.same_prefix?
              `Совпадают все команды и состояния до конца более короткой попытки (${format(Math.min(change.steps,change.new_steps))} действий).`:
              `Первая разница в командах — ${change.action??"нет"}, в состояниях — ${change.state??"нет"}.`;
            box.append(el("aside","warn",strong("Повторное исполнение кода"),p(acts[change.new_outcome]+" · "+format(change.new_steps)+" действий"),small(s)));
          }
        }
        box.append(p(codeLink(pair.repeat,version,a)));
        return box;
      });
      $("testDetails").replaceChildren(strong("Сцена "+i),span("muted"," · seed "+seed),div("two",...results));
      const group=D.groups.findIndex(g=>g.clips.some(x=>x.stage==="test"&&x.task===pair.task&&x.repeat===pair.repeat&&x.index===i));
      if(group>=0)$("testDetails").append(button("Смотреть обе записи",()=>{
        $("clipPicker").value=String(group);showMovie();toSection("watch");
      },"compact"));
      if(pair.choices.report===pair.choices.lesson&&pair.choices.report)
        $("testDetails").append(small("Обе ветки выбрали одну общую программу. Одна запись обслуживает два назначения."));
    }
    $("layout").replaceChildren(...cells);
    options("testIndex",kinds.map((_,i)=>[i,"№ "+i]),choice,()=>set(+$("testIndex").value));
    set(choice);
  }
  function afterRelease(){
    if(!D.stability?.length)return;
    $("afterRelease").hidden=false;
    const ok=D.stability.filter(r=>r.every_sample==="True");
    const times=D.stability.map(r=>[
      stages[r.stage],r.index,r.commands,r.first_loss_ms||"—",
      format(r.cap_error_mm_start,3),format(r.cap_error_mm_end,3),r.after_1s==="True"?"Да":"Нет"
    ]);
    $("afterTable").append(p(`Условие сохранилось на всех 20 измерениях в ${ok.length} из ${D.stability.length} успешных попыток. Для высоты крышки допуск строго меньше 20 мм по модулю.`),
      table(["Этап","Сцена","Шагов","Первый сбой, мс","Ошибка высоты, мм","Через 1 с, мм","Сборка через 1 с"],times,[1,2,3,4,5]));
  }

  const groupName={training:"Первая победа на обучении",switch_same:"Одинаковые команды",
    switch_changed:"Разные команды",report_win:"Победа со сводкой",
    lesson_win:"Победа с гипотезой",neither:"Два промаха",both:"Общий успех"};
  let playing=false, animation=null, feed=[], end=0, clock=null, generation=0, sameStart=false;
  const actionKeys=["X","Y","Z","Rx","Ry","Rz","Хват"];
  const differs=(x,y)=>Math.abs(x-y)>1e-5;
  function signalText(x){
    if(x===undefined)return "—";
    if(x && Math.abs(x)<.0005)return x.toExponential(0);
    return String(+x.toFixed(3)).replace("-","−").replace(".",",");
  }
  function inspection(){
    const box=$("commandMark");
    box.replaceChildren();
    const jump=(label,i,id)=> {
      const b=button(label+" · "+i,()=>{pause();frame(i)},"compact");
      b.id=id;
      box.append(b);
    };
    const close=feed.map(f=>f.m.actions.findIndex(a=>a[6]<0));
    if(sameStart){
      const [a,b]=feed.map(f=>f.m.actions);
      const first=a.findIndex((x,i)=>i<b.length && x.some((v,j)=>differs(v,b[i][j])));
      if(first>=0)jump("Первое отличие команд",first,"firstDifference");
      else box.append(small(a.length===b.length?
        "Команды совпали на всех шагах с точностью 0,00001.":
        "Команды совпадали до конца более короткой записи с точностью 0,00001."));
    }
    if(close.length===2 && close[0]===close[1] && close[0]>=0){
      jump("Первое закрытие в обеих версиях",close[0],"firstClose");
    }else{
      close.forEach((i,j)=>{
        if(i>=0)jump("Первое закрытие · "+feed[j].what,i,"firstClose"+j);
      });
    }
  }
  function pause(){
    playing=false;
    cancelAnimationFrame(animation);
    for(const f of feed)f.video.pause();
    $("play").textContent=+$("seek").value===end?"Сначала":"Пуск";
  }
  function freeze(){
    const tick=+$("seek").value;
    pause();
    frame(tick);
  }
  function frame(t,change=true){
    const tick=clamp(t,end);
    $("seek").value=String(tick);
    $("current").textContent=`${tick} / ${end}`;
    for(const [j,f] of feed.entries()){
      const i=Math.min(tick,f.m.steps);
      if(change && f.video.readyState>=1)f.video.currentTime=(i+.05)/f.m.hz;
      const [x,y,z,g]=f.m.hand[i];
      f.readout.textContent=`${i} · Рука (${x}, ${y}, ${z}) · Зазор ${g} мм${tick>i?" · конец":""}`;
      const act=f.m.actions[tick], other=sameStart?feed[1-j].m.actions[tick]:null;
      f.caption.textContent=act?"Команда "+tick+" · сдвиг, поворот, пальцы":"Конец записи";
      f.values.forEach((v,k)=>{
        v.textContent=signalText(act?.[k]);
        v.title=act?String(act[k]):"";
        v.classList.toggle("diff",Boolean(act && other && differs(act[k],other[k])));
      });
      for(const b of f.events.children)b.classList.toggle("past",i>=+b.value);
    }
    $("play").textContent=playing?"Пауза":tick===end?"Сначала":"Пуск";
  }
  function advance(){
    if(!playing)return;
    const t=clock.video.currentTime;
    const i=Math.min(end,Math.floor(t*clock.m.hz+1e-4));
    for (const f of feed){
      if(f!==clock && i<f.m.steps && Math.abs(t-f.video.currentTime)>1/f.m.hz)f.video.currentTime=t;
    }
    frame(i,false);
    if(i===end||clock.video.ended){pause();frame(end);return}
    animation=requestAnimationFrame(advance);
  }
  const fallback="Если видео не открывается в браузере, скачайте MP4 или откройте отдельный кадр. Замеры руки доступны под записью.";
  async function toggle(){
    if(playing){freeze();return}
    if(!feed.length)return;
    if(+$("seek").value===end)frame(0);
    const stamp=generation;
    playing=true;
    const active=feed.filter(f=>f.m.steps>+$("seek").value);
    for (const f of active) f.video.playbackRate=+$("speed").value;
    try{
      await Promise.all(active.map(f=>f.video.play()));
      if(stamp===generation)advance();
    }catch(error){
      if(stamp===generation&&playing){pause();$("playerNote").textContent=fallback}
    }
  }
  function film(c,group){
    const m=D.movies[c.record], video=el("video","");
    const base="movies/"+m.name;
    const isSwitch=group.kind.startsWith("switch_");
    const what=isSwitch? "V="+c.version.split(".")[1]:group.kind==="training"?"Сцена "+c.index:arm(c.arm);
    const label=`${what} · ${acts[c.outcome]}`;
    video.src=base+".mp4";video.poster=base+".png";video.muted=true;
    video.preload="auto";video.playsInline=true;video.setAttribute("aria-label",label);
    video.onclick=toggle;
    const readout=div("frameText");
    const events=div("events");
    const stamp=generation;
    video.onloadedmetadata=()=>{
      if(stamp===generation && !playing)video.currentTime=(Math.min(+$("seek").value,m.steps)+.05)/m.hz;
    };
    video.onerror=()=>{if(stamp===generation)$("playerNote").textContent=fallback};
    const ticks=Object.entries(m.milestones).sort((a,b)=>a[1]-b[1]);
    if(win(c.outcome))ticks.push(["solution",c.steps]);
    for (const [k,t] of ticks) {
      const b=button((marks[k]||"Успех")+" · "+t,()=>{pause();frame(t)});
      b.value=String(t);
      events.append(b);
    }
    const meta=div("line",
      div("between",codeLink(c.repeat,c.version,c.arm),
        span("","",aTag("MP4",base+".mp4")," · ",aTag("Кадр",base+".png"))),
      small(`${stages[c.stage]} · Повтор ${c.repeat} · seed ${c.seed} · ${c.steps} действий`),events);
    const caption=span("");
    const values=actionKeys.map(()=>el("b",""));
    const numbers=div("values",...actionKeys.map((name,i)=>div("signal",name,values[i])));
    const node=div("film",heading(label),video,readout,div("cmd",caption,numbers),meta);
    return {node,video,readout,caption,values,events,m,what};
  }
  function showMovie(at=0){
    pause();generation++;
    const group=D.groups[+$("clipPicker").value];
    if(!group){
      $("watch").hidden=true;
      return;
    }
    const a=group.clips[0];
    const msg=group.kind==="training"?
      (group.clips.length===2?"Один код на разных стартах. Обе записи относятся к обучению.":"Первая учебная победа, по порядку запросов.") :
      group.kind.startsWith("switch_")?
        "Один и тот же старт. Меняется номер версии внутри программы. Автор кода заявил перенос из Kits.":
        `Общий тестовый старт № ${a.index}. Показаны две программы, выбранные до теста.`;
    $("clipIntro").textContent=msg;
    feed=group.clips.map(c=>film(c,group));
    sameStart=feed.length===2&&group.clips[0].seed===group.clips[1].seed;
    inspection();
    $("filmPair").replaceChildren(...feed.map(f=>f.node));
    clock=feed.reduce((a,b)=>a.m.steps>=b.m.steps?a:b);
    end=clock.m.steps;
    $("seek").max=String(end);
    frame(at);
    $("playerNote").textContent="Кадр 0 — старт. Кнопки под записями ведут к событиям оценщика. Короткая запись останавливается на последнем кадре.";
  }
  function initPlayer(){
    options("clipPicker",D.groups.map((g,i)=>[i,title(g.task)+" · "+groupName[g.kind]]),query.get("clip"),()=>showMovie());
    $("seek").oninput=()=>{pause();frame(+$("seek").value)};
    $("next").onclick=()=>{pause();frame(+$("seek").value+1)};
    $("prev").onclick=()=>{pause();frame(+$("seek").value-1)};
    $("play").onclick=toggle;
    $("speed").onchange=()=>feed.forEach(f=>f.video.playbackRate=+$("speed").value);
    document.addEventListener("visibilitychange",()=>{if(document.hidden&&playing)freeze()});
    showMovie(clamp(query.get("frame"),1000));
  }
  const sourceNames=["Поворот при укладке","Центр захвата","Глубина захвата"];
  const fields={when:"Когда применить",change:"Что изменить",expect:"Прогноз",doubt:"Что ставит его под сомнение",test:"Как проверить"};
  function wording(lesson){
    if (!lesson) return small("Рецензент не оставил гипотезу. Обе ветки получили одинаковые факты.");
    const dl=el("dl","");
    Object.entries(fields).forEach(([k,label])=>dl.append(el("dt","",label),el("dd","en",lesson[k])));
    return dl;
  }
  function sourceView(){
    const n=+$("sourceItem").value,i=+$("sourceRepeat").value;
    const s=D.source[n], view=D.review[i-1], entry=view.entries.find(x=>x.id===s.id);
    const evidence=s.limit_kind==="reversal"?
      `На сцене ${s.limit} побеждает другой вариант. Это контрпример к правилу, которое отдало бы предпочтение только одному из них.`:
      `На сцене ${s.limit} оба варианта не справились. Эта сцена ограничивает уверенность в идее. Ухудшения здесь не наблюдали.`;
    const panel=div("panel",div("between",heading(sourceNames[n]),mono(s.id)),
      small(`Нумерация с нуля. Галочка — победа. Число на сером поле — номер сцены с промахом.`),
      ...[s.on,s.off].map(v=>stamps([...s.outcomes[String(v)]],"V="+v)),
      p(`На сцене ${s.witness} выигрывает V=${s.on}. ${evidence}`),
      small("Описание вариантов автором программы"),el("p","en",s.claims.variants),
      details("Исходная программа Kits",el("pre","",s.source)));
    const facts = [
      "Сравниваются выравнивание угла и пропуск выравнивания. По одному успеху у каждой версии.",
      "В выигравшем варианте V=1 поперечное смещение равно нулю. Версия V=0 корректирует положение захвата по центроиду.",
      "Вариант V=1 закрывает захват ниже. Одновременно меняются и другие части программы."
    ];
    const sample=div("panel kituse",heading(span("report","Сводка")," · "+entry.tokens+" токенов"),
      p(facts[n]),small("Смысл по-русски. Точный текст на английском доступен ниже."),
      details("Все измеренные факты",el("pre","wrap",JSON.stringify({
        witness:s.witness,limit:s.limit,first_difference:s.first_difference,samples:s.samples
      },null,2))));
    const reviewer=div("panel kituse alt",heading(span("lesson","Гипотеза")," · "+entry.tokens+" токенов"),
      wording(view.review[s.id]),details("Черновик первого запроса",wording(view.draft[s.id])));
    const prompt=div("two",...arms.map(a=>div("",heading(arm(a)),el("pre","wrap",view.blocks[a]))));
    $("donor").replaceChildren(panel,div("two",sample,reviewer),
      small(`Блок из трёх записей в этом повторе занимает ${format(view.tokens)} токенов в каждой ветке. Общая длина запроса зависит также от собственной истории.`),
      details("Оба блока без перевода и сокращений",prompt));
    if(i===3 && n===1 && view.review[s.id])$("donor").append(el("aside","warn",strong("Рецензент перепутал варианты. "),
      "В его прогнозе победе приписан захват по центроиду. На сцене 2 победила версия V=1 с нулевым смещением. Проверка ссылок пропустила смысловую ошибку."));
  }

  function funnel(){
    const items = [
      ["Запросов с записью",x=>x.offered],
      ["Получено ответов",x=>x.replies],
      ["Модель отказалась от идеи",x=>x.status.declined||0],
      ["Есть ссылка и два варианта",x=>x.tested],
      ["Условие V == 1 достигнуто",x=>x.probe.condition.yes],
      ["Другая команда хотя бы на одном учебном старте",x=>x.train.programs_changed],
      ["Улучшили учебный счёт",x=>x.train.programs_helped],
      ["Улучшили счёт при отборе",x=>x.validation.programs_helped]
    ];
    const sheet=table(["Что наблюдали","Сводка","Гипотеза","Всего"],
      items.map(([name,fn])=>[name,...[...arms,"all"].map(a=>fn(S.uptake[a]))]),[1,2,3]);
    const src=S.uptake.all, forecast=src.forecasts;
    $("funnel").append(sheet,small("Каждая строка считает программы. Условия могли записать иначе, а команды — изменить в нескольких местах. Эти группы не обязательно вложены друг в друга."),
      p(`Среди ${src.tested} заявленных проверок модель дала прогноз в требуемом формате ${forecast.issued} раз. ${forecast.issued?`Совпадений направления — ${forecast.verdict.agrees||0}. Без парного наблюдения осталось ${forecast.missing} из ${forecast.available+forecast.missing} стартов.`:""}`));
    const checks=div("note",heading("V=1 против V=0"),
      table(["Панель","Сцен в парах","Команды различаются","Меняется только длина","Без изменения","Нет данных","Победы + / −"],
        ["train","validation"].map(k=>{
          const x=src[k];
          return [k==="train"?"Обучение":"Отбор",x.n,x.changed,x.length_only,x.same,x.unavailable,`${x.gains} / ${x.losses}`];
        }),[1,2,3,4,5,6]),
        small("Изменение команды — разница более 0,00001 хотя бы по одной координате, пока обе версии действуют. «+» — побеждает только V=1, «−» — только V=0."));
    $("funnel").append(checks);
  }
  function showEffects(){
    const task=$("effectTask").value, filter=$("effectFilter").value;
    const items=D.transfer.filter(x=>(task==="all"||x.task===task)&&(filter==="all"||
      (filter==="other"?!["paired","declined"].includes(x.status):x.status===filter)));
    const pane=$("effects");
    if(!items.length){pane.replaceChildren(small("Таких ответов нет. Можно выбрать другую фильтрацию."));return}
    pane.replaceChildren(table(["Повтор","Программа","Решение","Изменены команды","На отборе + / −"],
      items.map(x=>{
        const paired=x.status==="paired";
        return [x.repeat,codeLink(+x.repeat,x.id,x.arm),
          paired?span("id",x.source):claimNames[x.status],
          paired?`${x.train_changed}/6 · ${x.validation_changed}/16`:"—",
          paired?`${x.validation_gains} / ${x.validation_losses}`:"—"];
      }),[0,3,4]));
  }
  const svgNS="http://www.w3.org/2000/svg";
  function draw(tag,attrs,content){
    const node=document.createElementNS(svgNS,tag);
    Object.entries(attrs).forEach(([k,v])=>node.setAttribute(k,v));
    if(content!=null)node.textContent=content;
    return node;
  }
  function chart(items,i,key,metric,xMax,yMax){
    const plot=draw("svg",{viewBox:"0 0 334 218",class:"chart",role:"img","aria-label":`Лучшее число решений в повторе ${i}`});
    const ox=31,oy=179,w=283,h=151;
    const x=t=>ox+t/xMax*w,y=n=>oy-n/yMax*h;
    const text=(tx,ty,value,anchor="middle")=>plot.append(draw("text",{x:tx,y:ty,fill:"#46616c","text-anchor":anchor,"font-size":12},value));
    const ticks=yMax<=5?Array.from({length:yMax+1},(_,i)=>i):[0,Math.round(yMax/2),yMax];
    for(const n of ticks){
      plot.append(draw("line",{x1:ox,x2:ox+w,y1:y(n),y2:y(n),stroke:n?"#dce4e1":"#9faeac"}));
      text(ox-10,y(n)+4,n,"end");
    }
    const xs=key==="call"?[1,2,3,4,5,6]:[0,Math.floor(xMax/2),xMax];
    for(const v of xs)text(x(v),oy+23,format(v),v===xMax?"end":"middle");
    const common=items.find(r=>+r.call===3&&+r.repeat===i);
    if(common){
      const cut=x(+common[key]);
      plot.append(draw("line",{x1:cut,x2:cut,y1:oy-h,y2:oy,stroke:"#809392","stroke-dasharray":"3 4"}));
      text(Math.max(66,Math.min(cut,280)),15,"разделение");
    }
    for(const a of ["report","lesson","prefix"]){
      const part=items.filter(t=>+t.repeat===i&&(a==="prefix"?t.arm==="report"&&+t.call<=3:t.arm===a&&+t.call>=3)&&t[metric]!=="");
      if(!part.length)continue;
      let d="";
      for(const row of part){
        const X=x(+row[key]),Y=y(+row[metric]);
        d+=d?`H${X}V${Y}`:`M${X} ${Y}`;
      }
      plot.append(draw("path",{d,stroke:colors[a],fill:"none","stroke-width":a==="report"?4:2.4,"stroke-dasharray":a==="lesson"?"6 3":"none"}));
      for(const row of part){
        const cx=x(+row[key]),cy=y(+row[metric]);
        const dot=a==="lesson"?draw("rect",{x:cx-3,y:cy-3,width:6,height:6,transform:`rotate(45 ${cx} ${cy})`,fill:colors[a],stroke:"white"}):
          draw("circle",{cx,cy,r:a==="prefix"?4:5,fill:colors[a],stroke:"white"});
        dot.append(draw("title",{},`${row.id} · ${format(row.training_steps)} действий · ${row[metric]} побед`));
        plot.append(dot);
      }
    }
    return plot;
  }
  function plots(){
    const task=$("plotTask").value, key=$("xAxis").value, m=$("yAxis").value;
    const items=D.curves.filter(t=>t.task===task);
    const maxX=Math.max(1,...items.map(x=>+x[key])),maxY=Math.max(1,...items.map(x=>+x[m]));
    const out=$("charts");
    out.replaceChildren();
    for(const i of [1,2,3]){
      const group=items.filter(t=>+t.repeat===i);
      const n=m==="best_training"?6:16;
      const panel=div("panel",heading("Повтор "+i),chart(items,i,key,m,maxX,maxY));
      panel.append(details("Данные кривой",table(["Ход","Ветка","Действия","Из "+n],group.filter(x=>+x.call>3||x.arm==="report").map(x=>[x.call,+x.call<=3?"Общая":arm(x.arm),format(x.training_steps),x[m]||"—"]),[0,2,3])));
      out.append(panel);
    }
    $("curveNote").textContent=`Снизу — ${key==="call"?"число запросов на этой задаче":"число исполненных учебных команд на пути одной ветки"}. Слева — лучшее число полных решений из ${m==="best_training"?"6 учебных":"16 отборочных"} сцен. Общую часть учитываем по одному разу на каждом пути. Если линии совпадают, символы накладываются. ${m==="best_training"?"До первой принятой программы счёта нет.":"Отбор проводился после всех запросов. Это ретроспективная кривая."}`;
  }
  let currentTurn=3;
  const programId = (task,branch,t)=>task+"-"+(t<=3?"prefix":branch)+"-"+String(t).padStart(2,"0");
  function programClaims(r){
    const view=el("dl","");
    const labels={hypothesis:"Предположение",expect:"Ожидание",variants:"Варианты",signals:"Значения сигналов",learned:"Что заметила модель",transfer:"Решение о переносе"};
    for (const [k,label] of Object.entries(labels)){
      if(!r.claims[k])continue;
      view.append(el("dt","",label),el("dd","en",r.claims[k]));
    }
    return view;
  }
  function switchNote(r){
    const s=r.switch,j=s.job;
    const bool=v=>v==null?"не определено":v?"да":"нет";
    const line=el("aside","");
    line.append(strong("Наблюдение за V=1. "));
    if(s.status!=="matched"){
      line.append("Точного воспроизведения команд с измерителем нет. Вывод об исполнении условия открыт.");
    }else{
      line.append(`Учебная сцена ${j.scene}. Проверка равенства V == 1 выполнена — ${bool(s.condition)}. Переход в явно выделенную ветку — ${bool(s.entered)}. Само значение V прочитано — ${bool(s.read)}.`);
      if(s.condition_at!=null)line.append(" Первое сравнение на шаге "+s.condition_at+".");
      if(s.sites.length)line.append(details("Строки, где читали V",table(["Строка","Операция","Шагов","Первый","Последний"],
        s.sites.map(x=>[x.line,{eq1:"V == 1",eq2:"V == 2",entered:"Ветка V=1",other:"Другое чтение"}[x.kind],x.steps,x.first??"—",x.last??"—"]),[0,2,3,4])));
    }
    line.append(small("Для проверки взяли первый старт с отличием команды или первый с действиями обеих версий. Засчитывается только полное совпадение команд с исходной записью. Более сложные условия могут остаться нераспознанными."));
    return line;
  }
  function closingTable(entries, variant){
    const rows = entries.filter(row=>row.v===variant).map(row=>[
      (row.stage==="fork"?"Уч. ":"Отб. ")+row.index,
      row.step_0==null?"—":row.step_0+"/"+row.z_0_mm,
      row.step_v==null?"—":row.step_v+"/"+row.z_v_mm,
      row.same_through_close==null?"—":row.same_through_close?"Да":"Нет",
      row.difference==="length_only"?"Только длина":row.first_changed_action??"—"
    ]);
    return details("Первое закрытие пальцев · V=0 и V="+variant,
      small("Учебные и отборочные сцены. Через дробь указаны номер первого сигнала закрытия и высота руки перед ним в мм. Прочерк в этих столбцах означает отсутствие сигнала. Совпадение требует точного равенства всех семи координат до этой команды включительно."),
      table(["Сцена","V=0","V="+variant,"Совпали","Первое отличие"],rows,[1,2,4]),
      small("Последняя колонка учитывает различия больше 0,00001 во всём эпизоде. Команды нумеруются с нуля. В протоколе сравнивались V=1 и V=0. Сравнение с V=2 добавлено для разбора поведения."));
  }
  function showProgram(){
    const t=$("codeTask").value,a=$("codeArm").value,i=+$("codeRepeat").value;
    const family=programId(t,a,currentTurn),r=D.programs[i+"/"+family];
    const menu=$("turns");
    menu.replaceChildren();
    for(let n=1;n<=6;n++){
      const id=programId(t,a,n);
      const rec=D.programs[i+"/"+id];
      const best=Math.max(0,...rec.versions.map(v=>v.train.filter(o=>win(o.result)).length));
      const b=button("",()=>{currentTurn=n;showProgram();$("turns").children[n-1].focus({preventScroll:true})},"turn");
      b.append(span("small","Ход "+n),strong(n<4?"Общий":arm(a)),span(rec.problem?"issue small":"small",rec.problem?"Отклонён":`Лучший ${best}/6`));
      b.setAttribute("aria-pressed",String(n===currentTurn));
      menu.append(b);
    }
    const box=div("panel",div("between",heading(mono(family)),span("muted","Повтор "+i)));
    if(r.usage)box.append(small(`Вход ${format(r.usage.input_tokens)} · Выход ${format(r.usage.output_tokens)} токенов · ${format(r.usage.seconds)} с`));
    const rejection=D.audit?.rejections.find(x=>x.repeat===i&&x.name===family);
    const match=x=>x.repeat===i&&x.name===family;
    const audit=D.audit?.paired.find(match)||D.audit?.declined?.find(match);
    const helpers=D.audit?.unread_helpers?.filter(match)||[];
    const prior=r.leader?p("Лидер при запросе ",codeLink(i,r.leader,a)):small("Запрос без выбранного лидера.");
    box.append(prior);
    if(r.problem)box.append(el("aside","warn",strong("Программа не участвовала в отборе. "),r.problem));
    for(const entry of rejection?.bindings||[]){
      const snippet=r.text.split("\n")[entry.line-1];
      box.append(div("note",strong("Дополнительная диагностика после поиска"),
        p("Строка "+entry.line+". "+(entry.kind==="parameter"?"Зарезервированное имя использовано как аргумент функции.":"Зарезервированное имя занято новой переменной.")),
        el("pre","wrap",snippet),small("Так можно было бы объяснить ошибку модели в следующем опыте"),
        el("p","en",entry.message)));
    }
    if(r.reuse){
      const status=r.reuse.status;
      box.append(p(strong(claimNames[status]+". "),span("en",r.claims.transfer||"")));
      if(status==="paired"){
        const c=D.transfer.find(x=>+x.repeat===i&&x.id===family);
        box.append(p(`V=1 изменила команды на ${c.train_changed} из 6 учебных и ${c.validation_changed} из 16 отборочных стартов. Побед на отборе добавлено ${c.validation_gains}, потеряно ${c.validation_losses}.`));
        const pred=r.reuse.prediction;
        if(pred){
          const words={agrees:"совпало",opposite:"противоположное",flat:"сдвига нет",unknown:"недостаточно данных"};
          box.append(p(`Прогноз ${pred.metric} ${pred.direction==="up"?"↑":"↓"} · ${pred.paired}/6 доступных пар · среднее изменение ${pred.mean_change==null?"—":format(pred.mean_change,6)}. Направление — ${words[pred.verdict]}.`));
        }else box.append(small("Прогноз в заданном формате PREDICT отсутствует."));
        if(r.switch)box.append(switchNote(r));
        box.append(p(button("К исходной записи "+r.reuse.source,()=>{
          $("sourceItem").value=String(D.source.findIndex(s=>s.id===r.reuse.source));
          $("sourceRepeat").value=String(i);
          sourceView();toSection("source");
        },"compact")));
      }
    }
    if(audit?.mentions?.length){
      box.append(el("aside","warn",strong("Есть ссылка при отказе. "),
        "В пояснении к skip упомянута запись "+audit.mentions.join(", ")+". По протоколу это отказ. Само упоминание не доказывает перенос."));
    }
    for(const helper of helpers){
      box.append(div("note",p("Строка "+helper.line+". Имя функции ",mono(helper.symbol)," нигде не читается в тексте программы."),
        small("После поиска проверены обращения к имени в синтаксическом дереве. Объявление, комментарий и строка текста не считаются обращениями.")));
    }
    if(r.audit?.commands){
      const xs=r.audit.commands;
      const n=sum(xs,"nonempty"), idle=sum(xs,"zero_arm");
      if(idle>0)box.append(el("aside","warn",strong("Только управление пальцами. "),
        "В "+idle+" из "+n+" запусков с командами первые шесть координат каждого действия равны нулю."));
      if(i===1&&family==="assembly-lesson-04")box.append(p(
        "В строке 10 матрица имеет определитель −1. Функция robot.move требует поворот с определителем +1. Код на строках 33–35 перехватывает ошибку и подаёт только сигнал пальцам. На контрольном старте условие V == 1 выполнялось на всех 1 000 шагах. Переключатель сработал, рука не получила ни одной ненулевой команды движения."));
      box.append(details("Действия по всем учебным запускам",
        table(["Версия","Нет команд","Только пальцы","Шагов с движением руки","С поворотом","Всего шагов"],
          xs.map(x=>["V="+x.v,x.empty,x.zero_arm,format(x.arm_steps),format(x.rotation_steps),format(x.steps)]),[1,2,3,4,5]),
        small("Движение и поворот означают ненулевую команду. Физический ответ руки здесь не измеряется. Отсутствие команды отличается от нулевых значений в полученной команде.")));
    }
    if(r.closing){
      if(i===2&&family==="peg-lesson-04")box.append(el("aside","warn",strong("Код расходится с описанием. "),
        "В строке 6 более глубокий захват приписан V=1, а в строке 3 — V=2. На 6 учебных и 12 отборочных стартах все три версии выдали одинаковые команды до первого закрытия пальцев включительно. На остальных 4 отборочных стартах сигнала закрытия не было. Строка 167 проверяет зазор у V=2 уже после закрытия."));
      if(i===3&&family==="assembly-report-05")box.append(el("aside","warn",strong("Сохранилась правка из предыдущей программы. "),
        "По описанию V=1 меняет только частоту измерений. В строках 89 и 162 остались разные высоты захвата из хода 4. На всех 22 стартах первая команда закрытия в V=1 дана на 6–10 мм ниже, чем в V=0. Медианная разница составила 8 мм. Вклад одного изменения частоты здесь выделить нельзя."));
      box.append(closingTable(r.closing,1),closingTable(r.closing,2));
    }else if(audit){
      const rows=audit.pairs.map(row=>[row.index,...row.closes.map(c=>c?c.step+" / "+c.hand_mm[2]:"—"),row.same_commands_through_close==null?"—":row.same_commands_through_close?"Да":"Нет",row.first_difference??"—"]);
      box.append(details("Первое закрытие пальцев",small("До первого отрицательного сигнала захвата, включая саму команду, сравниваются все семь координат действий без допуска. В двух средних колонках указаны номер команды с нуля и высота руки до неё в миллиметрах. Последняя колонка использует порог 0,00001."),
        table(["Сцена","V=0, шаг / мм","V=1, шаг / мм","Команды совпадают","Первое отличие"],rows,[0,1,2,4])));
    }
    if(r.versions.length){
      const rows=r.versions.map((v,j)=>{
        const id=family+"."+j;
        const selected=D.choices.filter(x=>x.repeat===i&&x.version===id).map(x=>arm(x.arm)).join(", ");
        const different=j===0?"—":r.first_move_diff[j-1].filter((step,n)=>step!=null&&step<Math.min(r.versions[0].train[n].steps,v.train[n].steps)).length+"/6";
        return ["V="+j,stamps(v.train.map(x=>x.result),""),different,
          v.validation.filter(win).length+"/16",selected||"—"];
      });
      box.append(table(["Версия","Обучение","Иные команды, чем V=0","Отбор","На тесте"],rows,[2,3]),
        small("✓ — успех, ! — ошибка, число — номер сцены с промахом. Для совпадающих команд при разной длине различие не засчитывается."));
    }
    box.append(details("Что предполагала DeepSeek",programClaims(r)),
      details("Код программы",el("pre","",r.text||"Ответ не сохранён.")),
      details("Задание модели",el("pre","wrap",r.prompt)));
    if(r.audit)box.append(details("Обратная связь для будущего опыта",
      small("Собрано после поиска. Этого сообщения не было в показанном выше задании. Здесь только данные команд, синтаксиса и проверки кода."),
      el("pre","wrap",JSON.stringify(r.audit,null,2))));
    if(r.versions.length)box.append(details("Наблюдения на обучении",el("pre","wrap",JSON.stringify({
      first_move_diff:r.first_move_diff, observations:r.versions.map(v=>v.train), execution:r.execution, signals:r.signals, fields:r.fields},null,2))));
    $("reply").replaceChildren(box);
  }

  function alternatives(){
    const area=$("tiesInfo"), d=D.tie_results;
    const pool=d.cases;
    area.append(p(`В ${d.opportunities.tied||0} из 42 запросов нашлась хотя бы одна такая альтернатива. После удаления повторов осталось ${pool.length} наборов.`));
    if(!pool.length)return;
    const rows=[];
    for(const t of tasks){
      const cases=pool.filter(x=>x.task===t);
      if(!cases.length)continue;
      for(const [key,label] of [["leader","Лидер"],["farthest","Максимальное расстояние"],["uniform","Равномерный выбор"]]){
        const v=cases.map(x=>x[key]);
        rows.push([title(t),label,format(sum(v,"wins")),format(sum(v,"lifts")),format(sum(v,"faults")),16*v.length]);
      }
    }
    area.append(table(["Задача","Версия","Решений","Подъёмов","Ошибок","Назначений"],rows,[2,3,4,5]),
      small("Сцены и варианты могут повторяться в разных наборах. Дробные числа — математические ожидания. На подъём руки с предметом смотрели только после фиксации вариантов."));
    const choices=el("select","");
    D.ties.forEach((c,j)=>choices.add(new Option(`№ ${c.case} · ${title(c.task)} · Повтор ${c.repeat}`,String(j))));
    const box=div("note");
    const show=()=>{
      const i=+choices.value,c=D.ties[i],v=pool[i];
      const id=c.leader.split("-")[1], branch=id==="prefix"?"report":id;
      box.replaceChildren(p("Лидер ",codeLink(c.repeat,c.leader,branch)," · Альтернатива ",codeLink(c.repeat,c.chosen,branch)),
        small(`Выбор из ${c.pool.length} вариантов. Расстояние до лидера ${format(c.pool[0].mm)} мм.`),
        p(`По сравнению с лидером на отборе появилось ${v.farthest.wins_gained} побед и пропало ${v.farthest.wins_lost}. Подъёмы прибавились на ${v.farthest.lifts_gained} сценах, исчезли на ${v.farthest.lifts_lost}.`));
    };
    choices.onchange=show;
    area.append(div("controls",el("label","","Набор",choices)),box);
    show();
  }
  function cacheCase(){
    const records=D.cache_case;
    if(!records?.length)return;
    const box=$("cache");
    const rows=records.map(x=>[
      codeLink(3,x.program,"report",x.turn+" · V="+x.version),
      x.losses+" / 6",x.wins+" / 6",x.index??"—",format(x.steps),
      x.insert==null?"—":x.insert+" / "+x.cap,
      x.wall==null?"—":format(x.wall,2),
      x.cpu==null?"—":format(x.cpu,2)
    ]);
    box.append(heading("Как DeepSeek изменила работу со зрением"),
      p("Сборка, третий повтор, ветка со сводкой. На четвёртом ходу модель заново искала обе детали на каждом шаге. Во всех 18 запусках процесс контроллера остановился. Модель заподозрила высокие затраты на обработку кадров и на пятом ходу добавила кеш. Выбор частоты измерений остался за ней."),
      p("В пятом предложении все 18 попыток дошли до конца. Полных побед не было. Выберите строку с номером хода, чтобы посмотреть исходную гипотезу и код."),
      table(["Ход и версия","Потерян процесс","Победы","Сцена","Шагов","Зрение, вставка / крышка","Ожидание, с","CPU, с"],rows,[1,2,3,4,5,6,7]),
      small("Первые два счётчика относятся ко всем шести стартам версии. Остальные столбцы описывают одну учебную сцену. Зрение показывает число шагов с обращением к оценке позы каждой детали. Ожидание складывает длительности вызовов контроллера в исходной попытке. CPU показывает последнюю доступную отсечку внутреннего процесса в отдельном повторе. Прочерк означает отсутствие измерения."),
      el("aside","",strong("Что именно проверили. "),"В строке 6 пятой программы автор сослался на запись о глубине захвата и заявил, что меняет только период обработки кадров. В коде одновременно меняются высоты подхода на строках 89 и 162. Разделить вклад этих изменений по данному опыту нельзя."));
    if(D.runtime){
      const {lost,completed}=D.runtime;
      box.append(small(`В проверке времени взяли ${lost.n} учебных записей с потерей процесса. В ${lost.status.one_more_reply||0} случаях удалось повторить записанные команды и получить ещё один ответ. На этом проверка останавливалась. Из ${completed.n} обычных завершений ${completed.status.finished||0} повторились полностью. Время остановки может меняться от запуска к запуску.`));
    }
  }
  function accounting(){
    const values=Object.values(S.accounting);
    const hours=sum(Object.values(S.panels),"active_seconds")/3600;
    const rows=Object.entries(S.accounting).map(([k,x])=>[
      {prefix:"Общая часть",fork:"Продолжения",validation:"Отбор",test:"Тест"}[k],
      format(x.assignments),format(x.distinct),format(x.commands),format(x.fault)]);
    const area=$("account");
    area.append(p(`Из ${S.usage.reserved} запросов шесть ушли на составление и проверку гипотез. Остальные 54 — на программы. Допущено ${S.search.admitted||0}. Вход ${format(S.usage.input_tokens)} токенов, выход ${format(S.usage.output_tokens)}. На этапы поиска, отбора и теста ушло ${format(hours)} ч активного времени.`),
      table(["Этап","Назначений","Отдельных эпизодов","Команд","Назначений с ошибками"],rows,[1,2,3,4]),
      small(`Всего ${format(sum(values,"distinct"))} разных записей и ${format(sum(values,"commands"))} команд. Дополнительные повторы для измерений и проверки воспроизводимости учитываются отдельно.`));
    if(D.checks.physics&&D.checks.policy){
      const physics=Object.values(D.checks.physics.groups), programs=D.checks.policy.all;
      area.append(el("aside","",p(`Повторили в симуляторе ${format(sum(physics,"records"))} сохранённых последовательностей действий. Исходный код запускали заново для ${format(programs.records)} эпизодов. Полное совпадение проверяемой записи наблюдалось в ${format(programs.matched)} случаях, тип завершения совпал в ${format(programs.same_outcome)}. Число совпадений по полному успеху или неудаче — ${format(programs.same_success)}.`)));
    }
    if(D.changed_tests?.length){
      const list=div("controls");
      D.pairs.forEach((pair,index)=>{
        const group=D.changed_tests.filter(x=>x.repeat===pair.repeat&&x.task===pair.task);
        if(!group.length)return;
        const same=group.filter(x=>x.same_prefix).length;
        list.append(button(`${title(pair.task)} · Повтор ${pair.repeat} · Отличий ${group.length}`,()=>{
          selectPair(index,group[0].index); toSection("sceneTitle");
        },"compact"),small("Совпадение команд и состояний до конца более короткой записи — "+same+" из "+group.length+"."));
      });
      area.append(heading("Где повтор теста дал другую запись"),list,
        small("Время исполнения, служебные сведения о первом кадре и показания отдельного измерителя исключены из сравнения. Итоговые оценки взяты из первого запуска."));
    }
  }
  function markActive(){
    const list=[...document.querySelectorAll("nav a")];
    const current=list.filter(a=>{const box=document.querySelector(a.hash);return !box.hidden&&box.getBoundingClientRect().top<=100}).pop();
    list.forEach(a=>a.classList.toggle("active",a===current));
  }
  const taskOptions=Object.entries(taskNames), repeatOptions=[1,2,3].map(i=>[i,"№ "+i]);
  overview();
  const task=tasks.includes(query.get("task"))?query.get("task"):"assembly";
  const repeat=Math.max(1,clamp(query.get("repeat"),3));
  selectPair(D.pairs.findIndex(p=>p.task===task&&p.repeat===repeat),query.get("scene"));
  initPlayer();
  afterRelease();
  options("sourceRepeat",repeatOptions,repeat,sourceView);
  options("sourceItem",sourceNames.map((x,i)=>[i,x]),clamp(query.get("donor"),2),sourceView);
  sourceView();
  funnel();
  options("effectTask",[["all","Обе задачи"],...taskOptions],"all",showEffects);
  if(!S.uptake.all.tested)$("effectFilter").value="all";
  $("effectFilter").onchange=showEffects;
  showEffects();
  options("plotTask",taskOptions,task,plots);
  $("xAxis").onchange=plots;
  $("yAxis").onchange=plots;
  plots();
  options("codeTask",taskOptions,task,showProgram);
  options("codeArm",arms.map(a=>[a,arm(a)]),query.get("arm")==="report"?"report":"lesson",showProgram);
  options("codeRepeat",repeatOptions,repeat,showProgram);
  currentTurn=Math.max(1,clamp(query.get("turn")||4,6));
  showProgram();
  cacheCase();
  alternatives();
  accounting();
  document.querySelectorAll("pre").forEach(pre=>{pre.tabIndex=0});
  document.addEventListener("scroll",markActive,{passive:true});
  if(location.hash&&document.getElementById(location.hash.slice(1)))toSection(location.hash.slice(1));
  markActive();
})();
