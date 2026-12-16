# La prédiction conforme

Quatre étapes, un piège, une hypothèse. Module : `archlux.uq.conformal`.
Source : Vovk, Gammerman & Shafer (2005), [bibliographie](../formulas/sources.md) n° 12.

## Les quatre étapes

1. **Geler** le substitut, émettre le jeton (`freeze_and_issue`). Le jeu de
   calibration n'a jamais été lu à l'entraînement.
2. **Scorer** chaque plan de calibration : \(s_i = \lvert y_i - \hat y_i\rvert / \hat\sigma_i\).
3. **Prendre le rang** \(k = \lceil (n+1)(1-\alpha)\rceil\) dans les scores triés.
   C'est \(q̂\). Pas le quantile empirique à \(1-\alpha\).
4. **Annoncer** l'intervalle \(\hat y \pm q̂\,\hat\sigma\) et la couverture
   visée \(1-\alpha\), avec \(n\) affiché.

Exemple chiffré. \(n = 100\), \(\alpha = 0{,}10\). Le rang conforme est
\(\lceil 101 \times 0{,}90\rceil = 91\). Le quantile empirique à 0,90 tombe plus
bas (entre les rangs 90 et 91, interpolation). L'intervalle conforme est
**strictement plus large**. Avec 1 000 points l'écart est minime ; avec 100, la
garantie tombe si on omet la correction.

Si \(k > n\) (jeu trop petit pour \(\alpha\)), `conformal_quantile` lève
`InvariantViolation`. Pas de borne infinie silencieuse.

## L'hypothèse d'échangeabilité

La couverture \(\ge 1-\alpha\) vaut si le plan à borner est **échangeable** avec
les \(n\) plans de calibration. Un plan *sélectionné* par Frank-Wolfe pour
maximiser \(\hat y\) ne l'est plus tout à fait : l'optimiseur cherche les
erreurs du réseau (malédiction du vainqueur). Chaque borne déclare donc son **régime** (`PerformanceBound.regime`), et le rapport
n'imprime une couverture que pour les trois régimes qui en garantissent une :

| Régime | Calibration | Plan borné | Couverture \(\ge 1-\alpha\) |
|---|---|---|---|
| `"exchangeable"` | plans passifs | un plan échangeable avec eux | garantie, marginalement |
| `"selected"` | plans passifs | un plan choisi par Frank-Wolfe | **non** garantie (malédiction du vainqueur) |
| `"policy_calibrated"` | sorties de la même politique figée | une sortie de cette politique | garantie, marginalement sur les plans de départ |
| `"selection_adjusted"` | les mêmes, pondérées par les probabilités de conservation | une sortie de cette politique conservée par une règle randomisée | garantie, marginalement sur les plans de départ et le tirage |

`legalize` choisit le régime selon la calibration reçue (`Calibration`,
`PolicyCalibration`, `SelectionCalibration`). Pour un plan échangeable, si un test
d'échangeabilité rejette, `build_bound` rend `None` et le certificat porte
`NOT EVALUABLE`.

## Échangeabilité et données groupées

Les variantes d'un même logement (azimuts, corruptions) ne sont pas échangeables
entre elles. Les ensembles sont tirés sur les **plans sources**
(`data.provenance.split_by_group`), `check_no_group_leakage` refuse une source
présente dans deux ensembles, et chaque calibration ne garde **qu'une variante par
source**. La garantie est **marginale** : elle ne dit rien d'une orientation donnée.

## Mesuré : couverture après sélection

Protocole `experiments/j5_selection.py` (`results/j5_selection.md`) : 400 plans
sources synthétiques à deux pièces x 4 azimuts, 10 répétitions, \(\alpha = 0{,}10\),
moyenne des répétitions et intervalle de Student à 95 % :

| Procédure | Couverture | Largeur moyenne | Garantie |
|---|--:|--:|---|
| calibration passive, plans passifs | 88,6 % [85,9 ; 91,4] | 31,3 | oui |
| calibration passive, plans choisis par Frank-Wolfe | **76,0 %** [71,9 ; 80,0] | 31,3 | **non** |
| calibration sur les sorties de la politique figée | 91,3 % [88,2 ; 94,4] | 38,0 | oui, pour cette politique |

La couverture passive ne se transporte pas aux plans sélectionnés. Calibrer sur les
sorties de la politique figée (son \(\hat q\) vient de la moitié passive, la
calibration de la politique d'une seconde moitié disjointe) rétablit la garantie, au
prix d'intervalles 21 % plus larges. Sous le minimum conforme, `guarantee` rend
`refused` ; `below_target` signale toute strate dont l'intervalle sur les répétitions
reste sous \(1-\alpha\).

**Par pièce et avec un \(\hat\sigma\) variable** (`experiments/j5_rooms.py`,
`results/j5_rooms.md`) : 400 plans synthétiques typés à quatre pièces x 4 azimuts,
5 répétitions. Par pièce : passive 91,1 %, passive sur plans sélectionnés **59,2 %**,
politique figée 90,1 % ; la chute est la même pour chaque type de pièce (58,6-59,7 %),
elle dépend de l'orientation. Par plan, ensemble bootstrap de 5 `DenseSurrogate` :
passive 88,3 %, sur plans sélectionnés **45,1 %**, politique figée 90,3 %, mais
seulement 81,4 % à l'ouest. Plans synthétiques, référence en forme close : aucune de
ces valeurs ne mesure l'éclairement.

## Le régime ajusté à la sélection (PLAN.md 6.4)

Un concepteur garde rarement tous les plans que rend l'optimiseur : il garde ceux qui
**prédisent le mieux**, une seconde sélection après celle de Frank-Wolfe. La calibration
sur la politique ne la couvre pas : elle est échangeable avec *toutes* les sorties de la
politique, pas avec les mieux prédites. Module `archlux.uq.weighted` ; sources :
Tibshirani, Foygel Barber, Candès & Ramdas (2019), conforme pondéré sous décalage de
covariables ; Fannjiang, Bates, Angelopoulos, Listgarten & Jordan (2022), prédiction
conforme sous décalage de covariables rétroactif ([bibliographie](../formulas/sources.md) n° 29 et 30).

1. **La covariable est le plan de départ** \(Z\), pas le plan rendu. Le score d'un
   départ de calibration est pris à la sortie de la politique figée,
   \(s(Z) = \lvert y(\pi(Z)) - \hat y(\pi(Z))\rvert / \hat\sigma(\pi(Z))\). Le
   déplacement déterministe \(Z \mapsto \pi(Z)\) fait partie du score : aucune densité
   des plans rendus n'est nécessaire (ils n'en ont pas : Frank-Wolfe aboutit sur des
   faces du polytope).
2. **La conservation est randomisée** avec une probabilité connue
   \(p = \min(1, \exp(\lambda(\hat y - t)/s))\) (`SoftSelection`), tirée par
   `solve.selection.select_randomized`. Un départ conservé a une densité proportionnelle
   à \(p(Z)\,P(dZ)\) : un décalage de covariables dont le rapport de vraisemblance est
   \(p\) lui-même, connu exactement, à partir de ce qu'archlux possède (la prédiction
   du substitut au plan rendu).
3. **Quantile pondéré.** L'intervalle est \(\hat y \pm \hat q(Z)\,\hat\sigma\), où
   \(\hat q(Z)\) est le quantile \(1-\alpha\) de
   \(\sum_i p_i\,\delta_{s_i} + p_{n+1}\,\delta_{+\infty}\),
   \(p_i \propto p(Z_i)\), \(p_{n+1} \propto p(Z)\) (`weighted_conformal_quantile`).
   Des poids égaux redonnent le rang conforme habituel.

**Quand la couverture tient**, marginalement sur le tirage de la calibration, le plan
de départ et la conservation : les départs de calibration et d'usage viennent d'une même
loi ; la politique (substitut, son \(\hat q\), budget, réglages de Frank-Wolfe) et la
règle (\(t\), \(s\), \(\lambda\)) ont été figées sur des données disjointes de la
calibration ; le plan a été conservé par la règle randomisée avec exactement ces
probabilités, toutes \(> 0\). **Quand elle ne tient pas** : plan gardé par un seuil
strict (probabilité nulle en dessous, pas de rapport de vraisemblance), meilleur d'un
lot, choix à la main, règle ajustée sur la calibration, ou politique aux autres réglages
(`legalize` refuse alors cette calibration). Elle n'est jamais conditionnelle au plan,
à une orientation ou à un niveau de prédiction. Avec des poids lourds, la taille
effective \(( \sum p_i)^2 / \sum p_i^2\) diminue ; quand le point testé porte plus de
\(\alpha\) de la masse, le quantile est infini et le certificat dit `NOT EVALUABLE` au
lieu de publier une borne. Un calibrateur non pondéré ne peut pas revendiquer ce
régime : `bound(..., regime="selection_adjusted")` lève une erreur.

**Mesuré** (pré-enregistrement `docs/preregistration/6.4-coverage-under-selection.md`,
`experiments/p64_selection.py`, `results/p64_selection.md`) : 24 tirages de
calibration x 400 plans sources synthétiques à deux pièces x 4 azimuts, référence
`SplitFluxOracle` figée (le pipeline Radiance de 6.2 est reporté), \(\lambda = 1\),
\(t\) et \(s\) médiane et écart-type des prédictions aux sorties de la politique
depuis la moitié passive. Moyenne sur les tirages, intervalle de Student à 95 % :

| Procédure | Plans | Couverture | Largeur / écart-type cible | TOST dans [86 ; 94] % |
|---|---|--:|--:|:--:|
| passive (régime échangeable) | tous les plans de test | 88,9 % [86,5 ; 91,3] | 1,30 | oui (p = 0,011) |
| passive | sorties de Frank-Wolfe conservées par la règle (75,9 %) | **72,3 %** [67,1 ; 77,5] | 1,33 | non |
| politique, non pondérée | les mêmes | 86,4 % [83,1 ; 89,8] | 1,53 | non |
| **ajustée à la sélection** (régime sélectionné) | les mêmes | **91,2 %** [88,9 ; 93,5] | 1,60 | oui (p = 0,009) |

La couverture est rétablie dans les deux régimes. Le critère de succès pré-enregistré
n'est pourtant **pas atteint** : les intervalles font 1,6 écart-type de la cible
(critère < 1). La largeur est celle du substitut, pas de la procédure : les intervalles
passifs sur plans non sélectionnés mesurent déjà 1,3. Plans synthétiques, référence en
forme close : rien de ceci ne mesure l'éclairement.

## Sens des indicateurs

- sDA, UDI, vue : on publie la **borne inférieure** (`>=`).
- ASE : on publie la **borne supérieure** (`<=`).

Un calibrateur par indicateur : les erreurs n'ont pas la même échelle.

## Objectif pessimiste

Frank-Wolfe maximise \(J = \hat\mu - q̂\,\hat\sigma\), pas \(\hat\mu\). Là où
\(\hat\sigma\) s'ouvre, \(J\) chute, l'optimiseur revient. Classe :
`light.objective.Daylight`. Le flottant \(q̂\) est injecté : `light` n'importe
pas `uq`.

**Limite mesurée.** Tous les substituts livrés rendent un \(\hat\sigma\)
**constant** : la pénalité est alors un décalage constant, sans effet sur le gradient,
et l'optimiseur aboutit au même plan avec ou sans elle (`results/ablations.md`).

Formule : [statistique](../formulas/statistics.md).
Tutoriel : [calibrer un substitut](../tutorials/calibrate-a-surrogate.md).
