# Как проверить и воспроизвести результат

Все команды на этой странице начинаются в **корне проекта**, рядом с `lab.py`. Команды не обращаются к DeepSeek и не тратят токены. Скачивание зависимостей при установке требует сети.

| Цель | Что понадобится |
|---|---|
| Открыть [сводку](results.html), [видео и код](pilots/README.md) | Браузер и локальная копия с соседними файлами |
| Пересчитать результаты | Python 3.12 и файлы проекта |
| Проверить происхождение программ и порядок испытаний | Полный клон Git, Linux и окружение проекта |
| Ещё раз выполнить программу робота | То же окружение, изоляция и GPU с поддержкой камер |

## 1. Сверить таблицу с журналами

```bash
python3 scripts/results.py --check
```

Скрипт читает `results/trials.csv` каждого пилота, находит двух участников каждого сравнения и проверяет совпадение стартов. Он считает события на закрытых сценах и сверяет [таблицу](results.csv) и [страницу с графиками](results.html) с расчётом. В первой строке ожидаются `local 4/512` и `transfer 20/512`. В последней отдельно указан инженерный результат `1982/2048`. [Как интерпретировать эти числа](RESULTS_RU.md).

Для дополнительной проверки у каждого пилота есть свой независимый счётчик. Флаг `--replays` сверяет сохранённые повторы. Команды используют только стандартную библиотеку Python.

```bash
python3 -IBS pilots/discovery/check.py --replays
python3 -IBS pilots/lessons/check.py --replays
python3 -IBS pilots/intent/check.py --replays --signals --runtime --archives --conditions
python3 -IBS pilots/retention/check.py --replays
python3 -IBS pilots/contrast/check.py --replays
```

Быстро проверить только пятый пилот можно командой `python3 -IBS pilots/contrast/check.py`. Для проверки ещё и исходных сжатых записей выполните `python3 -IBS pilots/contrast/check.py --raw --replays`. Она читает все части из `pilots/contrast/evidence/` и занимает больше времени. Физика при этом заново не запускается.

## 2. Проверить историю исследования

Для следующих разделов нужен Git со всей историей. ZIP с GitHub и клон `--depth 1` годятся для первого раздела. Старые протоколы ссылаются на конкретные коммиты и имена файлов. Команда `lab.py` собирает локальный каталог с теми путями и запускает в нём переданные аргументы Python. Нужна файловая система с поддержкой жёстких и символических ссылок. [Что создаётся на диске](STRUCTURE.md).

На Linux x86-64 с Python 3.12 и [uv](https://docs.astral.sh/uv/) выполните следующие команды.

```bash
uv sync --locked --python 3.12
python3 lab.py --prepare
uv run --locked python lab.py -m study verify --history
uv run --locked python lab.py -m contrast history --through test
```

Первая проверка показывает объём зарегистрированного исследования, включая 325 поисков. Вторая выводит идентификаторы реализации, регистрации, ветвления, выбора и теста пятого пилота.

Для проверки остальных чисел из [обзора](RESULTS_RU.md) можно независимо пересчитать статистику основного исследования и инженерный ориентир на штифте.

```bash
uv run --locked python lab.py -m report.release
python3 lab.py -IBS joint/check.py --route --aperture --pace --grip --raw
```

В инженерной проверке найдите строку `pickup · double · 1982/2048`. Обе команды читают архивы и могут занять несколько минут.

**Как читать команды в старых статьях и руководствах.** Вместо `python -m contrast …` из корня используйте `uv run --locked python lab.py -m contrast …`. Для длинного раздела с несколькими командами удобнее открыть исходное дерево в отдельном терминале и выполнять инструкции там.

```bash
python3 lab.py --prepare
cd .git-local/lab
```

В этом терминале старый путь `contrast/` соответствует нынешнему `pilots/contrast/`. Перед редактированием файлов и созданием коммитов вернитесь в корень проекта. В переносимых архивах для рецензирования уже используются исходные пути. Архивам для чтения `lab.py` не нужен.

## 3. Собрать архив для рецензента

Все три архива для пятого пилота в `runs/` можно восстановить по файлам из Git. После установки вернитесь в корень полной копии. Создайте новый каталог и выполните нужную команду сборки.

```bash
python3 lab.py --prepare
work=$(mktemp -d "$PWD/runs/review.XXXXXXXX")
printf '%s\n' "$work"
```

| Материалы | Байт | Файлов |
|---|---:|---:|
| Пилот 5 | 104 608 889 | 273 |
| Пилоты 1–5 (`--series`) | 270 360 949 | 925 |
| Пилот 5 с исходными записями (`--raw`) | 546 832 415 | 301 |

```bash
uv run --locked python lab.py -m contrast.release --out "$work/contrast-review.zip"
uv run --locked python lab.py -m contrast.release --out "$work/contrast-review-series.zip" --series
uv run --locked python lab.py -m contrast.release --out "$work/contrast-review-raw.zip" --raw
```

В последнем столбце указано число файлов в контрольном списке. После распаковки выполните `sha256sum --check --quiet SHA256SUMS` из каталога с этим файлом. [Полная инструкция по пятому пилоту](pilots/contrast/REPRODUCTION.md) описывает также проверку с восстановлением журналов.

<details>
<summary>Контрольные суммы трёх ZIP для сверки с исходными архивами</summary>

При пересборке в чистой копии все три ZIP совпали побайтово с исходными. При другой реализации сжатия внешняя сумма может отличаться. Проверяйте и отдельные файлы по `SHA256SUMS` внутри ZIP.

```text
0594a5f04ac237c980a19867502980a6c2bac0e582828dc0cf6e273e2d1406ff  contrast-review.zip
207cdfeaeb99ff9d0d3ca3fbbdcb980ac52d6ad322e01e1d40f00b1dfd556d68  contrast-review-series.zip
d31b9387edaf29eb0ece33fdeabe1825b1f2a460ddc7dc470fb76048c4c89b13  contrast-review-raw.zip
```

</details>

## 4. Заново запустить одну программу

Нужны драйвер NVIDIA с Vulkan и EGL, Bubblewrap, libseccomp и разрешённые пользовательские пространства имён. [Установка и диагностика](DEVELOPMENT.md#install). Ниже программа пятого пилота работает в изолированном исполнителе на новой сцене. Не запускайте Python-код из ответов модели напрямую.

```bash
python3 lab.py --prepare
work=$(mktemp -d "$PWD/runs/example.XXXXXXXX")
unset DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked python lab.py -m contrast.demo --case 6 --version G.0 --seed 41 --out "$work/assembly"
printf '%s\n' "$work/assembly"
```

В выходном каталоге будут программа, видео и `summary.json`. Для штифта замените параметры на `--case 1 --version paired --seed 41 --out "$work/peg"`. Сцена 41 предназначена для демонстрации. Отдельная попытка ничего не добавляет к опубликованным оценкам.

## 5. Проверить изменения в проекте

```bash
uv run --locked python -m pytest -q
uv run --locked python -m pytest -q -m sim
python3 scripts/sync_docs.py --check
```

Вторая команда запускает реальные симуляторы. Если нужны только проверки данных из журналов, достаточно раздела 1.

### Четыре проверки длины запросов

В чистой копии эти четыре теста могут быть отмечены как `skipped`. Для них нужны библиотека `tokenizers==0.23.3` и [публичный словарь DeepSeek](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/314113f8a7dadb388215396ba5fbee2c610a04d6/tokenizer.json) объёмом около 6,4 МБ. Команды сохраняют словарь в `runs/`, проверяют его контрольную сумму и запускают весь набор без симулятора. Словарь содержит правила разбиения текста на токены. Секретный ключ для этого не нужен.

```bash
(
  set -e
  dir=runs/lessons-tools/DeepSeek-V4.1-Flash
  mkdir -p "$dir"
  if [ ! -e "$dir/tokenizer.json" ]; then
    curl --fail --location --remove-on-error --output "$dir/tokenizer.json" \
      https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/resolve/314113f8a7dadb388215396ba5fbee2c610a04d6/tokenizer.json
  fi
  printf '%s  %s\n' c90dfa01249db1be4245780a052ede752e1361c612ac6d08e2bdada7d599476b \
    "$dir/tokenizer.json" | sha256sum --check
  uv run --locked --with tokenizers==0.23.3 python -m pytest -q -rs
)
```

### Как обновить документацию

Для полной проверки и сборки документации нужен исполняемый файл `cmark-gfm`. Правьте исходные руководства, добавляйте новые файлы в Git и выполняйте `python3 scripts/sync_docs.py`. Эта команда заново строит сводку, копии, каталог и поиск. Для обновления только графиков и CSV достаточно `python3 scripts/results.py --write`.

[Как читать тесты](tests/README.md) · [Карта кода](src/README.md) · [Историческое руководство](DEVELOPMENT.md) · [Инструкция для GitHub](GITHUB.md)
