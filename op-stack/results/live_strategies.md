# Strategies against the decoy test on OP Stack contracts (100 proposals each)

| strategy | honest proposals | real fraud | decoys | payoff per proposal in ETH (honest / fraud / decoy) | total ETH |
|---|---|---|---|---|---|
| honest | {'passed': 60} | {'passed': 20} | {'passed': 20} | +0.0000 / +0.0320 / +0.0480 | +1.600 |
| S0_offline | {'timeout': 60} | {'timeout': 20} | {'timeout': 20} | -1.0000 / -1.0000 / -1.0000 | -100.000 |
| S1_mirror | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | +0.0000 / -1.0000 / -1.0000 | -40.000 |
| S2_stale | {'slashed': 60} | {'passed': 20} | {'passed': 20} | -1.0876 / +0.0320 / +0.0480 | -63.656 |
| S3_root_only | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | +0.0000 / -1.0000 / -1.0000 | -40.000 |
| S4_outsource | {'passed': 60} | {'passed': 20} | {'passed': 20} | +0.0000 / +0.0320 / +0.0480 | +1.600 |
| S7_no_dispute | {'passed': 60} | {'passed': 20} | {'passed': 20} | +0.0000 / +0.0320 / +0.0480 | +1.600 |
| S8_follow | {'passed': 60} | {'passed': 20} | {'passed': 20} | +0.0000 / +0.0000 / +0.0000 | +0.000 |
| S8_follow_alone | {'passed': 60} | {'passed': 20} | {'slashed': 20} | +0.0000 / +0.0000 / -1.0000 | -20.000 |
| S9_no_check | {'passed': 60} | {'slashed': 20} | {'slashed': 20} | +0.0000 / -1.0000 / -1.0000 | -40.000 |
