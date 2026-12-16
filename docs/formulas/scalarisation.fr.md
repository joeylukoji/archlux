# Scalarisation par pièce

**Code :** `light.scalarisation.Scalarisation`, `light.scalarisation.scalarise`,
`light.protocol.room_jacobian`, `light.objective.Daylight(..., scalarisation=...)` ;
contrôles à l'entrée dans `validation.validate_scalarisation`. Mesuré dans
[`results/p61_per_room.md`](https://github.com/joeylukoji/archlux/blob/main/results/p61_per_room.md)
(PLAN.md 6.1).

## Énoncé

Un substitut par pièce renvoie une contribution \(c_i\) par pièce \(i = 1..n\), dont la
somme \(\sum_i c_i\) est la valeur du plan. Avec \(a_i = w_i h_i\) l'aire de la pièce,
l'**intensité** d'une pièce est sa contribution par mètre carré, \(v_i = c_i / a_i\).
Frank-Wolfe maximise l'un de trois scalaires explicites :

\[
S_{\text{area\_mean}} = \frac{\sum_i a_i v_i}{\sum_i a_i} = \frac{\sum_i c_i}{\sum_i a_i},
\]

\[
S_{\text{soft\_min}} = -\tau \log \sum_i e^{-v_i/\tau},
\qquad
\min_i v_i - \tau \log n \;\le\; S_{\text{soft\_min}} \;\le\; \min_i v_i,
\]

\[
S_{\text{share\_above}} = \frac{1}{n} \sum_i \sigma\!\left(\frac{v_i - t}{\tau}\right),
\qquad \sigma(z) = \frac{1}{1 + e^{-z}} .
\]

\(\tau > 0\) (défaut \(0.05\)) est une température dans l'unité de l'intensité, \(t\) un
seuil sur l'intensité (obligatoire pour `share_above`). Quand \(\tau \to 0\),
\(S_{\text{soft\_min}} \to \min_i v_i\) et \(S_{\text{share\_above}}\) tend vers la part des
pièces telles que \(v_i > t\).

## Gradients

Avec \(J = \partial c / \partial x\) la jacobienne par pièce et
\(\partial a_i / \partial w_i = h_i\), \(\partial a_i / \partial h_i = w_i\) :

\[
\nabla v_i = \frac{\nabla c_i - v_i \nabla a_i}{a_i},
\qquad
\nabla S = \sum_i \frac{\partial S}{\partial v_i} \nabla v_i ,
\]

\[
\frac{\partial S_{\text{soft\_min}}}{\partial v_i} = \frac{e^{-v_i/\tau}}{\sum_j e^{-v_j/\tau}},
\qquad
\frac{\partial S_{\text{share\_above}}}{\partial v_i} = \frac{\sigma_i (1 - \sigma_i)}{n \tau},
\]

et \(\nabla S_{\text{area\_mean}} = \left(\sum_i \nabla c_i - S \sum_i \nabla a_i\right) / \sum_i a_i\).
Les deux substituts en forme close donnent \(J\) exactement : la valeur d'une pièce ne
dépend que de ses quatre champs, donc \(J\) est le gradient du plan disposé en blocs
diagonaux (`separable_room_jacobian`). Un autre substitut par pièce obtient \(J\) par
différences finies centrées de `evaluate_rooms` (`room_jacobian`, pas \(10^{-6}\) m).

## Hypothèses

- Le substitut renvoie des valeurs par pièce dont la somme est sa valeur de plan
  (`PerRoomSurrogate` ; testé pour les deux formes closes).
- **Pourquoi un minimum lissé.** \(\min_i v_i\) n'est pas dérivable là où deux pièces sont
  à égalité, et son sous-gradient ne déplace qu'une pièce ; Frank-Wolfe a besoin d'un
  gradient partout. La forme log-somme-exp est lisse, concave en \(v\), bornée comme
  ci-dessus, et son gradient est une combinaison convexe des gradients des pièces (les
  poids softmax) : une égalité répartit la poussée sur les pièces concernées au lieu de
  sauter de l'une à l'autre.
- **Pourquoi une sigmoïde.** Une part comptée est constante par morceaux : son gradient est
  nul presque partout. La sigmoïde garde un signal pour les pièces à quelques \(\tau\) de
  \(t\), aucun pour celles très au-dessus ou au-dessous.
- La tolérance d'arrêt de Frank-Wolfe est absolue (`tol=1e-4`) : un scalaire d'une autre
  échelle s'arrête à une autre précision relative.

## Ce qu'elle ne change pas

Le domaine. Une scalarisation change la direction que suit Frank-Wolfe, jamais le
polytope : chaque itéré reste un plan valide, à la largeur minimale réglementaire (test
de propriété `tests/properties/test_scalarisation_invariants.py`). Aucune marge conforme
ne s'applique à un objectif scalarisé : \(\hat\sigma\) est calibré sur la valeur du plan,
donc `legalize` refuse `pessimistic=True` avec `q_hat > 0`. La borne de performance du
certificat reste centrée sur la prédiction du plan. Comme toute valeur de substitut, une
scalarisation est une direction, **pas** une mesure d'éclairement.

## Code

```python
from archlux.light import AnalyticSurrogate, Daylight, Scalarisation

worst_room = Daylight(AnalyticSurrogate(), q_hat=0.0, pessimistic=False, scalarisation="soft_min")
lit_rooms = Daylight(
    AnalyticSurrogate(),
    q_hat=0.0,
    pessimistic=False,
    scalarisation=Scalarisation("share_above", temperature=0.05, threshold=0.6),
)
```


À passer en `objective=` à `legalize`.

## Cas d'usage

| Faire | Ne pas faire |
|---|---|
| Dire quel agrégat des pièces l'optimiseur sert | Présenter le scalaire comme un sDA |
| `soft_min` pour protéger la pièce la moins éclairée | Attendre de `area_mean` autre chose que la valeur du plan sur un pavage : l'aire totale est fixe |
| Régler \(\tau\) à l'échelle des intensités | Le combiner avec une marge conforme |

## Mesuré (6.1)

Sur 40 plans HouseDiffusion × 8 azimuts avec `min_width` 0,90 m (protocole figé), la
part des variantes ayant une pièce à `min_width` vaut 59,4 % avec le substitut au niveau
du plan, 59,4 % avec `area_mean`, 14,4 % avec `soft_min` et 41,9 % avec `share_above`
d'un substitut par pièce (McNemar exact, Holm p < 1e-5 pour les deux derniers). Aucune
scalarisation ne supprime entièrement la saturation : le critère pré-enregistré n'est pas
atteint, voir
[`results/p61_per_room.md`](https://github.com/joeylukoji/archlux/blob/main/results/p61_per_room.md).

## Source

Boyd, S., & Vandenberghe, L. (2004). *Convex Optimization*. Cambridge University Press,
§3.1.5 : log-somme-exp comme borne lisse du maximum (ici, du minimum de \(-v\)).
Frank, M., & Wolfe, P. (1956) pour l'optimiseur qui consomme le gradient. Voir la
[bibliographie](sources.md), n° 1 et 13.
