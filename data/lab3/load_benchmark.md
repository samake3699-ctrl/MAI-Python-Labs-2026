# Lab 3 - Performances séquentielles et threads

Charge : 30 tâches ; délai : 0.05 s ; répétitions : 3.

| Mode | Temps moyen (s) | Débit (jobs/s) | Erreurs |
|---|---:|---:|---:|
| sequential | 3.421 | 8.80 | 3 |
| threads | 2.146 | 14.00 | 3 |

Les deux modes utilisent la même charge synthétique.
Les temps incluent les opérations SQLite.
La limite de concurrence est mesurée.
Les erreurs sont simulées de manière déterministe.
La charge CPU sera étudiée séparément.
