# Realistic builder plans: archlux reading benchmark

30 plans (6 templates x 5 seeds) from `housegen.py`, drawn by `builder_style.py` at
67 px/m like a French builder's plan. Reproduce with `realistic_bench.py` then this script.

| Mode | Score /10 | Rooms found | Mean IoU | Types right | Certified | Extra rooms |
|---|--:|--:|--:|--:|--:|--:|
| labels given, clean PNG | 9.97 | 326/326 | 0.920 | 326/326 | 30/30 | 0 |
| labels given, WebP q50 | 9.89 | 325/326 | 0.917 | 324/326 | 30/30 | 3 |
| no text, clean PNG | 9.73 | 322/326 | 0.911 | 310/326 | 29/30 | 0 |
| no text, WebP q50 | 9.53 | 318/326 | 0.899 | 299/326 | 29/30 | 3 |

## Type confusions without text (clean PNG)

- Buanderie -> bedroom: 5
- Entrée -> None: 2
- Terrasse couverte -> porch: 2
- Dgt -> None: 1
- Porche -> terrace: 1
- Gaine technique -> None: 1
- Entrée -> bedroom: 1
- Entrée -> storage: 1
- Cuisine / Salon / Séjour -> porch: 1
- Suite parentale -> living_kitchen: 1
