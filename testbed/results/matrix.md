# Mechanism × strategy matrix — measured (trials=100, N=5)

● caught (≥90% penalized) · ◐ partial · ○ missed (≤10%) · — not run

RAT/KB-RAT: fraction of targeted epochs penalized. Decoy: fraction of DECOY epochs penalized (per-epoch deterrence = that × π_d). PoD-like: fraction of lottery wins slashed (0 evaluations = ●).

| | honest | S0 offline | S1 mirror | S2 stale10 | S3 root only | S4 outsource | S5 delegate | S7 misconfigured | S8 collude | S6 sybil |
|---|---|---|---|---|---|---|---|---|---|---|
| **RAT** | ○ 0% | ● 100% | ○ 0% | ◐ 46% | ● 100% | ○ 0% | ○ 0% | ○ 0% | ○ 0% | — |
| **KB-RAT** | ○ 0% | ● 100% | ○ 0% | ◐ 47% | ● 100% | ● 100% | ● 100% | ○ 0% | ● 100% | — |
| **PoD-like** | ○ 0% | ● 100% | ◐ 12% | ◐ 52% | ◐ 12% | ○ 0% | — | ○ 0% | — | ○ 0% |
| **Decoy** | ○ 0% | ● 100% | ● 100% | ● 100% | ● 100% | ○ 0% | ○ 0% | ○ 0% | ○ 0% | — |

## Notes per cell

- RAT × honest: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}}
- RAT × S0_offline: ● by epoch kind: {'honest': {'timeout': 80}, 'fraud': {'timeout': 20}}
- RAT × S1_mirror: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}}
- RAT × S2_stale10: ◐ by epoch kind: {'honest': {'slashed': 46, 'passed': 34}, 'fraud': {'passed': 20}}
- RAT × S3_root_only: ● by epoch kind: {'honest': {'timeout': 80}, 'fraud': {'timeout': 20}}
- RAT × S4_outsource: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}}
- RAT × S5_delegate: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}} (no key binding: identical to S4)
- RAT × S7_misconfigured: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}}
- RAT × S8_collude: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}} (no key binding: identical to S4)
- KB-RAT × honest: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}}
- KB-RAT × S0_offline: ● by epoch kind: {'honest': {'timeout': 80}, 'fraud': {'timeout': 20}}
- KB-RAT × S1_mirror: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}}
- KB-RAT × S2_stale10: ◐ by epoch kind: {'honest': {'passed': 33, 'slashed': 47}, 'fraud': {'passed': 20}}
- KB-RAT × S3_root_only: ● by epoch kind: {'honest': {'timeout': 80}, 'fraud': {'timeout': 20}}
- KB-RAT × S4_outsource: ● by epoch kind: {'honest': {'seized': 80}, 'fraud': {'seized': 20}} exposed=100%
- KB-RAT × S5_delegate: ● by epoch kind: {'honest': {'seized': 80}, 'fraud': {'seized': 20}} exposed=100%
- KB-RAT × S7_misconfigured: ○ by epoch kind: {'honest': {'passed': 80}, 'fraud': {'passed': 20}}
- KB-RAT × S8_collude: ● by epoch kind: {'honest': {'seized': 80}, 'fraud': {'seized': 20}} exposed=100%
- Decoy × honest: ○ by epoch kind: {'honest': {'passed': 60}, 'fraud': {'passed': 20}, 'decoy': {'passed': 20}}
- Decoy × S0_offline: ● by epoch kind: {'honest': {'timeout': 60}, 'fraud': {'timeout': 20}, 'decoy': {'timeout': 20}}
- Decoy × S1_mirror: ● by epoch kind: {'honest': {'passed': 60}, 'fraud': {'passed': 20}, 'decoy': {'slashed': 20}}
- Decoy × S2_stale10: ● by epoch kind: {'honest': {'slashed': 60}, 'fraud': {'passed': 20}, 'decoy': {'slashed': 20}}
- Decoy × S3_root_only: ● by epoch kind: {'honest': {'passed': 60}, 'fraud': {'passed': 20}, 'decoy': {'slashed': 20}}
- Decoy × S4_outsource: ○ by epoch kind: {'honest': {'passed': 60}, 'fraud': {'passed': 20}, 'decoy': {'passed': 20}}
- Decoy × S5_delegate: ○ by epoch kind: {'honest': {'passed': 60}, 'fraud': {'passed': 20}, 'decoy': {'passed': 20}} (no key binding: identical to S4)
- Decoy × S7_misconfigured: ○ by epoch kind: {'honest': {'passed': 60}, 'fraud': {'passed': 20}, 'decoy': {'passed': 20}}
- Decoy × S8_collude: ○ by epoch kind: {'honest': {'passed': 60}, 'fraud': {'passed': 20}, 'decoy': {'passed': 20}} (no key binding: identical to S4)
- PoD-like × honest: ○ evaluated=100 wins=32 rewarded=21 slashed=0 fraud-epoch wins=6 of which slashed=0
- PoD-like × S0_offline: ● evaluated=0 wins=0 rewarded=0 slashed=0 fraud-epoch wins=0 of which slashed=0
- PoD-like × S1_mirror: ◐ evaluated=100 wins=33 rewarded=15 slashed=4 fraud-epoch wins=4 of which slashed=4
- PoD-like × S2_stale10: ◐ evaluated=100 wins=40 rewarded=0 slashed=21 fraud-epoch wins=5 of which slashed=5
- PoD-like × S3_root_only: ◐ evaluated=100 wins=33 rewarded=15 slashed=4 fraud-epoch wins=4 of which slashed=4
- PoD-like × S4_outsource: ○ evaluated=100 wins=32 rewarded=21 slashed=0 fraud-epoch wins=6 of which slashed=0
- PoD-like × S6_sybil: ○ evaluated=100 wins=32 rewarded=21 slashed=0 fraud-epoch wins=6 of which slashed=0
- PoD-like × S7_misconfigured: ○ evaluated=100 wins=32 rewarded=21 slashed=0 fraud-epoch wins=6 of which slashed=0

## Gas by mechanism (honest run, mean)

| mechanism | call | mean gas |
|---|---|---|
| RAT | commit | 278,044 |
| RAT | respond | 74,301 |
| RAT | settle | 36,195 |
| KB-RAT | commit | 274,158 |
| KB-RAT | commit_answer | 75,722 |
| KB-RAT | reveal | 115,498 |
| KB-RAT | settle | 38,410 |
| PoD-like | commit | 148,826 |
| PoD-like | claim | 116,388 |
| PoD-like | settle | 102,936 |
| Decoy | commit | 273,327 |
| Decoy | verdict | 42,582 |
| Decoy | settle | 72,084 |
| Decoy | precommit | 145,959 |
| Decoy | reveal | 135,434 |
