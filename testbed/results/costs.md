# Normalized on-chain cost (USD/month), N=10, hourly commitments, ETH $3691, 1.855 gwei

| mechanism | assures | non-transferability | USD/month | basis |
|---|---|---|---|---|
| RAT | L1 state possession | none | 56 | measured gas, RAT constants |
| KB-RAT | L1 state possession | economic (bond seizure) | 61 | measured gas |
| Decoy (+RAT sampling) | L4 detection behaviour | none (combinable) | 75 | measured gas; π_d=10/month |
| PoD-like (testbed) | L1 root (claims L3) | economic (VRF key), collusion analysis | 2,389 | measured gas, θ=0.9, 2 claims/epoch |
| PoD (paper) | L1 root (claims L3) | economic | 3,747 | reported 380K gas/bounty, 2 bounties/epoch, RAT constants |
| ONTR (paper, prover only) | L3 trace knowledge | cryptographic (non-amortizable) | 6,552 | reported d_a=$0.91/h/identity, N=2^20, 10 identities |
| ONTR (paper, A=29 target) | L3 trace knowledge | cryptographic | 301,000 | reported, N=2^24, decreasing reward |
| TRACE/ONTR prover (our bench, extrapolated) | L3 | cryptographic | — | T(N) ≈ 160 µs/element on 2 cores → T(2^20) ≈ 168 s/proof (reference impl, unoptimized) |

## IPA prover benchmark (bn254, Bulletproofs-style, 2 cores)

| log N | T single (s) | 8 identities shared (s) | 8 identities key-bound (s) | ratio |
|---|---|---|---|---|
| 8 | 0.05 | 0.06 | 0.42 | 7.5× |
| 9 | 0.10 | 0.10 | 0.77 | 7.8× |
| 10 | 0.25 | 0.17 | 1.45 | 8.8× |
| 11 | 0.37 | 0.38 | 2.61 | 6.9× |
| 12 | 0.69 | 0.68 | 5.71 | 8.3× |
| 13 | 1.68 | 1.33 | 10.09 | 7.6× |
| 14 | 2.63 | 2.59 | 20.52 | 7.9× |

Key-bound proving costs ≈ k× for k identities (no shared folding); with a common challenge the folding is shared and k identities cost ≈ 1×. This is the non-amortizability ONTR formalizes, measured.
