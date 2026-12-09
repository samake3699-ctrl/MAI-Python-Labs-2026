# Lab 4 - validation finale, Windows PowerShell.
# Executer depuis la racine Lab1, sur la branche lab-4.
# Ce script ne fait pas de commit, push ni tag automatiquement.

$ErrorActionPreference = 'Continue'  # unittest ecrit sur stderr sous Windows; on controle LASTEXITCODE

if (-not (Test-Path '.\pyproject.toml')) {
    throw 'Lancer depuis la racine Lab1 (pyproject.toml introuvable).'
}
if ((git branch --show-current).Trim() -ne 'lab-4') {
    throw 'La branche courante doit etre lab-4. Aucun changement Git effectue.'
}
if (-not (Test-Path '.\src\school\keyword_plugin.py')) {
    throw 'KeywordAnalyzer absent. Extraire le kit ZIP a la racine Lab1.'
}
if (-not (Test-Path '.\tests\test_lab4_keyword_plugin_contract.py')) {
    throw 'Tests de contrat absents. Extraire le kit ZIP a la racine Lab1.'
}

New-Item -ItemType Directory -Path '.\Lab4' -Force | Out-Null

Write-Host '[1/5] Contrat du nouveau plugin...'
python -m unittest discover -s tests -p 'test_lab4_keyword_plugin_contract.py' -v *> '.\Lab4\plugin_contract_results.txt'
if ($LASTEXITCODE -ne 0) {
    Get-Content '.\Lab4\plugin_contract_results.txt' -Tail 40
    throw 'Tests du plugin echoues. Aucun tag a creer.'
}
Get-Content '.\Lab4\plugin_contract_results.txt' -Tail 5

Write-Host '[2/5] Suite complete Labs 1-4...'
python -m unittest discover -s tests -v *> '.\Lab4\test_results.txt'
if ($LASTEXITCODE -ne 0) {
    Get-Content '.\Lab4\test_results.txt' -Tail 60
    throw 'La suite generale echoue. Aucun tag a creer.'
}
Get-Content '.\Lab4\test_results.txt' -Tail 5

Write-Host '[3/5] Construction wheel 1.0.2...'
python -m build --wheel *> '.\Lab4\build_results.txt'
if ($LASTEXITCODE -ne 0) {
    Get-Content '.\Lab4\build_results.txt' -Tail 40
    throw 'Construction echouee. Aucun tag a creer.'
}
$wheelPath = (Resolve-Path '.\dist\school_submission_lab-1.0.2-py3-none-any.whl').Path
python -c "from zipfile import ZipFile; from pathlib import Path; p=Path('dist/school_submission_lab-1.0.2-py3-none-any.whl'); names=set(ZipFile(p).namelist()); required={'src/school/keyword_plugin.py','src/school/examples/demo_submission.json','src/school/lab4_workflow.py','src/school/teacher_decisions.py'}; missing=required-names; print('Wheel content:', 'OK' if not missing else missing); assert not missing"
if ($LASTEXITCODE -ne 0) {
    throw 'Contenu du wheel incomplet. Aucun tag a creer.'
}

Write-Host '[4/5] Installation independante et workflow...'
$testDir = Join-Path $env:TEMP ('school-lab4-final-' + [guid]::NewGuid().ToString('N').Substring(0,8))
python -m venv (Join-Path $testDir 'venv')
if ($LASTEXITCODE -ne 0) { throw 'Creation venv independant echouee.' }
$testPython = Join-Path $testDir 'venv\Scripts\python.exe'
& $testPython -m pip install --no-deps $wheelPath *> '.\Lab4\release_install_results.txt'
if ($LASTEXITCODE -ne 0) {
    Get-Content '.\Lab4\release_install_results.txt' -Tail 25
    throw 'Installation independante echouee.'
}

Push-Location $testDir
try {
    $modulePath = (& $testPython -I -c 'import src.school.lab4_workflow as w; print(w.__file__)') -join ''
    if ($LASTEXITCODE -ne 0 -or -not $modulePath.Contains('site-packages')) {
        throw 'Import non isole : le module ne vient pas de site-packages.'
    }
    & $testPython -I -c 'from src.school.lab4_workflow import SAMPLE; from src.school.keyword_plugin import KeywordAnalyzer; assert SAMPLE.is_file(); assert KeywordAnalyzer.analyzer_id; print(KeywordAnalyzer.analyzer_id)'
    if ($LASTEXITCODE -ne 0) { throw 'Exemple ou plugin absent du wheel installe.' }

    # Le module affiche un seul objet JSON. On le conserve pour audit.
    $workflowFile = Join-Path $testDir 'workflow_result.json'
    & $testPython -I -m src.school.lab4_workflow *> $workflowFile
    if ($LASTEXITCODE -ne 0) { throw 'Scenario de bout en bout echoue.' }
    $workflow = Get-Content $workflowFile -Raw | ConvertFrom-Json
    if ($workflow.status -ne 'succeeded' -or -not $workflow.report_saved -or $workflow.teacher_decisions -ne 1) {
        throw 'Scenario execute mais resultat inattendu.'
    }
    Write-Host ('Workflow independant: ' + $workflow.status + ', decisions=' + $workflow.teacher_decisions)
    Write-Host ('Modules installes dans : ' + $modulePath)
}
finally { Pop-Location }

Write-Host '[5/5] Rapport de validation et controle Git...'
$hash = (Get-FileHash -Algorithm SHA256 $wheelPath).Hash
$testsLine = (Select-String -Path '.\Lab4\test_results.txt' -Pattern 'Ran \d+ tests in ' | Select-Object -Last 1).Line
$pluginLine = (Select-String -Path '.\Lab4\plugin_contract_results.txt' -Pattern 'Ran \d+ tests in ' | Select-Object -Last 1).Line
$pythonVersion = python --version
$checkedAt = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
$report = @"
# Итоговая локальная проверка — лабораторная работа № 4

- Дата проверки: $checkedAt
- Ветка Git: lab-4
- Версия пакета: 1.0.2
- Версия Python: $pythonVersion
- Контрактные тесты нового анализатора: $pluginLine / OK
- Общий набор тестов: $testsLine / OK
- Файл wheel: school_submission_lab-1.0.2-py3-none-any.whl
- Контрольная сумма SHA-256: $hash
- Установка в независимое виртуальное окружение: OK
- Импорт модулей из site-packages: OK
- Демонстрационные данные и новый анализатор: OK
- Полный сценарий: status=succeeded, report_saved=true, teacher_decisions=1
- Независимая проверка другим студентом или преподавателем: ещё не выполнена.
- Ограничения: см. KNOWN_LIMITATIONS.md.
- Назначение: учебный прототип Python Core, не промышленная система.
"@
$report | Set-Content '.\Lab4\FINAL_VALIDATION.md' -Encoding UTF8
Write-Host 'Rapport genere: Lab4/FINAL_VALIDATION.md'
Write-Host 'Verifier les fichiers locaux avant de faire commit et tag:'
git status --short
Write-Host 'VALIDATION_LOCALE_OK - vous pouvez preparer le commit, puis le tag release-1.0.2 (sans toucher release-1.0).'
