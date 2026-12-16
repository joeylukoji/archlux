# Realistic builder plans: archlux reading benchmark

40 plans (8 templates x 5 seeds) from `housegen.py`, drawn by `builder_style.py` at
67 px/m like a French builder's plan. Reproduce with `realistic_bench.py` then this script.

| Mode | Score /10 | Rooms found | Mean IoU | Types right | Certified | Extra rooms |
|---|--:|--:|--:|--:|--:|--:|
| labels given, clean PNG | 10.00 | 440/440 | 0.984 | 440/440 | 40/40 | 0 |
| labels given, WebP q50 | 9.96 | 440/440 | 0.982 | 440/440 | 40/40 | 3 |
| no text, clean PNG | 9.85 | 436/440 | 0.978 | 411/440 | 40/40 | 0 |
| no text, WebP q50 | 9.73 | 432/440 | 0.966 | 402/440 | 40/40 | 3 |

## Type confusions without text (clean PNG)

- Terrasse couverte -> porch: 7
- Buanderie -> bedroom: 5
- Entrée -> bedroom: 5
- Bureau -> bedroom: 5
- SDE -> wc: 3
- Entrée -> shaft: 2
- Gaine technique -> None: 2
