| strategy | valid (60) | fraud (20) | decoy (20) | payoff (ETH) | seconds to answer |
|---|---|---|---|---|---|
| honest | {'passed': 60} | {'passed': 20} | {'passed': 20} | +1.600 | 0.861 |
| S0_offline | {'timeout': 60} | {'timeout': 20} | {'timeout': 20} | -100.000 | 0.000 |
| S1_S3_mirror_decoy_served | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | -40.000 | 0.008 |
| S1_S3_mirror_decoy_not_served | {'passed': 60} | {'slashed': 20} | {'passed': 20} | -20.000 | 0.010 |
| S2_stale | {'slashed': 60} | {'passed': 20} | {'passed': 20} | -60.000 | 0.000 |
| S4_outsource | {'passed': 60} | {'passed': 20} | {'passed': 20} | +1.600 | 0.681 |
| S7_no_dispute | {'passed': 60} | {'passed': 20} | {'passed': 20} | +0.000 | 0.680 |
| S8_follow | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | -40.000 | 0.006 |
| S9_no_check | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | -40.000 | 0.694 |
