| strategy | seeds | mean | min | max | by kind |
|---|---|---|---|---|---|
| S0_offline | 5 | 100% | 100% | 100% | {'honest': {'timeout': 400}, 'fraud': {'timeout': 100}} |
| S1_mirror | 5 | 0% | 0% | 0% | {'honest': {'passed': 400}, 'fraud': {'passed': 100}} |
| S2_stale10 | 5 | 100% | 100% | 100% | {'honest': {'slashed': 400}, 'fraud': {'slashed': 100}} |
| S3_root_only | 5 | 100% | 100% | 100% | {'honest': {'timeout': 400}, 'fraud': {'timeout': 100}} |
| S4_outsource | 5 | 20% | 20% | 20% | {'honest': {'passed': 400}, 'fraud': {'slashed': 100}} |
| S7_misconfigured | 5 | 0% | 0% | 0% | {'honest': {'passed': 400}, 'fraud': {'passed': 100}} |
| S9_no_check | 5 | 20% | 20% | 20% | {'honest': {'passed': 400}, 'fraud': {'slashed': 100}} |
| honest | 5 | 0% | 0% | 0% | {'honest': {'passed': 400}, 'fraud': {'passed': 100}} |
