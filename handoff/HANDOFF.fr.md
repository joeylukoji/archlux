# Reprise du travail : article archlux (session du 2026-12-16)

Ce document permet de reprendre, dans une nouvelle session, le chantier « tous les éléments
de l'article présents dans le projet » (`paper/OUTLINE.fr.md` §3). Radiance (PLAN 6.2,
travail n° 2) est **volontairement reporté**.

- Branche de travail : `claude/brave-curie-5k6x9n` (poussée, dernier contrôle complet :
  3979 tests verts, ruff, mypy et `make check-complexity` propres).
- Environnement cloud : `archlux` (hôtes en plus : zenodo.org, export.arxiv.org,
  huggingface.co). Démarrer la nouvelle session sur cet environnement.
- Lire d'abord `AGENTS.md`, `docs/specification/ARCHITECTURE.md`, `paper/OUTLINE.fr.md`.

---

## 1. Avancement : environ 60 % de la liste de l'article

| n° (OUTLINE §3) | Travail | État | Où |
|--:|---|---|---|
| 1 | Pré-enregistrements 6.1, 6.3, 6.4, 6.6 figés | ✅ fusionné | `docs/preregistration/`, `experiments/prereg_power.py` (commit de gel `87f5ce7`) |
| 2 | Radiance / Honeybee | ⏸ reporté (demande utilisateur) | — |
| 3 | Substitut par pièce + scalarisation (6.1) | ✅ fusionné | `light/scalarisation.py`, `results/p61_per_room.md` |
| 4 | Substitut contre baselines (6.3) | 🟡 code fait, **non exécuté**, non fusionné | bundle, branche `worktree-agent-af9500d43a853ff20` |
| 5 | Conforme valide sous sélection (6.4) | ✅ fusionné | `uq/weighted.py`, régime `selection_adjusted`, `results/p64_selection.md` |
| 6a | 3ᵉ générateur public (Graph2Plan) | ✅ fusionné | `lab/archlux_by_models/results/graph2plan.md` |
| 6b | Baselines de réparation (grille, MILP), métriques, ablations | 🟡 code fait, **résultats à relancer**, non fusionné | bundle, branche `worktree-agent-aaa3068d33de89877` |
| 7 | Lab + nouvelles expériences dans `make paper` | ⏳ à faire | — |
| 8 | Bibliographie systématique | ✅ fusionné | `paper/references.bib` (70 entrées), `paper/related_work/` |
| 9 | Artefact (Zenodo, CITATION, lock, Docker, docs) | ✅ fusionné (hors actions humaines) | `.zenodo.json`, `paper/ARTIFACT.md`, `requirements-lock.txt` |
| 10 | Brouillon de l'article + relecture avec grille | ⏳ à faire | — |
| (hors liste) | 6.6 apprentissage actif refait | ✅ fusionné | `results/p66_active.md` |
| (correctif) | Ablations non reproductibles | 🟡 presque fini, non fusionné | bundle, branche `worktree-agent-a0892d2d10886d64a` |

### Résultats mesurés (déjà fusionnés)

- **6.1** (40 plans × 8 azimuts, figé) : part des variantes avec une pièce à 0,90 m :
  plan entier 59,4 % ; `soft_min` 14,4 % (−45,0 points [−54,4 ; −35,3], Holm p ≈ 4·10⁻³²) ;
  `share_above` 41,9 % (−17,5 [−27,8 ; −7,8]) ; `area_mean` inchangé. Critère (zéro pièce
  dégénérée) **non atteint** ; J9 reste suspendu. Écart : plans reconstruits à ~1 mm depuis
  les planches J8 publiées (corpus HouseDiffusion absent du dépôt).
- **6.4** : couverture 88,9 % [86,5 ; 91,3] (échangeable), 91,2 % [88,9 ; 93,5] (sélectionné,
  nouvelle borne) contre 72,3 % pour l'ancienne. Critère de largeur (< 1 écart-type) **non
  atteint** : 1,60. Valide seulement si le plan est gardé par `select_randomized` (règle
  aléatoire λ = 1 choisie par l'agent, le pré-enregistrement ne la fixait pas). Changement de
  certificat : version majeure suivante.
- **6.6** (959 campagnes, sans écart) : actif ≡ aléatoire. Différence +0,026
  [−0,275 ; +0,327], Wilcoxon p = 0,80, TOST p = 0,0006 → **équivalent** (résultat négatif).
- **Graph2Plan** (320 sorties) : 0/320 valides bruts ; 317/320 certifiés ; 313/320 avec
  toutes les pièces ; protocole J8 : 32,8 % (HouseDiffusion ~20 %, DiffPlanner 29,4 %).
  Ne classe pas les modèles (Graph2Plan reçoit positions et aires grossières du vrai plan).
- **Bibliographie** : 20 entrées gardent un champ non vérifié (note `unverified field`),
  Crossref/DBLP/Semantic Scholar bloqués. archlux n'a pas de code Clopper-Pearson générique
  (6.4 en a ajouté un pour son rapport ; McNemar exact ajouté par 6.1).

---

## 2. Travail non fusionné : le bundle `handoff/wip-2026-12-16.bundle`

Les trois branches inachevées sont sauvegardées dans ce bundle (prérequis : commit
`512f13e`, présent sur la branche de travail). Pour les récupérer :

```bash
git fetch handoff/wip-2026-12-16.bundle 'refs/heads/*:refs/heads/wip/*'
```

```bash
git branch --list 'wip/*'
```

| Branche (dans le bundle) | Contenu | Reste à faire |
|---|---|---|
| `wip/worktree-agent-af9500d43a853ff20` (6.3) | Lecteur Swiss Dwellings par pièce sans jointure MSD (`data`), descripteurs avec baies, perceptron et ensemble bootstrap par site (`light`), étude complète et `experiments/p63_baselines.py` | Vérifier que les tests de l'étude existent et passent ; **télécharger Swiss Dwellings v3.0.0** depuis Zenodo (DOI 10.5281/zenodo.7070952) dans un dossier hors dépôt ; lancer l'expérience à la taille figée (≥ 11 919 pièces de test, ~10 200 appartements) ; commiter `results/p63_baselines.*` ; si le critère échoue, marquer le mode lumière « expérimental » (README, `docs/limitations*`) ; note « État (6.3) » dans OUTLINE |
| `wip/worktree-agent-aaa3068d33de89877` (6.5) | Plans en guillotine 4–8 pièces avec porteur, métriques (IoU, adjacence, programme, déplacement), réparation par grille, **MILP sur toutes les disjonctions** (CP-SAT), étude d'ablations, page `docs/formulas/repair-baselines(.fr).md` ; déjà fusionnée avec la branche de travail jusqu'à `6a5ccdf` | Dernier correctif (`56e2b85`, marge d'aire du MILP) **après** l'exécution précédente : **relancer** `experiments/p65_repair_baselines.py`, commiter `results/p65_repair_baselines.*`, compléter la page de docs avec les chiffres, enregistrer la page dans `mkdocs.yml`, note dans OUTLINE, CHANGELOG |
| `wip/worktree-agent-a0892d2d10886d64a` (ablations) | Cause trouvée : fichiers **périmés**, pas de non-déterminisme. `04061bb` a changé `DenseSurrogate.fit` sans régénérer `results/ablations*` ni `results/j7_sd_groups*`. Les deux sont régénérés (q̂ ensemble 2,028 → 7,280 ; MAE dense 0,838 → 1,890, ensemble 0,783 → 1,908) ; test de garde sur q̂ ; `ARTIFACT.md` et CHANGELOG corrigés | Lancer `make reconcile` et vérifier que tous les chiffres de l'article concordent ; mettre à jour `results/SHA256SUMS` ; fusionner |

Pour fusionner une branche : `git merge wip/<branche>`, puis la porte complète (§4).

---

## 3. Étapes restantes, dans l'ordre

1. **Fusionner le correctif des ablations** (le plus court) après `make reconcile`.
2. **Terminer 6.5** : relancer, commiter résultats et docs, fusionner.
3. **Terminer 6.3** : télécharger le corpus, exécuter, commiter, fusionner. C'est le plus long.
4. **n° 7, `make paper`** : ajouter à la cible `paper` (ou à `reproduce`) `p61`, `p64`
   (déjà dans `reproduce`), `p65`, `p66` (~7 min), `p63` (corpus restreint, comme
   `results-corpus`), et le lab `lab/archlux_by_models/run_lab.py` + `graph2plan_bench.py` /
   `diffplanner_bench.py` (entrées hors dépôt : documenter les options). Étendre
   `experiments/reconcile.py` pour qu'il vérifie les nouveaux chiffres.
5. **n° 10, brouillon de l'article** dans `paper/` (anglais), plan de `OUTLINE.fr.md` §2 :
   chaque chiffre **généré** depuis `results/` (tables produites par script, jamais
   recopiées), chaque affirmation avec son domaine de validité, sections Limites et Menaces
   à la validité reprises de `docs/limitations.md`. Puis relecture avec la grille d'un
   relecteur (`AUDIT.md` §12, PLAN §9.2). Décider l'option de PLAN §9.1 selon 6.3 et 6.4
   (6.4 a échoué sur la largeur, 6.1 et 6.6 sont négatifs : l'éclairement sera probablement
   présenté comme limite mesurée).
6. Mettre à jour `PLAN.md` (phase 6, tableau d'état) et cocher ce qui est fait en §9.2.

### Actions humaines (impossibles pour un agent)

1. Activer l'intégration Zenodo pour `joeylukoji/archlux` et publier une release
   `vX.Y.Z` ; recopier le DOI dans `CITATION.cff` et le badge du README.
2. Activer GitHub Pages (source « GitHub Actions »).
3. Ajouter les noms réels et ORCID des auteurs (`CITATION.cff`, `pyproject.toml`,
   `.zenodo.json`).
4. Faire relire l'article par une personne extérieure au projet.

Liste complète : `paper/ARTIFACT.md`.

---

## 4. Pièges rencontrés

- **Porte avant chaque commit** : `ruff check .`, `ruff format --check .`,
  `mypy src/ examples/ experiments/`,
  `python -m pytest -q -o addopts="" -W ignore -p no:cacheprovider`, `make check-complexity`.
  Sans `-o addopts=""`, la sortie de pytest est noyée sous pytest-benchmark.
- **Install éditable** : elle pointe sur `/home/user/archlux/src`. Dans un worktree,
  lancer avec `PYTHONPATH=<worktree>/src`, sinon les tests testent le mauvais code.
- **Worktrees d'agents** : ils peuvent partir d'un commit ancien (`c5a1441`). Toujours
  commencer par fusionner la branche de travail et vérifier `git log -1`.
- **Fusions** : pour `CHANGELOG.md`, garder les deux côtés convient. Pour
  `paper/OUTLINE.fr.md`, **non** : un tableau finit avec des lignes en double. Garder une
  ligne par affirmation et y ajouter les notes « État ».
- **Données hors dépôt** : Swiss Dwellings, les sorties DiffPlanner et Graph2Plan étaient
  dans le scratchpad de cette session et seront perdues. Leur provenance (URL, commit,
  SHA-256, commandes) est dans `lab/archlux_by_models/results/*.md` et `paper/ARTIFACT.md`.
- Les fichiers pré-enregistrés ne se modifient jamais ; un écart s'écrit dans la section
  « Deviations from the preregistration » du fichier de résultats.
