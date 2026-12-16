# Plans réalistes : avant et après correction par archlux

Dix plans de maison tirés du banc `defect_bench.py` (60 plans dessinés comme la
plaquette d'un constructeur français), plus un plan témoin sans défaut. Pour chacun :

- **la figure avant / après** : à gauche le plan **non corrigé**, tel qu'archlux le
  reçoit (une image, lue pixel par pixel : murs, portes, fenêtres, libellés) ; à
  droite le plan **corrigé** et certifié par archlux, redessiné dans le même style,
  portes et fenêtres replacées sur les nouveaux murs ;
- **la superposition** : le plan corrigé posé sur le plan dessiné (pointillés noirs).
  En vert les pièces qu'archlux n'a pas touchées, en orange celles qu'il a modifiées ;
- **le tableau des corrections** : chaque pièce dont la surface a changé.

Les surfaces des tableaux sont des **surfaces à l'axe des murs** (celles sur lesquelles
porte le minimum réglementaire du banc) ; les « S … m2 » imprimés sur les plans sont
des surfaces nettes, intérieures aux murs, donc plus petites.

Minimums appliqués (`french_house_regulation()`) : chambre 9 m², bureau 6 m², salle
de bains 3 m², WC 1 m², garage 12 m².

## Ce que montrent ces exemples

| # | Plan | Défaut(s) injecté(s) | Pièces sous le minimum (avant → après) | Pièces modifiées / laissées | IoU emprise |
|--:|---|---|:-:|:-:|--:|
| 1 | `user_01_bedroom` | chambre trop petite | 1 → 0 | 2 / 9 | 0,998 |
| 2 | `rectangle_03_garage` | garage trop petit | 1 → 0 | 3 / 7 | 0,998 |
| 3 | `l_shape_01_bathroom` | salle de bains trop petite | 1 → 0 | 5 / 2 | 0,999 |
| 4 | `suite_02_bedroom+bathroom` | chambre **et** salle de bains | 2 → 0 | 8 / 3 | 0,998 |
| 5 | `small_02_bedroom` | chambre trop petite | **2** → 0 | 9 / 0 | 0,999 |
| 6 | `garage_front_04_bedroom` | chambre trop petite | 1 → 0 | 2 / 7 | 0,997 |
| 7 | `office_01_bathroom+office` | salle de bains **et** bureau | 2 → 0 | 4 / 7 | 0,999 |
| 8 | `compact_04_bedroom` | chambre trop petite | **2** → 0 | 3 / 4 | 0,999 |
| 9 | `user_07_bathroom+wc` | salle de bains **et** WC | 2 → 0 | 4 / 7 | 0,998 |
| 10 | `rectangle_05_garage` | garage trop petit | 1 → 0 | 10 / 0 | 0,998 |
| témoin | `office_02_clean` | aucun | 0 → 0 | 0 / 11 | 0,998 |

Sur les 11 plans : toutes les pièces retrouvées, toutes les portes et fenêtres lues
puis replacées, 11/11 certifiés géométriquement valides, aucune pièce laissée sous son
minimum. L'IoU d'emprise (recouvrement entre la maison corrigée et la maison dessinée)
reste au-dessus de 0,996 : la correction ne déplace jamais la maison, seulement des
cloisons.

---

## 1. `user_01_bedroom` : chambre de 8,24 m² (modèle de la maison de l'utilisateur)

Le cas le plus simple : une seule cloison bouge. La chambre 2 prend 0,76 m² à sa
voisine, la chambre 1, qui reste largement au-dessus du minimum.

![user_01_bedroom avant/après](results/examples/d_user_01_bedroom.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Chambre 1 | 18,82 m² | 18,12 m² |
| **Chambre 2** | **8,24 m²** | **9,00 m²** (minimum 9) |

![user_01_bedroom superposition](results/examples/o_user_01_bedroom.webp)

9 pièces laissées en place (IoU moyen 0,990), 2 modifiées (IoU 0,936).

## 2. `rectangle_03_garage` : garage de 10,71 m²

Le garage doit gagner 1,29 m². archlux le prend sur deux voisines, le séjour et la
buanderie, plutôt que d'amputer une seule pièce.

![rectangle_03_garage avant/après](results/examples/d_rectangle_03_garage.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Cuisine / Salon / Séjour | 52,17 m² | 51,67 m² |
| Buanderie | 12,60 m² | 11,82 m² |
| **Garage** | **10,71 m²** | **12,00 m²** (minimum 12) |

![rectangle_03_garage superposition](results/examples/o_rectangle_03_garage.webp)

## 3. `l_shape_01_bathroom` : salle de bains de 2,78 m² dans une maison en L

Maison en L avec terrasse couverte dans l'angle (la terrasse reste hors du pavage).
Pour donner 0,22 m² à la salle de bains, la correction se propage le long du
dégagement : WC, chambres 1 et 2 bougent de quelques centimètres.

![l_shape_01_bathroom avant/après](results/examples/d_l_shape_01_bathroom.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Dgt | 17,51 m² | 17,61 m² |
| **SDB** | **2,78 m²** | **3,00 m²** (minimum 3) |
| WC | 7,92 m² | 8,23 m² |
| Chambre 1 | 13,15 m² | 12,82 m² |
| Chambre 2 | 12,45 m² | 12,13 m² |

![l_shape_01_bathroom superposition](results/examples/o_l_shape_01_bathroom.webp)

## 4. `suite_02_bedroom+bathroom` : deux défauts à la fois

Une maison avec suite parentale, où la chambre 3 et la salle de bains sont toutes les
deux trop petites. Les deux sont corrigées dans la même résolution ; le dégagement,
la plus grande pièce de service, cède l'essentiel (0,85 m²).

![suite_02_bedroom+bathroom avant/après](results/examples/d_suite_02_bedroom_bathroom.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| **SDB** | **2,67 m²** | **3,00 m²** (minimum 3) |
| Chambre 2 | 12,95 m² | 12,65 m² |
| Dgt | 24,28 m² | 23,43 m² |
| Dressing | 3,23 m² | 3,37 m² |
| SDE | 5,79 m² | 5,66 m² |
| **Chambre 3** | **8,24 m²** | **9,00 m²** (minimum 9) |
| Suite parentale | 20,17 m² | 20,25 m² |

![suite_02_bedroom+bathroom superposition](results/examples/o_suite_02_bedroom_bathroom.webp)

## 5. `small_02_bedroom` : un défaut injecté, deux trouvés

Le défaut injecté est la chambre 3 (8,23 m²). Mais à la lecture, archlux trouve aussi
la chambre 1 sous le minimum (8,33 m²) : sur ce petit modèle, le générateur l'avait
déjà dessinée trop juste. Les deux sont remises à 9 m², et comme la maison est
compacte, les neuf pièces bougent un peu.

![small_02_bedroom avant/après](results/examples/d_small_02_bedroom.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Cuisine / Salon / Séjour | 47,99 m² | 47,81 m² |
| **Chambre 1** | **8,33 m²** | **9,00 m²** (minimum 9) |
| Dgt | 9,36 m² | 8,62 m² |
| Chambre 2 | 10,37 m² | 11,12 m² |
| Entrée | 6,40 m² | 5,63 m² |
| Cellier | 2,58 m² | 2,31 m² |
| WC | 2,55 m² | 2,25 m² |
| SDB | 7,28 m² | 7,36 m² |
| **Chambre 3** | **8,23 m²** | **9,00 m²** (minimum 9) |

![small_02_bedroom superposition](results/examples/o_small_02_bedroom.webp)

## 6. `garage_front_04_bedroom` : maison à garage en façade

Le garage en façade n'est pas concerné. La chambre 3 prend 0,74 m² à la chambre 1 ;
rien d'autre ne bouge.

![garage_front_04_bedroom avant/après](results/examples/d_garage_front_04_bedroom.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Chambre 1 | 17,00 m² | 16,32 m² |
| **Chambre 3** | **8,26 m²** | **9,00 m²** (minimum 9) |

![garage_front_04_bedroom superposition](results/examples/o_garage_front_04_bedroom.webp)

## 7. `office_01_bathroom+office` : bureau et salle de bains

Deux pièces de nature différente sous leur minimum (bureau 6 m², salle de bains
3 m²). Le grand séjour et l'entrée absorbent la différence.

![office_01_bathroom+office avant/après](results/examples/d_office_01_bathroom_office.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Cuisine / Salon / Séjour | 67,03 m² | 66,28 m² |
| **Bureau** | **5,30 m²** | **6,00 m²** (minimum 6) |
| **SDB** | **2,57 m²** | **3,00 m²** (minimum 3) |
| Entrée | 16,53 m² | 16,17 m² |

![office_01_bathroom+office superposition](results/examples/o_office_01_bathroom_office.webp)

## 8. `compact_04_bedroom` : deux chambres trop petites côte à côte

Comme l'exemple 5, la lecture trouve une chambre de plus que le défaut injecté. Les
deux chambres partagent le même dégagement : c'est lui qui cède 1,53 m².

![compact_04_bedroom avant/après](results/examples/d_compact_04_bedroom.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Dgt | 13,60 m² | 12,07 m² |
| **Chambre 1** | **8,26 m²** | **9,00 m²** (minimum 9) |
| **Chambre 2** | **8,22 m²** | **9,00 m²** (minimum 9) |

![compact_04_bedroom superposition](results/examples/o_compact_04_bedroom.webp)

## 9. `user_07_bathroom+wc` : salle de bains et WC

Les deux pièces d'eau sont trop petites. La gaine technique (le carré barré d'une
croix) est lue comme une pièce à part et n'est pas touchée.

![user_07_bathroom+wc avant/après](results/examples/d_user_07_bathroom_wc.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| **SDB** | **2,61 m²** | **3,00 m²** (minimum 3) |
| Dgt | 7,95 m² | 7,73 m² |
| Chambre 3 | 15,70 m² | 15,37 m² |
| **WC** | **0,84 m²** | **1,00 m²** (minimum 1) |

![user_07_bathroom+wc superposition](results/examples/o_user_07_bathroom_wc.webp)

## 10. `rectangle_05_garage` : le cas le plus coûteux

Un seul défaut (garage à 11,10 m²), mais le garage est enclavé : pour qu'il gagne
0,90 m² en gardant toutes les pièces rectangulaires et alignées, archlux fait glisser
une file entière de cloisons. Les dix pièces bougent, chacune de peu (IoU moyen 0,907
avec la pièce dessinée), et l'emprise reste identique (0,998).

![rectangle_05_garage avant/après](results/examples/d_rectangle_05_garage.webp)

| Pièce | Avant | Après |
|---|--:|--:|
| Chambre 1 | 10,62 m² | 9,94 m² |
| Dgt | 8,77 m² | 7,18 m² |
| Cuisine / Salon / Séjour | 50,14 m² | 49,78 m² |
| Buanderie | 8,42 m² | 7,89 m² |
| Chambre 3 | 17,08 m² | 17,76 m² |
| WC | 2,44 m² | 3,12 m² |
| Dressing | 3,76 m² | 4,11 m² |
| **Garage** | **11,10 m²** | **12,00 m²** (minimum 12) |
| SDB | 8,29 m² | 8,85 m² |

![rectangle_05_garage superposition](results/examples/o_rectangle_05_garage.webp)

## Témoin : `office_02_clean`, un plan déjà conforme

Aucun défaut : archlux lit le plan, le certifie et le rend tel quel. Aucune pièce
modifiée, onze laissées en place. C'est la vérification qu'archlux ne « corrige » pas
un plan qui n'en a pas besoin.

![office_02_clean avant/après](results/examples/d_office_02_clean.webp)

![office_02_clean superposition](results/examples/o_office_02_clean.webp)

---

## Reproduire

```bash
python lab/archlux_by_models/defect_bench.py
python lab/archlux_by_models/overlay_bench.py
python lab/archlux_by_models/summary.py
```

Les 60 plans, leurs figures SVG d'origine et les chiffres complets sont dans
`results/defects.md` et `results/overlay.md` ; la méthode dans `REPORT.md` §7. Les
images de ce document sont ces SVG rendus en WebP (Chromium, puis 1 800 px de large
pour l'avant/après et 1 100 px pour la superposition).
