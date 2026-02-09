# ZKBioTime Sync

Synchronisation automatisée entre **ZKBioTime** (serveur local de pointeuses biométriques) et la base de données distante **db_rdc_enf**.

## Structure du Projet

```
zkbiotime/
├── scripts/
│   ├── sync_schedule_remote.py      # Sync horaires & pointages personnel
│   ├── sync_student_attendance.py   # Sync présences étudiants
│   └── utils/
│       ├── fix_pointage_types.py    # Correction alternance type 1/2
│       ├── reset_schema.py          # Reset schéma coupon
│       ├── check_remote_struct.py   # Vérification tables distantes
│       ├── verify_remote.py         # Vérification données insérées
│       └── explore_db.py            # Exploration schéma ZK
├── docs/
│   └── documentation.tex            # Documentation LaTeX complète
└── README.md
```

## Modules

### Personnel (`sync_schedule_remote.py`)
- Synchronise les créneaux horaires → `personnel_pointage_coupon`
- Synchronise les pointages → `personnel_pointage`
- Suppression sécurisée (vérifie les dépendances)
- Alternance automatique Entrée(1)/Sortie(2)

### Étudiants (`sync_student_attendance.py`)
- Synchronise les présences → `horaire_presence`
- Enregistre les prestations → `prestation`
- Lie automatiquement les pointages aux créneaux programmés
- Identifie le délégué pour la prestation

## Déploiement

Les scripts sont déployés dans `C:\BioTimeSync\` et enregistrés dans **Plesk** (abonnement `smaprdc.pro`) pour une exécution **toutes les minutes**.

| Tâche Plesk | ID | Script |
|-------------|-----|--------|
| ZKBioTime Sync to Remote DB | 41 | `sync_schedule_remote.py` |
| ZKBioTime Student Attendance Sync | 47 | `sync_student_attendance.py` |

## Prérequis

- Python 3.x
- `pip install mysql-connector-python`

## Documentation

La documentation technique complète est disponible dans `docs/documentation.tex`.
