# Проверка лабораторных работ № 1–4 (Python Core).
# Скрипт не изменяет Git, теги и результаты валидации.
$ErrorActionPreference = 'Continue'
if (-not (Test-Path '.\pyproject.toml')) {
    throw 'Запустите проверку из корня проекта.'
}
$branch = (git branch --show-current).Trim()
if ($branch -notin @('master', 'lab-4')) {
    throw 'Откройте ветку master или lab-4.'
}
Write-Host 'Проверка Python Labs 1–4...'
python -m unittest discover -s tests -q
if ($LASTEXITCODE -ne 0) {
    throw 'Тесты завершились с ошибкой.'
}
Write-Host 'Тесты успешны. Версия пакета: 1.0.2.'
Write-Host 'Результаты исходного релиза: Lab4/FINAL_VALIDATION.md.'
Write-Host 'Независимая проверка: Lab4/REPRODUCIBILITY_CHECK.md.'
