| strategy | valid (60) | fraud (20) | decoy (20) | payoff (ETH) |
|---|---|---|---|---|
| honest | {'passed': 60} | {'passed': 20} | {'passed': 20} | +1.600 |
| S0_offline | {'timeout': 60} | {'timeout': 20} | {'timeout': 20} | -100.000 |
| S1_mirror | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | -40.000 |
| S2_stale | {'slashed': 60} | {'passed': 20} | {'passed': 20} | -60.000 |
| S3_root_only | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | -40.000 |
| S4_outsource | {'passed': 60} | {'passed': 20} | {'passed': 20} | +1.600 |
| S7_no_dispute | {'passed': 60} | {'passed': 20} | {'passed': 20} | +0.000 |
| S8_follow | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | -40.000 |
| S9_no_check | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | -40.000 |
