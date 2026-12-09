# Контракт plugin API — ЛР № 4, Python Core

## 1. Основной интерфейс анализатора

В проекте ЛР 1–4 `AnalyzerRegistry` хранит фабрики анализаторов; `AnalysisService` получает экземпляр и вызывает метод:

```python
analyze(submission: Submission, context: AnalysisContext) -> AnalysisReport
```

Обязательные атрибуты: `analyzer_id: str`, `analyzer_version: str`. Обязательные входы: неизменяемая модель `Submission` с данными работы, `AnalysisContext` с параметрами задания и авторизованными шаблонами. Результат: `AnalysisReport(analyzer_id, analyzer_version, submission_id, rubric_feedback, similarity, evidence)`. Анализатор не должен изменять данные работы и **не должен создавать TeacherDecision**.

Эта API отличается от внутренних callable-операций `PersistentAnalysisService`, используемых в отдельном примере ошибок ЛР № 4 (`FailingPlugin`, `WorkingPlugin`); для проверки контракта общего реестра используется новый анализатор ниже.

## 2. Новый plugin `KeywordAnalyzer`

Файл `src/school/keyword_plugin.py`: подсчитывает строки присланного кода, содержащие `TODO`. Алгоритм не исполняет код студента и возвращает пункт рубрики со значением `score = None`. Это учебный пример расширения, а не оценка академической добросовестности.

Пример регистрации:

```python
from src.school.keyword_plugin import KeywordAnalyzer
from src.school.registry import AnalyzerRegistry, AnalysisService

registry = AnalyzerRegistry()
registry.register("todo-keyword", KeywordAnalyzer)
service = AnalysisService(registry)
# report = service.run("todo-keyword", submission, context)
```

Проверки:

```powershell
python -m unittest discover -s tests -p "test_lab4_keyword_plugin_contract.py" -v
```

Проверяются: фабрика, интеграция `AnalysisService`, тип и поля отчёта, отсутствие выполнения текста кода и запрет одинакового ключа регистрации.

## 3. Версии и обработка ошибок

Поле `analyzer_version` должно отражать реальную версию алгоритма. Ошибки входных данных следует отделять от временных сбоев, чтобы permanent ошибка не повторялась автоматически. Retry должен применяться только к безопасным повторяемым действиям, с учётом идемпотентности и транзакций.

**Ограничение:** в части новых записей журнала попыток в исправленной версии 1.0.1 значение `analyzer_version` берётся из вызываемого адаптера при наличии атрибута; для адаптеров без версии остаётся `unknown`.
