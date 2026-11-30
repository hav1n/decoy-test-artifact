# Decoy on OP Stack: incentive model and parameters

Constants: ETH 3691 USD, 1.855 gwei, 720 proposals per month, root bond 295 USD, attack bond 323 USD, net prize of a first challenger without R 292.8 USD.

## Formula against simulation (USD per month, one validator)

| q | D | B | R | h | verify, formula | simulated | follow, formula | simulated | attest blindly, formula | simulated |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.0 | 4.0 | 3691 | 0 | 10 | -424.3 | -422.5 | -41.4 | -41.4 | -1517.7 | -1489.1 |
| 0.2 | 20.0 | 3691 | 0 | 10 | 77.3 | 76.2 | -8.3 | -8.3 | -1484.7 | -1499.4 |
| 1.0 | 10.0 | 1846 | 300 | 5 | 644.1 | 627.8 | -41.5 | -41.5 | -1886.8 | -1933.4 |

## Verifiers in equilibrium (N = 10, c = 500, q = 1)

| decoys and prize R in ETH | with a bond of 1 ETH | without a bond |
|---|---|---|
| D=1, R=0.0 | 1 | 0 |
| D=1, R=0.1 | 1 | 1 |
| D=1, R=0.3 | 2 | 2 |
| D=2, R=0.0 | 1 | 1 |
| D=2, R=0.1 | 2 | 2 |
| D=2, R=0.3 | 5 | 5 |
| D=3.5, R=0.0 | 2 | 2 |
| D=3.5, R=0.1 | 4 | 4 |
| D=3.5, R=0.3 | 9 | 9 |
| D=5, R=0.0 | 2 | 2 |
| D=5, R=0.1 | 6 | 6 |
| D=5, R=0.3 | 10 | 10 |
| D=10, R=0.0 | 5 | 5 |
| D=10, R=0.1 | 10 | 10 |
| D=10, R=0.3 | 10 | 10 |
| D=17, R=0.0 | 9 | 9 |
| D=17, R=0.1 | 10 | 10 |
| D=17, R=0.3 | 10 | 10 |
| D=20, R=0.0 | 10 | 10 |
| D=20, R=0.1 | 10 | 10 |
| D=20, R=0.3 | 10 | 10 |

## Designs

| scenario | q | decoys per month | bond (ETH) | prize R (ETH) | verifiers in equilibrium | stake locked, mean (ETH) | stake locked, 99th percentile (ETH) | proposer gas | validators gas | transfers | proposer outlay | delay to find a failure (months) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A. failure found within 3 months, no prize beyond the root bond | 0.96 | 3.5 | 0.806 | 0.000 | 2 | 6.50 | 12.10 | 357 | 408 | 1033 | 1391 | 2.98 |
| B. failure found within 1 month, no prize beyond the root bond | 1.0 | 10.0 | 0.271 | 0.000 | 5 | 2.28 | 4.33 | 379 | 445 | 2953 | 3331 | 1.00 |
| C. as A, with a prize at which all ten verify | 0.29 | 11.5 | 0.812 | 0.038 | 10 | 1.98 | 5.69 | 220 | 155 | 5029 | 5248 | 3.00 |
| D. as A with 30 validators | 1.0 | 10.0 | 0.813 | 0.000 | 5 | 2.28 | 5.69 | 379 | 445 | 2953 | 3331 | 3.00 |
| E. as C with 30 validators | 0.46 | 21.75 | 0.812 | 0.108 | 30 | 1.05 | 4.06 | 283 | 257 | 15054 | 15337 | 3.00 |

## Safety target

| case | largest tolerable share of time a validator is failed | decoy tests per validator and month | decoys per month at q = 1 |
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

## Low sampling rate

q = 0.01, D = 10: gas 180 USD per month, 0.010 decoy tests per validator and month.
