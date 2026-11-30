# Decoy test, verdict before the game: incentive model and parameters

## Formula against simulation (USD per month, one validator)

| q | D | B | R | verify f | s | attest blindly f | s | flag blindly f | s |
|---|---|---|---|---|---|---|---|---|---|
| 1.0 | 4.0 | 3691 | 0 | -545.4 | -545.4 | -1521.8 | -1546.8 | -265797.4 | -265384.8 |
| 0.02 | 4.0 | 3691 | 0 | -501.0 | -501.0 | -1477.4 | -1502.3 | -5316.0 | -5309.6 |
| 0.05 | 10.0 | 738 | 400 | -102.5 | -104.3 | -740.7 | -734.0 | -2260.0 | -2271.1 |

## Smallest deterring bond at c = 500 without margin (ETH)

- N=5, D=2: 0.339
- N=5, D=5: 0.135
- N=5, D=10: 0.068
- N=5, D=20: 0.034
- N=10, D=2: 0.677
- N=10, D=5: 0.271
- N=10, D=10: 0.135
- N=10, D=20: 0.068
- N=30, D=2: 2.032
- N=30, D=5: 0.813
- N=30, D=10: 0.406
- N=30, D=20: 0.203

## Designs

| scenario | share of real proposals sampled | decoys | decoy share of sampled | price of skipping one check USD | bond ETH | reward ETH | stake mean ETH | stake p99 ETH | proposer gas | validators gas | transfers | outlay | delay months |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A. failure found within 3 months, validators not paid | 0.01 | 3.5 | 0.327 | 935 | 0.774 | 0.000 | 0.07 | 0.77 | 195 | 5 | 0 | 195 | 2.86 |
| B. failure found within 1 month, validators not paid | 0.028 | 10.0 | 0.332 | 332 | 0.271 | 0.000 | 0.06 | 0.54 | 213 | 15 | 0 | 213 | 1.00 |
| C. as A, the reward pays for validation | 0.02 | 3.5 | 0.196 | 559 | 0.387 | 0.387 | 0.07 | 0.77 | 200 | 10 | 5000 | 5200 | 2.86 |
| D. as B, every real proposal sampled | 1.0 | 10.0 | 0.014 | 14 | 0.271 | 0.000 | 2.28 | 4.33 | 745 | 455 | 0 | 745 | 1.00 |
| E. as A with 30 validators | 0.028 | 10.0 | 0.332 | 995 | 0.813 | 0.000 | 0.06 | 0.81 | 213 | 15 | 0 | 213 | 3.00 |

## Per-root game: payoff per sampled root (USD)

delta=1/3, B=1 ETH, R=0, cv=5

| model | formula | simulated |
|---|---|---|
| check every root | -5.0 | -5.0 |
| always valid | -1230.3 | -1230.9 |
| always invalid | -2460.7 | -2460.2 |
| guess at the decoy share | -1640.4 | -1636.0 |
| coin flip | -1845.5 | -1848.2 |
| check half, else valid | -617.7 | -623.2 |
| check 90%, else valid | -127.5 | -129.3 |
| check half, else guess | -822.7 | -820.1 |

delta=0.2, B=0.5 ETH, R=0.2 ETH, cv=5

| model | formula | simulated |
|---|---|---|
| check every root | 142.6 | 142.5 |
| always valid | -369.1 | -368.5 |
| always invalid | -1328.8 | -1329.3 |
| guess at the decoy share | -561.0 | -560.8 |
| coin flip | -848.9 | -850.2 |
| check half, else valid | -113.2 | -116.5 |
| check 90%, else valid | 91.5 | 91.5 |
| check half, else guess | -209.2 | -208.3 |

## Safety target

| case | share of time failed | tests per validator and month | decoys per month at q = 1 |
|---|---|---|---|
| N=3, eps=1e-06 | 0.010 | 9.90 | 29.7 |
| N=3, eps=1e-09 | 0.001 | 99.90 | 299.7 |
| N=5, eps=1e-06 | 0.063 | 1.48 | 7.4 |
| N=5, eps=1e-09 | 0.016 | 6.21 | 31.0 |
| N=10, eps=1e-06 | 0.251 | 0.30 | 3.0 |
| N=10, eps=1e-09 | 0.126 | 0.69 | 6.9 |
| N=20, eps=1e-06 | 0.501 | 0.10 | 2.0 |
| N=20, eps=1e-09 | 0.355 | 0.18 | 3.6 |
| N=30, eps=1e-06 | 0.631 | 0.06 | 1.8 |
| N=30, eps=1e-09 | 0.501 | 0.10 | 3.0 |

## Every real proposal sampled

qr = 1, D = 10: gas 1200 USD per month, mean locked stake 2.28 ETH at a bond of 0.271 ETH.
