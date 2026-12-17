# Article : plan, affirmations et preuves

**Titre retenu**

> **Légalisation géométrique des plans générés : substitut d'éclairement différentiable,
> optimisation sans projection, borne conforme**

*English title:* Geometric legalization of generated floor plans: differentiable daylight
surrogate, projection-free optimization, conformal bound.

Ce fichier relie chaque partie du titre aux affirmations que l'article fera, au domaine
de validité de chacune et au fichier de `results/` qui la prouve. Il applique les règles
de `PLAN.md` §9.2 : **aucun chiffre recopié à la main** (chaque chiffre vient d'un fichier
régénéré par `make paper`), **chaque affirmation dit son domaine de validité**, et un
résultat négatif est publié comme tel.

La règle d'or d'`ARCHITECTURE.md` structure l'article : la géométrie est **exacte**,
l'éclairement est **probabiliste**. Les deux ne sont jamais confondus, ni dans le texte
ni dans les tableaux.

---

## 1. Les trois affirmations du titre

| Partie du titre | Affirmation | Domaine de validité | Preuve disponible | Ce qui manque |
|---|---|---|---|---|
| **Légalisation géométrique** | Un plan généré est réparé en un plan valide (pas de chevauchement ni de trou, surfaces et largeurs minimales, porteurs respectés, déplacement borné), avec un certificat vérifié exactement ; l'infaisabilité est prouvée par Farkas. | Pièces rectangulaires ou rectilignes fusionnées ; ordre relatif proposé par le générateur ; tolérance `SNAP_M`. | HouseDiffusion : 0/740 plans valides avant réparation (`docs/limitations.md`), environ 20 % certifiés et intacts après (`results/j8_generation.md`). DiffPlanner : 310/320 sorties certifiées, toutes les pièces gardées (`lab/archlux_by_models/results/diffplanner.md`). 60 plans réalistes : 67 pièces sous le minimum, 0 après, 60/60 certifiés (`lab/archlux_by_models/results/defects.md`). | 3ᵉ générateur public ; baselines de réparation (grille, MILP sur toutes les disjonctions) ; métriques d'adjacence et de programme ; résultats du lab branchés sur `make paper` (PLAN 6.5). **État (3ᵉ générateur) :** fait le 2026-12-16 avec Graph2Plan (SIGGRAPH 2020, poids officiels du dépôt GitHub, sans licence : rien n'est redistribué). Sorties brutes du réseau, avant son aligneur Matlab, sur les 320 premiers plans de test RPLAN (318 contours communs avec DiffPlanner) : 0/320 valides avant ; 317/320 certifiés et 313/320 avec toutes les pièces gardées (97,8 %, IC 95 % [95,6 ; 98,9]), IoU médiane par pièce 0,82, aucun certificat faux ; 32,8 % [27,9 ; 38,1] avec le protocole du jalon 8 (`lab/archlux_by_models/results/graph2plan.md`). Réserve : son entrée porte des attributs grossiers (position, aire) tirés du plan réel ; ce n'est pas un classement des modèles. **État (6.5) :** baselines de réparation mesurées le 2026-12-16 sur entrées synthétiques (90 plans 2 × 2, 40 plans en guillotine de 4 à 8 pièces avec porteur) : valides 39/40 (archlux), 27/40 (grille), 40/40 (MILP sur toutes les disjonctions) ; l'ordre relatif fixé coûte +0,200 m de déplacement L1 [0,072 ; 0,359] (+6,7 %) sur les 39 cas communs ; sans pavage, 37/90 et 0/40 ; ressemblance (IoU, adjacence) quasi égale (`results/p65_repair_baselines.md`, `docs/formulas/repair-baselines.md`). Non couvert : les plans générés. |
| **Substitut d'éclairement différentiable** | Le substitut donne une valeur et un gradient d'éclairement utilisables par l'optimiseur. | **Oracle figé** `SplitFluxOracle` (forme close), pas une sDA LM-83 ; un seul climat ; plans rectangulaires. | Chaîne complète exercée ; gradient comparé aux différences finies de la référence sur des plans tenus à l'écart : accord de signe 0,93, cosinus moyen 0,91 (`results/j4_reliability.csv`, `results/b3_gradient_continuous.csv`). | **Vérité terrain mesurée** (Radiance, PLAN 6.2 ; **État (2026-12-17) :** ponctuel fait, le substitut ne classe pas les plans comme Radiance, ρ ≈ 0 couvert, négatif sous soleil, `results/p62_radiance/`) ; **substitut par pièce** (6.1 : 20 variantes sur 48 poussent une pièce au plancher de 0,50 m, `results/j9_review.md`) ; **battre les baselines triviales** (6.3 : l'aire seule atteint ρ = 0,572 sur Swiss Dwellings). **État (6.3) :** fait le 2026-12-16, critère pré-enregistré **atteint**. Swiss Dwellings v3.0.0, 12 024 pièces de test sur 48 sites tenus à l'écart (≥ 11 919 prévues) : ρ de Spearman +0,711 [+0,645 ; +0,766] (perceptron avec ouvertures) et +0,763 [+0,724 ; +0,792] (ensemble) contre +0,526 [+0,480 ; +0,575] pour la surface seule ; Nadeau-Bengio sur 10 découpages, p = 0,018. Classement de l'éclairement d'un instant, pas une sDA ; R² faible (+0,23) ; écarts au pré-enregistrement listés (pièces rectangulaires, fenêtres pleine largeur, lecteur sans jointure MSD) (`results/p63_baselines.md`). État (6.1) : substitut par pièce et trois scalarisations implémentés ; protocole figé, 40 plans HouseDiffusion × 8 azimuts (`min_width` 0,90 m) : variantes avec une pièce à `min_width` 59,4 % [50,6 ; 68,1] au niveau du plan, 59,4 % (`area_mean`), 14,4 % [8,4 ; 21,6] (`soft_min`, Holm p = 4·10⁻³²), 41,9 % [34,4 ; 50,0] (`share_above`, Holm p = 6·10⁻⁶) ; réduction nette mais jamais nulle, critère non atteint, J9 reste suspendu (`results/p61_per_room.md`). |
| **Optimisation sans projection** | Frank-Wolfe améliore l'éclairement **sans quitter la validité** : l'oracle linéaire est le solveur de légalisation lui-même ; chaque itéré reste valide, sans projection. | Une seule cellule de l'espace des plans (ordre relatif figé, budget de déplacement) ; point stationnaire, pas l'optimum global. | 270/270 plans valides dans toutes les variantes ; gain +1,6 % sur le substitut, +0,7 % sur la référence ; gain prédit contredit dans 7,9 % des cas (`results/ablations.md`). | Coût de l'ordre fixé, mesuré contre l'optimum global MILP (6.5) ; gain sur l'oracle mesuré (6.2) plutôt que sur la forme close. **État (2026-12-17) :** mesuré par Radiance sur 48 plans, ciel couvert : +2,9 % (oracle), +1,9 à +2,1 % (substituts), p < 1e-6 (`results/p62_radiance/`). |
| **Borne conforme** | L'éclairement du plan rendu est encadré avec une couverture ≥ 1 − α. | Régime **échangeable** seulement ; en régime **sélectionné** (plan choisi par l'optimiseur), la couverture n'est pas garantie et le certificat le dit (`PerformanceBound.regime`). | Échangeable : 88,6 % [87,6 ; 89,5] pour 90 % visés. Sélectionné : 76,0 % [71,9 ; 80,0] (`results/j5_selection.md`). | **Procédure valide sous sélection** (sélection conforme, Jin & Candès 2023, ou conforme pondéré, Fannjiang et al. 2022) qui ramène la couverture dans la bande [86 ; 94] % (PLAN 6.4). État (6.4) : conforme pondéré (Tibshirani et al. 2019 ; Fannjiang et al. 2022) sur les sorties de Frank-Wolfe conservées par une règle randomisée de probabilité connue, régime `selection_adjusted` ; 24 tirages × 400 plans × 4 azimuts, oracle `SplitFluxOracle` (Radiance 6.2 reporté) : échangeable 88,9 % [86,5 ; 91,3] (TOST p = 0,011), sélectionné 91,2 % [88,9 ; 93,5] (TOST p = 0,009), contre 72,3 % pour la calibration passive sur les mêmes plans ; largeur 1,60 écart-type de la cible (critère < 1), critère de succès non atteint (`results/p64_selection.md`). |

**Lecture honnête.** La première partie du titre est démontrée. Les trois suivantes sont
implémentées et testées, mais sur un oracle en forme close et, pour la borne, seulement en
régime échangeable. Le titre ne tient pleinement qu'une fois les expériences 6.1 à 6.4
faites. Si elles échouent, le titre reste valable, mais l'article présente l'éclairement
comme une limite mesurée (résultat négatif) et non comme un résultat (`PLAN.md` §9.1).

---

## 2. Plan de l'article

1. **Introduction.** Les générateurs produisent des plans invalides (0/740 pour
   HouseDiffusion). Contribution : une légalisation certifiée exactement, puis une
   amélioration de l'éclairement qui ne quitte jamais la validité, avec une borne
   probabiliste qui dit son régime.
2. **Travaux liés.** Légalisation en CAO de circuits ; HouseDiffusion, House-GAN++,
   DiffPlanner, GSDiff ; MSD et Swiss Dwellings ; substituts d'éclairement ; Frank-Wolfe et
   oracles linéaires ; prédiction conforme sous sélection. Brouillon :
   [`related_work/RELATED_WORK.md`](related_work/RELATED_WORK.md).
3. **Légalisation géométrique.** Ordre relatif → graphe de contraintes → polytope ;
   pièces rectilignes fusionnées (découpage le plus large, largeur portée par les
   coutures) ; pavage ; certificat exact en rationnels ; Farkas.
4. **Substitut d'éclairement différentiable.** Protocole `Surrogate` ; formes closes et
   perceptron ; oracle de référence ; ce que mesure et ne mesure pas la cible.
5. **Optimisation sans projection.** Le même solveur avec deux vecteurs objectifs ;
   pas, budget, démarrage à chaud ; garantie : point stationnaire dans une cellule.
6. **Borne conforme.** Calibration, régime échangeable contre régime sélectionné,
   procédure valide sous sélection.
7. **Expériences.** Générateurs (HouseDiffusion, DiffPlanner, 3ᵉ à choisir), plans
   réalistes, baselines de réparation, ablations, couverture par régime. Intervalles à
   95 % partout.
8. **Limites et menaces à la validité.** Reprises de `docs/limitations.md` :
   conditionnement synthétique, rectangles uniquement, un seul climat, oracle figé,
   granularité de prédiction.
9. **Conclusion et artefact.** Image Docker, DOI Zenodo, `make paper`.

---

## 3. Travaux à faire, dans l'ordre

| # | Travail | Débloque | Référence |
|--:|---|---|---|
| 1 | Figer les pré-enregistrements 6.1, 6.3, 6.4 et 6.6 (taille d'échantillon par `bench.stats.power`) | Toutes les expériences | `docs/preregistration/` |
| 2 | Pipeline Radiance / Honeybee hors CI, au moins 500 plans | Substitut et borne mesurés | PLAN 6.2. **État (2026-12-17) : fait en ponctuel, pas en annuel.** 755 tracés Radiance 6.1a dans [`results/p62_radiance/`](../results/p62_radiance/README.md) : gain Frank-Wolfe mesuré +1,9 à +2,9 % (48 plans, ciel couvert, p < 1e-6 pour chaque objectif) ; classement entre plans ρ ≈ 0 sous ciel couvert et négatif sous soleil (−0,36 sur la fraction éclairée saisonnière), dû au terme d'orientation de l'oracle ; référence non convergée en absolu (écart médian 43 % avec des réglages fins). Section 7.8 du brouillon, chiffres vérifiés par `reconcile`. Reste : sDA/ASE annuels, Honeybee, plans MSD, ≥ 500 plans ; un oracle qui connaît la façade vitrée. |
| 3 | Substitut par pièce et scalarisation explicite | Substitut ; figure J9 | PLAN 6.1 |
| 4 | Substitut contre baselines (constante, aire seule, analytique) | Substitut | PLAN 6.3 |
| 5 | Procédure conforme valide sous sélection | Borne conforme | PLAN 6.4 |
| 6 | Baselines de réparation (grille, MILP) et 3ᵉ générateur | Légalisation ; coût de l'ordre fixé | PLAN 6.5 |
| 7 | Brancher le lab `archlux_by_models` sur `make paper` | Chiffres reproductibles | PLAN 9.2 **État (2026-12-16) : fait.** `make paper` = `reproduce` + `make lab` (60 plans dessinés, besoin de Node et Playwright, sauté avec un message sinon) + 6.1, 6.5, 6.6 + `reconcile` ; 6.3 et les bancs Graph2Plan / DiffPlanner avec `SD=`, `G2P=`, `DP=`. `reconcile` vérifie aussi les chiffres de 6.1, 6.4, 6.5, 6.6 et Graph2Plan (tous cohérents ; le décompte arbitré de Graph2Plan reste invérifiable, sans ligne brute). 6.1, 6.6 et le lab rejoués à l'identique octet pour octet ; environ 30 min sur 4 cœurs. |
| 8 | Bibliographie systématique | Travaux liés | PLAN 9.2. **État (2026-12-16) : fait.** 70 références vérifiées dans [`references.bib`](references.bib), brouillon de la section 2 en anglais dans [`related_work/RELATED_WORK.md`](related_work/RELATED_WORK.md), protocole de recherche dans [`related_work/PROTOCOL.md`](related_work/PROTOCOL.md) ; 20 entrées gardent un champ non vérifié, signalé dans le fichier. Reste : relancer la recherche sur Scopus et Crossref (inaccessibles ici). |
| 9 | DOI Zenodo, auteurs avec ORCID, documentation publiée | Artefact | PLAN 8 |
| 10 | Relecture avec la grille d'un relecteur, plus une personne extérieure | Soumission | PLAN 9.2 **État (2026-12-16) : brouillon fait, relecture à faire.** [`draft/PAPER.md`](draft/PAPER.md) (anglais, plan du §2) est rendu depuis [`draft/PAPER.template.md`](draft/PAPER.template.md) par `make reconcile` : chaque chiffre est une valeur recalculée des lignes brutes par `bench.reconcile`, un chiffre tapé à la main fait échouer le test. Choix de PLAN §9.1 fait par les auteurs : **article complet sous le titre retenu**, l'éclairement présenté avec ses limites mesurées (6.3 réussi, 6.4 réussi en couverture mais pas en largeur). Restent : la relecture avec la grille, une personne extérieure, les chiffres de DiffPlanner et du protocole arbitré (pas de lignes brutes publiées). |

**État du n° 9 (2026-12-16).** Fait dans le dépôt : `.zenodo.json` (métadonnées de
l'archive, sans DOI ni ORCID inventés), l'article en `preferred-citation` de
`CITATION.cff`, `requirements-lock.txt` installé par le `Dockerfile` (CPython 3.13, avec
`make`), publication de la documentation par `.github/workflows/docs.yml`
(`mkdocs build --strict`, déploiement depuis `main` seulement), section « Artifact
available » de `REPRODUCING.md` et [`ARTIFACT.md`](ARTIFACT.md). Reste à faire par une
personne, avec ses comptes : relier Zenodo au dépôt GitHub, activer GitHub Pages
(source GitHub Actions), publier une release, recopier le DOI obtenu dans `CITATION.cff`
et en badge dans le README, ajouter les noms et ORCID des auteurs (liste dans
`ARTIFACT.md`).

État (6.6) : fait le 2026-12-16, tel que pré-enregistré (959 campagnes appariées,
graines `derive(17, "6.6/<k>")`, aucun écart au protocole). Différence moyenne
aléatoire − actif de +0,026 (IC 95 % [−0,275 ; +0,327]), actif plus étroit dans 464/959,
Wilcoxon p = 0,80 ; TOST à ±0,528 : **équivalent** (p = 0,0006). L'apprentissage actif
n'apporte rien de mesurable à ce budget : l'article le présente comme un résultat
négatif (équivalence démontrée), pas comme une contribution. Voir
`results/p66_active.md`.

**Revues visées** pour ce titre : Automation in Construction, Building and Environment,
Journal of Building Performance Simulation ; en conférence, CAADRIA, eCAADe ou SimAUD.
