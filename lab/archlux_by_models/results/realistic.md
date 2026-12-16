# Realistic builder plans: archlux reading benchmark

40 plans (8 templates x 5 seeds) from `housegen.py`, drawn by `builder_style.py` at
67 px/m like a French builder's plan. Reproduce with `realistic_bench.py` then this script.

| Mode | Score /10 | Rooms found | Mean IoU | Types right | Certified | Extra rooms |
|---|--:|--:|--:|--:|--:|--:|
| labels given, clean PNG | 10.00 | 436/436 | 0.982 | 436/436 | 40/40 | 0 |
| labels given, WebP q50 | 9.93 | 435/436 | 0.977 | 434/436 | 40/40 | 4 |
| no text, clean PNG | 9.85 | 433/436 | 0.975 | 408/436 | 40/40 | 0 |
| no text, WebP q50 | 9.72 | 429/436 | 0.961 | 399/436 | 40/40 | 4 |

## Type confusions without text (clean PNG)

- Terrasse couverte -> porch: 7
- Buanderie -> bedroom: 5
- Entrée -> bedroom: 5
- Bureau -> bedroom: 5
- SDE -> wc: 3
- Entrée -> None: 2
- Gaine technique -> None: 1
