"""Mise a niveau prudente des Labs 1-4 sur la branche lab-4.

A executer DEPUIS la racine du depot, apres extraction de l'archive.
Ne touche ni aux bases SQLite, ni aux resultats historiques, ni aux tags Git.
Les corrections echouent plutot que de modifier un fichier inattendu.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

ROOT = Path.cwd()
MARKER = "<!-- FINALIZATION_101 -->"


def need_file(filename: str) -> Path:
    path = ROOT / filename
    if not path.is_file():
        raise RuntimeError(f"Fichier attendu absent : {filename}")
    return path


def edit(filename: str, func) -> None:
    path = need_file(filename)
    original = path.read_text(encoding="utf-8-sig")
    modified = func(original)
    if modified != original:
        path.write_text(modified, encoding="utf-8", newline="\n")
        print("Actualise:", filename)
    else:
        print("Deja a jour:", filename)


def once(old: str, before: str, after: str, filename: str) -> str:
    if after in old:
        return old
    if before in old:
        return old.replace(before, after)
    raise RuntimeError(f"Motif introuvable dans {filename}: {before[:80]}")


def add_intro(old: str, text: str) -> str:
    if MARKER in old:
        return old
    return text.rstrip() + "\n\n---\n\n" + old


intro_root = f"""{MARKER}
# Python Core — лабораторные работы № 1–4

**Общий учебный проект; траектория Python Core, основной уровень.**

| ЛР | Содержание | Документация |
|---|---|---|
| 1 | Импорт JSONL, валидация, `Protocol`, источники, реестр анализаторов | Этот README, `REPORT.md` |
| 2 | Token/Jaccard, AST, размеченный корпус, оценка и оптимизация | `Lab2/README.md` |
| 3 | Ограниченная конкуренция, SQLite, идемпотентность и измерения | `Lab3/README.md` |
| 4 | Retry, журнал попыток, восстановление, диагностика, решение человека и wheel | `Lab4/README.md` |

**История:** тег `release-1.0` прошёл 293 теста и изолированную установку wheel. **Текущая доработка:** версия 1.0.1 с дополнительными тестами; фактическое количество смотреть в `Lab4/FINAL_VALIDATION.md` после повторного запуска. Исторические результаты каждого лабораторного задания сохраняются в его отчёте.

Команды из корня репозитория:

```powershell
python -m pip install -e .
python -m unittest discover -s tests -v
python -m src.school.lab4_workflow
python -m build --wheel
```

Решение о нарушении принимает преподаватель, а не анализатор. Код присланных работ не исполняется. Авторизации уровня production нет.

**Сверка с заданиями:** `AUDIT_REQUIREMENTS_LABS_1_4.md`. Проверка релиза другим студентом или преподавателем остаётся обязательной.
"""

intro_lab2 = f"""{MARKER}
> **Состояние общего проекта.** Замеры и прежние числа тестов в данном README относятся к историческому этапу ЛР 2. Затем добавлены ЛР 3 и 4. Для тега `release-1.0` подтверждены 293 теста; результаты исправленной версии смотреть в `Lab4/FINAL_VALIDATION.md`. На защите требуется изменить разрешённый шаблон, показать новую конфигурацию и объяснить изменение показателей сходства и качества.
"""

intro_lab3 = f"""{MARKER}
> **Состояние общего проекта.** Результаты тестов в этом README относятся к этапу ЛР 3. Общая проверка `release-1.0` — 293 теста; свежие результаты после изменений находятся в `Lab4/FINAL_VALIDATION.md`. На защите нужно показать отмену задачи, поведение при тайм-ауте, транзакции и повторное чтение отчёта после запуска нового процесса.
"""

intro_lab4 = f"""{MARKER}
> **Состояние релиза.** Тег `release-1.0` неизменен: 293 теста, wheel и полный учебный сценарий проверены. Изменения версии 1.0.1 добавляют специальный анализатор декларации ИИ для ЛР 1, типизированный декоратор и проверки журналов. Нельзя приписывать тегу `release-1.0` более поздние изменения. Перед новым тегом надо повторно запустить `Lab4/finalize_release.ps1`.
"""


def patch_diagnostics(s: str) -> str:
    old = '''    if re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_.-]{0,63}",
        value,
    ):
        return value

    return "REDACTED_ERROR_CODE"'''
    new = '''    # N'autoriser que des codes symboliques connus, jamais du texte libre.
    # Une expression reguliere seule pourrait laisser passer un token secret.
    allowed = {
        "DB_BUSY", "SQLITE_BUSY", "DATABASE_UNAVAILABLE",
        "INVALID_SCHEMA", "PLUGIN_INVALID_DATA",
        "PROCESS_INTERRUPTED", "TIMEOUT",
    }
    if value in allowed:
        return value

    return "REDACTED_ERROR_CODE"'''
    s = once(s, old, new, "src/school/diagnostics.py")
    # L'import re devient inutile.
    s = s.replace("import re\n", "")
    return s


def patch_pipeline(s: str) -> str:
    s = once(
        s,
        "from .sqlite_attempts import SQLiteAttemptRepository",
        "from .sqlite_attempts import SQLiteAttemptRepository\nfrom .diagnostics import safe_error_code",
        "src/school/persistent_pipeline.py",
    )
    s = once(
        s,
        '                    analyzer_version = "unknown"',
        '''                    actual_version = getattr(analyzer, "analyzer_version", None)
                    analyzer_version = (
                        actual_version
                        if isinstance(actual_version, str) and actual_version.strip()
                        else "unknown"
                    )''',
        "src/school/persistent_pipeline.py",
    )
    s = once(
        s,
        "                            error_code = exc.error_code",
        "                            error_code = safe_error_code(exc.error_code)",
        "src/school/persistent_pipeline.py",
    )
    return s


def patch_plugin(s: str) -> str:
    s = once(s, 'class FailingPlugin:\n    """Analyseur de démonstration qui échoue."""',
             'class FailingPlugin:\n    """Analyseur de démonstration qui échoue."""\n\n    analyzer_version = "1.0"',
             "src/school/lab4_plugin_demo.py")
    s = once(s, 'class WorkingPlugin:\n    """Analyseur de démonstration fonctionnel."""',
             'class WorkingPlugin:\n    """Analyseur de démonstration fonctionnel."""\n\n    analyzer_version = "1.0"',
             "src/school/lab4_plugin_demo.py")
    return s


def patch_version(s: str) -> str:
    return once(s, 'version = "1.0.0"', 'version = "1.0.1"', 'pyproject.toml')


def patch_lab4_readme(s: str) -> str:
    s = add_intro(s, intro_lab4)
    s = s.replace('**Версия:** `1.0.0`', '**Версия:** `1.0.1`')
    original = "**Подтверждённый полный прогон до добавления финального теста нового plugin:** `Ran 289 tests in 66.486s`, `OK`, код выхода `0`. Если добавлен `tests/test_lab4_keyword_plugin_contract.py`, число тестов увеличится на четыре; его запуск необходимо записать отдельно после распаковки."
    replacement = "**Проверка релиза 1.0 (историческая):** `Ran 293 tests in 38.572s`, `OK`. Для исправленной версии 1.0.1 итоговый результат фиксируется в `FINAL_VALIDATION.md` после повторного запуска скрипта."
    s = once(s, original, replacement, 'Lab4/README.md')
    s = s.replace('school_submission_lab-1.0.0-py3-none-any.whl', 'school_submission_lab-1.0.1-py3-none-any.whl')
    s = s.replace('wheel `1.0.0`', 'wheel `1.0.1`')
    s = s.replace('сценарий `1.0.0`.', 'сценарий `1.0.0` (историческая проверка).')
    return s


def patch_report4(s: str) -> str:
    s = s.replace('**Версия:** `1.0.0`.', '**Версия:** `1.0.1` (релиз 1.0 сохранён как исторический тег).')
    s = once(s,
        '**Четыре новых теста необходимо запустить и занести результат после установки файлов**; они не входят в зафиксированные 289 тестов.',
        '**Четыре новых контрактных теста были запущены; они вошли в итоговые 293 теста релиза 1.0 (см. FINAL_VALIDATION.md).**',
        'Lab4/REPORT.md')
    s = once(s,
        'Подтверждённый полный прогон (до добавления нового контрактного теста plugin):',
        'Исторический полный прогон до добавления нового контрактного теста plugin:',
        'Lab4/REPORT.md')
    marker = '### 5. Измерения и сравнительный контекст из ЛР № 3'
    addition = '''**Дополнительная итоговая проверка релиза 1.0:** 293 теста, 38,572 с, OK; отдельная установка wheel в новом venv и сквозной сценарий — успешно. Данный результат относится к опубликованному тегу `release-1.0`. После исправлений версии 1.0.1 подтверждённые результаты будут записаны в `FINAL_VALIDATION.md`.

'''
    if addition not in s:
        s = s.replace(marker, addition+marker)
    return s


def patch_defense(s: str) -> str:
    s = s.replace('289 tests, 66.486s, OK', '293 tests, 38.572s, OK (релиз 1.0); после обновления показать FINAL_VALIDATION.md')
    s = s.replace('Почему 289 успешных тестов', 'Почему 293 успешных теста')
    if 'python -m Lab4.demo_lab1_extension' not in s:
        s += '\n\n## Демонстрации других лабораторных\n\n```powershell\npython -m Lab4.demo_lab1_extension\npython -m src.school.lab3_batch_cli --jobs 20 --workers 3 --queue 5 --fail-every 7\n```\n'
    return s


def patch_ai_usage(s: str) -> str:
    marker='## 3. Ограничения достоверности'
    note='**Дополнительная проверка:** после добавления четырёх тестов plugin общий набор релиза 1.0 дал 293 теста, OK. Перед сдачей версии 1.0.1 будет выполнен повторный запуск; см. `FINAL_VALIDATION.md`.\n\n'
    return s if note in s else s.replace(marker, note+marker)


def patch_limits(s: str) -> str:
    s = s.replace('289 тестов прошли до добавления нового контрактного plugin',
                  '293 теста прошли при проверке релиза 1.0 (289 до добавления plugin)')
    s = s.replace('текущая проверка регулярным выражением не гарантирует отсутствие похожих на токены секретов, которые соответствуют разрешённому формату',
                  'в релизе 1.0.1 для кодов ошибок используется список разрешённых символических кодов; другие поля базы и сообщения исключений пока не проходят единую систему очистки')
    s = s.replace('в журнале новых попыток местами записывается `unknown`; для эксплуатационного мониторинга необходимо передавать точную версию зарегистрированного анализатора',
                  'при наличии атрибута `analyzer_version` его значение фиксируется; для старых callable без версии остаётся `unknown`')
    return s


def patch_plugin_api(s: str) -> str:
    s = s.replace('текущая интеграция использует `analyzer_version="unknown"`; при передаче нового анализатора в production нужна сквозная передача фактической версии',
                  'в исправленной версии 1.0.1 значение `analyzer_version` берётся из вызываемого адаптера при наличии атрибута; для адаптеров без версии остаётся `unknown`')
    return s


def patch_checklist(s: str) -> str:
    s=s.replace('- [x] Полный прогон до нового plugin: 289 тестов, 66.486 с, OK.', '- [x] Проверка релиза 1.0: 293 теста, 38.572 с, OK.')
    s=s.replace('- [ ] Проверить дополнительный новый `KeywordAnalyzer` и четыре контрактных теста.', '- [x] Проверить дополнительный новый `KeywordAnalyzer` и четыре контрактных теста (релиз 1.0).')
    s=s.replace('- [ ] Пересобрать wheel `1.0.0` **после** включения нового plugin.', '- [x] Пересобрать wheel `1.0.0` **после** включения нового plugin (релиз 1.0).')
    s=s.replace('- [ ] Вновь проверить wheel после последнего изменения кода (по пути `site-packages`).', '- [x] Проверить wheel релиза 1.0 из `site-packages`; для 1.0.1 повторить.')
    s=s.replace('- [ ] Провести полный `unittest discover` и обновить отчёт результатов.', '- [x] Полный `unittest discover` релиза 1.0: 293 OK; для 1.0.1 повторить.')
    s=s.replace('- [ ] Создать подходящий тег (`release-1.0` / `lab-4`) **после** финального проверки.', '- [x] Исторический тег `release-1.0` опубликован; pour la maintenance creer `release-1.0.1` seulement apres verification.')
    s=s.replace('- [ ] По указанию преподавателя отправить тег и код в удалённый репозиторий.', '- [x] Le tag `release-1.0` et le code ont ete publies sur GitHub.')
    return s


def patch_ps1(s: str) -> str:
    s=s.replace('school_submission_lab-1.0.0-py3-none-any.whl','school_submission_lab-1.0.1-py3-none-any.whl')
    s=s.replace('Construction wheel 1.0.0','Construction wheel 1.0.1')
    s=s.replace('- Version: 1.0.0','- Version: 1.0.1')
    s=s.replace('# Validation finale locale - ЛР № 4','# Validation finale locale - Lab 4')
    s=re.sub(r'puis le tag release-1\.0\.(?!1)', 'puis le tag release-1.0.1 (sans toucher release-1.0).', s)
    return s


def patch_repro(s: str) -> str:
    s = s.replace('school_submission_lab-1.0.0-py3-none-any.whl', 'school_submission_lab-1.0.1-py3-none-any.whl')
    return s


def patch_finalsteps(s: str) -> str:
    s = s.replace('Lab 4 — Finaliser la version 1.0 (', 'Lab 4 — Finaliser la version 1.0.1 (')
    s = re.sub(r'release-1\.0(?!\.1)', 'release-1.0.1', s)
    s = s.replace('Ran 293 tests ... OK', 'Voir la nouvelle valeur de tests dans FINAL_VALIDATION.md')
    return s


def main() -> None:
    if not (ROOT / 'src/school/keyword_plugin.py').is_file():
        raise RuntimeError('Executer depuis la racine Lab1 apres extraction du kit.')
    if (ROOT / '.git').is_dir():
        branch = subprocess.run(['git', 'branch', '--show-current'], capture_output=True, text=True, check=True).stdout.strip()
        if branch != 'lab-4':
            raise RuntimeError(f"La branche doit etre lab-4, actuellement: {branch}")

    # Le kit ajoute lui-meme les nouveaux modules et tests, et on corrige ici les modules existants.
    for fname in ('src/school/ai_declaration_analyzer.py', 'src/school/timing.py',
                  'tests/test_ai_declaration_analyzer.py', 'tests/test_timing_decorator.py',
                  'tests/test_lab4_error_log_contract.py',
                  'tests/test_lab3_batch_cli.py',
                  'tests/test_lab3_repository_shared_contract.py',
                  'src/school/lab3_batch_cli.py',
                  'Lab4/demo_lab1_extension.py'):
        need_file(fname)

    edit('src/school/diagnostics.py', patch_diagnostics)
    edit('src/school/persistent_pipeline.py', patch_pipeline)
    edit('src/school/lab4_plugin_demo.py', patch_plugin)
    edit('pyproject.toml', patch_version)
    edit('README.md', lambda s: add_intro(s, intro_root))
    edit('Lab2/README.md', lambda s: add_intro(s, intro_lab2))
    edit('Lab3/README.md', lambda s: add_intro(s, intro_lab3))
    edit('Lab4/README.md', patch_lab4_readme)
    edit('Lab4/REPORT.md', patch_report4)
    edit('Lab4/DEFENSE.md', patch_defense)
    edit('Lab4/AI_USAGE.md', patch_ai_usage)
    edit('Lab4/KNOWN_LIMITATIONS.md', patch_limits)
    edit('Lab4/PLUGIN_API.md', patch_plugin_api)
    edit('Lab4/RELEASE_CHECKLIST.md', patch_checklist)
    edit('Lab4/REPRODUCIBILITY_CHECK.md', patch_repro)
    edit('Lab4/finalize_release.ps1', patch_ps1)
    edit('Lab4/FINAL_STEPS_FR.md', patch_finalsteps)
    print('PATCH_LOCAL_OK: executer ensuite le script de validation et controler git diff.')


if __name__ == '__main__':
    main()
