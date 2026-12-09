<!-- FINALIZATION_101 -->
> **Состояние релиза.** Тег `release-1.0` неизменен: 293 теста, wheel и полный учебный сценарий проверены. Изменения версии 1.0.1 добавляют специальный анализатор декларации ИИ для ЛР 1, типизированный декоратор и проверки журналов. Нельзя приписывать тегу `release-1.0` более поздние изменения. Перед новым тегом надо повторно запустить `Lab4/finalize_release.ps1`.

---

# Лабораторная работа № 4 — Надёжность интеллектуального сервиса и релиз

**Траектория:** Python Core (основной уровень)\
**Версия:** `1.0.1` (wheel `school_submission_lab-1.0.1-py3-none-any.whl`)\
**Технологии:** Python 3.10+, `unittest`, SQLite, `concurrent.futures`, setuptools\
**Состояние:** учебный прототип; не production-сервис.

## 1. Назначение

Лабораторная № 4 завершает общий проект анализа студенческих работ (ЛР 1–4). Работы принимаются в виде данных, анализируются с помощью подключаемых анализаторов, результаты сохраняются в SQLite. Преподаватель отдельно принимает решение, которое не формируется автоматически. Присланный Python-код **не исполняется**.

## 2. Структура

- `src/school/` — общий исходный код всех четырёх лабораторных работ.
- `tests/` — общая автоматизированная проверка.
- `Lab4/` — документация, демонстрационная конфигурация, отчёт и протоколы проверки.
- `src/school/examples/demo_submission.json` — синтетический пример с полем `ai_declaration`.
- `dist/` — создаваемый при сборке wheel, не включается в Git.
- `data/lab4/` — локальные SQLite-базы, отчёты и резервные копии; не отправлять в Git.

## 3. Быстрый старт разработчика (PowerShell из корня `Lab1`)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m unittest discover -s tests -v
python -m pip install build
python -m build --wheel
```

**Проверка релиза 1.0 (историческая):** `Ran 293 tests in 38.572s`, `OK`. Для исправленной версии 1.0.1 итоговый результат фиксируется в `FINAL_VALIDATION.md` после повторного запуска скрипта.

## 4. Установка вне исходного каталога

Выполнить в PowerShell из `Lab1`, при этом в `dist/` должен быть wheel `1.0.1`:

```powershell
$wheel = (Resolve-Path .\dist\school_submission_lab-1.0.1-py3-none-any.whl).Path
$testDir = Join-Path $env:TEMP ("school-lab4-release-" + [guid]::NewGuid().ToString("N").Substring(0,8))
python -m venv (Join-Path $testDir "venv")
$pythonTest = Join-Path $testDir "venv\Scripts\python.exe"
& $pythonTest -m pip install --no-deps $wheel
Push-Location $testDir
& $pythonTest -I -c "import src.school.lab4_workflow as w; print(w.__file__); print('Example exists:', w.SAMPLE.is_file())"
& $pythonTest -I -m src.school.lab4_workflow
Pop-Location
```

Путь модуля должен содержать `site-packages`, а строка `Example exists:` — `True`. Проверенный автором сценарий `1.0.0` прошёл отдельно от исходного каталога. **Независимая проверка другим студентом или преподавателем ещё не засвидетельствована** (см. `REPRODUCIBILITY_CHECK.md`).

## 5. Использование командного интерфейса

Основной workflow из установленного wheel (из нового рабочего каталога):

```powershell
python -I -m src.school.lab4_workflow
```

Диагностика (из корня `Lab1`, после создания базы):

```powershell
python -m src.school.lab4_plugin_demo --db data/lab4/plugin_demo.sqlite3 --out data/lab4/diagnostics
python -m src.school.lab4_cli --db data/lab4/plugin_demo.sqlite3 diagnostics --out data/lab4/diagnostics
```

Просмотр отдельной задачи:

```powershell
python -m src.school.lab4_cli --db data/lab4/plugin_demo.sqlite3 status JOB_ID
python -m src.school.lab4_cli --db data/lab4/plugin_demo.sqlite3 attempts JOB_ID
```

Ручная регистрация решения (нужен реальный `JOB_ID` с сохранённым отчётом):

```powershell
python -m src.school.lab4_cli --db data/lab4/end_to_end_demo.sqlite3 teacher-decide JOB_ID --decision-id DECISION_ID --teacher-id teacher-demo --outcome needs_clarification --rationale "Нужно пояснение"
python -m src.school.lab4_cli --db data/lab4/end_to_end_demo.sqlite3 teacher-history JOB_ID
```

Восстановление **только при отсутствии активных работников**, обслуживающих эту базу:

```powershell
python -m src.school.lab4_cli --db data/lab4/plugin_demo.sqlite3 recover --confirm-no-workers
```

Восстановление завершает незаконченные работы по определённой политике; автоматический перезапуск анализатора не выполняется.

## 6. Резервное копирование и восстановление

```powershell
python -m src.school.sqlite_backup backup --db data/lab4/end_to_end_demo.sqlite3 --file data/lab4/backup/copy.sqlite3
python -m src.school.sqlite_backup restore --file data/lab4/backup/copy.sqlite3 --db data/lab4/backup/restore.sqlite3
python -m src.school.sqlite_backup verify --db data/lab4/backup/restore.sqlite3
```

При повторном запуске укажите новые имена файлов: существующие файлы утилита не перезаписывает. Защита от одновременного доступа и управление жизненным циклом приложений остаются обязанностью оператора.

## 7. Дополнительные документы

- `REPORT.md` — постановка, реализация, тесты и эксперименты.
- `AI_USAGE.md` — прозрачное описание использования ChatGPT.
- `PLUGIN_API.md` — контракт анализатора и пример нового plugin.
- `DATA_MODEL.md` — модель данных и переходы job.
- `KNOWN_LIMITATIONS.md` — границы учебного прототипа и риски.
- `REPRODUCIBILITY_CHECK.md` — протокол независимого запуска.
- `DEFENSE.md` — план защиты на 10–15 минут.
- `config.example.toml` — пример настроек (документальный образец, CLI сейчас не читает его автоматически).
- `RELEASE_CHECKLIST.md` — проверка перед коммитом и тегом.

**Важно:** не отправлять реальные студенческие работы, токены, пароли, базы `*.sqlite3` и резервные копии. Команды CLI служат для учебной демонстрации, а не для защищённого доступа студентов.
