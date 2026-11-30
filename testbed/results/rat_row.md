# RAT row — measured (in-process EVM, SortedMerkle state model)

N=5, bond=1 ETH, s_D=0.5 ETH, trials=45/strategy, fraud every 3rd epoch, state 500 keys, churn 5%/epoch

| strategy | cell | penalized | outcomes (all) | honest epochs | fraud epochs | mean Δstake (ETH) |
|---|---|---|---|---|---|---|
| honest | ○ | 0% | {'passed': 45} | {'passed': 30} | {'passed': 15} | +0.00 |
| S0_offline | ● | 100% | {'timeout': 45} | {'timeout': 30} | {'timeout': 15} | -1.00 |
| S1_mirror | ○ | 0% | {'passed': 45} | {'passed': 30} | {'passed': 15} | +0.00 |
| S2_stale5 | ◐ | 24% | {'slashed': 11, 'passed': 34} | {'slashed': 11, 'passed': 19} | {'passed': 15} | -0.12 |
| S2_stale20 | ◐ | 53% | {'slashed': 24, 'passed': 21} | {'slashed': 24, 'passed': 6} | {'passed': 15} | -0.27 |
| S3_root_only | ● | 100% | {'timeout': 45} | {'timeout': 30} | {'timeout': 15} | -1.00 |
| S4_outsource | ○ | 0% | {'passed': 45} | {'passed': 30} | {'passed': 15} | +0.00 |

## S2 staleness sweep (slashed fraction vs lag)

| lag (epochs) | slashed |
|---|---|
| 1 | 14% |
| 2 | 27% |
| 5 | 23% |
| 10 | 59% |
| 20 | 41% |
| 40 | 68% |

## Gas (honest run)

| call | n | mean | min | max |
|---|---|---|---|---|
| commit | 45 | 278,218 | 277,891 | 292,191 |
| respond | 45 | 74,298 | 74,279 | 74,315 |
| settle | 45 | 36,196 | 36,185 | 36,197 |

## Gas (dispute paths)

| call | n | mean | min | max |
|---|---|---|---|---|
| dispute_noninclusion | 24 | 124,650 | 118,016 | 126,908 |
| dispute_closer | 6 | 119,842 | 119,832 | 119,856 |
