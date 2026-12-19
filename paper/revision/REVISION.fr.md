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
