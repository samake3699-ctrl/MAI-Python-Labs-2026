# Lab 3 - Performances séquentielles et threads

Charge : 20 tâches ; délai : 0.02 s ; répétitions : 2.

| Mode | Temps moyen (s) | Débit (jobs/s) | Erreurs |
|---|---:|---:|---:|
| sequential | 1.711 | 11.70 | 0 |
| threads | 1.613 | 12.85 | 0 |

Les deux modes utilisent la même charge synthétique.
Les temps incluent les opérations SQLite.
La limite de concurrence est mesurée.
Les erreurs sont simulées de manière déterministe.
La charge CPU sera étudiée séparément.
