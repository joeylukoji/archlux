# Related work (draft of section 2)

Draft of section 2 of the paper *Geometric legalization of generated floor plans:
differentiable daylight surrogate, projection-free optimization, conformal bound*. Every
claim about another work cites it with a Pandoc key `[@key]` resolved by
[`../references.bib`](../references.bib); the search that produced the list is recorded in
[`PROTOCOL.md`](PROTOCOL.md). Claims about archlux point to the files of `results/` and
`docs/` that support them, and no figure is copied here by hand (`PLAN.md` §9.2).

The section follows the golden rule of `docs/specification/ARCHITECTURE.md`: geometry is
exact, daylight is probabilistic. The two halves of the related work are kept apart in
the same way.

## 2.1 Legalization in circuit CAD

Legalization is a standard step of VLSI placement: after global placement has put cells
at approximately the right positions, a legalizer moves them onto rows and sites so that
no two overlap, with as little movement as possible [@kahng2011vlsi]. The Tetris
legalizer sorts cells by abscissa and places them greedily, one at a time, where they
move least [@hill2002tetris]. Abacus keeps the same sweep but, each time a cell is
added to a row, re-optimizes the cells already in that row by dynamic programming to
minimize total movement [@spindler2008abacus]; later work solves restricted cases, such
as two adjacent rows, to optimality [@hougardy2021doublerow]. Two older ideas are closer
to archlux than row legalizers are. The sequence pair encodes the relative order of
rectangular modules as a pair of permutations, from which horizontal and vertical
constraint graphs, and hence a packing, follow [@murata1996sequencepair]. Layout
compaction solves exactly such constraint graphs, with lower bounds, upper bounds and
equalities between edges, as longest-path problems [@liao1983compaction].

archlux borrows this division of labour: the generator fixes the relative order of the
rooms, and a linear program over the induced constraint graph fixes their dimensions
(`docs/specification/ARCHITECTURE.md` §2). Two things differ. Rooms carry architectural
constraints that cells do not (minimum area, which is not linear in the two side lengths,
minimum width, load-bearing walls, a tiling of the outline with no gap), and the result
comes with a certificate checked in exact arithmetic instead of being legal by
construction of a heuristic.

## 2.2 Floor-plan generation

Learned generators of residential floor plans are conditioned on a bubble diagram, a
boundary or text. RPLAN, a large set of annotated residential plans, came with a
two-stage network that places rooms and then walls inside a given boundary
[@wu2019rplan]; Graph2Plan conditions on a layout graph and the boundary
[@hu2020graph2plan]. House-GAN generates room boxes from a relational graph
[@nauata2020housegan] and House-GAN++ refines them iteratively [@nauata2021housegan].
HouseDiffusion denoises room corners with discrete and continuous diffusion and outputs
vector polygons [@shabani2023housediffusion]. DiffPlanner generates vector plans
directly, without rasterization [@wang2025diffplanner], and GSDiff generates a structural
graph of wall junctions and segments with a geometric alignment loss
[@hu2025gsdiff]. Language enters through text-conditioned datasets [@leng2023tell2design],
LLMs that parse a prompt for a diffusion model [@qin2024chathousediffusion] or draft an
initial layout that diffusion then refines [@zong2024housetune], structured
representations for LLM generation [@luo2024dstruct2design], and reinforcement learning
with rewards computed by checking the generated plan against constraints
[@lara2026rlvr]. A recent benchmark asks whether people would live in generated plans at
all [@yang2026housebench].

Two lines of work combine generation with an explicit solver. Para et al. first generate a
constraint graph and then solve a constrained optimization for the layout
[@para2021constraint], and GPLAN computes dimensioned rectangular plans for a given
adjacency graph [@shekhawat2020gplan]. None of these generators guarantees the validity
of its output: on HouseDiffusion, archlux finds no valid plan before repair
(`docs/limitations.md`). archlux does not compete with them; it takes their output as
input, keeps their relative order, and either returns a certified valid plan or a proof
that none exists for that order.

## 2.3 Datasets

The Swiss Dwellings dataset gathers tens of thousands of digitized Swiss apartments with
simulation results, among them natural light, attached to each room
[@swissdwellings2022]. MSD (Modified Swiss Dwellings) derives from it a benchmark for the
generation of building complexes and reports that existing generators degrade sharply on
it [@vanengelenburg2024msd]. RPLAN [@wu2019rplan] is the training set of most of the
generators above, and CubiCasa5K annotates floor-plan images for recognition
[@kalervo2019cubicasa5k]. archlux uses MSD and Swiss Dwellings for repair and for its
daylight baselines (`results/j7_repair.md`, `results/j7_sd_groups.md`), and the
generators' own data through their released weights.

## 2.4 Floor-plan optimization and refinement

Before learned generators, floor plans were produced by optimization: stochastic search
over plans that match an architectural program sampled from a Bayesian network
[@merrell2010layouts], mathematical programming of architectural layouts
[@michalek2002layout], a mixed-integer quadratic program over rectangles inside a
hierarchical framework [@wu2018miqp], and gradient descent coupled with dynamic
simulation to choose the orientation of a plan [@rodrigues2013orientation]. Two reviews
classify the field [@weber2022review; @liu2025layoutreview]. These methods optimize a
layout from scratch or from a program. archlux instead stays inside one cell of the space
of plans, the one fixed by the generator's relative order, so that its legalization is a
linear program with an exact certificate and its daylight optimization is a sequence of
linear programs over the same polytope.

## 2.5 Daylight metrics, simulation and surrogates

Climate-based metrics such as daylight autonomy replaced the static daylight factor for
design decisions [@reinhart2006metrics]. LM-83 standardizes spatial daylight autonomy
(sDA) and annual sunlight exposure (ASE) [@ies2012lm83], and EN 17037 sets European
targets [@cen2018en17037]. They are computed by ray tracing with Radiance
[@ward1994radiance], usually driven from Grasshopper by Ladybug and Honeybee
[@roudsari2013ladybug]. British design guidance gives simpler criteria and calculation
methods for early design [@littlefair2022br209; @cibse2014lg10], and the split-flux
formula estimates the internally reflected component of the daylight factor in closed
form [@hopkinson1954splitflux].

Simulation is too slow to sit inside an optimizer, which has motivated machine-learning
surrogates [@ayoub2020review]: convolutional and adversarial networks that predict sDA,
useful daylight illuminance and illuminance maps of general floor plans
[@he2021daylight], neural networks for annual luminance [@liu2020luminance], and a
pipeline that generates plans with a fine-tuned diffusion model and scores their daylight
with a GAN [@hu2025daylightgen]. These surrogates are evaluated by their accuracy, not
used for their gradient, and their predictions carry no coverage guarantee. archlux's
current oracle is a frozen closed form (analytic plus split-flux), neither a simulation
nor a measured sDA (`docs/limitations.md`); its gradient drives the optimizer and is
checked against finite differences of the reference (`results/j4_reliability.csv`). A
Radiance check is in `results/p62_radiance/` (`PLAN.md` 6.2: point in time; annual
sDA/ASE still planned).

## 2.6 Frank-Wolfe and linear minimization oracles

The Frank-Wolfe method minimizes a smooth function over a compact convex set by calling a
linear minimization oracle at each step and moving toward its answer, so that every
iterate is a convex combination of feasible points and no projection is needed
[@frank1956algorithm]. Jaggi revisited it with a duality-gap certificate and an analysis
that tolerates approximate oracles [@jaggi2013revisiting]; away-step and pairwise
variants converge linearly on polytopes [@lacostejulien2015linear]; for nonconvex
objectives, the Frank-Wolfe gap goes to zero at a known rate, which certifies a
stationary point and nothing more [@lacostejulien2016nonconvex]. A recent survey covers
the family [@braun2022conditional]. archlux uses the method for its structural property
rather than its rate: the oracle is the legalization linear program itself, so every
iterate stays inside the certified polytope, and the guarantee is the nonconvex one, a
stationary point in one cell (`docs/specification/ARCHITECTURE.md` §1). Measured gains and
their failure rate are in `results/ablations.md`.

## 2.7 Farkas certificates and exact verification

Farkas' lemma states that a system of linear inequalities is infeasible exactly when a
nonnegative combination of them yields a contradiction [@farkas1902theorie]; that
combination is a certificate any reader can check [@schrijver1986theory]. Floating-point
LP solvers do not provide such guarantees by themselves. Exact rational LP
[@applegate2007exact], safe bounds by directed rounding [@neumaier2004safe] and
independent verification of integer-programming results [@cheung2017verifying] address
this in mathematical programming. archlux applies the same idea to floor plans: the
validity of a repaired plan and the infeasibility of a relative order are both checked in
rational arithmetic, independently of the solver that produced them (`src/archlux/certify/`).
We found no floor-plan generator or optimizer in §2.2 to §2.4 that reports such a
certificate.

## 2.8 Conformal prediction, and inference after selection

Conformal prediction turns any predictor into prediction sets with finite-sample coverage
under exchangeability [@vovk2005algorithmic]; the split (inductive) variant needs a single
fit [@papadopoulos2002inductive; @lei2018distribution], conformalized quantile regression
adapts the width to the input [@romano2019cqr], and a tutorial covers the field
[@angelopoulos2023gentle]. Exchangeability fails in two ways that matter here. Under
covariate shift, weighting calibration scores by the likelihood ratio restores coverage
[@tibshirani2019covariate], and bounds on the coverage gap hold beyond exchangeability
[@barber2023beyond]. Under selection, an interval reported only for the units an
algorithm chose loses its nominal coverage, which motivates the false coverage-statement
rate [@benjamini2005fcr]. Conformal selection controls the false discovery rate of units
chosen by thresholding predictions [@jin2023selection]; selective conformal inference
controls the false coverage-statement rate [@bao2024selective]; selection-conditional
coverage is studied in [@jin2024focal]. Closest to our setting, the test point of a design
problem is produced by an optimizer that used the predictor, a feedback covariate shift
for which Fannjiang et al. give a valid weighted procedure [@fannjiang2022feedback].

A plan returned by archlux's optimizer is such a selected point. The bound reports its
regime (`PerformanceBound.regime`), is valid only in the exchangeable one, and measures
the undercoverage in the selected one (`results/j5_selection.md`). A procedure valid under
selection, built on [@jin2023selection] or [@fannjiang2022feedback], is pre-registered
(`docs/preregistration/6.4-coverage-under-selection.md`).

## 2.9 Intervals and tests used in the experiments

Proportions (validity rates, empirical coverage) are reported with Wilson score intervals
[@wilson1927probable] (`archlux.export.wilson`), which Brown, Cai and DasGupta recommend
over the Wald interval [@brown2001binomial]; the exact Clopper-Pearson interval
[@clopper1934binomial] is the conservative alternative when a count is 0 or equal to the
sample size. Differences of cross-validated errors use the corrected resampled t test
[@nadeau2003inference] and claims of equivalence use two one-sided tests
[@schuirmann1987tost] (both in `archlux.bench.stats`). The repair baselines of `PLAN.md`
6.5 compare two methods on the same plans, the paired design of McNemar's test
[@mcnemar1947note].

## 2.10 Comparison with the closest works

"Exact certificate" means a proof object, of validity or of infeasibility, checked in
exact arithmetic independently of the solver. "Not reported" means the paper does not
claim it; it does not mean we showed it to be absent. The archlux row states the scope of
each claim, as `paper/OUTLINE.fr.md` §1 requires.

| Work | Output valid by design? | Exact certificate? | Daylight in the loop? | Bound valid under selection? |
|---|---|---|---|---|
| Tetris, Abacus [@hill2002tetris; @spindler2008abacus] | yes, for row-based cells | not reported | no | not applicable |
| Sequence pair, compaction [@murata1996sequencepair; @liao1983compaction] | yes, from a relative order | not reported | no | not applicable |
| HouseDiffusion, House-GAN++, GSDiff, DiffPlanner [@shabani2023housediffusion; @nauata2021housegan; @hu2025gsdiff; @wang2025diffplanner] | no | no | no | not applicable |
| Constraint-graph generation [@para2021constraint] | yes, after optimization | not reported | no | not applicable |
| MIQP layout design [@wu2018miqp] | yes, after optimization | not reported | no | not applicable |
| LLM with verifiable rewards [@lara2026rlvr] | checked during training | not reported | no | not applicable |
| Daylight surrogates [@he2021daylight; @hu2025daylightgen] | not applicable | not applicable | yes, prediction only | not reported |
| Feedback covariate shift [@fannjiang2022feedback] | not applicable | not applicable | not applicable (protein design) | yes, with known feedback |
| Conformal selection [@jin2023selection] | not applicable | not applicable | not applicable | yes, false discovery rate of the selected set |
| **archlux** | yes, for the proposed relative order and tolerance `SNAP_M` | yes: rational proof of validity, Farkas proof of infeasibility, for that order | yes: frozen split-flux oracle, gradient used by Frank-Wolfe | no: exchangeable regime only; selected regime flagged, procedure pre-registered (`PLAN.md` 6.4) |

No surveyed work has the three properties together. The last column is also where
archlux is not yet ahead: the coverage of its bound under selection is measured, not
guaranteed.
