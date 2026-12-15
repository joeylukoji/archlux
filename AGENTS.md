# Skills used to develop archlux

This file lists the skills (reusable instruction sets for coding agents) used on this
project: what each one is for, when to use it, and where it comes from. It is
tool-agnostic: any agent that can load a `SKILL.md` can follow it.

**Before any change**, read [`docs/specification/ARCHITECTURE.md`](docs/specification/ARCHITECTURE.md).
Geometry is exact; daylight is probabilistic. Never confuse the two.

The skills are **third-party** and are **not** redistributed in this repository. Install
them locally with your agent tooling; agent folders (`.claude/`, `.cursor/`, `.agents/`)
are ignored by git.

## Workflow

1. Classify the task with the routing table below (several rows may match).
2. Load **only** the listed skills; read their `SKILL.md` and follow the files it links.
3. Do the work, respecting the repository conventions (below), which win over any skill.
4. After non-trivial Python code, finish with a `review-and-refactor` pass.

## Routing table

| If the task… | Use | Avoid |
|---|---|---|
| Writes, fixes, types or debugs **Python** | `python-expert` | — |
| Designs or splits a module (SRP, composition, coupling, God class) | `python-design-patterns`, then `python-expert` | `architecture-blueprint-generator`, except for overall docs |
| Implements a feature or a bug fix **test-first** | `tdd` + `python-expert` | planning a refactor before the behaviour is pinned |
| **Plans** a refactor (RFC, tiny commits, issue) | `request-refactor-plan` | writing code before the plan is agreed |
| **Reviews or cleans up** existing code | `review-and-refactor`, `refactor` | `tdd`, unless tests break |
| Documents the architecture (blueprint, diagrams, ADR) | `architecture-blueprint-generator` | changing code in the same pass |
| Drives a browser (UI check, screenshot, scraping) | `agent-browser` | the Python skills |

### Frequent sequences

| Request | Sequence |
|---|---|
| "implement X" | `tdd` → `python-expert` → `review-and-refactor` |
| "refactor Y" | `request-refactor-plan` → (after agreement) `tdd` → `python-expert` → `review-and-refactor` |
| "new module or layer" | `python-design-patterns` → `python-expert` → `tdd` |
| "review this diff" | `review-and-refactor` (+ `python-design-patterns` if the diff is structural) |
| "document the architecture" | `architecture-blueprint-generator`, without contradicting `ARCHITECTURE.md` |

## The skills

### `python-expert`

Writes and reviews idiomatic Python 3.11+. Priority order: **correctness → types →
performance → style**. Single-module scope; structure across modules belongs to
`python-design-patterns`.

### `python-design-patterns`

Source: [`wshobson/agents`](https://github.com/wshobson/agents),
`plugins/python-development/skills/python-design-patterns`.
Decides how to **structure** code: KISS, single responsibility, composition over
inheritance, rule of three, dependency injection. Use it when a module grows too large,
when I/O and logic are entangled, or before creating a new component.

### `tdd`

Source: [`mattpocock/skills`](https://github.com/mattpocock/skills),
`skills/engineering/tdd`.
Red → green loop on one vertical slice, through public seams only. Agree on the seams
before the first test. Refactoring is not part of the loop: it is the
`review-and-refactor` step that follows.

### `request-refactor-plan`

Interview, exploration of the code, then a plan of tiny working commits filed as a GitHub
issue. **No implementation** during this skill. Originally from the `mattpocock/skills`
archive (upstream successors: `to-spec`, `improve-codebase-architecture`).

### `review-and-refactor`

Source: [`github/awesome-copilot`](https://github.com/github/awesome-copilot),
`skills/review-and-refactor`.
Senior review of a recent diff, then the cleanups it justifies. On this repository the
binding rules are `ARCHITECTURE.md` and this file. Keep existing files, do not split code
without need, and rerun the tests.

### `refactor`

Source: [`github/awesome-copilot`](https://github.com/github/awesome-copilot),
`skills/refactor`.
Surgical, behaviour-preserving refactoring: one smell per commit, tests before and after,
never mixed with a behaviour change.

### `architecture-blueprint-generator`

Source: [`github/awesome-copilot`](https://github.com/github/awesome-copilot),
`skills/architecture-blueprint-generator`.
Analyses the repository and writes an architecture blueprint (diagrams, flows, extension
points). Output: `docs/specification/Project_Architecture_Blueprint.md`. It must not
invent an architecture that breaks the layers of `ARCHITECTURE.md` §5.

### `agent-browser`

Source: [`vercel-labs/agent-browser`](https://github.com/vercel-labs/agent-browser),
`skills/agent-browser`.
Browser automation through the `agent-browser` CLI: navigation, forms, screenshots,
scraping, UI checks. Run `agent-browser skills get core` before the first command.

## Installing a skill

With the [`skills`](https://www.npmjs.com/package/skills) CLI, for example:

```bash
npx skills add https://github.com/github/awesome-copilot --skill review-and-refactor
```

Replace the repository and the skill name with the source listed above.

## Repository conventions (always win over a skill)

- NumPy-style docstrings on every public function (`docs/specification/DOCUMENTATION.md`).
- The four layers and their import rules (`ARCHITECTURE.md` §5), enforced by
  `tests/test_dependencies.py`.
- No module over 400 code lines, no function above cyclomatic complexity 10, no
  experiment script over 50 lines: each rule has a ratchet test under `tests/`.
- Before a commit: `ruff check .`, `ruff format --check .`, `mypy src/ examples/
  experiments/` and `pytest` must pass.
