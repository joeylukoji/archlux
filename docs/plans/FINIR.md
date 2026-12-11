# Comment finir archlux — état au 2026-12-11

Ce document fait le point après la fusion des PR de revue et de dependabot, et liste
ce qui reste, dans l'ordre où le faire. Il ne remplace pas `PLAN.md`
(plan de référence, portes de sortie) ni [`tech-debt.md`](tech-debt.md) : il les
résume et les ordonne.

## 1. PR traitées le 2026-12-11

| PR | Objet | Décision |
|---|---|---|
| #53 | CI : empreinte de neutralité indépendante de la plateforme, couverture docstrings ≥ 95 % | **Fusionnée en premier** : `main` était rouge depuis le 2026-10-25 (Windows + `qualite`), toutes les autres PR en héritaient |
| #48 | Skill `refactor` épinglé | Fusionnée (outillage seul) |
| #49 | Refactor sans changement de comportement (helpers dupliqués, constantes) | Fusionnée |
| #50 | Spearman stable sur dérivées nulles, bande de couverture dépendante de α | Fusionnée (2 tests ajoutés) |
| #51 | `ARCHITECTURE.md` + blueprint à jour des modules d'audit | Fusionnée (doc) |
| #52 | `limitations.md` : chiffres des bancs d'audit | Fusionnée (doc) |
| #42–#46 | Bumps d'actions GitHub (checkout v7, upload/download-artifact, pages) | Fusionnées ; leurs échecs CI étaient hérités de `main`, sauf un dépassement de budget de temps sur macOS (5,21 ms > 5 ms, test `test_budget_certification`, sans lien) |
| **#55** | ruff 0.14.10 → 0.17.6 | **Laissée ouverte** : voir étape A1 |

## 2. Ce qui reste, par ordre de priorité

### A. Hygiène immédiate (heures)

1. **A1 — ruff 0.17.6 (#55).** Le bump seul casse `qualite` : `ruff format --check`
   reformaterait 14 fichiers, et `pyproject.toml` exige que la version reste alignée
   sur la `rev` de `ruff-pre-commit` dans `.pre-commit-config.yaml`. À faire dans un
   seul commit : bump `pyproject.toml` + `rev` pre-commit + `ruff format .`, puis
   fermer #55.
2. **A2 — Vérifier la CI de `main`** après les fusions (runs en cours au moment de
   l'écriture). Si `tests-os (macos-latest)` retombe sur `test_budget_certification`,
   le budget de 5 ms est trop serré pour les runners macOS partagés : marge ou
   médiane sur plusieurs mesures, plutôt qu'un relâchement silencieux.
3. **A3 — CHANGELOG** : #50 n'a pas ajouté d'entrée (« à ajouter à la fusion ») ;
   l'ajouter sous `[Non publie]`.
4. **A4 — `actions/setup-python@v5`** tourne en Node 20 déprécié (avertissement CI) :
   passer à la version Node 24 quand dependabot la propose.
5. **A5 — Texte de l'article** : `results/RECONCILIATION.md` indique que les chiffres
   B3/B5 ont bougé avec le nouveau `DenseSurrogate.fit` ; le texte de l'article doit
   suivre.

### B. Clore la phase 2 (revue des jalons)

- Ré-exécuter le corpus **MSD** (J7) et mettre à jour les revues J7/J8 qui en
  dépendent (`docs/revues/`). Seule chose qui reste ; nécessite les données locales
  (`D:/archlux-donnees`), donc la machine du mainteneur.

### C. Clore la phase 5 (utilisabilité réelle)

- **5.7** — Export IFC testé dans au moins deux logiciels (BIMcollab Zoom, Revit ou
  FreeCAD), taux de survie remesuré.
- **5.8** — Test utilisateur externe : 3 personnes n'ayant jamais vu le code (dont un
  architecte), chronométrées, compte rendu des frictions, chaque friction corrigée et
  retestée.
- **5.4** — Revérifier sur Légifrance les sources du préréglage
  `fr/new-collective-housing` (RSD type, arrêté de 2015).
- **Porte** : 3/3 réussites en < 10 min ; `pip install archlux` en environnement vierge
  + exemple du README sur les 3 OS en CI (la partie CI existe déjà, le paquet n'est pas
  encore sur PyPI : voir F).

### D. Payer la dette technique (avant phase 7, `tech-debt.md`)

| Dette | Mesure initiale | Aujourd'hui | Porte |
|---|---|---|---|
| D1 Modules > 400 lignes | 19 | **32** (`wc -l`, docstrings incluses) | Trancher d'abord si les docstrings comptent ; mesurer sans |
| D2 Fonctions CC > 10 | 17 | 17 (`MAX_VIOLATIONS = 17`) | `radon cc src -n C` vide ; baisser le cliquet à chaque découpe |
| D3 Scripts d'expérience > 50 lignes | 8 | à recompter | Code de rapport déplacé dans `archlux.bench`, sorties identiques octet par octet |
| D4 Couverture | 93,8 % lignes / 81,5 % branches | à remesurer | ≥ 95 % lignes, ≥ 90 % branches |
| D5 `mypy experiments/` | 29 erreurs | à remesurer | 0 |

Ordre conseillé : D4 (branches, le plus gros écart) → D2 (cliquet) → D1 (une fois la
règle tranchée) → D3/D5. Utiliser `graphify explain` avant chaque extraction
(voir `CLAUDE.md`).

### E. Phase 6 — programme scientifique (le gros morceau)

Bloque l'article et la promesse du mode lumière. Rien n'est commencé.

1. **6.2 Vérité terrain d'éclairement** : Radiance sur un vrai jeu ; aujourd'hui seule
   la forme fermée existe. Prérequis de tout le reste.
2. **6.1 Substitut par pièce** (limite la plus profonde, `j7_variance.md`).
3. **6.3 Battre les baselines triviales** ; sinon le mode lumière reste
   « expérimental » et l'article porte sur la légalisation (option B).
4. **6.4 Garantie conforme sous sélection** : le banc à 200 tirages montre une
   sous-couverture significative (87,8 % vs 90 %, p = 5,6e-13).
5. **6.5 Élargir la preuve de légalisation** : 105 des 145 réparations B8 sont des
   déformations fortes.
6. **6.6 Apprentissage actif refait proprement** (B5 : pas de différence
   significative actif/aléatoire).
- Manques listés dans `docs/release-1.0.md` : corpus réel chargé, 3 générateurs
  publics comme baselines, couverture conforme sur corpus réel, ablations à
  l'échelle, comparaison à l'état de l'art.

**Porte** : chaque hypothèse pré-enregistrée (`docs/preregistration/`) a une réponse,
positive ou négative, publiée.

### F. Phases 7 à 9

- **7 Revue générale** : `python-design-patterns` + `review-and-refactor` à 0 Critique /
  0 Majeur (D4 n'a jamais été mesuré).
- **8 Publication open source** : PyPI par Trusted Publishing, Zenodo/DOI dans
  `CITATION.cff`, Pages, frontière de licence HouseDiffusion (GPL), ≥ 6 mois
  d'historique public, ≥ 1 usage tiers documenté (JOSS). `1.0.0` seulement quand les
  phases 1 à 5 sont closes.
- **9 Article** : choisi à la fin de la phase 6 (option A lumière / option B
  légalisation) ; `make paper` doit régénérer toutes les tables.

### G. Chantier E (anglais)

Code et docs publiques en anglais ; restent volontairement en français les documents
historiques et les données enregistrées. Rien de bloquant.

## 3. Chemin critique

```
A (hygiène) ─► B (MSD, J7/J8) ─┐
               C (5.7, 5.8)  ──┼─► 1.0.0 + PyPI (F/8)
               D (dette)     ──┴─► Phase 7
E (phase 6, Radiance d'abord) ───► choix de l'article ─► Phase 9
```

Ce qui dépend d'autre chose que du code : B (données locales), 5.7 (logiciels BIM),
5.8 (testeurs), 6.2 (Radiance + données), 8 (temps public, usage tiers).
