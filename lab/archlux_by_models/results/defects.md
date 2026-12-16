# Sixty realistic plans with drafting defects: archlux reads, corrects, redraws

60 plans from `housegen.py` (8 templates), drawn by `builder_style.py` like a
French builder's plan, with defects from `defects.py`: bedroom too small x31, bathroom too small x14, wc too small x7, office too small x4, garage too small x4; 8 plans have none injected. Reproduce with
`defect_bench.py` then `summary.py`. Each figure shows the image (left) and archlux's
certified correction redrawn in the same style, doors and windows included (right).

- Mean grade: **10.00 / 10**
- Rooms under their legal minimum: 67 read, 0 left after archlux
- Doors and windows read: 982/982
- Certified: 60/60

| Plan | Grade | Rooms found | Openings | Under minimum | Certified | Corrections (axis m2) |
|---|--:|--:|--:|--:|--:|---|
| [user_00_clean](figures/defects/user_00_clean.svg) | 10.00 | 13/13 | 17/17 (read 17) | 0 -> 0 | yes | - |
| [rectangle_00_bedroom](figures/defects/rectangle_00_bedroom.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Dgt: 10.06 -> 9.33 m2; Chambre 3: 8.24 -> 9.00 m2 (minimum 9) |
| [l_shape_00_bedroom](figures/defects/l_shape_00_bedroom.svg) | 10.00 | 8/8 | 13/13 (read 13) | 1 -> 0 | yes | Chambre 1: 11.83 -> 11.98 m2; Dgt: 15.25 -> 14.67 m2; Chambre 2: 8.27 -> 9.00 m2 (minimum 9); SDB: 8.13 -> 7.98 m2; WC: 7.84 -> 7.70 m2 |
| [suite_00_bathroom](figures/defects/suite_00_bathroom.svg) | 10.00 | 12/12 | 21/21 (read 21) | 1 -> 0 | yes | Suite parentale: 20.48 -> 20.78 m2; Dgt: 22.54 -> 22.05 m2; Dressing: 3.06 -> 3.18 m2; Chambre 3: 14.51 -> 14.22 m2; SDB: 2.63 -> 3.00 m2 (minimum 3) |
| [small_00_bedroom](figures/defects/small_00_bedroom.svg) | 10.00 | 11/11 | 12/12 (read 12) | 1 -> 0 | yes | Chambre 1: 8.36 -> 9.00 m2 (minimum 9); Dgt: 8.01 -> 7.87 m2; Entrée: 7.27 -> 6.71 m2; Chambre 2: 10.93 -> 10.99 m2 |
| [garage_front_00_bedroom](figures/defects/garage_front_00_bedroom.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Dgt: 21.28 -> 20.59 m2; Chambre 2: 8.31 -> 9.00 m2 (minimum 9) |
| [office_00_office](figures/defects/office_00_office.svg) | 10.00 | 13/13 | 18/18 (read 18) | 1 -> 0 | yes | Bureau: 5.31 -> 6.00 m2 (minimum 6); Cuisine / Salon / Séjour: 69.20 -> 68.41 m2; Entrée: 15.06 -> 15.15 m2 |
| [compact_00_bedroom](figures/defects/compact_00_bedroom.svg) | 10.00 | 9/9 | 12/12 (read 12) | 1 -> 0 | yes | Dgt: 14.42 -> 13.70 m2; Chambre 2: 8.28 -> 9.00 m2 (minimum 9) |
| [user_01_bedroom](figures/defects/user_01_bedroom.svg) | 10.00 | 13/13 | 17/17 (read 17) | 1 -> 0 | yes | Chambre 1: 18.82 -> 18.12 m2; Chambre 2: 8.24 -> 9.00 m2 (minimum 9) |
| [rectangle_01_wc](figures/defects/rectangle_01_wc.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Chambre 1: 9.60 -> 9.43 m2; WC: 0.83 -> 1.00 m2 (minimum 1) |
| [l_shape_01_bathroom](figures/defects/l_shape_01_bathroom.svg) | 10.00 | 8/8 | 13/13 (read 13) | 1 -> 0 | yes | Dgt: 17.51 -> 17.61 m2; SDB: 2.78 -> 3.00 m2 (minimum 3); WC: 7.92 -> 8.23 m2; Chambre 1: 13.15 -> 12.82 m2; Chambre 2: 12.45 -> 12.13 m2 |
| [suite_01_bathroom](figures/defects/suite_01_bathroom.svg) | 10.00 | 12/12 | 21/21 (read 21) | 1 -> 0 | yes | Suite parentale: 18.92 -> 18.69 m2; Chambre 1: 10.34 -> 10.21 m2; SDE: 2.60 -> 3.00 m2 (minimum 3); Dressing: 5.31 -> 5.13 m2; WC: 4.32 -> 4.44 m2 |
| [small_01_bedroom](figures/defects/small_01_bedroom.svg) | 10.00 | 11/11 | 14/14 (read 14) | 2 -> 0 | yes | Chambre 1: 8.38 -> 9.00 m2 (minimum 9); Dgt: 9.94 -> 9.32 m2; SDB: 8.08 -> 8.52 m2; Cuisine / Salon / Séjour: 45.31 -> 44.15 m2; Cellier: 2.46 -> 2.72 m2; Chambre 3: 8.54 -> 9.00 m2 (minimum 9) |
| [garage_front_01_bedroom](figures/defects/garage_front_01_bedroom.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Cuisine / Salon / Séjour: 63.32 -> 62.60 m2; Chambre 3: 8.28 -> 9.00 m2 (minimum 9) |
| [office_01_bathroom+office](figures/defects/office_01_bathroom+office.svg) | 10.00 | 13/13 | 18/18 (read 18) | 2 -> 0 | yes | Cuisine / Salon / Séjour: 67.03 -> 66.28 m2; Bureau: 5.30 -> 6.00 m2 (minimum 6); SDB: 2.57 -> 3.00 m2 (minimum 3); Entrée: 16.53 -> 16.17 m2 |
| [compact_01_clean](figures/defects/compact_01_clean.svg) | 10.00 | 9/9 | 12/12 (read 12) | 0 -> 0 | yes | - |
| [user_02_bathroom](figures/defects/user_02_bathroom.svg) | 10.00 | 13/13 | 17/17 (read 17) | 1 -> 0 | yes | SDB: 2.60 -> 3.00 m2 (minimum 3); Dgt: 6.63 -> 6.56 m2; Chambre 3: 16.01 -> 15.67 m2 |
| [rectangle_02_wc](figures/defects/rectangle_02_wc.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Chambre 1: 10.27 -> 10.13 m2; WC: 0.85 -> 1.00 m2 (minimum 1) |
| [l_shape_02_bedroom](figures/defects/l_shape_02_bedroom.svg) | 10.00 | 8/8 | 13/13 (read 13) | 1 -> 0 | yes | Chambre 1: 12.04 -> 12.19 m2; Dgt: 15.76 -> 15.22 m2; Chambre 2: 8.32 -> 9.00 m2 (minimum 9); WC: 8.37 -> 8.22 m2; SDB: 8.01 -> 7.87 m2 |
| [suite_02_bedroom+bathroom](figures/defects/suite_02_bedroom+bathroom.svg) | 10.00 | 12/12 | 22/22 (read 22) | 2 -> 0 | yes | SDB: 2.67 -> 3.00 m2 (minimum 3); Chambre 2: 12.95 -> 12.65 m2; Dgt: 24.28 -> 23.43 m2; Dressing: 3.23 -> 3.37 m2; SDE: 5.79 -> 5.66 m2; Chambre 3: 8.24 -> 9.00 m2 (minimum 9); Suite parentale: 20.17 -> 20.25 m2 |
| [small_02_bedroom](figures/defects/small_02_bedroom.svg) | 10.00 | 11/11 | 12/12 (read 12) | 2 -> 0 | yes | Cuisine / Salon / Séjour: 47.99 -> 47.81 m2; Chambre 1: 8.33 -> 9.00 m2 (minimum 9); Dgt: 9.36 -> 8.62 m2; Chambre 2: 10.37 -> 11.12 m2; Entrée: 6.40 -> 5.63 m2; Cellier: 2.58 -> 2.31 m2; WC: 2.55 -> 2.25 m2; SDB: 7.28 -> 7.36 m2; Chambre 3: 8.23 -> 9.00 m2 (minimum 9) |
| [garage_front_02_bedroom](figures/defects/garage_front_02_bedroom.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Cuisine / Salon / Séjour: 64.04 -> 63.43 m2; Chambre 1: 8.36 -> 9.00 m2 (minimum 9) |
| [office_02_clean](figures/defects/office_02_clean.svg) | 10.00 | 13/13 | 18/18 (read 18) | 0 -> 0 | yes | - |
| [compact_02_bedroom](figures/defects/compact_02_bedroom.svg) | 10.00 | 9/9 | 12/12 (read 12) | 2 -> 0 | yes | Chambre 1: 8.72 -> 9.00 m2 (minimum 9); Dgt: 13.84 -> 12.85 m2; Chambre 2: 8.29 -> 9.00 m2 (minimum 9) |
| [user_03_wc](figures/defects/user_03_wc.svg) | 10.00 | 13/13 | 17/17 (read 17) | 1 -> 0 | yes | WC: 0.87 -> 1.00 m2 (minimum 1); Dgt: 5.50 -> 5.38 m2 |
| [rectangle_03_garage](figures/defects/rectangle_03_garage.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Cuisine / Salon / Séjour: 52.17 -> 51.67 m2; Buanderie: 12.60 -> 11.82 m2; Garage: 10.71 -> 12.00 m2 (minimum 12) |
| [l_shape_03_bedroom](figures/defects/l_shape_03_bedroom.svg) | 10.00 | 8/8 | 13/13 (read 13) | 1 -> 0 | yes | Dgt: 14.67 -> 14.12 m2; SDB: 8.25 -> 8.11 m2; WC: 7.39 -> 7.26 m2; Chambre 1: 11.89 -> 12.03 m2; Chambre 2: 8.32 -> 9.00 m2 (minimum 9) |
| [suite_03_bathroom](figures/defects/suite_03_bathroom.svg) | 10.00 | 12/12 | 22/22 (read 22) | 1 -> 0 | yes | Dgt: 17.40 -> 17.28 m2; Dressing: 6.10 -> 5.74 m2; SDE: 2.57 -> 3.00 m2 (minimum 3) |
| [small_03_bedroom](figures/defects/small_03_bedroom.svg) | 10.00 | 11/11 | 12/12 (read 12) | 1 -> 0 | yes | Chambre 1: 11.92 -> 12.05 m2; Dgt: 9.73 -> 9.11 m2; Chambre 2: 8.29 -> 9.00 m2 (minimum 9); Entrée: 7.10 -> 6.98 m2 |
| [garage_front_03_clean](figures/defects/garage_front_03_clean.svg) | 10.00 | 11/11 | 18/18 (read 18) | 0 -> 0 | yes | - |
| [office_03_bedroom](figures/defects/office_03_bedroom.svg) | 10.00 | 13/13 | 18/18 (read 18) | 1 -> 0 | yes | Dgt: 18.20 -> 17.52 m2; Chambre 2: 8.32 -> 9.00 m2 (minimum 9) |
| [compact_03_bedroom](figures/defects/compact_03_bedroom.svg) | 10.00 | 9/9 | 12/12 (read 12) | 1 -> 0 | yes | Dgt: 13.81 -> 13.03 m2; Chambre 1: 8.23 -> 9.00 m2 (minimum 9) |
| [user_04_wc](figures/defects/user_04_wc.svg) | 10.00 | 13/13 | 17/17 (read 17) | 1 -> 0 | yes | WC: 0.85 -> 1.00 m2 (minimum 1); Dgt: 5.29 -> 5.14 m2 |
| [rectangle_04_bedroom+garage](figures/defects/rectangle_04_bedroom+garage.svg) | 10.00 | 11/11 | 18/18 (read 18) | 2 -> 0 | yes | Garage: 10.86 -> 12.00 m2 (minimum 12); Cuisine / Salon / Séjour: 52.57 -> 52.52 m2; Dgt: 9.84 -> 9.14 m2; Chambre 1: 18.32 -> 18.27 m2; Buanderie: 16.43 -> 15.34 m2; Chambre 2: 8.25 -> 9.00 m2 (minimum 9); Chambre 3: 11.84 -> 11.90 m2 |
| [l_shape_04_bathroom](figures/defects/l_shape_04_bathroom.svg) | 10.00 | 8/8 | 13/13 (read 13) | 1 -> 0 | yes | Dgt: 17.28 -> 17.38 m2; WC: 7.14 -> 7.48 m2; SDB: 2.73 -> 3.00 m2 (minimum 3); Chambre 1: 10.80 -> 10.45 m2; Chambre 2: 11.67 -> 11.30 m2 |
| [suite_04_bathroom+bedroom](figures/defects/suite_04_bathroom+bedroom.svg) | 10.00 | 12/12 | 21/21 (read 21) | 2 -> 0 | yes | Cuisine / Salon / Séjour: 46.01 -> 45.41 m2; Chambre 1: 8.40 -> 9.00 m2 (minimum 9); SDB: 2.81 -> 3.00 m2 (minimum 3); Dgt: 21.69 -> 21.50 m2 |
| [small_04_clean](figures/defects/small_04_clean.svg) | 10.00 | 11/11 | 14/14 (read 14) | 0 -> 0 | yes | - |
| [garage_front_04_bedroom](figures/defects/garage_front_04_bedroom.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Chambre 1: 17.00 -> 16.32 m2; Chambre 3: 8.26 -> 9.00 m2 (minimum 9) |
| [office_04_bathroom](figures/defects/office_04_bathroom.svg) | 10.00 | 13/13 | 18/18 (read 18) | 1 -> 0 | yes | SDB: 2.57 -> 3.00 m2 (minimum 3); Entrée: 18.42 -> 18.01 m2 |
| [compact_04_bedroom](figures/defects/compact_04_bedroom.svg) | 10.00 | 9/9 | 12/12 (read 12) | 2 -> 0 | yes | Dgt: 13.60 -> 12.07 m2; Chambre 1: 8.26 -> 9.00 m2 (minimum 9); Chambre 2: 8.22 -> 9.00 m2 (minimum 9) |
| [user_05_bedroom+bathroom](figures/defects/user_05_bedroom+bathroom.svg) | 10.00 | 13/13 | 17/17 (read 17) | 2 -> 0 | yes | Chambre 1: 14.78 -> 14.38 m2; Dgt: 6.96 -> 6.78 m2; SDB: 2.57 -> 3.00 m2 (minimum 3); Chambre 2: 20.52 -> 19.98 m2; Chambre 3: 8.30 -> 9.00 m2 (minimum 9) |
| [rectangle_05_garage](figures/defects/rectangle_05_garage.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Chambre 1: 10.62 -> 9.94 m2; Dgt: 8.77 -> 7.18 m2; Cuisine / Salon / Séjour: 50.14 -> 49.78 m2; Buanderie: 8.42 -> 7.89 m2; Chambre 3: 17.08 -> 17.76 m2; WC: 2.44 -> 3.12 m2; Dressing: 3.76 -> 4.11 m2; Garage: 11.10 -> 12.00 m2 (minimum 12); SDB: 8.29 -> 8.85 m2 |
| [l_shape_05_bathroom+bedroom](figures/defects/l_shape_05_bathroom+bedroom.svg) | 10.00 | 8/8 | 13/13 (read 13) | 2 -> 0 | yes | Chambre 1: 8.47 -> 9.00 m2 (minimum 9); Dgt: 18.63 -> 17.82 m2; SDB: 2.72 -> 3.00 m2 (minimum 3) |
| [suite_05_clean](figures/defects/suite_05_clean.svg) | 10.00 | 12/12 | 22/22 (read 22) | 0 -> 0 | yes | - |
| [small_05_bedroom](figures/defects/small_05_bedroom.svg) | 10.00 | 11/11 | 14/14 (read 14) | 2 -> 0 | yes | Chambre 1: 8.33 -> 9.00 m2 (minimum 9); Dgt: 9.46 -> 8.79 m2; SDB: 8.07 -> 8.35 m2; Cuisine / Salon / Séjour: 43.66 -> 42.91 m2; Cellier: 2.63 -> 2.81 m2; Chambre 3: 8.70 -> 9.00 m2 (minimum 9) |
| [garage_front_05_bedroom](figures/defects/garage_front_05_bedroom.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Chambre 1: 8.33 -> 9.00 m2 (minimum 9); Dgt: 16.89 -> 16.71 m2; Chambre 2: 17.36 -> 16.87 m2 |
| [office_05_office](figures/defects/office_05_office.svg) | 10.00 | 13/13 | 18/18 (read 18) | 1 -> 0 | yes | Entrée: 16.19 -> 16.44 m2; Cuisine / Salon / Séjour: 73.81 -> 72.96 m2; Bureau: 5.41 -> 6.00 m2 (minimum 6) |
| [compact_05_bedroom](figures/defects/compact_05_bedroom.svg) | 10.00 | 9/9 | 12/12 (read 12) | 2 -> 0 | yes | Chambre 1: 8.27 -> 9.00 m2 (minimum 9); Dgt: 12.85 -> 11.35 m2; Chambre 2: 8.23 -> 9.00 m2 (minimum 9) |
| [user_06_wc](figures/defects/user_06_wc.svg) | 10.00 | 13/13 | 17/17 (read 17) | 1 -> 0 | yes | Dgt: 5.79 -> 5.64 m2; WC: 0.85 -> 1.00 m2 (minimum 1) |
| [rectangle_06_garage+wc](figures/defects/rectangle_06_garage+wc.svg) | 10.00 | 11/11 | 18/18 (read 18) | 2 -> 0 | yes | Chambre 2: 11.74 -> 11.64 m2; Cuisine / Salon / Séjour: 47.91 -> 47.80 m2; Buanderie: 15.53 -> 14.44 m2; WC: 0.88 -> 1.00 m2 (minimum 1); Garage: 10.79 -> 12.00 m2 (minimum 12) |
| [l_shape_06_clean](figures/defects/l_shape_06_clean.svg) | 10.00 | 8/8 | 13/13 (read 13) | 0 -> 0 | yes | - |
| [suite_06_bedroom](figures/defects/suite_06_bedroom.svg) | 10.00 | 12/12 | 21/21 (read 21) | 1 -> 0 | yes | Chambre 1: 8.30 -> 9.00 m2 (minimum 9); Dgt: 18.85 -> 18.20 m2; Suite parentale: 20.78 -> 20.88 m2; WC: 4.29 -> 4.24 m2; SDE: 5.50 -> 5.44 m2 |
| [small_06_bedroom](figures/defects/small_06_bedroom.svg) | 10.00 | 11/11 | 12/12 (read 12) | 1 -> 0 | yes | Chambre 1: 8.29 -> 9.00 m2 (minimum 9); Dgt: 11.25 -> 10.62 m2; Chambre 2: 9.29 -> 9.35 m2; Entrée: 6.65 -> 6.57 m2 |
| [garage_front_06_bedroom](figures/defects/garage_front_06_bedroom.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | Dgt: 18.72 -> 18.50 m2; Chambre 1: 8.32 -> 9.00 m2 (minimum 9); Chambre 3: 19.16 -> 18.71 m2 |
| [office_06_office](figures/defects/office_06_office.svg) | 10.00 | 13/13 | 18/18 (read 18) | 1 -> 0 | yes | Cuisine / Salon / Séjour: 66.83 -> 66.02 m2; Bureau: 5.29 -> 6.00 m2 (minimum 6); Entrée: 14.30 -> 14.39 m2 |
| [compact_06_bedroom](figures/defects/compact_06_bedroom.svg) | 10.00 | 9/9 | 12/12 (read 12) | 1 -> 0 | yes | Chambre 1: 8.33 -> 9.00 m2 (minimum 9); Dgt: 13.99 -> 13.32 m2 |
| [user_07_bathroom+wc](figures/defects/user_07_bathroom+wc.svg) | 10.00 | 13/13 | 17/17 (read 17) | 2 -> 0 | yes | SDB: 2.61 -> 3.00 m2 (minimum 3); Dgt: 7.95 -> 7.73 m2; Chambre 3: 15.70 -> 15.37 m2; WC: 0.84 -> 1.00 m2 (minimum 1) |
| [rectangle_07_clean](figures/defects/rectangle_07_clean.svg) | 10.00 | 11/11 | 18/18 (read 18) | 1 -> 0 | yes | SDB: 9.18 -> 9.63 m2; Dgt: 9.11 -> 7.97 m2; WC: 2.14 -> 2.40 m2; Chambre 2: 8.58 -> 9.00 m2 (minimum 9) |
| [l_shape_07_bedroom](figures/defects/l_shape_07_bedroom.svg) | 10.00 | 8/8 | 13/13 (read 13) | 1 -> 0 | yes | Chambre 1: 10.91 -> 11.05 m2; Dgt: 14.09 -> 13.56 m2; Chambre 2: 8.33 -> 9.00 m2 (minimum 9); WC: 7.40 -> 7.26 m2; SDB: 7.51 -> 7.37 m2 |
| [suite_07_bathroom](figures/defects/suite_07_bathroom.svg) | 10.00 | 12/12 | 22/22 (read 22) | 1 -> 0 | yes | SDB: 2.58 -> 3.00 m2 (minimum 3); Chambre 2: 14.92 -> 14.77 m2; Dgt: 20.62 -> 20.15 m2; Dressing: 2.96 -> 3.02 m2; Suite parentale: 17.79 -> 17.93 m2 |
