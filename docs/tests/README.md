# Что проверяют тесты

Выполняйте из корня проекта после [установки зависимостей](../REPRODUCE.md).

```bash
uv run --locked python -m pytest -q
uv run --locked python -m pytest -q -m sim
```

Первая команда запускает проверки без симулятора. Вторая открывает ManiSkill и robosuite, для неё нужны рабочие драйверы. Для полного набора проверок ссылок установите также `cmark-gfm`. Ключ DeepSeek для тестов не нужен.

| Тема | С чего начать |
|---|---|
| Оценка, граница процесса и наблюдения | [Исполнитель](../../tests/test_evaluator.py) · [Изоляция](../../tests/test_sandbox.py) · [Датчики](../../tests/test_boundary.py) |
| Поиск, отбор, фиксация истории | [Поиск](../../tests/test_search.py) · [Регистрация](../../tests/test_study_registration.py) |
| Самостоятельные изменения | [Варианты](../../tests/test_discovery_program.py) · [Самопроверка](../../tests/test_contrast.py) |
| Документация и передача на GitHub | [Копии](../../tests/test_docs.py) · [Сводка](../../tests/test_results_page.py) · [Публикация](../../tests/test_github.py) · [Прежние пути](../../tests/test_layout.py) |

## Как выбрать одну группу

Для поиска теста достаточно знать название исследования. Например, команда ниже проверит выбор программ и самопроверку в двух последних пилотах.

```bash
uv run --locked python -m pytest -q -k 'retention or contrast'
```

| Что проверять | Значение параметра `-k` |
|---|---|
| Пять автономных пилотов | `'discovery or lesson or intent or retention or contrast'` |
| Поиск захвата и восстановление | `'wrist or joint or rewind'` |
| Ограничения на правки | `'guard or recovery or quartet'` |
| Первоначальное исследование | `'study or main or report'` |
| Новые пути и документация | `'test_layout or test_results_page or test_docs or test_github'` |

Фильтр ищет подстроку в пути и имени теста. Для точного выбора укажите файл, например `uv run --locked python -m pytest -q tests/test_contrast.py`. Чтобы включить [четыре проверки длины запросов](../REPRODUCE.md#четыре-проверки-длины-запросов), установите `tokenizers` и загрузите словарь по инструкции.

В имени теста после `test_` обычно стоит имя исследуемого модуля. Оригинальные тесты сверяются с протоколами экспериментов, поэтому сохраняют свои имена. [Подготовка путей](../../tests/conftest.py) позволяет запускать их из корня проекта.
