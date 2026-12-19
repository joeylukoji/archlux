# Révision de l'article (version 7) : ce qui a changé, ce qui reste

Fichiers :

- `article_revise_7.docx` : version propre (les marques vertes de la version 6 sont passées en noir).
- `article_revise_7_modifications_en_bleu.docx` : même contenu, tout texte ajouté ou modifié en **bleu**.

Rien n'a été réexécuté : aucune expérience nouvelle, aucun chiffre inventé. Chaque chiffre ajouté ou corrigé
vient du manuscrit ou de `results/` (`RECONCILIATION.md`, `j7_repair.md`, `j9_review.md`,
`lab/archlux_by_models/results/`).

## Réponse aux sept problèmes de l'évaluation

| # | Problème | Ce qui a été fait | Reste à faire |
|---|---|---|---|
| 1 | Chiffres incohérents | 93,0 % et 93,9 % ne se contredisent pas : ce sont deux stratégies (pavage seul ; pavage puis repli). Les deux sont désormais nommées partout (résumé, tableau 3, B6, synthèse, conclusion), avec l'intervalle par logement [93,1 ; 94,7]. « 208 variantes » (48 + 160, deux jeux de plans) est scindé. « 4 796 plans » devient « 4 796 corruptions de 300 plans ». Taux de rétention de 32,1 % (400 premiers) distingué de celui du corpus (22 %). ρ = 0,96 devient 0,95–0,96 (tableau 14). McNemar signalé comme indicatif (paires non indépendantes). | Publier les lignes brutes des 160 chronométrages de B9 (`reconcile.py` les classe `cannot_verify`). |
| 2 | Portée de « certifiée » | Titre : « Légalisation **géométrique** certifiée ». Paragraphe dédié dans l'introduction, tableau 2 (couvert / hors certificat), Proposition 5 (solidité des verdicts : « certifié » et « infaisable pour σ » sont prouvés, « refusé faute de trame » ne l'est pas), tolérance de recalage déclarée. | Décider si le titre garde « géométrique ». |
| 3 | Ordre relatif figé | Paragraphe « Coût de l'ordre fixé » (méthodologie), compromis validité / temps / déplacement (Q2), mise en garde sur B10 (plans perturbés de 0,30 m au plus, donc ordre presque toujours juste ; 40 plans ; temps non comparés à budget égal). | Recherche locale sur σ, comparaison à budget de calcul égal, borne théorique : non faits. |
| 4 | Partie IA peu convaincante | Contributions reformulées (les deux premières sont indépendantes de tout apprentissage ; la troisième est présentée comme évaluation négative). Nouvelle sous-section « Lecture d'ensemble et part de l'apprentissage » qui analyse les quatre résultats négatifs sans en retirer aucun. | — |
| 5 | Validation architecturale | Nouvelle section « Limites et menaces à la validité » (construction, interne, externe, physique, reproductibilité). Les affirmations sur l'aide à la décision sont ramenées à « verdicts vérifiables et explicables ». | Étude avec architectes ou bureaux d'études : **à conduire**, rien ne peut la remplacer. |
| 6 | Littérature | Trois sous-sections (optimisation de plans, certificats et vérification exacte, inférence après sélection), paragraphe de positionnement qui dit que chaque ingrédient est connu et que la nouveauté est l'assemblage, tableau 1. Dix-sept références ajoutées, prises dans `paper/references.bib`. | Vérifier chaque DOI (voir ci-dessous). |
| 7 | Comparaisons non équitables | B14 réécrit en trois niveaux (sortie brute, lecture directe, lecture arbitrée) plus un quatrième non mesuré (générateur + post-traitement d'origine), tableau 9, et mention explicite que le contour réel (et, pour Graph2Plan, positions et surfaces grossières) est fourni : ces taux ne classent pas les générateurs. | Mesurer le niveau 4, c'est une expérience. |

## Points à vérifier avant soumission

- **Références.** Aucun DOI n'a pu être revérifié ici (Crossref bloqué). Les références ajoutées viennent de
  `paper/references.bib`, dont 20 entrées portent un champ « non vérifié ». Parmi les 17 ajoutées, trois sont
  concernées : Bao et al. 2024 (volume et pages absents), Wu et al. 2019 (numéro d'article absent) et
  Michalek et al. 2002 (aucun DOI, les sources en donnent deux contradictoires).
- **Résumé.** Il dépasse 250 mots ; à raccourcir selon la revue.
- **B9, saturation du rayon.** Le manuscrit dit 34/48 (relance de `j9_review.md`), les tables publiées donnent
  36/48 ; c'est cohérent avec le dépôt, mais la phrase « publié : 36/48 » de `j9_review.md` mérite une note.
- **Numérotation.** Les tableaux ont été renumérotés (1 à 18) ; les renvois dans le texte ont suivi.
- **Mise en page.** Contrôlée à travers LibreOffice seulement (31 pages) ; à rouvrir dans Word.

## Note sur la note de 9/10

Ces corrections traitent la cohérence, la portée des affirmations, l'équité des comparaisons et le
positionnement. Elles ne remplacent ni l'audit des démonstrations par un tiers, ni la validation sur de vrais
projets, ni l'étude auprès de concepteurs : sans ces trois éléments, une revue de premier rang le demandera.

---

# Itération 2 : priorités 1 à 5 (version 8)

| Priorité | Fait | Reste |
|---|---|---|
| 1. Nouveauté vs FLOORIST | Le tableau 1 et le paragraphe de positionnement disent que la comparaison porte sur un **substitut** de FLOORIST (légalisation LP sans pavage), pas sur son code. | Implémenter ou obtenir FLOORIST et le comparer sur B1 et B6 ; je ne l'ai pas fait, et je n'ai pas pu lire l'article d'origine ici. |
| 2. Comparaison équitable des générateurs | Déjà structurée en niveaux (v7). | Impossible ici : pas de poids de générateurs, pas de torch, sorties HouseDiffusion non conservées. Il faut exécuter les trois générateurs sur les mêmes contours, avec leur post-traitement d'origine (niveau 4). |
| 3. Validation Radiance | Rien de nouveau : Radiance n'est pas installé, `github.com/NREL/Radiance` est hors du périmètre de la session, et **le pipeline de B11 et B13 n'est pas dans le dépôt**. | Verser dans le dépôt le générateur de maisons, les scripts, les étiquettes (143 200) et la configuration Radiance ; puis ajouter un contrôle contre des mesures ou un second outil. |
| 4. Robustesse statistique | Nouvelles analyses (`p67_robustness.py`) : B8 à 19,6 % passe de [16,9 ; 22,6] (Wilson) à [14,5 ; 24,8] par programme (effet de plan 1,95) ; B6 tiling [91,7 ; 94,0] par logement, effet de plan 2,46, écart avec legalize +57,0 points [+55,2 ; +58,7]. Holm remplace Bonferroni : Rayleigh 0,036, Friedman 0,06. | Sensibilité à α, à `w_min` et aux graines pour B4 et B9 ; analyse de puissance pour B9 (6 plans). |
| 5. Supplément de reproductibilité | `SUPPLEMENT_REPRODUCTIBILITE.fr.md` : état de chaque banc. Il révèle que B10, B11, B13, B15 ne sont pas reproductibles depuis le dépôt, et B4c, B15 introuvables ; la phrase du manuscrit qui affirmait le contraire est corrigée. | Fusionner la branche 6.5 (B10), publier les chronométrages de B9, étendre `reconcile.py`. |

---

# Itération 3 (version 9) : quatre problèmes bloquants et architecture de l'article

| Problème | Fait | Reste |
|---|---|---|
| 1. Reproductibilité | Branche 6.5 fusionnée et **exécutée** : B10 est reproductible (les chiffres de 40 plans sont retrouvés à l'identique). B15 recréé par `p68_decision_scenarios.py` (nouveau module `designer_simulation`, 3 tests). Les deux sont dans `make reproduce`. | B11 et B13 (Radiance) : le code et les étiquettes ne sont pas dans le dépôt ; B10b et B4c : script introuvable. |
| 2. Comparaison des générateurs | Rien de nouveau (poids et Radiance absents ici). La conclusion « supériorité sur les post-traitements natifs » reste explicitement non revendiquée. | Exécuter les trois générateurs avec leur post-traitement d'origine, à budget égal, sur les mêmes contours. |
| 3. Généralisation | B10 élargi à **200 plans** : archlux 190/200 [91,0 ; 97,3], grille 126, MILP 199/200, coût de l'ordre fixé +5,9 % [+0,115 ; +0,238 m]. Résultat honnête : l'écart de validité avec le MILP (95,0 % contre 99,5 %) était masqué à 40 plans. | B9 (6 plans reconstruits) et B2 (1 plan) restent petits ; B14 (320 contours). |
| 4. Constructibilité | La limite est écrite noir sur blanc (« aucune validation de constructibilité »). | Plans réels avec épaisseur des murs, circulation, structure : à conduire avec des architectes. |

**Architecture du manuscrit.** Suivant votre recommandation : contribution A (légalisation géométrique certifiée) au centre,
contribution B (éclairement : Frank-Wolfe, conforme, Radiance) explicitement exploratoire. Résumé, introduction, questions
(Q3 et Q4 « exploratoires »), conclusion et limites le disent, et l'article ne se présente plus comme une méthode complète
d'optimisation architecturale physique. Je n'ai pas déplacé B en annexe : c'est une option si la revue veut un article plus court.

Autre trouvaille : le tableau de B15 diffère de ±0,3 point du manuscrit d'origine (graine) ; la version 9 reprend le script.
