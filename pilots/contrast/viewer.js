"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const D = JSON.parse($("data").textContent);
  const arms = ["standard", "paired"];
  const branches = { standard: "Обычная", paired: "Парная", anchor: "Архив" };
  const taskNames = { peg: "Штифт", assembly: "Сборка" };
  const stages = { fork: "Обучение", validation: "Проверка", test: "Закрытые сцены" };
  const eventNames = {
    peg: ["рядом", "захват", "подъём", "вход"],
    assembly: [
      "рядом с деталью",
      "захват детали",
      "подъём детали",
      "установка",
      "рядом с крышкой",
      "захват крышки",
      "подъём крышки",
      "потеря установки",
    ],
  };
  const measure = {
    success: [
      "Полное решение",
      "Все условия задачи выполнены одновременно. Это единственный основной исход.",
    ],
    lift: ["Подъём детали", "Подъём нужной детали при подтверждённом захвате больше чем на 30 мм."],
    next: [
      "Следующий этап",
      "Для штифта это вход в отверстие. Для сборки достаточно установить и отпустить первую деталь.",
    ],
    second_lift: [
      "Подъём крышки",
      "Подъём второй детали в любой момент. Предыдущая установка могла быть уже потеряна.",
    ],
    H: [
      "Движение кисти H",
      "По суставам видно, что кисть поднялась с устойчивым раскрытием. Это возможно и без захвата нужного объекта.",
    ],
    fault: ["Сбой", "Ошибка исполнения, недопустимое действие или прерывание. Здесь меньше значит лучше."],
  };
  const statusText = {
    matched: "измерения доступны",
    missing: "нет отметок 255",
    invalid: "некорректная запись",
    archive: "старый формат",
    diverged: "разошлись команды",
    unavailable: "нет данных копии",
  };
  const outcomes = {
    success: "решено",
    terminated: "без успеха",
    truncated: "исчерпаны шаги",
    step_limit: "исчерпаны шаги",
    policy_error: "ошибка исполнения",
    invalid_action: "ошибка команды",
    policy_timeout: "лимит времени",
    interrupted: "прервано",
  };
  const number = (n) => Number(n).toLocaleString("ru-RU");
  const dec = (n, k = 1) =>
    Number(n).toLocaleString("ru-RU", { minimumFractionDigits: k, maximumFractionDigits: k });
  const pct = (n, d) => (d ? dec((100 * n) / d) + "%" : "—");
  const delta = (n, d) => (n > 0 ? "+" : "") + dec((n * 100) / d, 2) + " п. п.";
  const title = (u) => taskNames[u.task] + " · поиск " + u.case;
  const unit = (id) => D.units.find((u) => u.case === Number(id));
  const short = (x) => (x == null ? "—" : String(x));
  const answer = (x) => (x == null || x === -1 ? "нет данных" : x === 1 ? "да" : x === 0 ? "нет" : "ошибка");
  const el = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };
  const span = (text, cls) => el("span", text, cls);
  const p = (text, cls) => el("p", text, cls);
  const strong = (text, cls) => el("strong", text, cls);
  function block(cls, ...nodes) {
    const div = el("div", null, cls);
    div.append(...nodes);
    return div;
  }
  function button(text, action, cls) {
    const b = el("button", text, cls);
    b.type = "button";
    b.addEventListener("click", action);
    return b;
  }
  function options(id, choices, preferred) {
    const control = $(id);
    control.replaceChildren(...choices.map(([value, text]) => new Option(text, String(value))));
    if (preferred != null && choices.some((v) => String(v[0]) === String(preferred)))
      control.value = String(preferred);
    control.disabled = choices.length <= 1;
  }
  function tile(label, value, text, cls) {
    return block("card", p(label, "over"), strong(value, cls), p(text, "aside"));
  }
  function facts(records) {
    return block("status", ...records.map(([label, value]) => block("", span(label), strong(value))));
  }
  function notes(entries) {
    return block(
      "report",
      ...entries.filter((e) => e[1]).map(([label, value]) => block("", el("b", label), p(value))),
    );
  }
  function navigate(id) {
    location.hash = id;
    $(id).scrollIntoView();
  }
  function trial(u, stage, key, index) {
    const a = u.panels[stage]?.[key]?.[index];
    return a ? Object.fromEntries(D.fields.map((k, i) => [k, a[i]])) : null;
  }
  function series(u, stage, key) {
    return (u.panels[stage]?.[key] || []).map((_, i) => trial(u, stage, key, i));
  }
  function probePrograms(preferred, index) {
    const target = $("predict-task").value;
    const records = D.decoding.probes.filter((r) => unit(r.case).task === target);
    const labels = new Map(records.map((r) => [r.case + "/" + r.v, title(unit(r.case)) + " · " + r.v]));
    options("probe-program", [...labels], preferred);
    probeScenes(index);
  }
  function probeScenes(index) {
    const records = D.decoding.probes.filter((r) => r.case + "/" + r.v === $("probe-program").value);
    options(
      "probe-scene",
      records.map((r) => [r.i, r.i + " · старт " + trial(unit(r.case), "validation", r.v, r.i - 1).seed]),
      index,
    );
    probeDetails();
  }
  function probeDetails() {
    const row = D.decoding.probes.find(
      (r) => r.case + "/" + r.v === $("probe-program").value && r.i === +$("probe-scene").value,
    );
    const u = unit(row.case),
      t = trial(u, "validation", row.v, row.i - 1);
    const root = "?case=" + row.case + "&v=" + row.v + "&phase=validation&i=" + row.i;
    const here = el("a", "Ссылка на запись");
    here.href = root + "#probe";
    const links = block("jump");
    for (const [text, step] of [
      [row.kind, row.step],
      ["Контроль", row.control],
      ["H", t.hold],
      ["Подъём", t.marks[2] || null],
      ["Крышка", t.marks[6] || null],
    ]) {
      if (step == null) continue;
      const link = el("a", text + " · " + step);
      link.href = root + "&step=" + step + "#goal";
      links.append(link);
    }
    const label = u.task === "peg" ? "Подъём штифта" : "Подъём вставки";
    const legend = {
      R: "Сообщение об исполнении без последующей проверки",
      "L+": "Первая положительная проверка",
      L0: "Первая из отрицательных проверок",
    };
    const elements = Object.entries(row.fit).map(([task, values]) =>
      block(
        "",
        strong("Обучение · " + taskNames[task]),
        facts(["База", "В случайный момент", "У отметки"].map((k, i) => [k, dec(100 * values[i]) + "%"])),
      ),
    );
    $("probe-out").replaceChildren(
      block(
        "",
        strong(label + " за эпизод · " + answer(t.lift)),
        p(
          legend[row.kind] + " на шаге " + row.step + ". Вероятности рассчитаны после опыта по всей записи.",
          "note",
        ),
        p("Проверить движения по шагам", "over"),
        links,
        here,
      ),
      block("", p("Вероятность подъёма", "over"), ...elements),
    );
  }
  function decoding() {
    const source = $("fit-task").value,
      target = $("predict-task").value;
    const matches = (r) => r.source === source && r.target === target;
    const rows = D.decoding.scores.filter(matches);
    const all = rows.find((r) => r.unit === "mean");
    const cases = rows.filter((r) => r.unit !== "mean");
    const controls = D.decoding.controls.filter((r) => matches(r) && Number(r.draw) > 0);
    const signed = (x) => (Number(x) > 0 ? "+" : "") + dec(x, 5);
    const better = Number(all.control_minus_event) > 0;
    $("model-intro").textContent =
      "Отдельная модель по показаниям кисти оценивает, удалось ли хоть раз поднять штифт или вставку. Всего " +
      D.decoding.n_validation +
      " записей с проверочных сцен. Закрытые сцены не использовались. Эти прогнозы не передавали DeepSeek.";
    const combined = D.decoding.controls.find(
      (r) => r.source === "both" && r.target === "both" && +r.draw === 0,
    );
    $("model-total").textContent =
      "Средняя разность по двум направлениям переноса " +
      signed(combined.control_minus_event) +
      ". В сборке и на штифте результат различается по знаку.";
    const item = el("a", "Посмотреть, что поднялось на шаге 174 →");
    item.href = "?case=7&v=D.0&phase=fork&i=3&step=174#goal";
    $("probabilities").replaceChildren(
      strong(taskNames[source] + " → " + taskNames[target]),
      p(
        "Записей для обучения · " +
          all.n_fit +
          ". Для проверки · " +
          all.n +
          ", из них с подъёмом · " +
          all.lifts +
          ".",
        "aside",
      ),
      facts([
        ["Без трёх отсчётов", dec(all.base, 5)],
        ["В случайный момент", dec(all.control, 5)],
        ["У отметки программы", dec(all.event, 5)],
      ]),
      block(
        "row divider",
        strong(better ? "У отметки ошибка ниже" : "У отметки ошибка выше"),
        strong(signed(all.control_minus_event), "meta"),
      ),
      p(
        "Разность = ошибка в случайный момент минус ошибка у отметки. У каждого поиска с данными одинаковый вес.",
        "note",
      ),
      p("На сборке кисть может удерживать другую деталь.", "aside"),
      item,
    );
    const present = cases.filter((r) => Number(r.n) > 0);
    const wins = (list) => list.filter((r) => Number(r.control_minus_event) > 0).length;
    $("stability").replaceChildren(
      strong("Разность по поискам"),
      facts(
        cases.map((r) => [
          "Поиск " + parseInt(r.unit.slice(5, 7), 10) + " · n = " + r.n,
          +r.n ? signed(r.control_minus_event) : "—",
        ]),
      ),
      p(
        "Измерения у отметки снизили ошибку в сравнении со случайным временем в " +
          wins(present) +
          " из " +
          present.length +
          " поисков с данными.",
        "note",
      ),
      p(
        controls.length
          ? "При смене случайного времени ошибка у отметки ниже в " +
              wins(controls) +
              " из " +
              controls.length +
              " проверок. Во всех проверках использовали те же записи."
          : "Здесь меняются сцены. Программы и поиски в обучении и проверке могут совпадать.",
        "note",
      ),
      p("Меньшая ошибка не означает, что робот научился чаще поднимать деталь.", "aside"),
    );
  }
  function discrepancy(r) {
    const sameEnd = r.same
      ? "Результат по основному критерию сохранился."
      : "Результат по основному критерию изменился.";
    const why =
      r.commands === "length_only" && r.prefix
        ? "Все команды на общей части записи и соответствующие им состояния совпали."
        : r.commands === "command_change"
          ? "Изменились команды."
          : r.commands === "length_only"
            ? "Различаются длина записи и состояния."
            : "Команды совпали, прочие поля различаются.";
    const reason = r.error ? " (" + r.error + ")" : "";
    return (
      "Исходный запуск · " +
      r.original +
      " шагов, " +
      (outcomes[r.outcome] || r.outcome) +
      ". Повтор · " +
      r.repeat +
      " шагов, " +
      (outcomes[r.new] || r.new) +
      reason +
      ". " +
      why +
      " " +
      sameEnd
    );
  }
  function showRepeats() {
    const node = $("replay-differences");
    node.hidden = !D.deviations.length;
    if (node.hidden) return;
    node.replaceChildren(el("h3", "Где повтор расходится с исходной записью"));
    for (const r of D.deviations) {
      const label = title(unit(r.case)) + " · " + r.v + " · " + stages[r.phase] + " · " + r.i;
      const link = el("a", label + " →");
      link.href =
        "?case=" +
        r.case +
        "&v=" +
        r.v +
        "&phase=" +
        r.phase +
        "&i=" +
        r.i +
        "&step=" +
        Math.min(r.original, r.repeat) +
        "#goal";
      node.append(p(discrepancy(r), "note"), link);
    }
    node.append(
      p(
        "В итогах остаётся оценка исходного запуска. Причину остановки процесса по времени выполнения установить нельзя.",
        "note",
      ),
    );
  }
  function headline() {
    const primary = D.summary.primary,
      n = primary.n;
    const prob = primary.assignment_test.two_sided_p;
    const score = (arm, v) =>
      block(arm, smallLegend(arm), el("div", pct(v, n), "big"), p(number(v) + " из " + number(n), "aside"));
    function smallLegend(k) {
      return block("legend", span(branches[k], k));
    }
    $("score").replaceChildren(
      p("Завершение на новых сценах", "over"),
      block("twins", score(arms[0], primary.base), score(arms[1], primary.candidate)),
      block(
        "row divider",
        strong(delta(primary.candidate - primary.base, n)),
        span("p = " + dec(prob, 3) + " · 200 назначений", "meta"),
      ),
      p(
        prob <= 0.05
          ? "Результат различается по основному критерию."
          : "Преимущество парной подборки по основной метрике не установлено. Равенство методов из этого не следует.",
        "note",
      ),
    );
    const first = D.exposure.find(
      (x) => x.kind === "parent" && x.phase === "first" && x.group === "different_next",
    );
    const a = first ? +first.standard_pairs : 0,
      b = first ? +first.paired_pairs : 0,
      total = first ? +first.pairs : 0;
    const slots = D.delivery.reduce((v, r) => v + (+r.full_families > 0 ? 1 : 0), 0);
    $("exposure").replaceChildren(
      tile(
        "Обычная подборка",
        number(a) + " из " + number(total),
        "Сравнения с подробностями с обеих сторон",
        "standard",
      ),
      tile(
        "Парная подборка",
        number(b) + " из " + number(total),
        "Те же сравнения в первом раунде",
        "paired",
      ),
      tile("Все раунды", slots + " из 60", "Запросы с базой и всеми тремя вариантами на одном старте"),
    );
    const caption = p(
      "Первые два числа относятся к стартовым парам на одинаковых сценах, где обе версии подняли деталь и только одна прошла дальше. Во время поиска модель этих событий не видела.",
      "note",
    );
    $("exposure").after(caption);
    const v = D.signals.find((t) => t.stage === "validation" && t.arm === "all" && t.task === "all");
    const f = D.summary.forecasts;
    $("funnel").replaceChildren(
      block(
        "tiles",
        tile("Проверочные сцены", number(v.n), "Назначения новых программ по всем запросам"),
        tile("Исполнение R", number(v.count_run_seen), "Был хотя бы один положительный сигнал запуска"),
        tile("Проверка L", number(v.count_positive), "Был положительный сигнал позже запуска"),
      ),
      p(
        "Модель заранее указала, какая из двух версий чаще покажет L. Точных прогнозов " +
          number(f.hit || 0) +
          ", ничьих " +
          number(f.tie || 0) +
          ", противоположных исходов " +
          number(f.reversed || 0) +
          ", без проверяемой пары " +
          number(f.unavailable || 0) +
          ". В счёт сигналов входят и показания до сбоев.",
        "note",
      ),
    );
    const cost = D.summary.cost.all,
      replay = D.replay;
    $("checks").replaceChildren(
      tile(
        "Симулятор",
        number(cost.distinct),
        "Уникальные запуски на " + number(D.verified.layouts) + " сценах",
      ),
      tile(
        "Время эксперимента",
        dec(cost.active_s / 3600, 2) + " ч",
        "Без повторов, анализа, видео и пауз между этапами",
      ),
      tile(
        "Повтор кода",
        number(replay.policy.match) + " из " + number(replay.physics.trajectories),
        "Повторы с совпадением записи после исключения времени, особенностей сброса и диагностики",
      ),
    );
  }

  // An individual start is paired across both selected versions and the archive.
  let selected = 1,
    scene = 0;
  const signals = {
    H: "Движение кисти",
    run: "Исполнение",
    witness: "Эффект в любое время",
    effect: "Эффект позже",
  };
  const symbols = { H: "H", run: "R", witness: "W", effect: "L" };
  const kinds = ["Только у версии с событием", "Только у версии без события", "Одинаково", "Мало данных"];
  let contrasts = [];
  function readPairs() {
    const task = $("sib-task").value,
      arm = $("sib-arm").value,
      event = $("sib-event").value;
    contrasts = [];
    for (const u of D.units) {
      if (task !== "all" && u.task !== task) continue;
      for (const src of Object.values(u.programs)) {
        if (src.arm === "anchor" || (arm !== "all" && src.arm !== arm) || src.versions.length !== 3) continue;
        const runs = src.versions.map((v) => series(u, "validation", v));
        for (const [a, b] of [
          [0, 1],
          [0, 2],
          [1, 2],
        ]) {
          for (const [index, x] of runs[a].entries()) {
            const y = runs[b][index];
            if (
              !y ||
              [x, y].some((t) => !["terminated", "truncated", "step_limit", "success"].includes(t.outcome))
            )
              continue;
            if (event === "next" && !(x.lift && y.lift)) continue;
            if (x[event] === y[event]) continue;
            const pair = [
              { key: src.versions[a], t: x },
              { key: src.versions[b], t: y },
            ];
            if (!x[event]) pair.reverse();
            contrasts.push({ u, index, pair });
          }
        }
      }
    }
    const plot = $("sib-plot");
    const what =
      event === "next" ? "Оба подняли деталь, дальше прошёл один." : "Только один вариант поднял деталь.";
    plot.replaceChildren(block("row", strong(what), span("Пар без ошибок · " + contrasts.length, "meta")));
    $("sib-controls").hidden = !contrasts.length;
    $("sib-start").replaceChildren();
    if (!contrasts.length) {
      plot.append(p("С такими условиями подходящих пар нет. Попробуйте другую задачу или ветку.", "note"));
      return;
    }
    plot.append(block("row sib-legend", ...kinds.map((label, j) => span(label, "kind" + j))));
    for (const key of Object.keys(signals)) {
      const tally = kinds.map(() => 0);
      for (const c of contrasts) tally[category(c, key)]++;
      const stack = block("stack");
      stack.setAttribute("aria-hidden", "true");
      for (const [j, n] of tally.entries()) {
        const bar = span("", "kind" + j);
        bar.style.width = (100 * n) / contrasts.length + "%";
        bar.title = kinds[j] + " · " + n;
        stack.append(bar);
      }
      const totals = block(
        "sib-counts",
        ...tally.map((n, j) => {
          const v = strong(n, "kind" + j);
          v.setAttribute("aria-label", kinds[j] + " " + n);
          return v;
        }),
      );
      plot.append(block("sib-line", span(symbols[key] + " · " + signals[key]), stack, totals));
    }
    exampleList();
  }
  function category(c, key) {
    const [x, y] = c.pair.map((e) => e.t[key]);
    return x == null || y == null ? 3 : x === y ? 2 : x === 1 ? 0 : 1;
  }
  function exampleList() {
    const key = $("sib-sign").value;
    options(
      "sib-example",
      contrasts.map((c, i) => [
        i,
        title(c.u) +
          " · " +
          c.pair.map((e) => e.key).join(" / ") +
          " · сцена " +
          (c.index + 1) +
          " · " +
          kinds[category(c, key)],
      ]),
      0,
    );
    exampleSelected();
  }
  function exampleSelected() {
    const c = contrasts[+$("sib-example").value],
      key = $("sib-sign").value;
    if (!c) return;
    $("sib-start").replaceChildren(
      ...c.pair.map(({ key: id, t }, i) =>
        button(
          (i ? "Без события" : "С событием") +
            " · " +
            id +
            " · " +
            symbols[key] +
            " " +
            answer(t[key]) +
            " ↓",
          () => {
            loadVersion(c.u.case, id, "validation", c.index);
            navigate("inspect-lines");
          },
        ),
      ),
    );
  }
  function taskChanged(id) {
    const task = $("task").value;
    selected = id || D.units.find((x) => x.task === task).case;
    scene = 0;
    options(
      "metric",
      Object.entries(measure)
        .filter(([k]) => k !== "second_lift" || task === "assembly")
        .map(([k, v]) => [k, v[0]]),
      $("metric").value,
    );
    showTest();
  }
  function testRows(u) {
    const names = [u.picks.standard, u.picks.paired, "B.0"];
    return Array.from({ length: u.panels.test["B.0"].length }, (_, i) =>
      names.map((n) => trial(u, "test", n, i)),
    );
  }
  const scoreOf = (t, k) => Number(t?.[k] || 0);
  function showTest() {
    const task = $("task").value,
      key = $("metric").value;
    $("definition").textContent = measure[key][1];
    const subset = D.units.filter((u) => u.task === task);
    const all = subset.flatMap(testRows);
    const count = (x) => [0, 1, 2].map((j) => x.reduce((n, r) => n + scoreOf(r[j], key), 0));
    const [a, b] = count(all);
    const gains = all.filter((x) => scoreOf(x[1], key) > scoreOf(x[0], key)).length;
    const losses = all.filter((x) => scoreOf(x[1], key) < scoreOf(x[0], key)).length;
    $("contrast").replaceChildren(
      block(
        "row",
        strong(taskNames[task] + " · " + measure[key][0]),
        strong(pct(a, all.length) + " → " + pct(b, all.length) + "   (" + delta(b - a, all.length) + ")"),
      ),
    );
    $("paired-explanation").textContent =
      "В " +
      gains +
      " из " +
      all.length +
      " сравнений событие есть только у парной ветки, в " +
      losses +
      " — только у обычной. Каждая строка представляет одну пару историй поиска. Пять поисков по сборке происходят из двух прежних историй, по штифту — из пяти.";
    const rows = [
      block(
        "table-row rowhead",
        span("Поиск"),
        span("Обычная", "standard"),
        span("Парная", "paired"),
        span("B.0"),
      ),
    ];
    const column = (n, d, cls) => {
      const s = span(n + " / " + d, "column " + cls),
        bar = el("i");
      bar.style.width = (100 * n) / d + "%";
      s.append(bar);
      return s;
    };
    for (const u of subset) {
      const row = testRows(u),
        [x, y, z] = count(row);
      const b = button(
        "",
        () => {
          selected = u.case;
          scene = 0;
          showTest();
          $("search").value = selected;
          searchChanged();
          loadVersion(selected, u.picks.paired || "B.0", "test", 0);
          $("searches").querySelector('[aria-pressed="true"]').focus({ preventScroll: true });
        },
        "table-row",
      );
      b.setAttribute("aria-pressed", String(u.case === selected));
      b.setAttribute(
        "aria-label",
        title(u) + ". Обычная " + x + ", парная " + y + ", архив " + z + " из " + row.length,
      );
      b.append(
        strong("№ " + u.case),
        column(x, row.length, "standard"),
        column(y, row.length, "paired"),
        column(z, row.length, "archive"),
      );
      rows.push(b);
    }
    $("searches").replaceChildren(...rows);
    showGrid();
  }
  function showGrid() {
    const u = unit(selected),
      rows = testRows(u),
      metric = $("metric").value;
    const state = ([a, b]) => scoreOf(a, metric) + 2 * scoreOf(b, metric);
    const status = ["ни одна", "только обычная", "только парная", "обе"];
    const cls = ["", "bg-standard", "bg-paired", "bg-both"];
    function inspect(index, focus = false) {
      scene = index;
      const [a, b, c] = rows[index];
      $("starts-title").textContent = "Поиск " + u.case + " · сцена " + (index + 1);
      $("start").replaceChildren(
        p(
          "Старт " + c.seed + " · " + status[state(rows[index])] + ". Архив B.0 — " + answer(c[metric]) + ".",
        ),
        ...[a, b].map((t, j) =>
          t
            ? button(
                branches[arms[j]] + " " + u.picks[arms[j]] + " ↘",
                () => openVersion(u.case, u.picks[arms[j]], "test", index),
                "minor",
              )
            : span("Нет версии"),
        ),
      );
      [...$("grid").children].forEach((b, i) => {
        b.setAttribute("aria-pressed", String(i === index));
        b.tabIndex = i === index ? 0 : -1;
      });
      if (focus) $("grid").children[index].focus({ preventScroll: true });
    }
    $("grid").replaceChildren(
      ...rows.map((entry, i) => {
        const b = button("", () => inspect(i), cls[state(entry)]);
        b.title = "Сцена " + (i + 1) + " · " + status[state(entry)];
        b.setAttribute("aria-label", b.title);
        return b;
      }),
    );
    $("grid").onkeydown = (e) => {
      const cols = getComputedStyle($("grid")).gridTemplateColumns.split(" ").length;
      const step = { ArrowLeft: -1, ArrowRight: 1, ArrowDown: cols, ArrowUp: -cols }[e.key];
      if (step) {
        e.preventDefault();
        inspect(Math.max(0, Math.min(rows.length - 1, scene + step)), true);
      }
    };
    const different = rows
      .map((e, i) => [state(e), i])
      .filter(([k]) => k === 1 || k === 2)
      .map(([_, i]) => i);
    $("disagree").disabled = !different.length;
    $("disagree").onclick = () => inspect(different.find((i) => i > scene) ?? different[0]);
    inspect(scene);
  }
  function when(c, n, i, real) {
    const region = $("interval"),
      card = D.intervals?.[c.slot];
    region.hidden = true;
    if (!real || !card || c.latest !== n[0]) return;
    const find = (label) => card[label].rows.find((r) => r[0] === Number(n.slice(2)) && r[1] === i);
    const a = find("event"),
      b = find("random");
    if (!a || !b) return;
    const [, , kind, mark] = a;
    const cost = card.pricing;
    const names = {
      "L+": "Первое подтверждение эффекта после R",
      L0: "Первый отрицательный ответ после R, без подтверждений позже",
      R: "Сработал признак R, но позднее эффект не проверялся",
      R0: "Изменение не отмечено, оба блока получили одинаковые отсчёты",
      "?": "Нет измерения R, оба блока получили одинаковые отсчёты",
      fault: "Исполнение прервано или программа дала сбой. Наблюдений в обоих блоках нет",
    };
    const view = $("interval-body");
    view.replaceChildren(
      el("h3", n + " · сцена " + i + " · " + names[kind] + (mark == null ? "" : " · шаг " + mark)),
      p(
        "Ни один блок не отправлялся. Для обеих копий сообщения используются те же попытки, датчики и число отсчётов.",
        "aside",
      ),
    );
    if (a[5].length) {
      const both = block("columns times");
      for (const [label, row] of [
        [mark == null ? "Общий момент" : "У отметки", a],
        ["Случайный момент", b],
      ]) {
        const panel = block("");
        panel.append(strong(label + " · " + row[4]));
        for (const [offset, z, gap, sign] of row[5]) {
          const selected = row[4] + offset === mark;
          panel.append(
            block(
              "time-sample" + (selected ? " selected" : ""),
              span(row[4] + offset),
              span(z + " мм"),
              strong(gap + " мм"),
              span(sign == null ? "—" : sign < 0 ? "Закрыть" : sign > 0 ? "Открыть" : "Ноль"),
            ),
          );
        }
        both.append(panel);
      }
      view.append(
        p(
          "Слева направо — шаг, высота кисти, раскрытие и команда пальцам. Выделен шаг, выбранный по самоотчёту.",
          "aside",
        ),
        both,
      );
    }
    view.append(
      p(
        "Входных токенов во всём запросе с дополнением — " +
          number(cost.event_tokens) +
          " и " +
          number(cost.random_tokens) +
          (cost.usable === "1"
            ? ". Обе версии помещаются в бюджет."
            : ". Пара не удовлетворяет условиям включения."),
        "aside",
      ),
    );
    region.hidden = false;
  }
  function searchChanged(slot, focus) {
    const u = unit($("search").value);
    const calls = u.calls.slice().sort((a, b) => a.slot - b.slot);
    options(
      "which",
      calls.map((c) => [c.slot, c.slot + " · раунд " + c.turn + " · " + branches[c.arm]]),
      slot,
    );
    messageChanged(focus);
  }
  function messageChanged(focus) {
    $("mode").value = "actual";
    message(focus);
  }
  function feedback(c, real) {
    const returns = D.availability?.[c.slot],
      coverage = D.maps?.[c.slot];
    const pane = $("sense"),
      region = $("sense-body");
    pane.hidden = !real || !returns || !coverage;
    region.replaceChildren();
    if (pane.hidden) return;
    const label = c.latest;
    const u = unit($("search").value);
    const sizes = coverage.log.length || coverage.edit.length;
    const names = Array.from({ length: sizes }, (_, i) => label + "." + i);
    function cells(name, series) {
      const row = block("sense-row", span(name));
      for (const seq of series) {
        const glyphs = el("code");
        for (const letter of seq)
          glyphs.append(span(letter, letter === "1" ? "paired" : letter === "0" ? "standard" : ""));
        row.append(glyphs);
      }
      return row;
    }
    function titleRow(text) {
      return block("sense-row sense-head", strong(text), ...names.map((n) => strong(n)));
    }
    function literal(item) {
      const details = el("details");
      const cost = item.pricing;
      const ok = cost.usable === "1";
      details.append(
        el(
          "summary",
          "Сводка · прирост в токенах +" + cost.added_tokens + " · " + (ok ? "помещается" : "не помещается"),
        ),
        el("pre", item.appendix.trimStart()),
      );
      return details;
    }
    const labelKey = returns.pricing.prior;
    const camera = block(
      "sense-part",
      el("h3", "Что вернула камера?"),
      p(
        "0 — только None, 1 — только значения, b — встречались оба исхода. Прочерк означает отсутствие завершённого вызова, ? — нет интервала или надёжной записи.",
        "aside",
      ),
    );
    for (const key of Object.keys(returns)) {
      if (!Array.isArray(returns[key])) continue;
      camera.append(titleRow(key));
      ["За эпизод", "При R", "После R", "При L"].forEach((caption, i) => {
        camera.append(
          cells(
            caption,
            returns[key].map((v) => v[i]),
          ),
        );
      });
    }
    camera.append(
      p(
        "Значение может быть неточным или не участвовать в решении. Прямой анализ пикселей и исключения здесь не видны.",
        "aside",
      ),
      literal(returns),
    );
    const places = block(
      "sense-part",
      el("h3", "Какие строки выполнились?"),
      p(
        "1 — отмечено исполнение, 0 — нет, ? — нет надёжной записи. Строки, которые выполнялись на одних и тех же сценах, объединены в группы.",
        "aside",
      ),
      titleRow("Строки"),
    );
    const tags = { log: "Отметка", edit: "Правка", then: "Если", else: "Иначе" };
    for (const [kind, lines, seen] of coverage.locations)
      places.append(cells(tags[kind] + " " + lines.join(", "), seen));
    places.append(
      p(
        "Видно групп — " +
          coverage.locations.length +
          " из " +
          coverage.patterns +
          ". Точек наблюдения — " +
          coverage.sampled_sites +
          " из " +
          coverage.eligible_sites +
          ".",
        "aside",
      ),
      literal(coverage),
    );
    const links = block("jump");
    for (const [i, name] of names.entries()) {
      const identity = labelKey + "." + i;
      const records = u.panels.fork[identity];
      const first = records.findIndex((_, j) => trial(u, "fork", identity, j)?.effect_at != null);
      const sample = first < 0 ? 1 : first + 1;
      const a = el("a", name + " → " + identity + " · сцена " + sample);
      a.href = "?case=" + u.case + "&v=" + identity + "&phase=fork&i=" + sample + "#goal";
      links.append(a);
    }
    const together = D.combined[c.slot];
    region.append(
      p(
        "К запросу " +
          c.slot +
          " мы подготовили две возможные сводки. Стоимость каждой посчитана отдельно. Ни одна не отправлялась. Здесь видны только учебные сцены предыдущей программы " +
          labelKey +
          ", обозначенной в запросе как " +
          label +
          ". В каждой строке по шесть знаков в порядке сцен.",
        "note",
      ),
      block("columns sense-tables", camera, places),
      links,
      p(
        "Оценка длины всего запроса в токенах. Исходный — " +
          number(+together.original_tokens) +
          ", со сводками строк и камеры — " +
          number(+together.common_tokens) +
          ". Если добавить ещё и отсчёты кисти, получим " +
          number(+together.event_tokens) +
          " при выборе момента по событию и " +
          number(+together.random_tokens) +
          " при случайном выборе. " +
          (together.usable === "1"
            ? "Оба варианта укладываются в лимиты."
            : "Для этого запроса сравнение выходит за бюджет."),
        "note joint-cost",
      ),
    );
  }

  function message(focus) {
    const u = unit($("search").value),
      c = u.calls.find((x) => x.slot === +$("which").value);
    const real = $("mode").value === "actual";
    const scheme = real ? c.arm : arms.find((a) => a !== c.arm);
    const selected = c.sample[scheme],
      indices = selected.indices;
    const map = Object.fromEntries(Object.entries(c.aliases).map(([a, b]) => [b, a]));
    const globals = Object.keys(c.aliases).flatMap((k) => u.programs[k].versions);
    const local = (k) => c.aliases[k[0]] + k.slice(1);
    const pctText = number(selected.tokens) + " токенов · " + selected.size + " примеров";
    $("message-meta").replaceChildren(
      strong(
        (real ? "Отправлено" : "Только расчёт") + " · " + branches[scheme].toLowerCase() + " подборка",
        scheme,
      ),
      span(pctText, "meta"),
    );
    const grid = $("samples");
    const own = (k) => map[k[0]] + k.slice(1);
    const included = (k, i) => indices[k]?.includes(String(i)) || false;
    const cells = [];
    function display(n, i) {
      const global = own(n),
        t = trial(u, "fork", global, i - 1);
      const inBlock = included(n, i),
        original = c.examples[n]?.[i];
      const details = $("sample-card");
      const label = n + " · сцена " + i;
      details.replaceChildren(
        el("h3", label),
        p(
          "В общем журнале " +
            global +
            ". " +
            (inBlock
              ? real
                ? "Есть подробный пример."
                : "Вошёл бы в подборку."
              : "В подборке нет подробностей."),
          "aside",
        ),
        facts([
          ["Шаги", t.steps],
          ["Исход", outcomes[t.outcome] || t.outcome],
          ["Движение H", answer(t.H)],
        ]),
      );
      if (inBlock && original) {
        const readings = original.readings;
        details.append(
          el("h3", "Кисть · мм"),
          p("Шаг, X, Y, Z, раскрытие и знак следующей команды пальцам.", "aside"),
          el(
            "pre",
            (original.hand || []).map((line) => line.map((v) => short(v).padStart(4)).join(" ")).join("\n") ||
              "Нет наблюдений",
          ),
        );
        if (readings)
          details.append(
            el("h3", "Измерения программы"),
            el(
              "pre",
              Array.isArray(readings) ? readings.map((line) => line.join("  ")).join("\n") : "Недоступны",
            ),
          );
      } else if (inBlock) {
        details.append(
          p(
            "Числа из этой ячейки не передавались. Состав альтернативы восстановлен по тем же учебным запускам.",
            "note",
          ),
        );
      }
      details.append(
        p("Можно открыть исходную попытку с разбором событий симулятора.", "note"),
        button("К программе " + global, () => openVersion(u.case, global, "fork", i - 1), "minor"),
      );
      when(c, n, i, real);
      for (const [b, key, j] of cells) b.setAttribute("aria-pressed", String(n === key && i === j));
    }
    grid.replaceChildren(span("Код"), ...Array.from({ length: 6 }, (_, i) => span(i + 1)));
    for (const k of globals) {
      const alias = local(k);
      const label = span(alias + (alias === c.local ? " ★" : ""), "label");
      if (alias === c.local) label.title = "Рекомендованная версия";
      grid.append(label);
      for (let j = 1; j <= 6; j++) {
        const has = included(alias, j);
        const b = button(has ? "●" : "·", () => display(alias, j), has ? "included" : "");
        b.setAttribute("aria-label", alias + ", сцена " + j + (has ? ", с примером" : ", только сводка"));
        grid.append(b);
        cells.push([b, alias, j]);
      }
    }
    const first = Object.keys(indices)[0];
    if (Array.isArray(focus) && cells.some(([, n, j]) => n === focus[0] && j === focus[1])) display(...focus);
    else display(first, Number(indices[first][0]));
    feedback(c, real);
    $("prompt").textContent = "SYSTEM\n" + D.system + "\n\nUSER\n" + c.prompt;
    const r = u.programs[c.name],
      alias = String.fromCharCode(66 + c.turn);
    $("response").replaceChildren(
      el("h3", "Ответ " + c.name + " · раунд " + c.turn + " · " + branches[c.arm].toLowerCase() + " ветка"),
      p(
        "★ Рекомендация " +
          c.local +
          " в локальных именах. Программа " +
          c.name +
          (c.turn < 3 ? " в следующем раунде обозначена буквой " + alias + ". " : " завершает поиск. ") +
          number(c.out) +
          " выходных токенов.",
        "aside",
      ),
      notes([
        ["Вывод модели", r.claims.learned],
        ["Гипотеза", r.claims.hypothesis],
        ["Перенос", r.claims.transfer],
        ["Допуск", r.problem],
      ]),
    );
    const overlap = D.overlap.find((x) => +x.slot === c.slot);
    $("xref").textContent =
      "Источник X из поиска " +
      u.donor +
      ". " +
      (overlap.donor_overlap !== ""
        ? "Токенов в совпадающих фрагментах только с X — " + overlap.donor_overlap + "."
        : "Полный код X для сравнения недоступен.");
    $("open-program").onclick = () => openVersion(u.case, r.versions[0] || c.name, "fork", 0);
  }

  function loadVersion(id, name, phase, index) {
    const u = unit(id);
    $("unit").value = u.case;
    const choices = [];
    for (const [letter, r] of Object.entries(u.programs)) {
      const mark = branches[r.arm] + (r.turn > 0 ? " · " + r.turn : "");
      if (!r.versions.length) choices.push([letter, letter + " · отклонена"]);
      for (const v of r.versions) choices.push([v, v + " · " + mark + (u.picks[r.arm] === v ? " ✓" : "")]);
    }
    options("version", choices, name || u.picks.paired || "B.0");
    stagesChanged(phase, index);
  }
  function openVersion(id, name, phase, index) {
    loadVersion(id, name, phase, index);
    navigate("source");
  }
  function stagesChanged(phase, index) {
    const u = unit($("unit").value),
      n = $("version").value;
    const choices = Object.keys(stages)
      .filter((k) => u.panels[k]?.[n])
      .map((k) => [k, stages[k]]);
    options("stage", choices.length ? choices : [["", "Нет запуска"]], phase);
    sceneChanged(index);
  }
  function sceneChanged(index) {
    const u = unit($("unit").value),
      n = $("version").value;
    const trials = series(u, $("stage").value, n);
    const choices = trials.map((t, i) => [
      i,
      i +
        1 +
        " · " +
        (t.fault
          ? "сбой"
          : t.success
            ? "решено"
            : t.effect === 1
              ? "L = 1"
              : t.run === 1
                ? "R = 1"
                : t.status === "archive"
                  ? "архив"
                  : "R " + answer(t.run)),
    ]);
    options("scene", choices.length ? choices : [["", "Нет запуска"]], index);
    source();
  }
  function jump(line) {
    const panel = $("code");
    const target = panel.children[line - 1];
    if (!target) return;
    for (const n of panel.querySelectorAll(".arrival")) n.classList.remove("arrival");
    target.classList.add("arrival");
    panel.scrollTop += target.getBoundingClientRect().top - panel.getBoundingClientRect().top - 50;
    panel.scrollLeft = 0;
    if (document.body.clientWidth < 710) panel.scrollIntoView({ block: "center" });
  }
  function recipients(u, key, scene, at) {
    const links = block("delivery");
    const calls = u.calls.filter((c) => c.aliases[key[0]]).sort((a, b) => a.slot - b.slot);
    if (!calls.length) {
      links.append(
        p("В этой ветке больше не было запросов, которым можно было передать наблюдение.", "aside"),
      );
      return links;
    }
    links.append(el("h3", "Что получила модель после этой попытки?"));
    for (const c of calls) {
      const alias = c.aliases[key[0]] + key.slice(1);
      const hand = (c.examples[alias]?.[scene]?.hand || []).map((r) => r[0]);
      const near = hand.filter((step) => step >= at && step <= at + 10);
      let description = "В сводке есть время L. ";
      if (hand.length) {
        description += "Шаги с показаниями кисти — " + hand.join(", ") + ". ";
        description += near.length
          ? "В интервале от L до L + 10 есть " + near.length + "."
          : "От L до L + 10 отсчётов кисти нет.";
      } else {
        description += "Для этой версии и сцены в примерах нет показаний кисти.";
      }
      links.append(
        block(
          "row",
          button(
            "Запрос " + c.slot + " · " + alias + " · сцена " + scene,
            () => {
              $("search").value = u.case;
              searchChanged(c.slot, [alias, scene]);
              navigate("evidence");
            },
            "minor",
          ),
          p(description, "aside"),
        ),
      );
    }
    return links;
  }
  function handWindow(t, u, key, phase) {
    const container = $("hand");
    container.replaceChildren();
    container.hidden = !t?.window?.length;
    if (container.hidden) return;
    const series = t.window;
    const at = series.findIndex((row) => row[0] === t.effect_at);
    const last = series.at(-1),
      now = series[at];
    container.append(
      block("row", el("h3", "Что делала рука в момент проверки?"), span("L · шаг " + now[0], "meta")),
      p(
        "Зелёный столбец отмечает первое подтверждение после запуска по критерию модели. Выберите другой шаг и сравните показания датчиков.",
        "aside",
      ),
    );
    const graphs = block("columns windows");
    const numbers = [];
    const bars = [];
    for (const [idx, title] of [
      [1, "Высота кисти"],
      [2, "Раскрытие пальцев"],
    ]) {
      const graph = block("hand-plot");
      const samples = series.map((s) => s[idx]);
      const low = Math.min(0, ...samples),
        high = Math.max(1, ...samples);
      const n = strong("");
      numbers.push(n);
      const line = block("hand-bars");
      for (const [i, s] of series.entries()) {
        const b = button("", () => set(i), "hand-point" + (i === at ? " signal" : ""));
        b.setAttribute("aria-label", "Шаг " + s[0] + ", " + title.toLowerCase() + " " + s[idx] + " мм");
        b.title = b.getAttribute("aria-label");
        const fill = span();
        fill.style.height = (Math.abs(s[idx]) * 100) / (high - low) + "%";
        fill.style.bottom = ((Math.min(0, s[idx]) - low) * 100) / (high - low) + "%";
        b.append(fill);
        bars.push([b, i]);
        line.append(b);
      }
      const axis = block("row meta hand-axis", span(series[0][0]), span(last[0]));
      const position = (at + 0.5) / series.length;
      if (position > 0.22 && position < 0.78) {
        const flag = span("L · " + now[0]);
        flag.style.left = 100 * position + "%";
        axis.append(flag);
      }
      graph.append(block("row", span(title), n), line, axis);
      graphs.append(graph);
    }
    const value = el("output");
    const slider = el("input");
    slider.type = "range";
    slider.min = 0;
    slider.max = series.length - 1;
    slider.step = 1;
    slider.setAttribute("aria-label", "Наблюдение рядом с отметкой эффекта");
    slider.oninput = () => set(+slider.value);
    const until = last[0] - now[0];
    const story = until
      ? "От шага " +
        now[0] +
        " до " +
        last[0] +
        " раскрытие изменилось с " +
        now[2] +
        " до " +
        last[2] +
        " мм."
      : "После L нет более поздних измерений.";
    container.append(
      graphs,
      slider,
      value,
      p(story + " Масштаб для каждого графика свой. Сама отметка не доказывает физический эффект.", "aside"),
    );
    if (phase === "fork") container.append(recipients(u, key, +$("scene").value + 1, now[0]));
    function set(i) {
      const [step, z, gap, g] = series[i];
      slider.value = i;
      slider.setAttribute(
        "aria-valuetext",
        "Шаг " + step + " · высота " + z + " мм · раскрытие " + gap + " мм",
      );
      for (const [b, index] of bars) b.setAttribute("aria-pressed", i === index);
      numbers[0].textContent = z + " мм";
      numbers[1].textContent = gap + " мм";
      const what =
        g == null
          ? "последнее наблюдение"
          : g === 0
            ? "нейтральная команда"
            : g < 0
              ? "команда закрыть пальцы"
              : "команда открыть пальцы";
      value.textContent = "Шаг " + step + (i === at ? " · первая L" : "") + " · " + what;
    }
    set(at);
  }
  function cameraCard(samples) {
    const rows = el("details");
    rows.className = "cameras";
    rows.append(el("summary", "Что вернули функции камеры?"));
    const labels = ["За весь эпизод", "В момент R", "После R", "В момент L"];
    const kind = { None: "нет значения", value: "есть значение", both: "оба исхода" };
    samples.forEach((value, i) => {
      if (!value) return;
      rows.append(el("b", labels[i]));
      if (value === "-") {
        rows.append(p("Нет записанных возвратов", "aside"));
        return;
      }
      for (const pair of value.split(" ")) {
        const [api, status] = pair.split("=");
        rows.append(block("row aside", el("code", api), span(kind[status])));
      }
    });
    rows.append(
      p(
        "Учитываются шесть функций. Прямое чтение пикселей и исключения здесь не видны. Полученное значение может остаться без применения.",
        "aside",
      ),
    );
    return rows;
  }
  // A state on the plot follows i actions. The code at i will choose action i+1.
  function nativeTimeline(t, u, key, phase) {
    const host = $("conditions");
    const details = $("goal");
    host.querySelector("video")?.pause();
    host.replaceChildren();
    details.hidden = !t?.steps || !t.timeline;
    if (details.hidden) return;
    const [goals, grip, lines, tracker, special, lifts] = t.timeline;
    const n = t.steps,
      assembly = u.task === "assembly";
    const constraints = assembly
      ? [
          "Вставка над основанием · XY",
          "Крышка над вставкой · XY",
          "Высота крышки",
          "Кисть не держит вставку",
          "Кисть не держит крышку",
        ]
      : ["Глубина вставки", "Отклонение по Y", "Отклонение по Z"];
    const bars = block("goal-bars");
    const caret = [],
      labels = [];
    const thumb = el("input");
    thumb.id = "goal-step";
    thumb.type = "range";
    thumb.min = 0;
    thumb.max = n;
    thumb.setAttribute("aria-label", "Шаг для проверки условий");
    const nearest = (series, i) => {
      let value = null;
      for (const [step, v] of series) {
        if (step > i) break;
        value = v;
      }
      return value;
    };
    const position = (i) => (100 * i) / (n + 1) + "%";
    function lane(name, data, stop, positive) {
      const rail = block("goal-rail"),
        current = span("", "goal-tick");
      const status = strong("", "meta");
      const segments = [];
      for (const [at, v] of data) {
        const status = positive(v);
        if (segments.at(-1)?.[1] !== status) segments.push([at, status]);
      }
      for (const [j, [start, color]] of segments.entries()) {
        if (!color) continue;
        const left = position(start);
        const segment = span("", color);
        segment.style.left = left;
        segment.style.width = position((segments[j + 1]?.[0] ?? stop) - start);
        rail.append(segment);
      }
      rail.append(current);
      rail.setAttribute("aria-hidden", "true");
      rail.onclick = (event) => {
        const bounds = rail.getBoundingClientRect();
        show(Math.floor(((event.clientX - bounds.left) * (n + 1)) / bounds.width));
      };
      bars.append(block("goal-lane", span(name), rail, status));
      caret.push(current);
      labels.push(status);
    }
    constraints.forEach((name, j) => lane(name, goals, n + 1, (v) => (v & (1 << j) ? "met" : "")));
    lane("Следующая команда", grip, n, (v) => (v > 0 ? "loosen" : v < 0 ? "tighten" : ""));
    const readout = el("output");
    readout.setAttribute("for", "goal-step");
    const previous = button("−1", () => show(+thumb.value - 1));
    previous.setAttribute("aria-label", "Предыдущий шаг");
    const next = button("+1", () => show(+thumb.value + 1));
    next.setAttribute("aria-label", "Следующий шаг");
    thumb.oninput = () => show(+thumb.value);
    const jumps = block("jump");
    const links = el("a", "Ссылка на шаг");
    const base =
      "?case=" + u.case + "&v=" + key + "&phase=" + phase + "&i=" + (1 + Number($("scene").value)) + "&step=";
    const caption = block(
      "row",
      strong(title(u) + " · " + key + " · " + stages[phase] + " · " + (1 + Number($("scene").value))),
      links,
    );
    const context = p("", "note");
    const inspected = block("jump");
    const perception = p("", "aside");
    const explanation = assembly
      ? "Для обеих горизонтальных ошибок допускается меньше 20 мм. Высота крышки относительно основания должна быть в пределах 20 мм от 80 мм. Обе детали должны быть вне захвата."
      : "Цель требует, чтобы кончик штифта прошёл до отметки −15 мм или дальше вдоль оси отверстия. По обеим поперечным координатам отклонение должно быть не больше радиуса отверстия.";
    const legend = p(
      "Бирюзовый участок — условие выполнено. Внизу синий цвет означает команду закрыть, оранжевый — открыть. После последнего действия новой команды нет.",
      "aside",
    );
    let video;
    const part = block(
      "goal-main",
      caption,
      bars,
      block("goal-scrub", previous, thumb, next),
      block("row goal-nav", readout, jumps),
      context,
      inspected,
      perception,
    );
    const rerun = D.deviations.find(
      (r) => r.case === u.case && r.v === key && r.phase === phase && r.i === 1 + Number($("scene").value),
    );
    if (rerun) part.append(p(discrepancy(rerun) + " Шкала показывает исходный запуск.", "note"));
    host.append(part);
    host.classList.toggle("extra-clip", special);
    if (special) {
      video = el("video");
      video.muted = true;
      video.playsInline = true;
      video.controls = true;
      video.preload = "metadata";
      video.poster = "cap/episode.png";
      video.src = "cap/episode.mp4";
      video.setAttribute("aria-label", "Первая деталь установлена, крышка остаётся в захвате");
      video.onloadedmetadata = () => show(+thumb.value);
      function tick() {
        if (video.isConnected && !video.seeking)
          show(Math.min(n, Math.floor(video.currentTime * D.cap.hz + 1e-5)), false);
      }
      video.ontimeupdate = tick;
      video.onseeked = tick;
      video.onended = () => show(n, false);
      video.onerror = () =>
        video.insertAdjacentElement(
          "afterend",
          p("Видео недоступно. Условия и показания можно изучить по журналу.", "aside"),
        );
      host.append(
        block(
          "cap-film",
          video,
          p(
            "Только в этом эпизоде одновременно выполнились все условия, кроме отпускания крышки. Выбрана после опыта. Нельзя узнать, сохранилась бы установка при отпускании.",
            "aside",
          ),
        ),
      );
    }
    host.append(
      block(
        "goal-note",
        legend,
        p(explanation + " Эти условия симулятора видны только при анализе.", "aside"),
      ),
    );
    let lastStep = -1;
    function show(i, seek = true) {
      i = Math.max(0, Math.min(n, Math.round(i)));
      if (video && seek) {
        video.pause();
        if (video.readyState >= 1) video.currentTime = (i + 0.05) / D.cap.hz;
      }
      if (i === lastStep) return;
      lastStep = i;
      thumb.value = i;
      previous.disabled = i <= 0;
      next.disabled = i >= n;
      const bits = nearest(goals, i);
      const cmd = i < n ? nearest(grip, i) : null;
      links.href = base + i + "#goal";
      let count = 0;
      caret.forEach((tick, k) => {
        tick.style.left = position(i + 0.5);
        const met = Boolean(bits & (1 << k));
        if (k < constraints.length && met) count++;
        labels[k].textContent =
          k === constraints.length
            ? cmd == null
              ? "конец"
              : cmd > 0
                ? "открыть"
                : cmd < 0
                  ? "закрыть"
                  : "ноль"
            : bits == null
              ? "—"
              : met
                ? "да"
                : "нет";
        labels[k].classList.toggle("paired", k < constraints.length && met);
      });
      readout.textContent =
        "Шаг " +
        i +
        " / " +
        n +
        " · " +
        (bits == null ? "старт" : "выполнено " + count + " из " + constraints.length);
      if (special) {
        const [, , z, gap] = D.cap.hand[i];
        readout.textContent += " · высота кисти " + z + " мм · зазор " + gap + " мм";
      }
      if (i > 0) {
        const flags = nearest(lifts, i);
        const object =
          flags === 3
            ? "обе детали"
            : flags === 2
              ? "крышка"
              : flags === 1
                ? assembly
                  ? "вставка"
                  : "штифт"
                : "нет";
        readout.textContent += " · подъём сейчас — " + object;
      }
      inspected.replaceChildren();
      let summary =
        i === n
          ? "Конец записи. Программа больше не выбирает действие."
          : i === 0
            ? "Ещё нет шага физики. "
            : "";
      if (lines.length && i < n) {
        const mask = BigInt("0x" + D.patterns[nearest(lines, i)]);
        const visible = u.programs[key[0]].sites.filter((_, k) => mask & (1n << BigInt(k)));
        const lineNumbers = [...new Set(visible.map((x) => x.line))].sort((a, b) => a - b);
        if (!lineNumbers.length) summary += "При выборе следующей команды нет отмеченных строк.";
        else {
          summary += "Перед следующей командой наблюдатель отметил эти строки";
          for (const k of lineNumbers)
            inspected.append(
              button(String(k), () => {
                jump(k);
                $("code").scrollIntoView({ block: "center" });
              }),
            );
        }
      } else if (i < n) summary += "Для этой программы нет отдельной записи посещения строк.";
      context.textContent = summary;
      perception.hidden = !tracker;
      if (tracker) {
        const called = tracker.filter((r) => r[0] === i);
        const reasons = {
          221: "меньше 100 точек",
          230: "недостаточная поверхность",
          238: "проверка плоскости",
          248: "проверка ширины",
          257: "не найден ориентир вдоль оси",
          260: "получена поза",
        };
        perception.textContent = called.length
          ? called
              .map(([, at, same, points, kept, line]) => {
                const source =
                  at == null
                    ? "Пока нет исходной оценки."
                    : same
                      ? "Ожидаемая поза совпадает с оценкой на шаге " + at + "."
                      : "Ожидаемая поза отличается от оценки на шаге " + at + ".";
                return (
                  "track_peg · " +
                  reasons[line] +
                  " (строка " +
                  line +
                  "). " +
                  source +
                  " Число точек после отбора по цвету и глубине — " +
                  number(points) +
                  ". В области поиска осталось " +
                  number(kept) +
                  "."
                );
              })
              .join(" ")
          : i === n
            ? ""
            : "На этом шаге нет завершённого вызова track_peg.";
      }
    }
    const stops = new Map();
    function stop(i, label) {
      if (i != null && i >= 0 && i <= n) stops.set(i, [...(stops.get(i) || []), label]);
    }
    if (special) stop(D.cap.still, "Позиция");
    if (rerun && rerun.repeat < n) stop(rerun.repeat, "Конец повтора");
    if (t.H) stop(t.hold, "Удержание H");
    stop(t.run_at, "R");
    stop(t.effect_at, "L");
    if (tracker) stop(tracker[0][0], "Камера");
    const good = tracker?.find((x) => x[5] === 260);
    if (good) stop(good[0], "Поза");
    for (const [step, text] of [...stops].sort((a, b) => a[0] - b[0]))
      jumps.append(button(text.join(" + ") + " · " + step, () => show(step)));
    const offered = query.get("step");
    const here =
      Number(query.get("case")) === u.case &&
      query.get("v") === key &&
      query.get("phase") === phase &&
      +query.get("i") === 1 + +$("scene").value;
    const requested = here && offered != null && /^\d{1,4}$/.test(offered) ? Number(offered) : null;
    show(requested ?? (special ? D.cap.still : null) ?? t.effect_at ?? tracker?.[0][0] ?? t.run_at ?? n);
    if (location.hash === "#goal" && here) details.open = true;
    details.ontoggle = () => {
      if (!details.open) video?.pause();
    };
  }

  function source() {
    const u = unit($("unit").value),
      key = $("version").value;
    const letter = key[0],
      phase = $("stage").value;
    const r = u.programs[letter],
      c = u.calls.find((x) => x.name === letter);
    const t = trial(u, phase, key, +$("scene").value);
    handWindow(t, u, key, phase);
    nativeTimeline(t, u, key, phase);
    const content = $("program-info");
    const name = title(u) + "  /  " + key + "  /  " + branches[r.arm];
    content.replaceChildren(el("h3", name));
    if (c) {
      const f = c.forecast;
      const verdict = {
        hit: "подтвердился",
        tie: "ничья",
        reversed: "обратный результат",
        unavailable: "сравнение недоступно",
      };
      const budget =
        f.usable === "1"
          ? "V=" +
            f.i +
            " против V=" +
            f.j +
            " · " +
            f.val_i_positive +
            " : " +
            f.val_j_positive +
            " на 12 стартах. Проверок после R было на " +
            f.val_i_checked +
            " и " +
            f.val_j_checked +
            " стартах. Обе версии дали явное «да» или «нет» на " +
            f.val_both_checked +
            " из 12 общих сцен." +
            (+f.val_both_checked
              ? " На них число подтверждений L составило " + f.val_both_i + " и " + f.val_both_j + "."
              : "")
          : "Нет двух сопоставимых вариантов.";
      content.append(
        p(
          "Запрос " +
            c.slot +
            " · база " +
            c.base +
            (c.declared ? " по заявлению модели." : " по рекомендации.") +
            " Прогноз " +
            (c.report.bet || "отсутствует") +
            " · " +
            verdict[f.verdict] +
            ". " +
            budget,
          "aside",
        ),
        notes([
          ["Исполнение R", c.report.run],
          ["Свидетельство E", c.report.effect],
          ["Варианты", r.claims.variants],
          ["Допуск", r.problem],
        ]),
        button(
          "К запросу " + c.slot + " ↑",
          () => {
            $("search").value = u.case;
            searchChanged(c.slot);
            navigate("evidence");
          },
          "minor",
        ),
      );
    } else {
      content.append(
        p(
          "Архив прошлого пилота. Источник — запрос " +
            u.slot +
            " и его родитель. Прежняя отметка 255 имела другое значение.",
          "aside",
        ),
        notes([
          ["Гипотеза", r.claims.hypothesis],
          ["Варианты", r.claims.variants],
        ]),
      );
    }
    const info = $("sample-status");
    info.replaceChildren(el("h3", t ? "Старт " + t.seed : "Нет исполнения"));
    if (t) {
      info.append(
        strong((outcomes[t.outcome] || t.outcome) + " · " + t.steps + " шагов"),
        p(statusText[t.status] || t.status, "aside"),
      );
      if (t.error || t.line) info.append(p((t.error || "Ошибка") + " · строка " + short(t.line), "standard"));
      if (c) {
        const warning =
          t.run == null
            ? "Без данных R нельзя определить, сработала ли правка."
            : !t.run
              ? "Есть отрицательные ответы R. Их частота может быть недостаточной."
              : t.effect == null
                ? "После исполнения нет явной проверки эффекта."
                : t.witness_at != null && t.witness_at <= t.run_at
                  ? "Признак был положительным ещё до действия или на том же шаге."
                  : "Свидетельство относится к критерию самой модели.";
        info.append(
          facts([
            ["R · запуск", answer(t.run)],
            ["Первый R", short(t.run_at)],
            ["W · любая отметка E", answer(t.witness)],
            ["L · позже R", answer(t.effect)],
            ["Первый L", short(t.effect_at)],
            ["Проверки после R", t.after_checks],
          ]),
          p(warning, "aside"),
        );
      }
      const signs = eventNames[u.task].map((k, i) => [k, t.marks[i] || "—"]);
      info.append(
        el("h3", "Этапы по симулятору"),
        facts(signs),
        p("Номера первых наблюдений после действий. Доступны только при анализе.", "aside"),
      );
      if (c) {
        const known = Boolean(t.hit);
        info.append(el("h3", "Исполнение кода"));
        if (known) {
          const tracked = r.sites.filter((s) => s.kind !== "trace255").length;
          info.append(
            facts([
              ["Новые участки", t.edit_hit + " из " + tracked],
              ["Стороны условий", short(t.branch_hit)],
              ["Шаги с вызовом 255", short(t.report_steps)],
              ["Камера после старта", short(t.camera_later)],
              ["Камера после R", short(t.camera_after_run)],
            ]),
          );
          if (t.cameras) info.append(cameraCard(t.cameras));
          if (r.eligible > r.sites.length)
            info.append(p("Отмечено " + r.sites.length + " из " + r.eligible + " участков.", "aside"));
        } else info.append(p("Нет подтверждённого наблюдения строк.", "aside"));
      }
    } else info.append(p("Ответ сохранился в журнале. Его не удалось оценить.", "aside"));
    $("filename").textContent =
      key + (phase ? " · " + stages[phase] + " · " + (Number($("scene").value) + 1) : "");
    const panel = $("code");
    panel.replaceChildren();
    const lines = r.text ? r.text.trimEnd().split("\n") : ["# Нет исходного текста ответа"];
    const hits = t?.hit ? BigInt("0x" + t.hit) : null;
    const map = new Map();
    const marked = r.sites.map((s, i) => ({
      ...s,
      active: hits != null && Boolean(hits & (1n << BigInt(i))),
    }));
    for (const s of marked) {
      if (!map.has(s.line)) map.set(s.line, []);
      map.get(s.line).push(s);
    }
    lines.forEach((text, i) => {
      const n = i + 1,
        sites = map.get(n) || [];
      const active = sites.some((x) => x.active),
        signal = sites.some((x) => x.kind === "trace255");
      const error = n === t?.line;
      const marker = error ? "!" : signal ? "◆" : sites.length && hits != null ? (active ? "●" : "○") : " ";
      const css = [
        "code-line",
        active ? "active" : "",
        signal ? "reporter" : "",
        error ? "has-error" : "",
        text.trimStart().startsWith("#") ? "comment" : "",
      ].join(" ");
      const line = block(css, span(marker + " " + String(n).padStart(3), "gutter"), span(text || " "));
      if (sites.length)
        line.title = sites
          .map((x) => x.kind + (hits != null ? (x.active ? " · достигнуто" : " · не отмечено") : ""))
          .join(", ");
      panel.append(line);
    });
    const trace =
      marked.find((x) => x.kind === "trace255" && x.active) || marked.find((x) => x.kind === "trace255");
    const branch =
      marked.find((x) => ["then", "else"].includes(x.kind) && x.active) ||
      marked.find((x) => ["then", "else"].includes(x.kind));
    for (const [id, n] of [
      ["show-trace", trace?.line],
      ["show-edit", branch?.line],
      ["show-error", t?.line],
      ["show-start", 1],
    ]) {
      $(id).disabled = !n;
      $(id).onclick = () => jump(n);
    }
    panel.scrollTop = 0;
    panel.scrollLeft = 0;
  }

  const reasons = {
    first: "Первая доступная сцена задачи",
    success: "Успех на закрытой сцене",
    branches: "Показательное сравнение двух веток",
    delivered: "В запросе были подробные измерения обеих попыток",
    reach: "Разбор обучения · В первой версии нет отметок, хотя программа дошла до установки",
    aperture: "Разбор обучения · Обе программы сообщили об эффекте, но ни одна не захватила вставку",
    estimate:
      "Разбор обучения · По оценке программы штифт прошёл плоскость отверстия. Критерий входа в симуляторе не выполнен",
    sustained: "Проверка · Здесь пальцы удержали вставку, и обе программы дошли до первой установки",
    refit_reverse: "Проверка · C.0 сообщает о продвижении, C.2 отрицает. Вход зарегистрирован только у C.2",
    refit_forward: "Проверка · Те же ответы программ, но на этом старте в отверстие вошёл штифт C.0",
    witness: "Отметка эффекта и продвижение",
    witness_only: "Отметка эффекта без следующего этапа",
    native_fork: "Успех на обучении",
    native_validation: "Успех на проверке",
    native_test: "Успех на закрытой сцене",
  };
  let videos = [],
    raf = 0,
    playing = false,
    revision = 0;
  function pause() {
    playing = false;
    cancelAnimationFrame(raf);
    for (const v of videos) v.video.pause();
    $("play").textContent = "Пуск";
  }
  function sync(t, seek) {
    const max = Number($("time").max);
    t = Math.min(max, Math.max(0, Math.round(t)));
    $("time").value = t;
    $("tick").textContent = t + " / " + max;
    for (const side of videos) {
      const { c, clip, video, label, fields } = side,
        i = Math.min(c.steps, t);
      if (seek && video.readyState >= 1) video.currentTime = (i + 0.05) / c.hz;
      const [, , z, gap] = c.hand[i];
      const signs = i ? parseInt(c.states.slice((i - 1) * 2, i * 2), 16) : 0;
      const names = eventNames[clip.task].filter((_, j) => signs & (1 << j));
      const tag = side.tags.get(i);
      const mark = tag ? "R " + answer(tag[1]) + " · E " + answer(tag[2]) : "нет отсчёта R/E";
      const reached = side.points[i];
      label.textContent = "кадр " + i + " · " + dec(i / c.hz, 2) + " c" + (t > i ? " · конец" : "");
      fields.replaceChildren(
        p("Z " + z + " мм · зазор " + gap + " мм · " + (clip.arm === "anchor" ? "архив" : mark)),
        p("Сейчас · " + (names.join(", ") || (i ? "нет событий" : "начало")), "physical"),
        p(
          reached
            ? "Участки кода · " + reached
            : clip.arm === "anchor"
              ? ""
              : i === c.steps
                ? "Конец записи"
                : "Нет отмеченных строк",
        ),
      );
    }
  }
  function seek(t) {
    pause();
    sync(t, true);
  }
  async function play() {
    if (playing) {
      pause();
      return;
    }
    const current = revision;
    if (+$("time").value >= +$("time").max) sync(0, true);
    playing = true;
    $("play").textContent = "Пауза";
    const leader = videos.reduce((a, b) => (a.c.steps >= b.c.steps ? a : b));
    const start = +$("time").value;
    try {
      await Promise.all(videos.filter((v) => v.c.steps > start).map((v) => v.video.play()));
      if (current !== revision || !playing) return;
      const frame = () => {
        if (!playing || current !== revision) return;
        const t = leader.video.currentTime * leader.c.hz;
        sync(Math.floor(t), false);
        if (leader.video.ended) {
          seek(leader.c.steps);
          return;
        }
        for (const v of videos) {
          if (v !== leader && !v.video.ended && Math.abs(v.video.currentTime * v.c.hz - t) > 2)
            v.video.currentTime = Math.min(v.c.steps, t) / v.c.hz;
        }
        raf = requestAnimationFrame(frame);
      };
      raf = requestAnimationFrame(frame);
    } catch (error) {
      if (current !== revision || !playing) return;
      pause();
      $("player-note").textContent =
        "Встроенное видео недоступно. Скачайте MP4 по ссылке у каждой попытки. Показания доступны по шкале кадров.";
    }
  }
  function pairChanged() {
    revision++;
    pause();
    $("players").replaceChildren();
    videos = [];
    const pair = D.movies.pairs[+$("pair").value],
      u = unit(pair.case);
    $("why").textContent = pair.reasons.map((k) => reasons[k]).join(". ") + ".";
    $("player-note").textContent =
      "Кадр 0 — начальное наблюдение. Отметка R на кадре t относится к следующей команде. События показаны после t действий.";
    const marks = [];
    for (const [i, clip] of pair.clips.entries()) {
      const c = D.movies.clips[clip.record],
        video = el("video"),
        label = span(),
        fields = block("telemetry");
      const t = trial(u, clip.stage, clip.version, clip.index - 1);
      const prefix = i === 0 ? "① " : "② ";
      const name = prefix + branches[clip.arm] + " · " + clip.version;
      video.muted = true;
      video.playsInline = true;
      video.preload = "metadata";
      video.poster = "movies/" + c.name + ".png";
      video.setAttribute("aria-label", name);
      video.src = "movies/" + c.name + ".mp4";
      video.addEventListener("loadedmetadata", () => {
        if (!playing) sync(+$("time").value, true);
      });
      const a = el("a", "Открыть MP4 ↗");
      a.href = video.getAttribute("src");
      a.target = "_blank";
      a.rel = "noopener";
      const code = button("Код " + clip.version, () =>
        openVersion(u.case, clip.version, clip.stage, clip.index - 1),
      );
      const sites = u.programs[clip.version[0]].sites;
      const points = [];
      for (let j = 0; j < c.reach.length; j++) {
        const [start, bits] = c.reach[j],
          end = c.reach[j + 1]?.[0] ?? clip.steps;
        const mask = BigInt("0x" + bits);
        const lines = sites
          .filter((_, k) => mask & (1n << BigInt(k)))
          .map((s) => s.line)
          .sort((a, b) => a - b);
        const value = [...new Set(lines)].join(", ");
        for (let t = start; t < end; t++) points.push(value);
      }
      videos.push({ c, clip, video, label, fields, points, tags: new Map(c.declared.map((x) => [x[0], x])) });
      $("players").append(
        block(
          "",
          block("row", strong(name), label),
          video,
          fields,
          block("row", code, span(outcomes[clip.outcome] || clip.outcome), a),
        ),
      );
      for (const [text, step] of [
        ["R", t.run_at],
        ["L", t.effect_at],
        ["подъём", t.marks[2] || null],
        [u.task === "peg" ? "вход" : "установка", t.marks[3] || null],
        ["крышка", t.marks[6] || null],
      ]) {
        if (step != null) marks.push([prefix + text + " · " + step, step]);
      }
    }
    $("jumps").replaceChildren(
      ...marks.sort((a, b) => a[1] - b[1]).map(([s, t]) => button(s, () => seek(t))),
    );
    $("time").max = Math.max(...videos.map((v) => v.c.steps));
    seek(0);
  }
  // URL parameters are used only to look up valid rows. All paths come from the verified manifest.
  const query = new URLSearchParams(location.search);
  const initial = unit(query.get("case")) || D.units[0];
  const choices = D.units.map((u) => [u.case, title(u)]);
  headline();
  showRepeats();
  const fromProbe = location.hash === "#probe";
  if (fromProbe) {
    $("predict-task").value = initial.task;
    $("fit-task").value = initial.task === "assembly" ? "peg" : "assembly";
    $("probe").open = true;
  }
  decoding();
  probePrograms(
    fromProbe ? initial.case + "/" + query.get("v") : "7/D.0",
    fromProbe ? Number(query.get("i")) : 1,
  );
  $("probe-program").onchange = () => probeScenes();
  $("probe-scene").onchange = probeDetails;
  $("fit-task").onchange = decoding;
  $("predict-task").onchange = () => {
    decoding();
    probePrograms();
  };
  if (location.hash === "#transfer" || fromProbe) $("transfer").open = true;
  for (const id of ["sib-task", "sib-arm", "sib-event"]) $(id).onchange = readPairs;
  $("sib-sign").onchange = exampleList;
  $("sib-example").onchange = exampleSelected;
  if (location.hash === "#siblings") $("siblings").open = true;
  readPairs();
  options("search", choices, initial.case);
  options("unit", choices, initial.case);
  $("task").value = initial.task;
  taskChanged(initial.case);
  $("task").onchange = () => {
    taskChanged();
    $("search").value = selected;
    searchChanged();
    loadVersion(selected, unit(selected).picks.paired || "B.0", "test", 0);
  };
  $("metric").onchange = showTest;
  $("search").onchange = () => searchChanged();
  $("which").onchange = messageChanged;
  $("mode").onchange = message;
  searchChanged(query.get("slot"), [query.get("sample"), Number(query.get("layout"))]);
  if (location.hash === "#sense" && !$("sense").hidden) $("sense").open = true;
  if (location.hash === "#interval" && !$("interval").hidden) $("interval").open = true;
  $("unit").onchange = () => loadVersion($("unit").value);
  $("version").onchange = () => stagesChanged($("stage").value, +$("scene").value);
  $("stage").onchange = () => sceneChanged(0);
  $("scene").onchange = source;
  loadVersion(
    initial.case,
    query.get("v") || initial.picks.paired,
    query.get("phase") || "test",
    Number(query.get("i")) - 1,
  );
  options(
    "pair",
    D.movies.pairs.map((pair, i) => [
      i,
      i +
        1 +
        ". " +
        title(pair) +
        " · " +
        stages[pair.stage] +
        " · " +
        pair.index +
        " · " +
        pair.clips.map((c) => c.version).join(" / "),
    ]),
    Number(query.get("pair")) - 1,
  );
  $("pair").onchange = pairChanged;
  $("time").oninput = () => seek(+$("time").value);
  $("play").onclick = play;
  $("back").onclick = () => seek(+$("time").value - 1);
  $("forward").onclick = () => seek(+$("time").value + 1);
  pairChanged();
  if (query.has("frame")) seek(Number(query.get("frame")) || 0);
  if (location.hash && $(location.hash.slice(1))) $(location.hash.slice(1)).scrollIntoView();
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) pause();
  });
})();
