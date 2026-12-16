# Repair baselines and resemblance metrics

**Code:** `bench.grid_snap`, `bench.milp_repair`, `bench.fixed_order`,
`bench.resemblance`, `bench.repair_study`, `bench.repair_report`, `data.guillotine`.
**Results:** `results/p65_repair_baselines.md` (PLAN.md 6.5).

## Statement

archlux repairs a plan inside **one cell** of the space of plans: the relative order read
from the proposed plan. For a proposed plan \(\hat x\) (the \(x, y, w, h\) of every room)
and that order \(\sigma\), it returns

\[
x^{\sigma} = \arg\min_{x \in P_\sigma} \lVert x - \hat x \rVert_1 ,
\]

where \(P_\sigma\) is the polytope of [linear separations](separated-polytope.md),
with the [tiling grid](tiling.md) and the [area cuts](area-cuts.md). The **global**
repair lets every pair choose its side:

\[
x^{\star} = \arg\min_{x \in \bigcup_\sigma P_\sigma} \lVert x - \hat x \rVert_1 ,
\qquad
\text{cost of the fixed order} = \lVert x^{\sigma} - \hat x \rVert_1 - \lVert x^{\star} - \hat x \rVert_1 \ge 0 .
\]

Two baselines bracket archlux: a greedy **grid snap** (no solver) and a **MILP** over all
disjunctions, which estimates \(x^\star\).

### MILP over all pairwise disjunctions

For every room \(i\), integer millimetre coordinates: start \(x_i\), end \(e_i\),
\(y_i\), \(f_i\), sizes \(w_i = e_i - x_i\), \(h_i = f_i - y_i\). For every pair
\(i < j\), four Booleans \(\ell, r, b, a\):

\[
\ell \Rightarrow e_i \le x_j,\quad r \Rightarrow e_j \le x_i,\quad
b \Rightarrow f_i \le y_j,\quad a \Rightarrow f_j \le y_i,\qquad
\ell \lor r \lor b \lor a .
\]

This is the big-M disjunction \(e_i \le x_j + M(1-\ell)\) written as CP-SAT enforcement
literals, with no \(M\) to tune. A load-bearing wall segment gets the same four-way
choice with each room (the room may sit on either side, unlike archlux, which keeps the
side it read). Minimum width \(w_i, h_i \ge w_{\min}\); minimum area
\(p_i = w_i h_i \ge a_{\min} - 10^{-2}\,\mathrm{m}^2\); tiling of a rectangular outline
\(O\):

\[
\sum_i p_i = |O| ,
\]

which, with no overlap and every room inside \(O\), is an exact tiling. Objective:
\(\sum_i |x_i - \hat x_i| + |y_i - \hat y_i| + |w_i - \hat w_i| + |h_i - \hat h_i|\).

Each axis takes its values in a finite set: a grid of 0.10 m, the outline's ends, the wall
lines and every edge of the proposed plan and of the warm start (archlux's own repair).
Each integer decodes to the exact float it came from, so a room edge lands exactly on a
wall. Because archlux's coordinates are in the domain, the MILP optimum is never worse
than archlux's.

### Polish in the MILP's order

The MILP's coordinates live on a grid. `legalize_in_order` re-solves archlux's own L1 LP
in the order the MILP chose (the order and tiling grid are read from the MILP plan, the
displacement still from \(\hat x\)), which gives the exact continuous optimum of that
cell. The baseline reports the better valid plan of the two. Comparing it with archlux is
the ablation *heuristic order against MILP order*: same LP, only the order differs.

### Grid snap

Snap every edge to a 0.10 m grid (a load-bearing wall line within half a step wins), cut a
room crossed by a wall to its larger side, remove each overlap by moving the edge of the
smaller room that loses the least area (larger rooms first; shrinking never creates an
overlap, so one pass suffices), then grow every edge outwards until it meets a room, a
wall or the outline. No minimum area or width is enforced.

### Resemblance

Measured against the proposed plan (what a method sees) and, for synthetic inputs,
against the clean source plan (the intent the fault hid). Rooms match by identifier.

\[
\mathrm{IoU}_i = \frac{|R_i \cap \hat R_i|}{|R_i \cup \hat R_i|},\qquad
J = \frac{|E \cap \hat E|}{|E \cup \hat E|},\qquad
d_i = \max(|\Delta x_i|, |\Delta y_i|, |\Delta w_i|, |\Delta h_i|) .
\]

\(E\) is the adjacency graph: an edge when two rooms are within 0.05 m on one axis and
share at least 0.30 m on the other, or overlap. A dropped room has IoU 0. The program is
kept when every room survives with its type and both sides at least 0.50 m. Reported: mean
and minimum IoU, \(J\), mean and maximum \(d_i\), and the L1 sum (the objective both
solvers minimize).

## Assumptions

- Axis-aligned rectangles, rectangular outline, axis-aligned walls; no fused rooms.
- `optimal` is optimality **on the discretized domain**. The CP-SAT lower bound is a
  bound on that domain, not on the continuous problem: \(x^\star\) can lie below it by
  the discretization error. The polish removes the error inside the chosen cell only.
- The search runs on a **deterministic** time limit (CP-SAT work units, interleaved
  workers), so the rows are reproducible; a case that times out is reported as
  `feasible` with its gap, never as optimal.
- Inputs are synthetic (2 × 2 plans corrupted at 0.25 m; guillotine plans of 4 to 8 rooms
  jittered by 0.30 m). Generated plans (HouseDiffusion, DiffPlanner) are not in the
  repository: their regime (dozens of grid cells, rooms sharing no line) is not covered.

## Derivation

Every valid plan lies in some \(P_\sigma\): pick, for each pair, one axis on which the two
rooms are separated. So \(\bigcup_\sigma P_\sigma\) is the set of valid plans (given
areas, widths, walls and tiling) and \(x^\star\) is the best valid repair. archlux fixes
one \(\sigma\), hence \(\lVert x^\sigma - \hat x\rVert_1 \ge \lVert x^\star - \hat x\rVert_1\)
whenever both exist. The MILP encodes \(\bigcup_\sigma\) with one Boolean per side and
pair (the standard disjunctive model of rectangle packing, Meller, Chen & Sherali 2007),
so its optimum on the discretized domain upper-bounds \(\lVert x^\star - \hat x\rVert_1\)
up to the discretization; the polish makes it exact within the chosen cell.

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

`experiments/p65_repair_baselines.py` runs the whole study
(`bench.repair_study.run_repair_study`).

## Use cases

- **Price of the fixed order**: the paired difference archlux − MILP, on cases both
  repair; and the cases the MILP repairs while archlux refuses (another order existed).
- **Not** a claim about the continuous global optimum when the MILP times out: read the
  gap column.
- **Not** a plan-quality score: resemblance to a faulty input rewards keeping its faults;
  the source columns say how much of the intent came back.

## Measured (6.5)

Synthetic inputs only (90 2 × 2 plans of milestone 2, 40 guillotine plans of 4 to 8
rooms with a load-bearing wall), main configuration `tiling=True`, `repair_budget=4`,
MILP time limit 5 (deterministic units). Every output judged by `verify_exactly` and
`validate_plan`; Wilson 95 % intervals (one case per plan).

- **2 × 2 plans**: archlux, grid snapping and the MILP all repair 90/90, and archlux
  reaches the MILP optimum on every case (cost of the fixed order 0.000 m).
- **Guillotine plans**: valid 39/40 [87.1 ; 99.6] for archlux, 27/40 [52.0 ; 79.9] for
  grid snapping, 40/40 [91.2 ; 100.0] for the MILP (30 optimal, 10 stopped at the time
  limit with a feasible plan). On the 39 cases both repair, archlux's L1 displacement is
  3.203 m against 3.003 m: the fixed relative order costs **+0.200 m [0.072 ; 0.359]
  (+6.7 %)**, and archlux is within 1 mm of the MILP on 29/39. The MILP repairs the one
  case archlux refuses (another order existed).
- **Resemblance** barely moves: mean IoU to the input 0.867 (archlux), 0.866 (MILP),
  adjacency Jaccard 0.561 and 0.556. Every valid repair keeps the program.
- **Ablations of archlux**: without tiling, 37/90 and 0/40 valid, so tiling carries the
  repair; the repair budget changes little (0 → 39/40 already, 8 or 16 lower the L1 sum
  to 3.138 m); `min_width` 0 drops to 12/40 (the LP crushes rooms), 3 m to 21/40 (the
  floor binds); without the load-bearing wall, 38/40.

Read: the fixed order is cheap but not free on plans of 4 to 8 rooms, and tiling, not the
budget, is what makes the repair succeed. Not measured: generated plans (their grids are
far larger), and the continuous optimum where the MILP timed out. Full tables:
[`results/p65_repair_baselines.md`](https://github.com/joeylukoji/archlux/blob/main/results/p65_repair_baselines.md).

## Source

- Meller, R. D., Chen, W., Sherali, H. D. (2007). Applying the sequence-pair
  representation to optimal facility layout designs. *Operations Research Letters* 35(5),
  651–659. DOI 10.1016/j.orl.2006.10.007 (disjunctive non-overlap model).
- Perron, L., Didier, F. *CP-SAT*, OR-Tools 9 (Google), `NoOverlap2D` and enforcement
  literals.
