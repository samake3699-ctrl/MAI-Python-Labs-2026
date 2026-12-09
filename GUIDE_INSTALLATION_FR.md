# Finalisation des quatre Labs Python Core — version 1.0.1

Ce kit ne contient ni base SQLite ni travaux réels d'étudiants. Il complète le dépôt MAI-Python-Labs-2026 sans toucher au tag existant `release-1.0`.

## Étape 1 — Depuis PowerShell, à la racine `Lab1`

```powershell
Get-Location
git branch --show-current
git status --short
```

La branche attendue est `lab-4`.

## Étape 2 — Extraire le kit

Si le fichier ZIP est dans Téléchargements :

```powershell
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\MAI_Labs_1_4_Finalisation_1_0_1.zip" -DestinationPath . -Force
```

Si le ZIP est déjà dans `Lab1` :

```powershell
Expand-Archive -LiteralPath .\MAI_Labs_1_4_Finalisation_1_0_1.zip -DestinationPath . -Force
```

N'exécuter qu'une des deux commandes.

## Étape 3 — Appliquer les changements contrôlés

```powershell
python .\tools\apply_finalization.py
```

Message attendu : `PATCH_LOCAL_OK`.

## Étape 4 — Vérifier les nouvelles démonstrations

```powershell
python -m Lab4.demo_lab1_extension
python -m src.school.lab3_batch_cli --jobs 20 --workers 3 --queue 5 --fail-every 7
```

La démonstration Lab 3 montre 20 tâches (18 réussies, 2 échouées volontairement).

## Étape 5 — Exécuter tous les tests et reconstruire le wheel

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Lab4\finalize_release.ps1
```

Le script reconstruit `school_submission_lab-1.0.1-py3-none-any.whl`, vérifie son contenu et teste le scénario complet dans un environnement isolé. Le total attendu **si aucun autre test n'a changé** est 309 ; la seule preuve finale est la sortie réelle `VALIDATION_LOCALE_OK` et le contenu généré de `Lab4/FINAL_VALIDATION.md`.

Si une erreur apparaît, ne pas effectuer de commit/tag avant sa résolution.

## Étape 6 — Préparer Git sans les données locales

```powershell
git add README.md pyproject.toml AUDIT_REQUIREMENTS_LABS_1_4.md GUIDE_INSTALLATION_FR.md
git add Lab2/README.md Lab3/README.md
git add src/school tests Lab4 tools/apply_finalization.py
git diff --cached --check
git diff --cached --name-only
```

**Attention :** l'archive a pu être extraite depuis `Downloads`, donc `GUIDE_INSTALLATION_FR.md` est bien créé à la racine du dépôt. Ne pas ajouter les bases `data/lab3/*.sqlite3`, `data/lab4/*.sqlite3`, `dist`, `.venv` ou le ZIP. Vérifier également l'absence de secrets.

Une fois les tests et les différences vérifiés :

```powershell
git commit -m "Labs 1-4: final requirement audit, docs and reliability checks"
git push origin lab-4
git tag -a release-1.0.1 -m "Python Core Labs 1-4 maintenance release 1.0.1"
git push origin refs/tags/release-1.0.1:refs/tags/release-1.0.1
```

Ne jamais déplacer ni effacer le tag historique `release-1.0`.

## Dernier point indépendant

Le professeur demande qu'une autre personne exécute la release en suivant le README. Les commandes et les résultats **réels** doivent être renseignés dans `Lab4/REPRODUCIBILITY_CHECK.md`. Ce kit n'invente aucune preuve de cette vérification.
