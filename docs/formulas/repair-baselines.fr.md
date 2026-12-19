# Baselines de réparation et métriques de ressemblance

**Code :** `bench.grid_snap`, `bench.milp_repair`, `bench.fixed_order`,
`bench.resemblance`, `bench.repair_study`, `bench.repair_report`, `data.guillotine`.
**Résultats :** `results/p65_repair_baselines.md` (PLAN.md 6.5).

## Énoncé

archlux répare un plan dans **une seule cellule** de l'espace des plans : l'ordre relatif
lu sur le plan proposé. Pour un plan proposé \(\hat x\) (les \(x, y, w, h\) de chaque
pièce) et cet ordre \(\sigma\), il rend

\[
x^{\sigma} = \arg\min_{x \in P_\sigma} \lVert x - \hat x \rVert_1 ,
\]

où \(P_\sigma\) est le polytope des [séparations linéaires](separated-polytope.md), avec la
[trame de pavage](tiling.md) et les [coupes d'aire](area-cuts.md). La réparation
**globale** laisse chaque paire choisir son côté :

\[
x^{\star} = \arg\min_{x \in \bigcup_\sigma P_\sigma} \lVert x - \hat x \rVert_1 ,
\qquad
\text{coût de l'ordre fixé} = \lVert x^{\sigma} - \hat x \rVert_1 - \lVert x^{\star} - \hat x \rVert_1 \ge 0 .
\]

Deux baselines encadrent archlux : un **accrochage à la grille** glouton (sans solveur) et
un **MILP** sur toutes les disjonctions, qui estime \(x^\star\).

### MILP sur toutes les disjonctions de paires

Pour chaque pièce \(i\), des coordonnées entières en millimètres : début \(x_i\), fin
\(e_i\), \(y_i\), \(f_i\), dimensions \(w_i = e_i - x_i\), \(h_i = f_i - y_i\). Pour chaque
paire \(i < j\), quatre booléens \(\ell, r, b, a\) :

\[
\ell \Rightarrow e_i \le x_j,\quad r \Rightarrow e_j \le x_i,\quad
b \Rightarrow f_i \le y_j,\quad a \Rightarrow f_j \le y_i,\qquad
\ell \lor r \lor b \lor a .
\]

C'est la disjonction big-M \(e_i \le x_j + M(1-\ell)\) écrite avec les littéraux
d'activation de CP-SAT, sans \(M\) à régler. Un mur porteur reçoit le même choix à quatre
branches avec chaque pièce (la pièce peut passer de l'autre côté, contrairement à archlux
qui garde le côté lu). Largeur minimale \(w_i, h_i \ge w_{\min}\) ; aire minimale
\(p_i = w_i h_i \ge a_{\min} - 10^{-2}\,\mathrm{m}^2\) ; pavage d'un contour rectangulaire
\(O\) :

\[
\sum_i p_i = |O| ,
\]

ce qui, sans chevauchement et avec toutes les pièces dans \(O\), est un pavage exact.
Objectif : \(\sum_i |x_i - \hat x_i| + |y_i - \hat y_i| + |w_i - \hat w_i| + |h_i - \hat h_i|\).

Chaque axe prend ses valeurs dans un ensemble fini : une grille de 0,10 m, les extrémités du
contour, les lignes des murs et chaque arête du plan proposé et du point de départ (la
réparation d'archlux). Chaque entier se décode en le flottant exact dont il vient : une
arête tombe exactement sur un mur. Comme les coordonnées d'archlux sont dans le domaine,
l'optimum du MILP n'est jamais pire que celui d'archlux.

### Polissage dans l'ordre du MILP

Les coordonnées du MILP vivent sur une grille. `legalize_in_order` résout à nouveau le PL
L1 d'archlux dans l'ordre choisi par le MILP (ordre et trame lus sur le plan du MILP,
déplacement toujours mesuré depuis \(\hat x\)), ce qui donne l'optimum continu exact de
cette cellule. La baseline rend le meilleur plan valide des deux. Le comparer à archlux,
c'est l'ablation *ordre heuristique contre ordre MILP* : même PL, seul l'ordre change.

### Accrochage à la grille

Accrocher chaque arête à une grille de 0,10 m (une ligne de mur porteur à moins d'un
demi-pas l'emporte), couper une pièce traversée par un mur du côté le plus grand, supprimer
chaque chevauchement en déplaçant l'arête de la plus petite pièce qui perd le moins d'aire
(les plus grandes d'abord ; rétrécir ne crée jamais de chevauchement, une passe suffit),
puis pousser chaque arête vers l'extérieur jusqu'à une pièce, un mur ou le contour. Aucune
aire ni largeur minimale n'est imposée.

### Ressemblance

Mesurée contre le plan proposé (ce que voit une méthode) et, pour les entrées
synthétiques, contre le plan source propre (l'intention que le défaut cachait). Les pièces
s'apparient par identifiant.

\[
\mathrm{IoU}_i = \frac{|R_i \cap \hat R_i|}{|R_i \cup \hat R_i|},\qquad
J = \frac{|E \cap \hat E|}{|E \cup \hat E|},\qquad
d_i = \max(|\Delta x_i|, |\Delta y_i|, |\Delta w_i|, |\Delta h_i|) .
\]

\(E\) est le graphe d'adjacence : une arête quand deux pièces sont à moins de 0,05 m sur un
axe et partagent au moins 0,30 m sur l'autre, ou se chevauchent. Une pièce perdue a une IoU
nulle. Le programme est préservé quand chaque pièce survit avec son type et deux côtés d'au
moins 0,50 m. Rapportés : IoU moyenne et minimale, \(J\), \(d_i\) moyen et maximal, et la
somme L1 (l'objectif que les deux solveurs minimisent).

## Hypothèses

- Rectangles alignés, contour rectangulaire, murs alignés ; pas de pièces fusionnées.
- `optimal` veut dire optimal **sur le domaine discrétisé**. La borne inférieure de CP-SAT
  vaut pour ce domaine, pas pour le problème continu : \(x^\star\) peut passer sous elle
  de l'erreur de discrétisation. Le polissage supprime cette erreur dans la cellule
  choisie seulement.
- La recherche tourne sur une limite de temps **déterministe** (unités de travail de
  CP-SAT, workers entrelacés) : les lignes sont reproductibles ; un cas qui atteint la
  limite est rapporté `feasible` avec son écart, jamais comme optimal.
- Entrées synthétiques (plans 2 × 2 corrompus à 0,25 m ; plans en guillotine de 4 à 8
  pièces bruités de 0,30 m). Les plans générés (HouseDiffusion, DiffPlanner) ne sont pas
  dans le dépôt : leur régime (des dizaines de cellules, des pièces sans ligne commune)
  n'est pas couvert.

## Dérivation

Tout plan valide est dans un \(P_\sigma\) : choisir, pour chaque paire, un axe sur lequel
les deux pièces sont séparées. Donc \(\bigcup_\sigma P_\sigma\) est l'ensemble des plans
valides (aires, largeurs, murs et pavage donnés) et \(x^\star\) la meilleure réparation
valide. archlux fixe un \(\sigma\), d'où
\(\lVert x^\sigma - \hat x\rVert_1 \ge \lVert x^\star - \hat x\rVert_1\) dès que les deux
existent. Le MILP encode \(\bigcup_\sigma\) avec un booléen par côté et par paire (le modèle
disjonctif classique du placement de rectangles, Meller, Chen & Sherali 2007) : son optimum
sur le domaine discrétisé majore \(\lVert x^\star - \hat x\rVert_1\) à la discrétisation
près ; le polissage le rend exact dans la cellule choisie.

## Code

```python
from archlux.bench.milp_repair import solve_milp
from archlux.bench.resemblance import resemblance
from archlux.types import Context, Orientation, Plan, Regulation, Room, Structure

outline = ((0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0))
plan = Plan(
    rooms=(
        Room(id="a", type="living_room", x=0.0, y=0.0, w=3.4, h=4.0),
        Room(id="b", type="bedroom", x=3.2, y=0.0, w=2.8, h=4.0),
    ),
    outline=outline,
)
ctx = Context(Structure(()), Orientation(0.0), Regulation((), 1.0), outline=outline)
solution = solve_milp(plan, ctx, time_limit=5.0)
assert solution.status == "optimal" and abs(solution.objective_m - 0.2) < 1e-9
assert solution.plan is not None
assert resemblance(solution.plan, plan).program_kept
```

`experiments/p65_repair_baselines.py` lance l'étude entière
(`bench.repair_study.run_repair_study`).

## Cas d'usage

- **Prix de l'ordre fixé** : la différence appariée archlux − MILP, sur les cas que les
  deux réparent ; et les cas que le MILP répare quand archlux refuse (un autre ordre
  existait).
- **Pas** une affirmation sur l'optimum global continu quand le MILP atteint sa limite :
  lire la colonne d'écart.
- **Pas** une note de qualité du plan : ressembler à une entrée fautive récompense le fait
  de garder ses défauts ; les colonnes « source » disent combien de l'intention revient.

## Mesures (B10)

Plans en guillotine de 4 à 8 pièces, coordonnées perturbées de 0,30 m au plus, graine 17, limite de 5 s pour
le MILP (`make reproduce` ; lignes brutes dans `results/p65_repair_baselines_raw.csv`, grande série dans
`results/p65_large/`) :

| plans | archlux | arrondi sur grille | MILP (ordre libre) | coût de l'ordre fixé (L1) |
|--:|--:|--:|--:|--:|
| 40 | 39 (97,5 %) | 27 (67,5 %) | 40 | +0,200 m [0,072 ; 0,359], +6,7 % |
| 200 | 190 (95,0 %) [91,0 ; 97,3] | 126 (63,0 %) | 199 (99,5 %) | +0,173 m [0,115 ; 0,238], +5,9 % |

La grande série montre ce que 40 plans masquaient : archlux est valide sur 95,0 % des plans contre 99,5 %
pour le MILP, valide dans 9 cas où archlux ne l'est pas. L'ordre fixé coûte de la validité, pas seulement du
déplacement. Non mesuré : le temps à budget de calcul égal, et des entrées générées (non perturbées).

## Source

- Meller, R. D., Chen, W., Sherali, H. D. (2007). Applying the sequence-pair
  representation to optimal facility layout designs. *Operations Research Letters* 35(5),
  651–659. DOI 10.1016/j.orl.2006.10.007 (modèle disjonctif de non-chevauchement).
- Perron, L., Didier, F. *CP-SAT*, OR-Tools 9 (Google), `NoOverlap2D` et littéraux
  d'activation.
