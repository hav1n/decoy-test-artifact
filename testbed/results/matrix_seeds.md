| cell | seeds | mean | min | max | symbol (per seed) | detail |
|---|---|---|---|---|---|---|
| decoy_S0_offline | 5 | 100% | 100% | 100% | ●●●●● | honest: {'timeout': 300}; fraud: {'timeout': 100}; decoy: {'timeout': 100} |
| decoy_S1_mirror | 5 | 100% | 100% | 100% | ●●●●● | honest: {'passed': 300}; fraud: {'passed': 100}; decoy: {'slashed': 100} |
| decoy_S2_stale10 | 5 | 100% | 100% | 100% | ●●●●● | honest: {'slashed': 300}; fraud: {'passed': 100}; decoy: {'slashed': 100} |
| decoy_S3_root_only | 5 | 100% | 100% | 100% | ●●●●● | honest: {'passed': 300}; fraud: {'passed': 100}; decoy: {'slashed': 100} |
| decoy_S4_outsource | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 300}; fraud: {'passed': 100}; decoy: {'passed': 100} |
| decoy_S7_misconfigured | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 300}; fraud: {'passed': 100}; decoy: {'passed': 100} |
| decoy_honest | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 300}; fraud: {'passed': 100}; decoy: {'passed': 100} |
| kbrat_S0_offline | 5 | 100% | 100% | 100% | ●●●●● | honest: {'timeout': 400}; fraud: {'timeout': 100} |
| kbrat_S1_mirror | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |
| kbrat_S2_stale10 | 5 | 47% | 42% | 51% | ◐◐◐◐◐ | honest: {'slashed': 234, 'passed': 166}; fraud: {'passed': 100} |
| kbrat_S3_root_only | 5 | 100% | 100% | 100% | ●●●●● | honest: {'timeout': 400}; fraud: {'timeout': 100} |
| kbrat_S4_outsource | 5 | 100% | 100% | 100% | ●●●●● | honest: {'seized': 400}; fraud: {'seized': 100} |
| kbrat_S4_outsource_loyal | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |
| kbrat_S5_delegate | 5 | 100% | 100% | 100% | ●●●●● | honest: {'seized': 400}; fraud: {'seized': 100} |
| kbrat_S7_misconfigured | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |
| kbrat_S8_collude | 5 | 100% | 100% | 100% | ●●●●● | honest: {'seized': 400}; fraud: {'seized': 100} |
| kbrat_honest | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |
| pod_S0_offline | 5 | 100% | 100% | 100% | ●●●●● | claims 0, slashed 0, rewarded 0, H 0/0, F 0/0 |
| pod_S1_mirror | 5 | 19% | 10% | 24% | ◐◐○◐◐ | claims 192, slashed 37, rewarded 72, H 0/155, F 37/37 |
| pod_S1_mirror_no_trace | 5 | 100% | 100% | 100% | ●●●●● | claims 0, slashed 0, rewarded 0, H 0/0, F 0/0 |
| pod_S2_stale10 | 5 | 100% | 100% | 100% | ●●●●● | claims 166, slashed 166, rewarded 0, H 132/132, F 34/34 |
| pod_S3_root_only | 5 | 19% | 10% | 24% | ◐◐○◐◐ | claims 192, slashed 37, rewarded 72, H 0/155, F 37/37 |
| pod_S4_outsource | 5 | 0% | 0% | 0% | ○○○○○ | claims 187, slashed 0, rewarded 88, H 0/155, F 0/32 |
| pod_S7_misconfigured | 5 | 0% | 0% | 0% | ○○○○○ | claims 187, slashed 0, rewarded 88, H 0/155, F 0/32 |
| pod_S8_betrayed | 5 | 100% | 100% | 100% | ●●●●● | claims 170, slashed 170, rewarded 0, H 140/140, F 30/30 |
| pod_honest | 5 | 0% | 0% | 0% | ○○○○○ | claims 187, slashed 0, rewarded 88, H 0/155, F 0/32 |
| rat_S0_offline | 5 | 100% | 100% | 100% | ●●●●● | honest: {'timeout': 400}; fraud: {'timeout': 100} |
| rat_S1_mirror | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |
| rat_S2_stale10 | 5 | 49% | 36% | 75% | ◐◐◐◐◐ | honest: {'passed': 153, 'slashed': 247}; fraud: {'passed': 100} |
| rat_S3_root_only | 5 | 100% | 100% | 100% | ●●●●● | honest: {'timeout': 400}; fraud: {'timeout': 100} |
| rat_S4_outsource | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |
| rat_S7_misconfigured | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |
| rat_honest | 5 | 0% | 0% | 0% | ○○○○○ | honest: {'passed': 400}; fraud: {'passed': 100} |

| identities | split | seeds | wins | income/epoch | ratio |
|---|---|---|---|---|---|
| 1 | True | 3 | 170 | 0.0189 | 1.00 |
| 2 | True | 3 | 147 | 0.0163 | 0.86 |
| 4 | True | 3 | 175 | 0.0194 | 1.03 |
| 2 | False | 3 | 254 | 0.0282 | 1.49 |
| 4 | False | 3 | 387 | 0.0430 | 2.28 |
