"use strict";
// The viewer receives recordings, never executable policy text.
function pairedPlayer(D, ui) {
  const {by, box, txt, button, option, taskName, outcome, title, openProgram, url, param, f, events} = ui;
  const labels = {
    short: "Сдвиг меньше прогноза", met: "Прогноз выполнен", opposite: "Обратный эффект",
    flat: "Нет сдвига в среднем", unknown: "Измерения не хватило", training: "Победа и промах одной версии",
    counterexample: "Одна сцена и контрпример",
    retry:"Сработал повторный захват",opening:"Совпали поперечные координаты",cap:"Подъём крышки после установки",
    founder:"Сохранить программу первого хода",lost_lift:"Потерянный подъём",
    seat:"Положение вставки сохранилось",displaced:"Вставка сместилась",
    motion: "Появилась команда руке", gain: "Только с проверкой", loss: "Только со сводкой", tie: "Равный исход"
  };
  if (!D.schedule.length) {
    by("watch").hidden = true;
    return;
  }
  let feeds = [], playing = false, generation = 0, raf = 0;
  let time = 0, end = 0, pairIndex = 0, hz = 20;
  const playback = by("play"), slider = by("seek");
  by("instruments").onclick=()=>{
    const visible=by("players").classList.toggle("expanded");
    by("instruments").setAttribute("aria-expanded",String(visible));
    by("instruments").textContent=visible?"Скрыть команды и измерения":"Показать команды и измерения";
  };
  const frames = m => m.actions.findIndex(a => a[6] < 0);
  const equalStart = g => g.clips[0].seed === g.clips[1].seed;
  const firstDifference = () => {
    const [a,b] = feeds.map(o => o.m.actions);
    for (let i=0; i<Math.min(a.length,b.length); i++) {
      if (a[i].some((v,j) => Math.abs(v-b[i][j])>1e-5)) return i;
    }
    return -1;
  };

  function updateAddress() {
    url({clip:pairIndex,frame:time});
  }
  function stop(sync=true) {
    cancelAnimationFrame(raf);
    playing=false;
    for (const feed of feeds) feed.video.pause();
    playback.textContent="Пуск";
    if (sync) updateAddress();
  }
  function draw(n,seek) {
    time=Math.max(0,Math.min(end,Math.floor(n)));
    slider.value=String(time);
    by("clock").textContent=`${time} / ${end} · ${f(time/hz,2)} с`;
    for (const feed of feeds) {
      const {m,video}=feed;
      const i=Math.min(time,m.steps);
      if (seek && video.readyState>=1) video.currentTime=(i+.05)/m.hz;
      const [x,y,z,opening]=m.hand[i];
      feed.hand.textContent=`X ${x}  Y ${y}  Z ${z} мм · Зазор ${opening} мм`;
      const action=m.actions[i];
      feed.grip.textContent=action ? (action[6]<0 ? "Закрытие" : action[6]>0 ? "Открытие" : "Сигнал 0") : "Финал";
      feed.terms?.render(i);
      feed.tick.textContent=`Кадр ${i}`;
      feed.outputs.forEach(([span,b],k) => {
        const a=action?.[k];
        b.textContent=a==null ? "—" : !a ? "0" : (Math.abs(a)<.005 ? (a<0?"−ε":"+ε") : f(a,2));
        span.className=k===6 && a<0 ? "closing" : a ? "active" : "";
        span.title=a==null?"Сцена завершена":String(a);
      });
      const now=Object.entries(m.milestones).filter(([,at]) => at<=i).sort((a,b)=>a[1]-b[1]);
      const event=now.at(-1);
      feed.event.textContent = event ? `${events[event[0]] || event[0]} · ${event[1]}` : "Отметок пока нет";
      if (!action) feed.event.textContent=outcome(feed.entry.outcome);
    }
  }
  function jump(n) {
    stop(false); draw(n,true); updateAddress();
  }
  function advance() {
    if (!playing) return;
    const clock=feeds.find(o=>o.m.steps===end);
    const t=clock.video.currentTime;
    const i=Math.min(end,Math.floor(t*hz+.001));
    for (const feed of feeds) {
      const v=feed.video;
      if (feed!==clock && i<feed.m.steps && v.readyState>=1 && Math.abs(t-v.currentTime)>1/hz) v.currentTime=t;
    }
    if (clock.video.ended || i>=end) {jump(end);return;}
    if (i!==time) draw(i,false);
    raf=requestAnimationFrame(advance);
  }
  async function toggle() {
    if (playing) {jump(time);return;}
    if (time>=end) jump(0);
    const stamp=generation;
    playing=true;
    playback.textContent="Пауза";
    by("playNote").textContent="";
    const live=feeds.filter(o=>time<o.m.steps);
    try {
      for (const f of live) f.video.playbackRate=Number(by("speed").value);
      await Promise.all(live.map(f=>f.video.play()));
      if (generation===stamp && playing) advance();
    } catch (e) {
      if (generation!==stamp || !playing) return;
      stop();
      by("playNote").textContent="Браузер не открыл MP4. Распакуйте каталог movies рядом со страницей или откройте нужную запись в разделе материалов.";
    }
  }

  function termPanel(entry,m) {
    if(!m.margins)return null;
    const peg=entry.task==="peg";
    const names=peg?["depth","y","z"]:["insert_xy","cap_xy","cap_z","free_insert","free_cap"];
    const cells=names.map(()=>txt("span",""));
    const panel=box("terms",...cells);
    const render=i=>{
      const row=m.margins[i-1];
      for(const [k,n] of names.entries()){
        const val=row?.[k];
        const ok=k>=3?val:peg?val<=0:val<0;
        const text=!row?"· ":ok?"✓ ":"× ";
        cells[k].className=!row?"":ok?"met":"missed";
        cells[k].textContent=text+ui.termLabel[n]+(row&&!ok&&k<3?" +"+ui.mm(val*1000)+" мм":"");
      }
    };
    return {panel,render};
  }
  function build(entry,caption) {
    const m=D.videos[entry.record], stamp=generation;
    const video=document.createElement("video");
    video.muted=true;
    video.playsInline=true;
    video.preload="auto";
    video.setAttribute("aria-label",caption);
    video.poster=`movies/${m.name}.png`;
    video.onloadedmetadata=()=>{
      if (generation===stamp && !playing) video.currentTime=(Math.min(time,m.steps)+.05)/m.hz;
    };
    video.onerror=()=>{
      if (generation===stamp) by("playNote").textContent="Не удаётся открыть запись. Проверьте, что каталог movies находится рядом с index.html.";
    };
    video.onclick=toggle;
    video.src=`movies/${m.name}.mp4`;
    const tick=txt("span",""), grip=txt("b",""), hand=txt("span",""), event=txt("span","");
    const head=txt("h3",caption);
    head.append(tick);
    const outputs=["X","Y","Z","Rx","Ry","Rz","Хват"].map(s=>{
      const b=txt("b",""),span=txt("span",s);
      span.append(b); return [span,b];
    });
    const panel=box("movie",head,video,box("tele",hand),box("channel",...outputs.map(x=>x[0])),
      box("row apart tele",grip,event));
    const terms=termPanel(entry,m);
    if(terms) panel.append(terms.panel);
    return {entry,m,video,tick,grip,hand,event,outputs,panel,terms};
  }
  function load(index,n=0,save=true) {
    stop(false);
    generation++;
    for (const f of feeds) {
      f.video.onerror=null; f.video.removeAttribute("src"); f.video.load();
    }
    pairIndex=index;
    by("clip").value=String(index);
    const group=D.schedule[index];
    const isTest=group.clips[0].stage==="test";
    const isRetry=group.kind==="retry";
    const isSelection=group.clips[0].stage==="validation"&&!isRetry;
    const caption=(entry,k)=>{
      if (isRetry) return k?"V=1 · с повтором":"V=2 · без повтора";
      if (isSelection) return k?"Стабильный зазор":"Новее по времени";
      if (group.kind==="counterexample") return k?"Контрпример · старт "+entry.index:"Подробная запись · старт 0";
      if (group.kind==="training") return `Старт ${entry.index}`;
      if (group.kind==="motion") return k?"Следующий ход":"До изменения";
      if (isTest) return title(entry.arm);
      return "V="+entry.version.split(".")[1];
    };
    feeds=group.clips.map((entry,k)=>build(entry,caption(entry,k)));
    hz=feeds[0].m.hz;
    end=Math.max(...feeds.map(o=>o.m.steps));
    slider.max=String(end);
    by("players").replaceChildren(...feeds.map(f=>f.panel));
    by("playNote").textContent="";
    let note=equalStart(group) ? `Один старт № ${group.clips[0].index}. ` : "Одна программа на разных стартах. ";
    note+=isRetry?(group.clips[0].stage==="validation"?"Отбор. ":"Обучение. "):isSelection?"Отборочные сцены. Ветка «"+title(group.branch)+"». ":isTest?"Две версии, выбранные до теста. ":group.kind==="motion"?"Сравнение соседних программ. ":"Учебные сцены. ";
    if(isRetry){
      const tape=feeds[1].m,close=tape.actions.flatMap((cmd,j)=>cmd[6]<0&&(!j||tape.actions[j-1][6]>=0)?[j]:[]);
      note+="В обеих версиях задана одна высота первого захвата. В варианте V=1 DeepSeek добавила повтор с целью на 8 мм ниже. Фактическая высота руки при начале закрытия "+tape.hand[close[0]][2]+" мм, при повторе "+tape.hand[close[1]][2]+" мм. Для разбора взяты обе сцены из 22, где команды различались.";
    } else if (isSelection) {
      note+="При одинаковых учебных баллах в первом видео оставили более новую программу, во втором учли зазор пальцев при подъёме руки. Этот пример подобран после отбора. ";
      note+={
        founder:"Начальная программа поднимает штифт и подводит конец к отверстию. Событие близости допускает больший зазор по глубине, чем условие успеха.",
        lost_lift:"Здесь более новая программа поднимает штифт. Это единственный потерянный подъём в этом сравнении.",
        seat:"Оценщик зафиксировал положение первой вставки. Подъём крышки не зарегистрирован.",
        displaced:"Положение первой вставки удовлетворяло условию сборки всего два шага до первого смещения."
      }[group.kind];
    } else if (group.kind==="counterexample") {
      note+="В следующем ответе модель написала, что пальцы ни разу не закрывались. На старте 0 сигнала действительно не было. Во всей серии V=0 команда закрытия была на "+group.closed+" из "+group.starts+" стартов. Этот пример выбран после чтения ответа.";
    } else if (!isTest && !["motion","training"].includes(group.kind)) {
      const id=group.clips[0].version.split(".")[0];
      const p=D.programs[group.clips[0].repeat+"/"+id];
      note+=ui.forecastText(p.forecast.train);
    }
    if(isTest&&feeds[0].m.margins){
      if(group.kind==="cap")note+="Во втором видео вставка уже на месте, затем рука поднимает крышку. ";
      if(group.kind==="opening")note+="В первом видео конец штифта подведён к отверстию. ";
      note+="Под кадрами показаны проверки симулятора после каждого действия. Галочка означает, что условие выполнено. При промахе указано превышение допуска. Эти данные закрыты от программы.";
    }
    by("movieNote").textContent=note;
    const jumps=[];
    const d=firstDifference();
    if (d>=0 && equalStart(group)) jumps.push(button("Первое отличие · "+d,()=>jump(d)));
    feeds.forEach((f,k)=>{
      const close=frames(f.m);
      if (close>=0) jumps.push(button((k?"Видео 2":"Видео 1")+" · закрытие "+close,()=>jump(close)));
    });
    if(group.kind==="counterexample" && feeds[1].m.milestones.lifted!=null) {
      const t=feeds[1].m.milestones.lifted;
      jumps.push(button("Видео 2 · подъём "+t,()=>jump(t)));
    }
    if(isRetry){
      const c=feeds[1].m.actions;
      const at=c.findIndex((a,k)=>a[6]<0&&k>frames(feeds[1].m)&&c[k-1][6]>=0);
      if(at>=0)jumps.push(button("Повторное закрытие · "+at,()=>jump(at)));
    }
    if (group.frame!=null)jumps.push(button((group.side?"Видео 2":"Видео 1")+" · "+(group.kind==="cap"?"подъём крышки ":"конец у отверстия ")+group.frame,()=>jump(group.frame)));
    if (isTest && group.kind==="cap"){
      const t=feeds[group.side].m.milestones.first_piece_assembled;
      jumps.push(button("Видео 2 · вставка на месте "+t,()=>jump(t)));
    }
    if (isSelection) {
      feeds.forEach((f,k)=>{
        for (const name of ["lifted","entered","piece_1_lifted","first_piece_assembled","lost_insert","piece_2_lifted"]) {
          const t=f.m.milestones[name];
          if (t!=null) jumps.push(button((k?"Видео 2":"Видео 1")+" · "+events[name]+" "+t,()=>jump(t)));
        }
      });
    }
    jumps.push(button("Финал",()=>jump(end)));
    by("jumps").replaceChildren(...jumps);
    by("jumps").scrollLeft=0;
    const sources=[];
    for (const [k,entry] of group.clips.entries()) {
      if (k && group.clips[0].version.split(".")[0]===entry.version.split(".")[0]) continue;
      const id=entry.version.split(".")[0];
      sources.push(button("Код "+id,()=>{stop();openProgram(entry.repeat+"/"+id,null,"code",group.branch);}));
    }
    if(isRetry) sources.push(button("Запись поправки · строка 130",()=>{stop();openProgram("2/assembly-audit-06",130);}));
    if (group.kind==="counterexample") {
      const c=group.clips[0],key=c.repeat+"/peg-"+c.arm+"-04";
      sources.push(button("Что написала модель дальше",()=>{stop();openProgram(key,5);}));
    }
    by("movieSources").replaceChildren(...sources);
    draw(n,true);
    if (save) updateAddress();
  }
  by("clip").replaceChildren(...D.schedule.map((g,i)=>option(i,
      `${i+1}. ${taskName(g.task)} · ${labels[g.kind]}${g.kind==="retry"?(g.clips[0].stage==="fork"?" · обучение":" · отбор"):""} · повтор ${g.clips[0].repeat}`)));
  by("clip").onchange=e=>load(Number(e.target.value));
  slider.oninput=e=>jump(Number(e.target.value));
  playback.onclick=toggle;
  by("speed").onchange=e=>feeds.forEach(o=>o.video.playbackRate=Number(e.target.value));
  by("prev").onclick=()=>jump(time-1);
  by("next").onclick=()=>jump(time+1);
  document.addEventListener("visibilitychange",()=>{if(document.hidden && playing) jump(time);});
  load(param("clip",0,D.schedule.length-1,0),param("frame",0,10000,0),false);
  return {load,jump,stop};
}
