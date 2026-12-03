# Artifact: Is Anyone Watching? A Decoy Test for Optimistic Rollup Validators

Anonymous artifact for the submission. Two parts.

    op-stack/   the decoy test on the published OP Stack fault proof contracts (Sections 4 to 7 of the paper)
    testbed/    the common testbed on which the test is compared with other attention mechanisms (Section 7.6)

Each part has its own README with setup and commands. Both need Node.js (solc), Python 3.10 or later, and pytest.
`op-stack/` also needs an `anvil` binary (Foundry).

## Layout of `op-stack/`

    contracts/DecoyManager.sol        the manager (Section 4)
    contracts/ValidatorRegistry.sol   stakes of the validators
    contracts/LiveDecoyManager.sol    the earlier variant in which a decoy is a live game (Section 7.5)
    contracts/FakeGame.sol            test helper
    contracts/L2.sol                  the message passer and the token of the small L2
    op/                               deployment of the published OP Stack bytecode on a local chain, withdrawal proofs,
                                      and the small L2 of the evaluation (l2.py): execution, batches on L1, derivation
    tests/                            41 tests: 22 for the design, 19 for the earlier variant
    experiments/                      benchmark scripts
    analysis/incentives_z3.py         SMT check of the incentive analysis (Section 5)
    kit/                              agents (proposer, validator, keeper), deployment and report scripts
    legacy/kit_live/                  agents of the earlier variant
    results/                          outputs of the scripts, as used in the paper

## Where each result of the paper comes from

| Paper | Command (run in the directory named) | Output |
|---|---|---|
| Safety, Section 7.2 | `op-stack`: `python3 -m pytest tests/test_decoy_op.py tests/test_rollup.py -q` | test results |
| Gas per call, Table 5 | `op-stack`: `python3 experiments/bench_gas.py` | `results/gas.json` |
| Strategies on the real contracts with an executed L2, Table 6 | `op-stack`: `python3 experiments/bench_rollup.py` | `results/rollup_strategies.md` |
| The same with stand-in nodes that serve one hash per block (not in the paper) | `op-stack`: `python3 experiments/bench_strategies.py` | `results/strategies.md` |
| Cost of checking a root, Section 7.4 | `op-stack`: `python3 experiments/bench_checkcost.py` | `results/checkcost.md` |
| Advantage of a validator that does not execute, Section 8 | `op-stack`: `python3 experiments/bench_advantage.py` | `results/advantage.md` |
| On-chain fields and gas of decoys and real roots (not in the paper) | `op-stack`: `python3 experiments/bench_observables.py` | `results/observables.md` |
| Earlier variant, Section 7.5 | `op-stack`: `python3 -m pytest tests/test_live_variant.py -q`, `experiments/live_*.py` | `results/live_*` |
| Cost of the full dispute, Section 7.7 | `op-stack`: `python3 experiments/bench_game_depth.py` | `results/game_depth.json` |
| Designs, Table 4 | `op-stack`: `python3 experiments/reward_model.py` | `results/reward_model.md`, `results/fig_reward.png` |
| SMT check, Section 5 | `op-stack`: `python3 analysis/incentives_z3.py` | 37 lines `proved` |
| Comparison, Table 7 | `testbed`: `python3 experiments/run_seeds.py 0 1`, `run_s9.py`, `aggregate.py`; RAT row: `run_rat2.py 0 1`, `run_rat2.py aggregate` | `results/matrix_seeds.md`, `results/rat2_row.md` |
| Monthly costs of RAT, its variant and the lottery, Section 7.6 | `testbed`: `python3 experiments/run_costs.py`, `normalize_costs2.py`; RAT: `run_rat2.py costs` | `results/costs2.json`, `results/costs_rat2.json` |
| Decoy columns of Table 8 | `op-stack`: `experiments/reward_model.py`; the column for one week is `costs(10, 2*43.5/720, 43.5, 0)` and `bond_min(10, 43.5, 0, 500)` | `results/reward_model.md` |
| Derivation of the strategies, Appendix | `testbed`: `python3 experiments/threat_enum.py` | `results/threat_enum.md` |

## Not covered

The L2 is a small rollup on a development node and not the node software of the OP Stack. There is no integration
with op-proposer or op-challenger, and no `step` with a witness of the fault proof program.
The paper states these limits in Sections 6 and 7.8.
