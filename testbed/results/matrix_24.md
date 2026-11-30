# Mechanism × strategy matrix — measured (trials=24, N=5)

● caught (≥90% penalized) · ◐ partial · ○ missed (≤10%) · — not run

RAT/KB-RAT: fraction of targeted epochs penalized. Decoy: fraction of DECOY epochs penalized (per-epoch deterrence = that × π_d). PoD-like: fraction of lottery wins slashed (0 evaluations = ●).

| | honest | S0 offline | S1 mirror | S2 stale10 | S3 root only | S4 outsource | S5 delegate | S7 misconfigured | S8 collude | S6 sybil |
|---|---|---|---|---|---|---|---|---|---|---|
| **RAT** | ○ 0% | ● 100% | ○ 0% | ◐ 25% | ● 100% | ○ 0% | ○ 0% | ○ 0% | ○ 0% | — |
| **KB-RAT** | ○ 0% | ● 100% | ○ 0% | ◐ 46% | ● 100% | ● 100% | ● 100% | ○ 0% | ● 100% | — |
| **PoD-like** | ○ 0% | ● 100% | ◐ 25% | ◐ 57% | ◐ 25% | ○ 0% | — | ○ 0% | — | ○ 0% |
| **Decoy** | ○ 0% | ● 100% | ● 100% | ● 100% | ● 100% | ○ 0% | ○ 0% | ○ 0% | ○ 0% | — |

## Notes per cell

- RAT × honest: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}}
- RAT × S0_offline: ● by epoch kind: {'honest': {'timeout': 19}, 'fraud': {'timeout': 5}}
- RAT × S1_mirror: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}}
- RAT × S2_stale10: ◐ by epoch kind: {'honest': {'slashed': 6, 'passed': 13}, 'fraud': {'passed': 5}}
- RAT × S3_root_only: ● by epoch kind: {'honest': {'timeout': 19}, 'fraud': {'timeout': 5}}
- RAT × S4_outsource: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}}
- RAT × S5_delegate: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}} (no key binding: identical to S4)
- RAT × S7_misconfigured: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}}
- RAT × S8_collude: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}} (no key binding: identical to S4)
- KB-RAT × honest: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}}
- KB-RAT × S0_offline: ● by epoch kind: {'honest': {'timeout': 19}, 'fraud': {'timeout': 5}}
- KB-RAT × S1_mirror: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}}
- KB-RAT × S2_stale10: ◐ by epoch kind: {'honest': {'passed': 8, 'slashed': 11}, 'fraud': {'passed': 5}}
- KB-RAT × S3_root_only: ● by epoch kind: {'honest': {'timeout': 19}, 'fraud': {'timeout': 5}}
- KB-RAT × S4_outsource: ● by epoch kind: {'honest': {'seized': 19}, 'fraud': {'seized': 5}} exposed=100%
- KB-RAT × S5_delegate: ● by epoch kind: {'honest': {'seized': 19}, 'fraud': {'seized': 5}} exposed=100%
- KB-RAT × S7_misconfigured: ○ by epoch kind: {'honest': {'passed': 19}, 'fraud': {'passed': 5}}
- KB-RAT × S8_collude: ● by epoch kind: {'honest': {'seized': 19}, 'fraud': {'seized': 5}} exposed=100%
- Decoy × honest: ○ by epoch kind: {'honest': {'passed': 15}, 'fraud': {'passed': 5}, 'decoy': {'passed': 4}}
- Decoy × S0_offline: ● by epoch kind: {'honest': {'timeout': 15}, 'fraud': {'timeout': 5}, 'decoy': {'timeout': 4}}
- Decoy × S1_mirror: ● by epoch kind: {'honest': {'passed': 15}, 'fraud': {'passed': 5}, 'decoy': {'slashed': 4}}
- Decoy × S2_stale10: ● by epoch kind: {'honest': {'slashed': 15}, 'fraud': {'passed': 5}, 'decoy': {'slashed': 4}}
- Decoy × S3_root_only: ● by epoch kind: {'honest': {'passed': 15}, 'fraud': {'passed': 5}, 'decoy': {'slashed': 4}}
- Decoy × S4_outsource: ○ by epoch kind: {'honest': {'passed': 15}, 'fraud': {'passed': 5}, 'decoy': {'passed': 4}}
- Decoy × S5_delegate: ○ by epoch kind: {'honest': {'passed': 15}, 'fraud': {'passed': 5}, 'decoy': {'passed': 4}} (no key binding: identical to S4)
- Decoy × S7_misconfigured: ○ by epoch kind: {'honest': {'passed': 15}, 'fraud': {'passed': 5}, 'decoy': {'passed': 4}}
- Decoy × S8_collude: ○ by epoch kind: {'honest': {'passed': 15}, 'fraud': {'passed': 5}, 'decoy': {'passed': 4}} (no key binding: identical to S4)
- PoD-like × honest: ○ evaluated=24 wins=7 rewarded=4 slashed=0 fraud-epoch wins=1 of which slashed=0
- PoD-like × S0_offline: ● evaluated=0 wins=0 rewarded=0 slashed=0 fraud-epoch wins=0 of which slashed=0
- PoD-like × S1_mirror: ◐ evaluated=24 wins=8 rewarded=3 slashed=2 fraud-epoch wins=2 of which slashed=2
- PoD-like × S2_stale10: ◐ evaluated=24 wins=7 rewarded=0 slashed=4 fraud-epoch wins=1 of which slashed=1
- PoD-like × S3_root_only: ◐ evaluated=24 wins=8 rewarded=3 slashed=2 fraud-epoch wins=2 of which slashed=2
- PoD-like × S4_outsource: ○ evaluated=24 wins=7 rewarded=4 slashed=0 fraud-epoch wins=1 of which slashed=0
- PoD-like × S6_sybil: ○ evaluated=24 wins=7 rewarded=4 slashed=0 fraud-epoch wins=1 of which slashed=0
- PoD-like × S7_misconfigured: ○ evaluated=24 wins=7 rewarded=4 slashed=0 fraud-epoch wins=1 of which slashed=0

## Gas by mechanism (honest run, mean)

| mechanism | call | mean gas |
|---|---|---|
| RAT | commit | 278,494 |
| RAT | respond | 74,301 |
| RAT | settle | 36,195 |
| KB-RAT | commit | 274,608 |
| KB-RAT | commit_answer | 75,720 |
| KB-RAT | reveal | 115,498 |
| KB-RAT | settle | 38,410 |
| PoD-like | commit | 148,734 |
| PoD-like | claim | 118,749 |
| PoD-like | settle | 102,522 |
| Decoy | commit | 273,778 |
| Decoy | verdict | 42,084 |
| Decoy | settle | 72,436 |
| Decoy | precommit | 149,372 |
| Decoy | reveal | 135,439 |
