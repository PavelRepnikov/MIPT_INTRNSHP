"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const D = JSON.parse($("data").textContent);
  const { summary: S, units: U } = D;
  const arms = ["recent", "hold"];
  const titles = { recent: "Недавняя", hold: "С удержанием", anchor: "Архив" };
  const tasks = { peg: "Штифт", assembly: "Сборка" };
  const ids = Object.keys(U);
  const locale = new Intl.NumberFormat("ru");
  const count = (v) => locale.format(v);
  const dec = (v, p = 1) =>
    v.toLocaleString("ru", { minimumFractionDigits: p, maximumFractionDigits: p });
  const pct = (n, d) => (d ? dec((100 * n) / d) + "%" : "—");
  const delta = (n, d = 1) => (n > 0 ? "+" : "") + dec(n, d) + " п. п.";
  const title = (unit) => tasks[unit.task] + " · Случай " + unit.case + " · Повтор " + unit.repeat;
  const stats = {
    success: "Полная задача",
    lift: "Подъём детали",
    next: "Следующий этап",
    H: "Признак удержания H",
    grasp: "Захват",
    fault: "Сбой программы",
  };
  const outcomes = {
    policy_error: "Ошибка в программе",
    policy_timeout: "Превышено время",
    invalid_action: "Недопустимая команда",
    interrupted: "Прервано",
    success: "Успех",
    terminated: "Завершено без успеха",
    truncated: "Исчерпан горизонт",
    step_limit: "Исчерпан горизонт",
  };
  function node(tag, text, cls) {
    const x = document.createElement(tag);
    if (text != null) x.textContent = String(text);
    if (cls) x.className = cls;
    return x;
  }
  function put(parent, ...children) {
    parent.replaceChildren(...children);
  }
  function option(id, v, txt) {
    $(id).append(new Option(txt, v));
  }
  function button(txt, action, active) {
    const b = node("button", txt);
    b.type = "button";
    b.onclick = action;
    if (active !== undefined) b.setAttribute("aria-pressed", String(active));
    return b;
  }
  function line(l, r, cls = "rowline") {
    const x = node("div", null, cls);
    x.append(node("span", l), node("b", r));
    return x;
  }
  function paper(name) {
    const x = node("article", null, "paper");
    x.append(node("h3", name));
    return x;
  }
  function total(metric, rule, group) {
    return D.totals.find((t) => t.metric === metric && t.comparison === rule && t.group === group);
  }
  function bar(parent, cls, head, value, n) {
    const x = line(head, count(value) + " / " + count(n) + " · " + pct(value, n));
    x.classList.add(cls);
    const track = node("div", null, "track " + cls);
    const span = node("i");
    span.style.width = (100 * value) / n + "%";
    track.append(span);
    parent.append(x, track);
  }
  function hit(r, m) {
    if (!r) return false;
    if (m === "success") return r[0] === "success";
    if (m === "placement_kept") return r.length === 12 && !!r[7] && !r[11];
    if (m === "ordered") return r[10] > r[7] && !!r[7] && (!r[11] || r[10] < r[11]);
    if (m === "fault")
      return ["policy_error", "policy_timeout", "invalid_action", "interrupted"].includes(r[0]);
    return r[{ H: 2, grasp: 5, lift: 6, next: 7 }[m]] > 0;
  }
  function amount(panel, m) {
    return panel.filter((t) => hit(t, m)).length;
  }
  const rules = {
    new: [
      "Недавняя",
      "С удержанием",
      "Только новые потомки. Для каждой ветки применён один порядок отбора по полным решениям, ошибкам и давности.",
    ],
    anchors: [
      "Недавний родитель",
      "Архивный родитель",
      "Две неизменённые программы, с которых начался поиск.",
    ],
    protected: [
      "Недавняя с защитой",
      "Удержание с защитой",
      "Новый победитель заменяет архивную программу, если на отборе и обучении у него лучше набор оценок. При равенстве сохраняется архив.",
    ],
    adapt_recent: [
      "Недавний родитель",
      "Его продолжение",
      "Сравнение первой подсказки с новым победителем ветки недавней версии.",
    ],
    adapt_hold: [
      "Архивный родитель",
      "Его продолжение",
      "Насколько победитель ветки с удержанием сохранил навыки исходного родителя.",
    ],
    archive_to_recent: [
      "Архивный родитель",
      "Недавняя ветка",
      "Какая часть навыков архивного родителя есть у победителя другой ветки.",
    ],
    fallback_recent: [
      "Потомок",
      "С защитой",
      "Эффект разрешения вернуться к архивной программе для недавней ветки.",
    ],
    fallback_hold: [
      "Потомок",
      "С защитой",
      "Эффект разрешения вернуться к архивной программе для ветки с удержанием.",
    ],
  };
  function choose(x, rule) {
    if (x[rule]) return arms.map((k) => x[rule][k]);
    const a = rule.endsWith("_recent") ? "recent" : "hold";
    if (rule.startsWith("fallback")) return [x.new[a], x.protected[a]];
    return [x.anchors[rule === "archive_to_recent" ? "hold" : a], x.new[a]];
  }
  function hero() {
    const pr = S.primary;
    for (const a of arms) {
      const x = node("div");
      x.append(node("strong", pr[a]), node("small", " / " + count(pr.n)), node("span", titles[a]));
      $("headline").append(x);
    }
    $("verdict").textContent =
      "Разность " +
      delta(S.primary_pp, 2) +
      ". Успех только при удержании — " +
      pr.gain +
      ", только в недавней ветке — " +
      pr.loss +
      ". " +
      (pr.gain + pr.loss === 0
        ? "Совпадение результатов не доказывает равенство методов."
        : "В обоих направлениях учитываются одни и те же старты.");
    for (const [n, t] of [
      [5, "исходных случаев"],
      [10, "поисков"],
      [S.usage.reservations, "запросов к модели"],
      [count(D.replays.policy.binding.count), "сохранённые траектории"],
    ]) {
      const cell = node("span");
      cell.append(node("b", n), " " + t);
      $("ribbon").append(cell);
    }
  }
  let scene = 0;
  function showOverall() {
    const metric = $("metric").value,
      rule = $("rule").value,
      names = rules[rule];
    $("ruleNote").textContent =
      names[2] + (metric === "fault" ? " Для сбоев меньшее значение лучше." : "");
    put($("overall"));
    for (const [key, task] of Object.entries(tasks)) {
      const box = paper(task),
        r = total(metric, rule, key);
      bar(box, "recent", names[0], +r.base, +r.n);
      bar(box, "hold", names[1], +r.candidate, +r.n);
      const note = line("Разность", delta(+r.delta_pp, 2));
      note.lastChild.className = "delta";
      box.append(
        note,
        node(
          "p",
          "Только в первой — " +
            r.losses +
            ", только во второй — " +
            r.gains +
            ", в обеих — " +
            r.both +
            ".",
          "note"
        )
      );
      $("overall").append(box);
    }
    showScene();
  }
  function describeScene(n, raw, heading, i, task) {
    const card = node("div");
    card.append(node("h3", heading + " · " + (n || "нет версии"), arms[i]));
    if (!raw) {
      card.append("Ни одна программа не прошла допуск.");
      return card;
    }
    const step = (t) => (t ? "Шаг " + t : "—");
    card.append(
      line("Исход", outcomes[raw[0]]),
      line("Действия", raw[1]),
      line("H по руке", step(U[$("unit").value].firstH?.[n + "/" + (scene + 1)])),
      line("Захват", step(raw[5])),
      line("Подъём", step(raw[6])),
      line(task === "peg" ? "Конец у отверстия" : "Установка", step(raw[7]))
    );
    if (task === "assembly")
      card.append(line("Подъём крышки", step(raw[10])), line("Потеря установки", step(raw[11])));
    if (task === "assembly" && raw[2] && !raw[6])
      card.append(
        node(
          "p",
          raw[10]
            ? "Был подъём крышки. Вставка не поднялась, хотя H сработал."
            : "H сработал без подъёма обеих целевых деталей.",
          "note"
        )
      );
    const u = U[$("unit").value];
    const diagnostic = u.camera?.[n + "/" + (scene + 1)];
    if (diagnostic) {
      card.append(
        node("p", "Проверка после теста", "kicker"),
        line("Шагов с измерением", diagnostic.camera_count),
        line("Первый кадр с целью", diagnostic.first_target || "—"),
        line("Возврат к поиску", +diagnostic.redetect ? "Да" : "Нет"),
        line("Ожидание все 100 шагов", +diagnostic.waiting ? "Да" : "Нет"),
        line("Вошла в фазу вставки", +diagnostic.insert ? "Да" : "Нет")
      );
    }
    const program = u.programs[n[0]];
    const details = node("details");
    const code = node("pre", program.text);
    code.tabIndex = 0;
    code.lang = "en";
    details.append(
      node("summary", "Код " + n + " · V=" + n.split(".")[1]),
      node(
        "p",
        program.call
          ? "Поколение " + program.turn + ". Модель получила рекомендацию " + program.parent + "."
          : "Исходная программа из архива DeepSeek.",
        "note"
      ),
      code
    );
    card.append(details);
    return card;
  }
  function simultaneous(unit, versions, names) {
    // All intervals are post-action and one based. A stopped stream has an unknown tail.
    const peg = unit.task === "peg";
    const labels = peg
      ? ["Глубина", "Центрирование по Y", "Центрирование по Z"]
      : ["Вставка на месте по XY", "Крышка на месте по XY", "Высота крышки",
         "Вставка отпущена", "Крышка отпущена"];
    const limit = peg ? 100 : 1000;
    const slider = $("stepTime");
    slider.max = limit;
    const root = $("physicalPair");
    put(root);
    $("physicalTask").textContent = peg
      ? "Кончик штифта должен пройти порог глубины и поместиться в оба поперечных допуска на одном шаге."
      : "Для сборки нужны три совпадения положения с допуском меньше 20 мм. Обе детали должны быть отпущены на том же шаге.";
    const columns = [];
    function stepTo(t) {
      const current = Math.min(limit, Math.max(Math.round(t) || 1, 1));
      slider.value = current;
      $("stepName").textContent = "Шаг " + current + " из " + count(limit);
      $("backStep").disabled = current === 1;
      $("forwardStep").disabled = current === limit;
      for (const { spans, cells, caption, cursor } of columns) {
        const segment = spans.find(([end]) => end >= current);
        let yes = 0;
        for (const [k, cell] of cells.entries()) {
          const hit = !!(segment && segment[1] & (1 << k));
          if (hit) yes++;
          cell.textContent = segment ? (hit ? "Да" : "Нет") : "—";
        }
        caption.textContent = segment
          ? "Выполнено " + yes + " из " + labels.length
          : "Запись уже закончилась";
        for (const mark of cursor)
          mark.style.left = (100 * (current - 0.5)) / limit + "%";
      }
    }
    for (const [i, version] of versions.entries()) {
      if (!version) continue;
      const item = unit.conditions[version + "/" + (scene + 1)];
      const [spans, jumps] = item;
      const col = node("div", null, "physical " + arms[i]);
      col.append(node("h3", names[i] + " · " + version));
      const caption = node("p", null, "status");
      col.append(caption);
      const cells = [], cursor = [];
      for (const [k, name] of labels.entries()) {
        const label = line(name, "");
        cells.push(label.lastChild);
        const rail = node("div", null, "band");
        rail.setAttribute("aria-hidden", "true");
        let begin = 0;
        for (const [end, mask] of spans) {
          if (mask & (1 << k)) {
            const bar = node("span");
            bar.style.left = (100 * begin) / limit + "%";
            bar.style.width = (100 * (end - begin)) / limit + "%";
            rail.append(bar);
          }
          begin = end;
        }
        if (begin < limit) {
          const cut = node("span", null, "stopped");
          cut.style.left = (100 * begin) / limit + "%";
          rail.append(cut);
        }
        const mark = node("i");
        cursor.push(mark);
        rail.append(mark);
        col.append(label, rail);
      }
      columns.push({spans, cells, cursor, caption});
      if (jumps.length) {
        col.append(node("p", "Не хватало одного условия", "note"));
        for (const [k, t, gap] of jumps) {
          const amount = gap === null ? "" : " · " +
            (gap > 0 && gap < 0.1 ? "<0,1" : dec(gap)) + " мм";
          col.append(button("Шаг " + t + " · " + labels[k] + amount, () => stepTo(t)));
        }
      }
      root.append(col);
    }
    slider.oninput = () => stepTo(+slider.value);
    $("backStep").onclick = () => stepTo(+slider.value - 1);
    $("forwardStep").onclick = () => stepTo(+slider.value + 1);
    stepTo(+slider.value);
  }
  function showScene() {
    const u = U[$("unit").value],
      rule = $("rule").value,
      m = $("metric").value;
    const versions = choose(u.choices, rule),
      pan = versions.map((n) => u.panels.test[n] || []);
    $("sceneTitle").textContent = title(u) + " · " + stats[m];
    const [a, b] = versions.map((n) => u.programs[n?.[0]]);
    let info = "";
    if (a?.call && b?.call && versions[0] !== versions[1]) {
      if (a.turn !== b.turn) info = "Отобраны разные поколения, " + a.turn + " и " + b.turn + ". ";
      else if (a.parent === b.parent)
        info = "Обе программы получены в ответ на одинаковый запрос с рекомендацией " + a.parent + ". ";
      else info = "В паре запросов различалась рекомендация, " + a.parent + " и " + b.parent + ". ";
    } else if (versions[0] && versions[0] === versions[1]) info = "Оба правила выбрали одну версию. ";
    $("sceneNote").textContent =
      info + "На 128 сценах событие зарегистрировано " + amount(pan[0], m) +
      " и " + amount(pan[1], m) + " раз соответственно. Выберите сцену для сравнения.";
    put($("seeds"));
    function update() {
      for (const b of $("seeds").children)
        b.setAttribute("aria-pressed", String(+b.textContent === scene + 1));
      $("sceneLabel").textContent = "Сцена " + (scene + 1) + " · Ключ " + u.seeds.test[scene];
      put(
        $("scenePair"),
        ...versions.map((n, k) => describeScene(n, pan[k][scene], rules[rule][k], k, u.task))
      );
      simultaneous(u, versions, rules[rule]);
      $("prevSeed").disabled = scene === 0;
      $("nextSeed").disabled = scene === 127;
    }
    for (let i = 0; i < 128; i++) {
      const code = Number(hit(pan[0][i], m)) + 2 * Number(hit(pan[1][i], m));
      const b = button(i + 1, () => {
        scene = i;
        update();
      });
      b.className = ["none", "left", "right", "both"][code];
      b.title = ["Ни в одной", "Только в первой", "Только во второй", "В обеих"][code];
      b.setAttribute("aria-label", "Сцена " + (i + 1) + ". " + b.title);
      $("seeds").append(b);
    }
    $("prevSeed").onclick = () => {
      scene = Math.max(scene - 1, 0);
      update();
    };
    $("nextSeed").onclick = () => {
      scene = Math.min(127, scene + 1);
      update();
    };
    update();
  }
  for (const id of ids) option("unit", id, title(U[id]));
  $("unit").onchange = () => {
    scene = 0;
    showScene();
  };
  $("rule").onchange = showOverall;
  $("metric").onchange = showOverall;
  hero();
  if (S.primary.recent + S.primary.hold === 0) {
    $("metric").value = "lift";
    $("whyMetric").hidden = false;
  }
  showOverall();

  const media = D.movies,
    byRecord = new Map(media.items.map((x) => [x.record, x]));
  const kind = {
    branches: "Потомки",
    gain: "Улучшение",
    loss: "Регрессия",
    signal: "Сигнал подцели",
    error: "Ошибка кода",
    angle: "Ориентация крышки",
    timing: "Момент закрытия",
    placement: "Потеря установки",
  };
  const labels = {
    near: "Рука у штифта",
    grasped: "Захват",
    lifted: "Подъём",
    entered: "У отверстия",
    piece_1_near: "Рука у детали",
    piece_1_grasped: "Захват детали",
    piece_1_lifted: "Подъём детали",
    first_piece_assembled: "Первая установка",
    piece_2_near: "Рука у крышки",
    piece_2_grasped: "Захват крышки",
    piece_2_lifted: "Подъём крышки",
    lost_insert: "Смещение первой детали",
  };
  let playing = false,
    animation = 0,
    anchorTime = 0,
    start = 0,
    frame = 0,
    players = [],
    speed = 1;
  function paint(f, force = false) {
    frame = Math.max(0, Math.min(+$("seek").max, Math.round(f)));
    $("seek").value = String(frame);
    for (const { item, video, status } of players) {
      const t = Math.min(frame, item.steps),
        sec = (t + 0.08) / item.hz;
      if (video.readyState && (force || Math.abs(video.currentTime - sec) > 0.085))
        video.currentTime = sec;
      const h = item.hand[t],
        a = item.actions[t];
      const grip = !a ? "конец" : a[6] > 0 ? "раскрыть" : a[6] < 0 ? "закрыть" : "без команды";
      status.textContent =
        "Шаг " + t + " / " + item.steps + " · z " + h[2] + " мм · пальцы " + h[3] + " мм · " + grip;
    }
  }
  function stop() {
    playing = false;
    cancelAnimationFrame(animation);
    players.forEach((p) => p.video.pause());
    $("play").textContent = frame === +$("seek").max ? "Сначала" : "Пуск";
  }
  function seek(t) {
    stop();
    paint(t, true);
    stop();
  }
  function loop(now) {
    if (!playing) return;
    const goal = start + ((now - anchorTime) * players[0].item.hz * speed) / 1000;
    paint(goal);
    if (frame >= +$("seek").max) seek(frame);
    else animation = requestAnimationFrame(loop);
  }
  async function play() {
    if (playing) {
      seek(frame);
      return;
    }
    if (frame === +$("seek").max) seek(0);
    const group = players;
    playing = true;
    $("play").textContent = "Пауза";
    $("status").textContent = "";
    try {
      await Promise.all(
        group.map(({ video, item }) => {
          video.playbackRate = speed;
          if (frame < item.steps) return video.play();
        })
      );
      if (!playing || players !== group) return;
      start = frame;
      anchorTime = performance.now();
      animation = requestAnimationFrame(loop);
    } catch (e) {
      if (group === players && playing) {
        stop();
        $("status").textContent =
          "Видео не запустилось. Откройте MP4 отдельно по ссылке под кадром. Для локального просмотра нужна папка movies рядом с этой страницей.";
      }
    }
  }
  function showFilm() {
    stop();
    players = [];
    frame = 0;
    put($("movies"));
    put($("jump"));
    put($("status"));
    const group = media.pairs[+$("film").value];
    $("seek").max = String(Math.max(...group.clips.map((t) => t.steps)));
    group.clips.forEach((clip, i) => {
      const item = byRecord.get(clip.record);
      const file = "movies/" + item.name;
      const card = node("article", null, "film");
      const top = node("div"),
        bottom = node("div");
      const heading =
        group.kind === "signal"
          ? i
            ? "Родитель"
            : "Проверка модели"
          : group.kind === "error"
          ? i
            ? "Поздняя версия"
            : "Сбой"
          : group.kind === "placement"
          ? i
            ? "Изменение"
            : "Общий родитель"
          : group.kind === "timing"
          ? i
            ? "На шаг раньше"
            : "Исходный момент"
          : group.kind === "angle"
          ? i
            ? "Угол крышки"
            : "Угол вставки"
          : clip.arm === "anchor"
          ? "Архивный родитель"
          : titles[clip.arm];
      top.append(
        node("h3", heading + " · " + clip.version, arms[i]),
        node("p", outcomes[clip.outcome], "note")
      );
      const video = node("video");
      video.muted = true;
      video.playsInline = true;
      video.preload = "metadata";
      video.poster = file + ".png";
      video.src = file + ".mp4";
      video.setAttribute("aria-label", heading + " · " + tasks[clip.task]);
      video.onclick = play;
      video.onloadedmetadata = () => {
        if (!playing) paint(frame, true);
      };
      video.onerror = () => {
        $("status").textContent = "Проверьте наличие локальных видео в папке movies и поддержку MP4.";
      };
      const status = node("p", "", "frame");
      const open = node("a", "Открыть MP4");
      open.href = video.src;
      open.target = "_blank";
      open.rel = "noopener";
      const names = item.camera.calls;
      const camera =
        item.camera.status === "matched"
          ? "Шаги с вызовом визуальных оценок — " + new Set(names.map((x) => x[0])).size + "."
          : "Вызовы камер не подтверждены.";
      bottom.append(status, node("p", camera, "note"), open);
      card.append(top, video, bottom);
      $("movies").append(card);
      players.push({ video, item, status });
      for (const [k, t] of Object.entries(item.milestones).sort((a, b) => a[1] - b[1])) {
        if (k.endsWith("near")) continue;
        const jump = button(clip.version + " · " + labels[k] + " · " + t, () => seek(t));
        jump.className = arms[i];
        $("jump").append(jump);
      }
    });
    const text =
      group.kind === "signal"
        ? "У H.0 следующий вызов trace на том же шаге затирает сигнал 255. Проверка не включает заявленный угол."
        : group.kind === "error"
        ? "В C.0 случилась ошибка после подъёма. G.0 вернулась к распознаванию. Проверка отметила измерения на 27 шагах у G.0, но цели в них не было. Между программами несколько отличий."
        : group.kind === "angle"
        ? "Обе версии установили вставку на шаге 117 и подняли крышку на шаге 207. Первая разница команд — при переходе от шага 247 к 248. На шаге 279 F.1 потеряла установку. У F.0 и F.1 различается и исходный угол, и план повторов."
        : group.kind === "timing"
        ? "При одинаковых H и подцели C.1 закрыла захват на шаг раньше. Обе версии подняли штифт на шаге 20. Только C.1 довела кончик до отверстия на шаге 47. На отборочных сценах у обеих по семь подведений, в том числе пять общих."
        : group.kind === "placement"
        ? "Обеим веткам рекомендовали E.0. На этой отборочной сцене E.0 установила вставку на шаге 120 и подняла крышку на шаге 192. " +
          (group.clips[1].version === "G.0"
            ? "G.0 потеряла установку на шаге 164."
            : "H.0 потеряла установку на шаге 456.") +
          " Все три версии получили H. Полного решения нет."
        : group.kind === "branches"
        ? "Сравнение двух выбранных потомков."
        : "Сравнение архивной программы и потомка ветки с удержанием. Прогресс определяется по полному успеху, следующему этапу и подъёму в этом порядке.";
    $("filmNote").textContent =
      title(group) +
      " · " +
      ({ test: "Тест", validation: "Отбор", fork: "Обучение" }[group.stage]) +
      " · Сцена " +
      group.index +
      " · Ключ " +
      group.seed +
      ". " +
      text +
      " Примеры отобраны для иллюстрации после завершения поиска. Более короткая запись останавливается на последнем кадре.";
    seek(0);
  }
  media.pairs.forEach((g, i) =>
    option("film", String(i), kind[g.kind] + " · " + title(g) + " · Сцена " + g.index +
      (g.kind === "placement" ? " · " + g.clips[1].version : ""))
  );
  $("film").onchange = showFilm;
  $("play").onclick = play;
  $("seek").oninput = () => seek(+$("seek").value);
  $("back").onclick = () => seek(frame - 1);
  $("forward").onclick = () => seek(frame + 1);
  $("rate").onchange = () => {
    const p = playing;
    seek(frame);
    speed = +$("rate").value;
    if (p) play();
  };
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && playing) seek(frame);
  });
  showFilm();

  function svg(tag, attrs, text) {
    const x = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) x.setAttribute(k, String(v));
    if (text != null) x.textContent = text;
    return x;
  }
  function showCurves() {
    put($("curves"));
    const metric = $("curveMetric").value,
      field = $("curvePool").value + "_" + metric;
    for (const [task, title] of Object.entries(tasks)) {
      const card = paper(title);
      const chart = svg("svg", {
        viewBox: "0 0 405 213",
        role: "img",
        "aria-label": stats[metric] + " по поколениям",
      });
      const horizontal = (t) => 49 + t * 109;
      const vertical = (f) => 166 - 140 * f;
      for (const q of [0, 0.25, 0.5, 0.75, 1]) {
        const y = vertical(q);
        chart.append(
          svg("line", { x1: 46, x2: 382, y1: y, y2: y, class: "grid" }),
          svg("text", { x: 37, y: y + 4, "text-anchor": "end" }, 100 * q + "%")
        );
      }
      for (const j of [0, 1, 2, 3])
        chart.append(
          svg(
            "text",
            { x: horizontal(j), y: 193, "text-anchor": "middle" },
            j === 0 ? "Старт" : String(j)
          )
        );
      for (const a of arms) {
        const values = [0, 1, 2, 3].map((j) => {
          const sample = D.learning.filter(
            (r) => r.task === task && r.arm === a && +r.generation === j
          );
          return sample.reduce((s, t) => s + Number(t[field]), 0) / 6 / sample.length;
        });
        const stroke = a === "recent" ? "var(--a)" : "var(--b)";
        const xy = values.map((z, j) => [horizontal(j), vertical(z)]);
        chart.append(
          svg("polyline", {
            points: xy.map((p) => p.join(",")).join(" "),
            stroke,
            fill: "none",
            "stroke-width": a === "recent" ? 5 : 2.5,
            "stroke-dasharray": a === "hold" ? "7 4" : "none",
          })
        );
        xy.forEach(([x, y], j) => {
          const dot = svg("circle", { cx: x, cy: y, r: a === "recent" ? 6.5 : 3.8, fill: stroke });
          dot.append(svg("title", {}, titles[a] + " · " + pct(values[j], 1)));
          chart.append(dot);
        });
        const row = line(titles[a], values.map((v) => pct(v, 1)).join(" → "));
        row.classList.add(a);
        card.append(row);
      }
      card.children[0].after(chart);
      $("curves").append(card);
    }
  }
  if (D.learning.every((r) => +r.best_success === 0)) $("curveMetric").value = "lift";
  $("curvePool").onchange = showCurves;
  $("curveMetric").onchange = showCurves;
  showCurves();
  const exp = S.exposure;
  $("recommend").append(
    node("h3", "Как часто менялась рекомендация"),
    node(
      "p",
      "В " +
        exp.different +
        " из 30 пар ветки получили разные рекомендации. В " +
        exp.different_sources +
        " парах различался и исходник. Когда рекомендация одинакова, разницу ответов нельзя приписать метке родителя."
    ),
    node(
      "p",
      "На " +
        2 * exp.different +
        " ответов при разных рекомендациях пришлось " +
        exp.followed_on_different +
        " точных совпадений с заявленным родителем. По сходству первых команд с рекомендуемой версией ближе оказались " +
        (exp.motion_vote.recommended || 0) +
        " ответов, с другой — " +
        (exp.motion_vote.other || 0) +
        ". Равных результатов — " +
        (exp.motion_vote.tie || 0) +
        ", без сравнения — " +
        (exp.motion_vote.missing || 0) +
        ". Это описательные признаки происхождения программы."
    )
  );
  const all = ids
    .flatMap((id) =>
      Object.entries(U[id].programs)
        .filter(([, p]) => p.call)
        .map(([n, p]) => ({ id, n, p, u: U[id], key: id + "/" + n }))
    )
    .sort((a, b) => a.p.call.slot - b.p.call.slot);
  for (const x of all)
    option(
      "proposal",
      x.key,
      "№ " + x.p.call.slot + " · " + title(x.u) + " · " + x.n + " · " + titles[x.p.arm]
    );
  /* Recompute same-start, within-answer differences directly from the three episode rows. */
  let examples = [];
  function different(rows, metric) {
    if (metric === "own")
      return rows.some((r) => r[3] === "1") && rows.some((r) => r[3] === "0");
    return new Set(rows.map((r) => hit(r, metric))).size > 1;
  }
  function showExample() {
    const e = examples[$("changeCase").selectedIndex];
    if (!e) return;
    const { x, rows, index, stage, child } = e;
    const root = $("changeVersions");
    put(root);
    for (const [j, r] of rows.entries()) {
      const label = child ? (j ? "Изменение · " + child : "Рекомендация · " + x.p.parent) : x.p.versions[j];
      const card = paper(label);
      const event = (s) => (r[s] ? "Шаг " + r[s] : "—");
      card.append(
        line("Захват", event(5)),
        line("Подъём", event(6)),
        line(x.u.task === "peg" ? "У отверстия" : "Установка", event(7)),
        line("Удержание H", r[2] ? "Да" : "Нет")
      );
      if (x.u.task === "assembly")
        card.append(line("Потеря установки", event(11)), line("Подъём крышки", event(10)));
      if (stage === "fork") card.append(line("Подцель", r[3] === "" ? "?" : r[3]));
      card.append(node("p", outcomes[r[0]], "note"));
      root.append(card);
    }
    $("changeNote").textContent =
      title(x.u) + ". Ключ сцены " + x.u.seeds[stage][index] + ". " +
      (stage === "validation"
        ? "Разметка отбора модели не сообщалась."
        : x.p.turn === 3
        ? "Последнее поколение. Следующей подсказки уже не было."
        : "Сравнение H могло войти в подсказку следующего поколения.") +
      " Указан шаг первого события." +
      (child ? " Свои подцели программ могут различаться." : "");
    $("goExample").onclick = () => {
      openProgram(x.id, x.n);
      location.hash = "programs";
      $("proposal").focus({preventScroll:true});
    };
  }
  function showDifferences() {
    const stage = $("changeStage").value;
    const select = $("changeMetric");
    select.querySelector('[value="own"]').disabled = stage !== "fork";
    if (stage !== "fork" && select.value === "own") select.value = "next";
    const m = select.value;
    const parent = m.startsWith("parent_");
    examples = [];
    let total = 0;
    put($("changeCase"));
    for (const x of all) {
      if (x.p.versions.length !== 3) continue;
      if (["placement_kept", "ordered"].includes(m) && x.u.task !== "assembly") continue;
      for (let i = 0; i < x.u.seeds[stage].length; i++) {
        const rows = x.p.versions.map((v) => x.u.panels[stage][v][i]);
        if (parent) {
          const prior = x.u.panels[stage][x.p.parent][i];
          const target = m === "parent_lift" ? "lift" : "next";
          for (const [j, now] of rows.entries()) {
            const pair = [prior, now];
            if (pair.some((r) => hit(r, "fault"))) continue;
            if (target === "next" && !pair.every((r) => hit(r, "lift"))) continue;
            total++;
            if (!different(pair, target)) continue;
            const key = x.key + "/" + (i + 1) + "/" + j;
            const child = x.p.versions[j];
            const desc = title(x.u) + " · " + x.p.parent + " → " + child;
            const sign = hit(now, target) ? "Приобретение" : "Потеря";
            examples.push({x, rows:pair, stage, index:i, child});
            option("changeCase", key, desc + " · Сцена " + (i + 1) + " · " + sign);
          }
          continue;
        }
        if (rows.some((r) => r[0] === "interrupted")) continue;
        total++;
        if (!different(rows, m)) continue;
        const key = x.key + "/" + (i + 1);
        examples.push({x, rows, stage, index:i});
        const short = tasks[x.u.task] + " · " + x.u.case + "." + x.u.repeat;
        option("changeCase", key, short + " · " + x.n + " · Сцена " + (i + 1));
      }
    }
    let text = "Результат различается в " + examples.length + " из " + total + " троек.";
    const changed = (key) => examples.filter((e) => different(e.rows, key)).length;
    if (parent) {
      const field = m === "parent_lift" ? "lift" : "next";
      const good = examples.filter((e) => e.rows.every((r) => hit(r, "H") === hit(r, field))).length;
      const gain = examples.filter((e) => hit(e.rows[1], field)).length;
      text = "Событие различается в " + examples.length + " из " + total +
        " пар. Приобретений " + gain + ", потерь " + (examples.length - gain) + ".";
      if (examples.length && examples.every((e) => e.rows.every((r) => hit(r, "H"))))
        text += " Во всех этих парах H сработал у обеих программ.";
      else
        text += " H сработал только у более успешной версии в " + good +
          " парах. В " + (examples.length - changed("H")) + " парах значения H совпали.";
    } else if (examples.length && m !== "H")
      text += " Из них с разными значениями H — " + changed("H") + ".";
    if (!parent && examples.length && stage === "fork" && m !== "own")
      text += " С явными 0 и 1 у модели — " + changed("own") + ".";
    $("changeStats").textContent = text;
    $("examples").hidden = !examples.length;
    showExample();
  }
  $("changeStage").onchange = showDifferences;
  $("changeMetric").onchange = showDifferences;
  $("changeCase").onchange = showExample;
  function openProgram(id, n) {
    const key = id + "/" + n;
    if (all.some((x) => x.key === key)) $("proposal").value = key;
    showProgram();
  }
  function formatVote(v) {
    return (
      {
        recommended: "Предложенный родитель",
        other: "Другой претендент",
        tie: "Совпадение оценок",
        missing: "Нет сравнения",
        same: "Один источник",
      }[v] || "—"
    );
  }
  function showProgram() {
    const x = all.find((p) => p.key === $("proposal").value);
    const { id, n, p, u } = x;
    const c = p.call,
      d = p.descent;
    put($("rounds"));
    for (const pair of u.pairs) {
      for (const a of arms) {
        const k = pair.names[a];
        $("rounds").append(
          button(pair.turn + " · " + k + " · " + titles[a], () => openProgram(id, k), k === n)
        );
      }
    }
    const root = $("proposalSummary");
    put(root, node("h3", title(u) + " · Поколение " + p.turn + " · " + n));
    const cols = node("div", null, "two");
    const a = node("div"),
      b = node("div");
    a.append(
      line("Рекомендация", p.parent),
      line("Заявлен родитель", p.reports.parent || "Неясно"),
      line("Второй запрос пары", d.alternative),
      line("Токены входа / выхода", count(+c.input_tokens) + " / " + count(+c.output_tokens))
    );
    b.append(
      line("По фрагментам кода", formatVote(d.code_vote)),
      line("По началу движения", formatVote(d.motion_vote)),
      line("Отметка X в TRANSFER", +c.mentions_X ? "Есть" : "Нет"),
      line("Допущено версий", c.versions)
    );
    cols.append(a, b);
    root.append(cols);
    if (p.problem) root.append(node("p", p.problem, "recent"));
    for (const [caption, v] of [
      ["Гипотеза", p.notes.hypothesis],
      ["Собственная подцель", p.reports.skill],
      ["Прогноз", p.notes.expect],
      ["Варианты", p.notes.variants],
      ["Вывод модели", p.notes.learned],
      ["Заявленный перенос", p.notes.transfer],
    ]) {
      if (!v) continue;
      const t = node("p", v);
      t.lang = "en";
      root.append(node("p", caption, "kicker"), t);
    }
    if (p.excerpts) {
      const transfer = node("details");
      const origin =
        "X · случай " + u.donor.case + " · " + u.donor.version + " · Общих позиций кода " + d.donor_overlap;
      transfer.append(node("summary", origin));
      if (!p.excerpts.length)
        transfer.append(node("p", "Не найдено совпадений, уникальных для X в этом запросе."));
      for (const clip of p.excerpts) {
        const pos = (a) => (a[0] === a[1] ? a[0] : a.join("–"));
        transfer.append(
          node(
            "p",
            "Строки ответа " + pos(clip.child) + " · строки X " + pos(clip.donor) + " · " +
              clip.tokens + " токенов",
            "note"
          ),
          node("code", clip.text, "excerpt")
        );
      }
      transfer.append(
        node(
          "p",
          "Убраны комментарии и отступы. Совпадения могут возникать при обычных операциях с матрицами и вызовах общего API. Сравнить полные тексты можно ниже.",
          "note"
        )
      );
      root.append(transfer);
    }
    root.append(
      node(
        "p",
        "Фрагментом считается уникальная последовательность из 12 токенов. Сходство движения оценивается по началу команд V=0 на шести сценах. Эти проверки не доказывают заимствование идеи.",
        "note"
      )
    );
    put($("variants"));
    for (const v of p.versions) {
      const pan = u.panels,
        rows = pan.fork[v],
        val = pan.validation[v],
        test = pan.test[v];
      const card = paper(v + (u.choices.new[p.arm] === v ? " · Победитель" : ""));
      const prior = pan.fork[p.parent];
      const signs = rows
        .map((r, j) => (r[2] === prior[j][2] ? (r[2] ? "=" : ".") : r[2] ? "+" : "−"))
        .join("");
      const own = rows.map((r) => (r[3] === "" ? "?" : r[3])).join("");
      for (const [lab, s] of [
        ["Обучение", rows],
        ["Отбор", val],
        ["Тест", test],
      ]) {
        if (!s) continue;
        card.append(
          line(lab + " · Успех", amount(s, "success") + " / " + s.length),
          line("Подъём / След. этап", amount(s, "lift") + " / " + amount(s, "next"))
        );
        if (u.task === "assembly")
          card.append(
            line("Установка без потери", amount(s, "placement_kept")),
            line("Крышка до потери", amount(s, "ordered"))
          );
        card.append(line("Сбои", amount(s, "fault")));
      }
      card.append(line("Изменения H", signs), line("Подцель", own));
      $("variants").append(card);
    }
    if (p.versions.length) {
      const note = node(
        "p",
        "Шесть знаков соответствуют шести учебным сценам. Для H сравнение с рекомендацией отмечено как + приобретено, − потеряно, = осталось, точка — отсутствует в обеих. Для подцели 1 означает срабатывание, 0 — явный отрицательный сигнал, ? — результат неизвестен.",
        "note"
      );
      note.style.gridColumn = "1 / -1";
      $("variants").append(note);
    }
    const choices = [
      ["Ответ", p.text || "Ответ не записан."],
      ["Родитель " + p.parent, u.programs[p.parent[0]].text],
    ];
    if (p.parent[0] !== d.alternative[0])
      choices.push(["Другой " + d.alternative, u.programs[d.alternative[0]].text]);
    if (+c.donor_source && u.donor) choices.push(["Пример X", u.donor.text]);
    choices.push(
      ["Запрос", u.prompts[p.turn] + "\n\nRecommended parent\n" + p.parent],
      ["Инструкция", D.system]
    );
    function pick(i) {
      const [what, source] = choices[i];
      $("codeTitle").textContent = what + " · " + n + " · " + titles[p.arm];
      $("code").textContent = source;
      $("code").scrollTop = 0;
      Array.from($("sources").children).forEach((b, j) =>
        b.setAttribute("aria-pressed", String(i === j))
      );
    }
    put($("sources"), ...choices.map(([txt], i) => button(txt, () => pick(i), false)));
    pick(0);
  }
  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText($("code").textContent);
      $("copy").textContent = "Готово";
    } catch {
      const range = document.createRange();
      range.selectNodeContents($("code"));
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      $("copy").textContent = "Ctrl+C или ⌘C";
    }
    setTimeout(() => {
      $("copy").textContent = "Скопировать";
    }, 2100);
  };
  $("proposal").onchange = showProgram;
  $("goProgram").onclick = () => {
    const id = $("unit").value,
      u = U[id];
    const versions = choose(u.choices, $("rule").value);
    const chosen = versions.slice().reverse().find((v) => u.programs[v?.[0]]?.call);
    const n = (chosen || u.choices.new.hold || u.choices.new.recent || "C")[0];
    openProgram(id, n);
    location.hash = "programs";
    $("proposal").focus({ preventScroll: true });
  };
  openProgram("case-04/repeat-01", "H");

  const checks = $("checks"),
    cost = S.cost.all;
  const items = [
    [
      "Расходы поиска",
      count(S.usage.input_tokens) +
        " входных и " +
        count(S.usage.output_tokens) +
        " выходных токенов. Поиск, отбор и тест заняли " +
        (cost.partial ? "не менее " : "") +
        dec(cost.active_s / 3600, 2) +
        " ч. Дополнительные проверки посчитаны отдельно.",
    ],
    [
      "Прерванные попытки",
      "За три этапа назначено " + count(S.distinct) + " запусков. При отборе прервались " + cost.interrupted +
        ". Их учли как сбои. При отдельной проверке на тех же стартах выбор новых программ остался прежним. Выбор с защитой изменился бы в одном поиске.",
    ],
    [
      "Отбор",
      exp.accepted +
        " из 60 ответов допущены. С учётом собственных вариантов модели получено " +
        exp.versions +
        " новых версий. Во всех сравнениях победители определялись до теста.",
    ],
    [
      "Повтор физики",
      count(D.replays.physics.summary.states) +
        " состояний сверены при воспроизведении команд. На тесте также проверено совместное выполнение условий задачи на каждом шаге.",
    ],
    [
      "Исполнение заново",
      count(D.replays.policy.summary.match) +
        " из " +
        count(D.replays.policy.binding.count) +
        " записей совпали по командам, состояниям и исходам. Время и служебные данные камеры могут отличаться. Диагностическую копию программы в этом повторе не запускали.",
    ],
    [
      "Отметки подцелей",
      "Отдельная запись метки 255 позволила увидеть сигнал в " +
        D.replays.physics.summary.recovered +
        " дополнительных обучающих эпизодах из " +
        D.replays.physics.summary.paired +
        " с двумя совпавшими копиями. Задним числом эти данные в поиск не передавались.",
    ],
    [
      "Перенос",
      "В " +
        exp.mentions_X +
        " ответах упомянут межзадачный источник X. В " +
        exp.child_with_donor_overlap +
        " из " +
        exp.child_with_donor_comparable +
        " сопоставимых программ найдены уникальные фрагменты его текста. Обе ветки имели одинаковый доступ к источнику.",
    ],
  ];
  for (const [name, text] of items) {
    const x = paper(name);
    x.append(node("p", text));
    if (name === "Перенос") {
      const links = node("div", null, "settings");
      for (const { p, id, n } of all) {
        if (!p.excerpts?.length) continue;
        const b = button("№ " + p.call.slot, () => {
          openProgram(id, n);
          const target = $("proposalSummary").querySelector("details");
          target.open = true;
          location.hash = "programs";
          target.scrollIntoView({ block: "center" });
          target.querySelector("summary").focus({ preventScroll: true });
        });
        b.title = "Открыть совпадающие фрагменты ответа № " + p.call.slot;
        links.append(b);
      }
      x.append(links);
    }
    checks.append(x);
  }
  // Actual user turns and offline-only substitutions share every field except Examples.
  const packets = D.feedback;
  const methods = {
    original: "Исходный запрос",
    paired: "Пара на одном старте",
    paired_h: "Пара с приоритетом H",
    family: "Родитель и три варианта",
  };
  function sampleName(r) {
    const u = U[r.unit];
    return [u.case + "." + u.repeat, r.first, r.second, r.index].join("-");
  }
  const comparisons = new Map(packets.comparisons.map((r) => [sampleName(r), r]));
  let sampleMode = "original";
  function showPacket() {
    const r = comparisons.get($("sampleCase").value);
    if (!r) return;
    const context = packets.inputs[r.unit + "/" + r.turn];
    const budget = context.budget[sampleMode];
    const select = $("sampleCase");
    const { selectedIndex, options } = select;
    let match = null;
    for (let j = 1; j < options.length; ++j) {
      const index = (selectedIndex + j) % options.length;
      const ex = comparisons.get(options[index].value);
      const records = packets.inputs[ex.unit + "/" + ex.turn].samples[sampleMode];
      if (records[ex.first]?.[ex.index]?.hand && records[ex.second]?.[ex.index]?.hand) {
        match = index;
        break;
      }
    }
    $("sampleNext").disabled = match === null;
    $("sampleNext").onclick = () => {
      if (match === null) return;
      select.selectedIndex = match;
      showPacket();
    };
    const examples = context.samples[sampleMode];
    const indices = context.slots.join(" и ");
    const sent = sampleMode === "original";
    const label = sent
      ? "В запросах " + indices + " модель получила эти сведения."
      : "Модель этого не видела. Альтернатива для запросов " + indices + " из тех же записей.";
    $("sampleStatus").textContent =
      label + " Вход на запрос — " + count(budget.tokens) + " токенов" +
      (sent ? "" : " при лимите " + count(context.budget.original.tokens)) +
      ". Образцов во всём сообщении — " + budget.size + ".";
    put($("samplePair"));
    const u = U[r.unit];
    for (const version of [r.first, r.second]) {
      const data = context.cards[version];
      const i = r.index - 1;
      const at = examples[version]?.[r.index];
      const raw = u.panels.fork[version][i];
      const card = node("article");
      const times = data.times?.[i]?.map((t) => t ?? "—").join(" · ") || "—";
      card.append(
        node("h3", version + " · Сцена " + r.index),
        line("Задача", data.results[i] === "S" ? "Решена" : "Не решена"),
        line("H по руке", data.H[i]),
        line("Подцель модели", data.own?.[i] ?? "нет в карточке"),
        line("Времена", times)
      );
      if (at?.hand) {
        const [step, x, y, z, gap] = at.hand[at.hand.length - 1];
        card.append(node("p", "Шаг " + step + ". Рука в точке (" + [x, y, z].join(", ") +
          ") мм, раскрытие " + gap + " мм.", "sampleData"));
        const trace = node("details");
        trace.append(node("summary", "Показания руки и метки"),
          node("pre", "hand\n" + JSON.stringify(at.hand) + "\nreadings\n" +
            (at.readings ? JSON.stringify(at.readings) : "нет записи")));
        card.append(trace);
      } else {
        const note = examples[version]
          ? "Показания руки есть только для других стартов."
          : "Для этой программы в блоке примеров нет показаний руки.";
        card.append(node("p", note, "sampleData"));
      }
      const event = (s) => raw[s] ? "шаг " + raw[s] : "нет";
      card.append(node("p", "Только у оценщика · подъём — " + event(6) +
        ", " + (u.task === "peg" ? "у отверстия" : "установка") + " — " + event(7) + ".", "note"));
      $("samplePair").append(card);
    }
    function follow(slot, request) {
      const item = all.find((a) => Number(a.p.call.slot) === Number(slot));
      openProgram(item.id, item.n);
      if (request) {
        const link = Array.from($("sources").children).find((b) => b.textContent === "Запрос");
        link.click();
        location.hash = "codeTitle";
        $("code").focus({preventScroll:true});
      } else {
        location.hash = "programs";
        $("proposal").focus({preventScroll:true});
      }
    }
    $("samplePrompt").textContent = "Открыть исходный запрос " + context.slots[0];
    $("samplePrompt").onclick = () => follow(context.slots[0], true);
    $("sampleCode").textContent = "Открыть ответ " + r.slot + " с программой";
    $("sampleCode").onclick = () => follow(r.slot, false);
  }
  function showMethods() {
    const source = $("sampleSource").value, task = $("sampleTask").value, group = $("sampleEvent").value;
    const records = packets.totals.filter((r) => r.source === source && r.task === task && r.group === group);
    const chosen = records.find((r) => r.method === sampleMode);
    for (const r of records) {
      const b = $("sampleMethods").querySelector('[data-kind="' + r.method + '"]');
      put(b, node("span", methods[r.method]), node("b", r.hand_paired + " из " + r.pairs),
        node("small", "Сцен " + r.covered_layouts + " из " + r.layouts));
      b.setAttribute("aria-pressed", String(r.method === sampleMode));
    }
    $("sampleItem").hidden = !chosen.pairs;
    if (!chosen.pairs) {
      $("sampleStats").textContent = "Сравнений с такими условиями нет.";
      return;
    }
    const note = sampleMode === "original"
      ? "Эти данные передавались DeepSeek."
      : "Без отправки модели. Из исходных пар с двумя примерами руки сохранилось " +
        chosen.kept + ", потеряно " + chosen.lost + ", добавлено " + chosen.gained + ".";
    $("sampleStats").textContent = note + (chosen.hand_paired
      ? " Пары с разными показаниями руки — " + chosen.hand_different + " из " + chosen.hand_paired + " с двумя образцами."
      : " Для выбранных сравнений нет двух образцов руки на одном старте.");
    showPacket();
  }
  function showFeedback(prefer) {
    const source = $("sampleSource").value, task = $("sampleTask").value, group = $("sampleEvent").value;
    const previous = $("sampleCase").value;
    put($("sampleCase"));
    for (const [k,r] of comparisons) {
      const u = U[r.unit];
      if (r.source !== source || r.group !== group || (task !== "all" && u.task !== task)) continue;
      const desc = tasks[u.task] + " " + u.case + "." + u.repeat + " · № " + r.index + " · " + r.first +
        (source === "recommended" ? " → " : " и ") + r.second;
      option("sampleCase", k, desc);
    }
    setOption("sampleCase", prefer || previous);
    showMethods();
  }
  function initFeedback(params) {
    const example = params.get("sample") || "4.1-C.0-E.0-5";
    const item = comparisons.get(example);
    if (item) {
      $("sampleSource").value = item.source;
      $("sampleEvent").value = item.group;
    }
    for (const key of Object.keys(methods)) {
      if (params.get("format") === key) sampleMode = key;
      const b = button(methods[key], () => {
        sampleMode = key;
        showMethods();
      });
      b.dataset.kind = key;
      $("sampleMethods").append(b);
    }
    for (const id of ["sampleSource", "sampleTask", "sampleEvent"]) $(id).onchange = () => showFeedback();
    $("sampleCase").onchange = showPacket;
    showFeedback(example);
  }
  /* Locations in the guide are one-based, except the camera reset at frame zero. */
  const params = new URLSearchParams(location.search);
  const sceneUnit = ids.find(
    (k) => U[k].case === +params.get("case") && U[k].repeat === (+params.get("repeat") || 1)
  );
  function setOption(id, value) {
    if (Array.from($(id).options).some((o) => o.value === value)) $(id).value = value;
  }
  initFeedback(params);
  setOption("changeStage", params.get("panel"));
  setOption("changeMetric", params.get("change"));
  showDifferences();
  if (sceneUnit) {
    $("unit").value = sceneUnit;
    const suffix = $("changeMetric").value.startsWith("parent_") ? "/" + (params.get("v") || "0") : "";
    setOption("changeCase", sceneUnit + "/" + params.get("letter") + "/" + params.get("scene") + suffix);
    showExample();
  }
  if (params.has("metric")) {
    setOption("metric", params.get("metric"));
    $("whyMetric").hidden = true;
  }
  if (params.has("rule")) setOption("rule", params.get("rule"));
  if (params.has("scene"))
    scene = Math.max(0, Math.min(127, (Number.parseInt(params.get("scene"), 10) || 1) - 1));
  if (params.size) showOverall();
  if (params.has("step") || location.hash === "#conditions") {
    $("conditions").open = true;
    const step = Number.parseInt(params.get("step"), 10);
    if (Number.isFinite(step)) $("stepTime").value = step;
    $("stepTime").oninput();
  }
  const proposal = all.find((p) => +p.p.call.slot === +params.get("slot"));
  if (proposal) openProgram(proposal.id, proposal.n);
  else if (sceneUnit && params.has("letter"))
    openProgram(sceneUnit, params.get("letter").toUpperCase());
  if (params.has("clip")) {
    setOption("film", String(Number(params.get("clip")) - 1));
    showFilm();
    if (params.has("frame")) seek(Number.parseInt(params.get("frame"), 10) || 0);
  }
  if (
    location.hash &&
    ["test", "conditions", "films", "evolution", "contrast", "feedback", "programs", "audit"].includes(location.hash.slice(1))
  ) {
    requestAnimationFrame(() => $(location.hash.slice(1))?.scrollIntoView());
  }
})();
