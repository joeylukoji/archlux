# Per-room scalarisation

**Code:** `light.scalarisation.Scalarisation`, `light.scalarisation.scalarise`,
`light.protocol.room_jacobian`, `light.objective.Daylight(..., scalarisation=...)`;
door checks in `validation.validate_scalarisation`. Measured in
[`results/p61_per_room.md`](https://github.com/joeylukoji/archlux/blob/main/results/p61_per_room.md)
(PLAN.md 6.1).

## Statement

A per-room surrogate returns one contribution \(c_i\) per room \(i = 1..n\), with
\(\sum_i c_i\) the plan value. With \(a_i = w_i h_i\) the room area, the **intensity** of a
room is its contribution per square metre, \(v_i = c_i / a_i\). Frank-Wolfe maximises one
of three explicit scalars:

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

\(\tau > 0\) (default \(0.05\)) is a temperature in the unit of the intensity, \(t\) a
threshold on the intensity (required for `share_above`). As \(\tau \to 0\),
\(S_{\text{soft\_min}} \to \min_i v_i\) and \(S_{\text{share\_above}}\) tends to the share of
rooms with \(v_i > t\).

## Gradients

With \(J = \partial c / \partial x\) the per-room Jacobian and
\(\partial a_i / \partial w_i = h_i\), \(\partial a_i / \partial h_i = w_i\):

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

and \(\nabla S_{\text{area\_mean}} = \left(\sum_i \nabla c_i - S \sum_i \nabla a_i\right) / \sum_i a_i\).
The two closed-form surrogates give \(J\) exactly: a room's value depends on its own four
fields only, so \(J\) is the plan gradient on a block diagonal
(`separable_room_jacobian`). Another per-room surrogate gets \(J\) by centred finite
differences of `evaluate_rooms` (`room_jacobian`, step \(10^{-6}\) m).

## Assumptions

- The surrogate returns per-room values whose sum is its plan value
  (`PerRoomSurrogate`; tested for both closed forms).
- **Why a smooth minimum.** \(\min_i v_i\) is not differentiable where two rooms tie, and its
  subgradient moves one room only; Frank-Wolfe needs a gradient everywhere. The
  log-sum-exp form is smooth, concave in \(v\), bounded as above, and its gradient is a
  convex combination of the room gradients (the softmax weights), so a tie spreads the
  push over the tied rooms instead of jumping between them.
- **Why a sigmoid.** A counted share is piecewise constant: its gradient is zero almost
  everywhere. The sigmoid keeps a signal for the rooms within a few \(\tau\) of \(t\) and
  none for rooms far above or below it.
- Frank-Wolfe's stopping tolerance is absolute (`tol=1e-4`): a scalar of a different
  scale stops at a different relative precision.

## What it does not change

The domain. A scalarisation changes the direction Frank-Wolfe follows, never the
polytope: every iterate stays a valid plan, with the regulatory minimum width
(property test `tests/properties/test_scalarisation_invariants.py`). No conformal margin
applies to a scalarised objective: \(\hat\sigma\) is calibrated on the plan value, so
`legalize` refuses `pessimistic=True` with `q_hat > 0`. The certificate's performance
bound stays centred on the plan prediction. Like any surrogate value, a scalarisation is a
direction, **not** a daylight measurement.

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

Pass either as `objective=` to `legalize`.

## Use cases

| Do | Do not |
|---|---|
| Say which aggregate of the rooms the optimiser serves | Report the scalar as an sDA |
| `soft_min` to protect the worst-lit room | Expect `area_mean` to differ from the plan value on a tiling: the total area is fixed |
| Set \(\tau\) to the scale of the intensities | Combine with a conformal margin |

## Measured (6.1)

On 40 HouseDiffusion plans × 8 azimuths with `min_width` 0.90 m (frozen design), the
share of variants with a room on `min_width` is 59.4 % under the plan-level surrogate,
59.4 % under `area_mean`, 14.4 % under `soft_min` and 41.9 % under `share_above` of a
per-room surrogate (exact McNemar, Holm p < 1e-5 for the last two). No scalarisation
removes the saturation entirely, so the preregistered criterion is not met: see
[`results/p61_per_room.md`](https://github.com/joeylukoji/archlux/blob/main/results/p61_per_room.md).

## Source

Boyd, S., & Vandenberghe, L. (2004). *Convex Optimization*. Cambridge University Press,
§3.1.5: log-sum-exp as a smooth bound on the maximum (here, on the minimum of \(-v\)).
Frank, M., & Wolfe, P. (1956) for the optimiser that consumes the gradient. See the
[bibliography](sources.md), no. 1 and 13.
