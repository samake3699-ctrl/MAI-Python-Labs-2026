# Lab 4 — Finaliser la version 1.0.1 (Windows PowerShell)

## Prérequis

Ouvrir **PowerShell à la racine `Lab1`**, sur la branche `lab-4`. `python -m build` doit déjà être installé dans le venv courant. Ne pas écraser ou supprimer les bases `data/`. Ne pas ajouter `data/lab4/` à Git.

## Installation des fichiers

1. Télécharger `Lab4_Finalisation_Release_1_0.zip` et le placer dans `Lab1/`.
2. Vérifier si certains fichiers ont déjà été modifiés localement (Git : `git status --short`), puis décompresser le kit. Il ajoute `Lab4/` et le nouveau plugin/test ; il **n'écrase pas** les fichiers des modules existants.
3. Exécuter le script fourni à partir de `Lab1` :

```powershell
Expand-Archive -Path .\Lab4_Finalisation_Release_1_0.zip -DestinationPath . -Force
powershell -NoProfile -ExecutionPolicy Bypass -File .\Lab4\finalize_release.ps1
```

Le script réalise : quatre tests du plugin, tous les tests, construction du wheel, vérification de son contenu, installation hors dépôt dans un nouveau venv, scénario complet depuis le wheel, et export d'un rapport local avec SHA-256. **Il ne fait ni commit, ni push, ni tag.**

## Résultat attendu

- `Ran 4 tests ... OK` (nouveau plugin).
- `Voir la nouvelle valeur de tests dans FINAL_VALIDATION.md` (si aucun autre test n'a changé).
- `Wheel content: OK`, `EXAMPLE_AND_PLUGIN_OK`.
- `Workflow independant: succeeded, decisions=1`.
- `VALIDATION_LOCALE_OK`.
- `Lab4/FINAL_VALIDATION.md` créé avec les résultats réellement observés.

Si une commande échoue : **ne pas créer de tag**. Corriger l'erreur et relancer.

## Enregistrement Git, après VALIDATION_LOCALE_OK

Sur la branche `lab-4`, vérifier d'abord que les modifications sont conformes :

```powershell
git status --short
git add -- pyproject.toml src/school/keyword_plugin.py tests/test_lab4_keyword_plugin_contract.py Lab4
git diff --cached --check
git diff --cached --name-only
```

Il ne doit pas y avoir de `.sqlite3`, `*.db`, `.env`, clé/token, `dist/`, `build/` ou `.venv/` en staged. Si de tels fichiers apparaissent, les retirer de l'index AVANT de committer (`git restore --staged -- <chemin>`). Ne pas utiliser `git add .`.

```powershell
git commit -m "Lab 4: final docs, new analyzer and release validation"
git push origin lab-4
git tag -a release-1.0.1 -m "Lab 4 Python Core release 1.0"
git push origin refs/tags/release-1.0.1:refs/tags/release-1.0.1
```

Cette release est un **prototype pédagogique**, pas une application de production. Il reste à faire exécuter le README par un autre étudiant ou professeur et à enregistrer l'issue dans `Lab4/REPRODUCIBILITY_CHECK.md`. Ne pas prétendre que cette vérification externe est déjà faite.

## Demain : révisions

Lab 1 → validation et architecture ; Lab 2 → comparaison et évaluation ; Lab 3 → exécution concurrente, SQLite et idempotence ; Lab 4 → retries, crash/recovery, diagnostic, TeacherDecision et release. Entraînement à l'oral en russe simple et français.
