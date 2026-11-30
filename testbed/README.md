# Common testbed for attention mechanisms

Runs attention mechanisms behind one interface (`IAttentionMechanism`) against one set of
lazy-validator strategies (S0–S8) on an **in-process EVM** (py-evm via eth-tester), so the
mechanism × strategy matrix can be filled without a devnet. The same contracts hook into the
OP Stack `DisputeGameFactory.create()` on the Kurtosis devnet by replacing `CommitmentHub`.

## Layout
```
contracts/
  IAttentionMechanism.sol   plug-in interface (onCommit / respond / verifyOrDispute / settle / status)
  ValidatorRegistry.sol     shared stake, uniform + stake-weighted selection, lock/slash/slashTo
  StateProof.sol            IStateProofVerifier + SortedMerkleVerifier (testbed stand-in for MPT)
  Randomness.sol            BlockhashRandomness (production-faithful) + MockRandomness (reproducible)
  CommitmentHub.sol         stand-in for DisputeGameFactory; revokeOutput/canFinalize for Decoy
  RAT2.sol                  RAT with the response of its public description: the two children of the state root.
                            This is the RAT row of the paper (sim/mech_rat2.py, experiments/run_rat2.py, tests/test_rat2.py)
  RAT.sol                   a closest-key variant of RAT (uniform selection, strict closer-key dispute); not reported in the paper
  KBRAT.sol                 key-bound RAT: VRF(ECDSA) target, commit–reveal, pre-commit claim (C2), lex closer (C1),
                            stake-weighted selection (C3), fraud exemption (D5)
  PoDLike.sol               Proof-of-Diligence-style lottery: VRF(ECDSA) on (root‖trace), threshold φ(α), trace oracle
  Decoy.sol                 pre-committed invalid commitment (L4 test): window-bound pre-commit, verdict+fork point,
                            reveal/revoke, voidPrecommit, canFinalize invariant, false-alarm dispute
sim/
  state.py                  L2 state model: sorted 256-bit keys, churn per epoch, SortedMerkle proofs, fraud epochs
  strategies.py             S0 offline, S1 mirror, S2 stale(k), S3 root-only, S4 outsource, S5 delegate, S7 misconfigured,
                            S8 collude, honest — with answer() (RAT), roots() (PoD), verdict() (Decoy)
  harness.py                generic deploy + run epochs + Meter; validators are eth_account keys (ECDSA ≈ VRF)
  mech_rat.py / mech_kbrat.py / mech_pod.py / mech_decoy.py   mechanism runners
tests/                      39 tests (rat 12, pod 5, kbrat 12, decoy 10)
experiments/run_rat_row.py  RAT row + staleness sweep
experiments/run_matrix.py   full mechanism × strategy matrix -> results/matrix.{json,md}
```

## Run
```
npm install            # solc-js
node compile.js        # -> build/artifacts.json
pip install web3 eth-tester py-evm pytest
python -m pytest tests -q
TRIALS=45 python experiments/run_rat_row.py
```

## Simplifications
- State = sorted key set with a binary Merkle commitment, not an MPT. Mechanism logic (closest key,
  non-inclusion / closer-key disputes, optimistic refund, bond flow) is unchanged; only the proof
  verifier is swapped. Gas for proof verification therefore differs from the OP Stack numbers.
- Fraud = one spurious key inserted into the posted state (invalid transition that a re-executing
  node detects as a root mismatch).
- Disputers are the other validators; the first able to prove wins (ordered abstraction, as in the paper).
- MockRandomness forces triggers and targets for reproducibility; BlockhashRandomness is the
  production path and is deployed but not used in experiments.

## Also
`bench-ipa/` Rust (arkworks bn254) IPA prover benchmark: `cargo run --release -- 14` -> results_ipa.jsonl
`experiments/normalize_costs.py` -> results/costs.md, frontier.json; figures in results/fig4_frontier.*, fig5_cache_survival.*

## Strengthened measurements (v2)

The numbers in the paper come from these scripts. `results/matrix.*` is the earlier single-seed run and is superseded.

- `experiments/run_seeds.py <shard> <nshards>`: every cell with five seeds, the sensitivity cells (mirror without a trace root, betraying provider under PoD-like, loyal leader under KB-RAT) and the PoD-like sybil runs. One json per job in `results/seeds/`.
- `experiments/aggregate.py`: `results/matrix_seeds.md`, `results/matrix_seeds.json`.
- `experiments/run_pod_and_sybil.py`: per-claim accounting for PoD-like and the sybil runs for the sampling mechanisms (`results/sybil.json`).
- `experiments/run_costs.py`: gas at N = 10 without the hook, with the hook and no challenge, and with a challenge, plus gas against the size of the state (`results/costs_measured.json`).
- `experiments/normalize_costs2.py`: monthly costs (`results/costs2.json`). `experiments/make_figures.py`: frontier figure.
- `experiments/cache_skew.py`: survival of a stale answer under three models of change (`results/cache_skew.json`).

PoD-like now records every claim, lets any claim be challenged, and rewards the smallest digest relative to the threshold of the claimant.

## Derived threat model, dispute drill and selection criteria (v3)

- `experiments/threat_enum.py`: enumerates the 144 configurations of a validator and derives the ten strategies (`results/threat_enum.md`).
- `contracts/Drill.sol`, `contracts/Router.sol`, `sim/mech_drill.py`, `sim/mech_combo.py`, `tests/test_drill.py`: the dispute drill and its composition with KB-RAT.
- `experiments/run_drill.py <shard> <nshards>` and `run_drill.py costs`: five seeds per cell (`results/seeds_drill/`, `results/matrix_drill.json`) and gas (`results/costs_drill.json`).
- `experiments/run_s9.py`: the strategy S9 under all six rows (`results/seeds_s9/`). `experiments/run_sybil_drill.py`: sybil runs for the drill rows.
- `experiments/normalize_costs3.py`: monthly cost of the drill rows, break-even table and the comparison with validity proofs (`results/costs3.json`).

## Literature check (v4)

- PoD-like now follows the two payment rules of the paper. `rule = 1` pays the smallest digest (deployed BountyManager, default), `rule = 0` pays every valid claim (analysis in the paper). `experiments/run_pod_final.py` reruns the rows and the sybil cases under both rules (`results/seeds_pod/`), and `results/costs_pod_rules.json` holds the gas.

## Relation to the paper

The paper reports the rows RAT (`RAT2.sol`), PoD-like, RAT with key binding (`KBRAT.sol`) and Decoy (comparison table and monthly cost table),
and the derivation of the strategies (`experiments/threat_enum.py`). The dispute drill (`Drill.sol`, `Router.sol`,
`mech_drill.py`, `mech_combo.py`), the closest-key variant of RAT (`RAT.sol`), the IPA benchmark (`bench-ipa/`) and the cache survival runs are further
mechanisms and measurements on the same testbed that the paper does not report. They are kept because other scripts import them.
