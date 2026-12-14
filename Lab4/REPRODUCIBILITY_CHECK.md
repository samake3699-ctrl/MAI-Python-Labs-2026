# Протокол независимой проверки воспроизводимости

**Студент:** Адама Самаке

**Группа:** M80-103CB-26

**Статус: УСПЕШНО — независимая проверка выполнена.**

**Дата:** 9 декабря 2026 г.  
**Проект:** MAI Python Labs 1–4  
**Траектория:** Python Core (основной уровень)  
**Версия пакета:** `1.0.2`  
**Git tag:** `release-1.0.2`  
**Проверяющий:** другой студент (ФИО не указано; при необходимости дополнить).

## 1. Условия независимой проверки

Проверка проведена на другом компьютере, отдельно от рабочего каталога разработчика.

| Параметр | Фактическое значение |
|---|---|
| ОС | Windows (PowerShell) |
| Python | `3.15.3` |
| Рабочий каталог | `C:\Users\hp\Desktop\Lab4_Verification` |
| Виртуальное окружение | `.venv` |
| Wheel | `school_submission_lab-1.0.2-py3-none-any.whl` |
| Установка в режиме editable | Нет |
| Исходный каталог проекта | Не использовался |
| Клонирование Git | Не требовалось |

## 2. Установка Python-пакета

Проверяющий выполнил следующие команды в PowerShell из каталога `Lab4_Verification`:

```powershell
python --version
python -m venv .venv
Test-Path .\.venv\Scripts\python.exe
.\.venv\Scripts\python.exe -m pip install --no-deps .\school_submission_lab-1.0.2-py3-none-any.whl
.\.venv\Scripts\python.exe -m pip show school-submission-lab
```

Фактически получены результаты:

```text
Python 3.15.3
True
Successfully installed school-submission-lab-1.0.2
Name: school-submission-lab
Version: 1.0.2
Summary: Student submission analysis and teacher decision system
Location: C:\Users\hp\Desktop\Lab4_Verification\.venv\Lib\site-packages
```

Пакет установлен из готового wheel-файла в отдельное виртуальное окружение. `Editable project location` отсутствует.

### Доказательство 1 — установка и сведения о пакете

![Успешная установка wheel 1.0.2 и сведения pip show](verification_installation.webp)

## 3. Полный демонстрационный сценарий

Команда проверяющего:

```powershell
.\.venv\Scripts\python.exe -I -m src.school.lab4_workflow
```

Фактический результат (основные поля):

```json
{
  "submission_id": "sub-final-001",
  "job_id": "lab4-workflow-1bda63f0c7bd",
  "analysis_created": true,
  "status": "succeeded",
  "report_saved": true,
  "teacher_decisions": 1
}
```

В `student_view` подтверждены `status: succeeded`, критерий обратной связи `length` и результат ручного решения `teacher_outcome: needs_clarification`. Поля `score` и `review_required` в данном демонстрационном анализаторе имеют значение `null`; это не ошибка установки.

Сценарий подтвердил приём работы, выполнение анализатора, сохранение отчёта, регистрацию решения преподавателя и формирование обратной связи студенту.

### Доказательство 2 — результат полного сценария

![Результат сквозного сценария Lab 4 в PowerShell](verification_workflow.webp)

## 4. Контроль целостности wheel

Команда проверяющего:

```powershell
Get-FileHash .\school_submission_lab-1.0.2-py3-none-any.whl -Algorithm SHA256
```

Фактическая контрольная сумма:

```text
4AB099AE15EC64E4C8DD97E55953488878ECB9A8911034DE9BA645C7C60E9064
```

Полученная сумма совпадает с контрольной суммой в `Lab4/FINAL_VALIDATION.md`, зафиксированной автором проекта. Это подтверждает использование проверяющим того же wheel-файла.

### Доказательство 3 — SHA-256

![Контрольная сумма SHA-256 wheel 1.0.2](verification_sha256.webp)

## 5. Результат и ограничения проверки

**Результат: проверка пройдена.** Установка пакета и запуск полного демонстрационного сценария на другом компьютере завершились успешно; скриншоты приведены выше.

Эта проверка подтверждает воспроизводимость установки и работоспособность проверенного сценария в указанной среде. Она не заменяет полный прогон автоматических тестов или аудит безопасности. Автоматические тесты проекта проверялись автором отдельно.

При необходимости преподаватель может запросить ФИО проверяющего и исходный вывод PowerShell; их следует указывать только по фактическим данным.
