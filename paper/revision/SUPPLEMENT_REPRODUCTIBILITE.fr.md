# Supplément de reproductibilité : état réel de chaque banc

Établi en lisant le dépôt (scripts de `experiments/`, `lab/`, `results/`, `results/RECONCILIATION.md`), pas
d'après le manuscrit. Commande de base : `make reproduce` (bancs sans corpus restreint, puis `reconcile`).

| Banc | Script | Données brutes publiées | Entrée externe | État |
|---|---|---|---|---|
| B1 | `j2_validity.py`, `b1_naive.py` | `j2_validity_raw.csv`, `b1_naive_raw.csv` | non | reproductible |
| B2 | `j3_orientation.py` | `j3_orientation.csv` | non | reproductible (un seul plan) |
| B3 | `j4_gradient.py`, `b3_gradient_continuous.py` | `j4_gradient.csv` | non | reproductible |
| B4, B4b | `j5_coverage.py`, `j5_selection.py`, `p64_selection.py` | `j5_*`, `p64_selection_raw.csv` | non | reproductible |
| B4c (oracle à façade vitrée) | non identifié | non identifié | non | **à retrouver** : aucun script ni résultat nommé ainsi |
| B5 | `j6_active.py`, `p66_active.py`, `j6_ifc.py` | `j6_*.csv`, `p66_active_raw.csv` | non | reproductible |
| B6 | `j7_msd_idempotence.py`, `j7_msd_repair.py`, `j7_msd_summary.py` | `j7_repair_raw.csv` | corpus MSD (non redistribuable) | résumé recalculable depuis les lignes brutes ; génération des corruptions : corpus requis |
| B7 | `j7_sd_*.py` | résumés seulement | Swiss Dwellings | **non recalculable** sans le corpus (`reconcile` : `cannot_verify`) |
| B8 | `j8_generation.py`, `j8_summary.py` | `j8_*_raw.csv` | poids HouseDiffusion ; sorties non conservées | résumé recalculable ; génération non reproductible |
| B9 | `j9_orientation.py`, `j9_review.py` | `orientation/*.md`, `j9_*.csv` | plans reconstruits à ~1 mm | variantes reproductibles ; **chronométrages bruts non publiés** (160 exécutions) |
| B10 | `p65_repair_baselines.py` (branche 6.5 fusionnée) | `results/p65_repair_baselines_raw.csv` (40 plans), `results/p65_large/` (200 plans) | non | **reproductible** (grille, MILP CP-SAT, 5 s) ; chiffres de 40 plans retrouvés à l'identique |
| B10b | post-traitement de DiffPlanner sur plans synthétiques | non identifié | non | **à retrouver** |
| B11, B13 (Radiance) | `light/radiance.py` (enveloppe seulement) | **aucun** | Radiance, TMY3, générateur de maisons | **absents du dépôt** : ni script, ni étiquettes, ni résultats |
| B12 | `lab/archlux_by_models/realistic_bench.py` | `lab/.../results/realistic*.json` | non | présent, non relié à `make paper` |
| B14 | `lab/.../diffplanner_bench.py`, `graph2plan_bench.py` | `diffplanner_raw.csv`, `graph2plan_raw.csv` | poids officiels, jeu RPLAN | résumé recalculable ; génération : entrées externes |
| B15 | `p68_decision_scenarios.py` | `results/p68_decision_scenarios.md` (lit les lignes brutes de B8) | non | **reproductible** ; les valeurs du tableau diffèrent de ±0,3 point du manuscrit v6 (graine), et le manuscrit v9 reprend celles du script |

## Écarts qui touchent le manuscrit

1. B11 et B13 : le manuscrit les rapporte, le dépôt public ne permet pas de les refaire (B10 et B15 ont été
   ajoutés dans la version 9). La phrase « les scripts qui produisent chaque nombre sont publics » reflète l'état réel.
2. `reconcile.py` ne couvre que B1 à B9 ; il faut l'étendre à B10 à B15 (voir `handoff/HANDOFF.fr.md`, n° 7).
3. Aucune graine, version de Radiance ni fichier météo n'est consignée dans le dépôt pour B11 et B13.

## Ajouté dans cette itération

`experiments/p67_robustness.py` (+ `archlux.bench.robustness`, `tests/test_robustness.py`, ligne dans `make reproduce`) :
intervalles par grappe (logement pour B6, programme pour B8), effet de plan, écart apparié par grappe.
Sortie : `results/p67_robustness.md`.
