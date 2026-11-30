# Strengthened measurements

## PoD-like rows, per-claim accounting (100 epochs, 20% fraud)

| strategy | cell | claims | slashed | rewarded | honest epochs slashed/claims | fraud epochs slashed/claims |
|---|---|---|---|---|---|---|
| honest | ○ 0% | 33 | 0 | 19 | 0/28 | 0/5 |
| S0_offline | ● 100% | 0 | 0 | 0 | 0/0 | 0/0 |
| S1_mirror | ◐ 22% | 36 | 8 | 15 | 0/28 | 8/8 |
| S2_stale10 | ● 100% | 28 | 28 | 0 | 21/21 | 7/7 |
| S3_root_only | ◐ 22% | 36 | 8 | 15 | 0/28 | 8/8 |
| S4_outsource | ○ 0% | 33 | 0 | 19 | 0/28 | 0/5 |
| S7_misconfigured | ○ 0% | 33 | 0 | 19 | 0/28 | 0/5 |

## Sybil, operator level, PoD-like (400 honest epochs, one execution per epoch)

| identities | stake of operator (ETH) | claims | income per epoch (ETH) | relative to one identity |
|---|---|---|---|---|
| 1 (split) | 10 | 151 | 0.0198 | 1.00 |
| 2 (split) | 10 | 178 | 0.0177 | 0.90 |
| 4 (split) | 10 | 155 | 0.0143 | 0.72 |
| 2 (full stake each) | 20 | 266 | 0.0300 | 1.52 |
| 4 (full stake each) | 40 | 410 | 0.0430 | 2.18 |

## Sybil, sampling mechanisms (400 epochs; operator splits 10 ETH into two identities; stake share 25%, identity share 40%)

| mechanism | times operator selected | share | penalized |
|---|---|---|---|
| rat | 160 | 40% | 0 |
| kbrat | 100 | 25% | 0 |
| decoy | 160 | 40% | 0 |
