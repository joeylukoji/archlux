# Reprise du travail : article archlux (mise à jour du 2026-12-16, 2ᵉ session)

La session précédente avait laissé trois branches inachevées dans un bundle
(`handoff/wip-2026-12-16.bundle`). Elles sont **toutes fusionnées** dans la branche
`claude/hopeful-feynman-rus3cq` ; le bundle a été retiré du dépôt (il reste dans
l'historique, commit `847f87b`). Radiance (PLAN 6.2) reste **volontairement reporté**.

Lire d'abord `AGENTS.md`, `docs/specification/ARCHITECTURE.md`, `paper/OUTLINE.fr.md`,
puis `PLAN.md` (« État de la phase 6 »).

---

## 1. Ce qui est fait

| Étape (ancienne liste) | État | Où |
|---|---|---|
| 1. Correctif des ablations périmées | ✅ fusionné ; `make reconcile` inchangé ; `SHA256SUMS` ne couvre pas ces fichiers (rien à mettre à jour) | `results/ablations*`, `results/j7_sd_groups*` |
| 2. Terminer 6.5 | ✅ relancé après le correctif MILP, résultats et page de docs (EN/FR, navigation, catalogue) | `results/p65_repair_baselines.md`, `docs/formulas/repair-baselines*.md` |
| 3. Terminer 6.3 | ✅ Swiss Dwellings v3.0.0 téléchargé, exécuté, **critère atteint** (ρ +0,711 contre +0,526) ; rejoué à l'identique | `results/p63_baselines.md` |
| 4. `make paper` | ✅ `reproduce` + `make lab` + 6.1, 6.5, 6.6 + `reconcile` ; `SD=`, `G2P=`, `DP=` pour les corpus ; ~30 min | `Makefile`, `paper/ARTIFACT.md` |
| 4 bis. `reconcile` étendu | ✅ 6.1, 6.3, 6.4, 6.5, 6.6, Graph2Plan, J4, J5, ablations, lab | `bench/_reconcile_phase6.py`, `bench/_reconcile_paper.py` |
| 5. Brouillon de l'article | 🟡 brouillon fait ; **relecture avec la grille à faire** | `paper/draft/PAPER.md` (rendu depuis `PAPER.template.md`) |
| 6. `PLAN.md` | ✅ « État de la phase 6 », cases de §9.2 cochées quand c'est vrai | `PLAN.md` |

Corrigé en route : le fichier brut de 6.3 était écrit en CRLF (le SHA-256 du manifeste
ne correspondait jamais au fichier commité) et à 6 chiffres significatifs (le ρ de la
baseline analytique recalculé depuis le fichier valait 0,379 au lieu de 0,395).

## 2. Points relevés par la réconciliation (à trancher dans l'article)

- **Ablations, « gain prédit contredit »** : 7,9 % dans `results/ablations.md`, 6,8 %
  (18/264) depuis `ablations_raw.csv`. Cause vérifiée : 6 gains prédits inférieurs à
  1e-4 %, du bruit numérique, que les 6 décimales du CSV transforment en égalités ; 3
  sont « contredits ». Verdict `ambiguous` ; le brouillon cite 6,8 %.
- **J5, couverture sélectionnée** : l'OUTLINE cite 76,0 % [71,9 ; 80,0] (intervalle sur
  les répétitions) à côté de 88,6 % [87,6 ; 89,5] (intervalle par grappes). Même
  intervalle partout : 75,9 % [74,6 ; 77,2].
- **DiffPlanner 310/320 et Graph2Plan 317/320** (protocole arbitré) : pas de lignes
  brutes publiées, donc `cannot_verify` et absents du brouillon. Pour les citer, il
  faut que `box_bench.run_arbitrated` écrive ses lignes, ce qui demande les sorties des
  générateurs (hors dépôt).
- **Baseline analytique de 6.3** : même MAE et R² que la constante à 3 décimales (son
  recalage affine est presque plat). Sans effet sur le critère (comparé à l'aire).

## 3. Étapes restantes, dans l'ordre

1. **Décision des auteurs, PLAN §9.1** : 6.3 réussi, 6.4 réussi en couverture mais pas
   en largeur. Le brouillon garde le titre complet et présente l'éclairement avec ses
   limites mesurées ; l'alternative est l'article B.
2. **Relecture du brouillon avec la grille** (`AUDIT.md` §12, PLAN §9.2), puis une
   personne extérieure. Les chiffres ne se modifient que dans `results/` ; la prose dans
   `paper/draft/PAPER.template.md`, puis `make reconcile`.
3. Facultatif : rejouer 6.5 une 2ᵉ fois pour vérifier son déterminisme annoncé
   (8 min) ; rendre publiques les lignes brutes du protocole arbitré.

### Actions humaines (impossibles pour un agent)

Inchangées : intégration Zenodo et release, GitHub Pages, noms et ORCID des auteurs,
relecture extérieure. Liste complète : `paper/ARTIFACT.md`.

## 4. Pièges rencontrés

- **Zenodo** répond 403 (« unusual traffic ») aux clients sans User-Agent : passer
  `-A "archlux-research-client"` à `curl`. L'environnement cloud doit autoriser
  `zenodo.org`.
- **Corpus** : placer le zip dans `donnees/` (ignoré par git) pour que le manifeste
  enregistre un chemin relatif : `make paper SD=donnees/swiss-dwellings-v3.0.0.zip`.
- **Rejouer une expérience** sur un arbre propre (mettre le travail en cours de côté) :
  le manifeste enregistre le commit et l'état « dirty ».
- **Le lab** a besoin de Node et Playwright (pas dans l'image Docker) ; `make paper` le
  saute avec un message s'ils manquent.
- **Porte avant chaque commit** : `ruff check .`, `ruff format --check .`,
  `mypy src/ examples/ experiments/`,
  `python -m pytest -q -o addopts="" -W ignore -p no:cacheprovider`, `make check-complexity`.
- Fusions : `CHANGELOG.md`, garder les deux côtés ; `paper/OUTLINE.fr.md`, une ligne par
  affirmation, avec ses notes « État ».
