combinations: 144
dropped as dominated (R4): 16
classes after normalisation: 27 (one is the honest validator)
lazy classes: 26
single deviations: 10 -> S0, S1, S2, S3, S4, S5, S6, S7, S8, S9
combinations of deviations: 8

| deviations | class (src, hold, key, check, pipe) | raw combinations mapped |
|---|---|---|
| S0 | ('nobody', '-', 'own_one', 'no', 'broken') | 8 |
| S1 | ('proposer', 'full', 'own_one', 'no', 'broken') | 4 |
| S2 | ('self_past', 'full', 'own_one', 'no', 'broken') | 4 |
| S3 | ('proposer', 'digest', 'own_one', 'no', 'broken') | 4 |
| S3 | ('provider', 'digest', 'own_one', 'no', 'broken') | 4 |
| S3 | ('peer', 'digest', 'own_one', 'no', 'broken') | 4 |
| S4 | ('provider', 'full', 'own_one', 'yes', 'broken') | 2 |
| S4 | ('provider', 'full', 'own_one', 'no', 'broken') | 2 |
| S5 | ('leader', '-', 'handed', '-', '-') | 48 |
| S6 | ('self_now', 'full', 'own_many', 'yes', 'works') | 1 |
| S7 | ('self_now', 'full', 'own_one', 'yes', 'broken') | 1 |
| S8 | ('peer', 'full', 'own_one', 'yes', 'broken') | 2 |
| S8 | ('peer', 'full', 'own_one', 'no', 'broken') | 2 |
| S9 | ('self_now', 'full', 'own_one', 'no', 'broken') | 2 |
| S0+S6 | ('nobody', '-', 'own_many', 'no', 'broken') | 8 |
| S1+S6 | ('proposer', 'full', 'own_many', 'no', 'broken') | 4 |
| S2+S6 | ('self_past', 'full', 'own_many', 'no', 'broken') | 4 |
| S3+S6 | ('proposer', 'digest', 'own_many', 'no', 'broken') | 4 |
| S3+S6 | ('provider', 'digest', 'own_many', 'no', 'broken') | 4 |
| S3+S6 | ('peer', 'digest', 'own_many', 'no', 'broken') | 4 |
| S4+S6 | ('provider', 'full', 'own_many', 'yes', 'broken') | 2 |
| S4+S6 | ('provider', 'full', 'own_many', 'no', 'broken') | 2 |
| S7+S6 | ('self_now', 'full', 'own_many', 'yes', 'broken') | 1 |
| S8+S6 | ('peer', 'full', 'own_many', 'yes', 'broken') | 2 |
| S8+S6 | ('peer', 'full', 'own_many', 'no', 'broken') | 2 |
| S9+S6 | ('self_now', 'full', 'own_many', 'no', 'broken') | 2 |
