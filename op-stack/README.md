# Decoy test on the OP Stack fault proof contracts

The L1 contracts are the published bytecode of `@eth-optimism/contracts-bedrock` 0.17.3
(DisputeGameFactory, FaultDisputeGame 1.2.0, AnchorStateRegistry, DelayedWETH, PreimageOracle, MIPS,
OptimismPortal2 3.10.0, SuperchainConfig, Proxy). None of them is modified. They run on a local anvil chain
with the configuration that the paper states (depth 73, split depth 30, clock 3.5 days, WETH delay 7 days, root bond 0.08 ETH).

Ours: `contracts/DecoyManager.sol` and `contracts/ValidatorRegistry.sol`. A sampled validator answers before any
dispute game for the root exists; a decoy never becomes a game.
`contracts/LiveDecoyManager.sol` (with `GuardianGate`) is the earlier variant in which a decoy is a live game. It is
kept with its tests (`tests/test_live_variant.py`), benchmarks (`experiments/live_*.py`, `results/live_*`) and kit
(`legacy/kit_live/`), because the paper reports what was measured on it.
`contracts/FakeGame.sol` is a test helper that poses as a dispute game.

## Setup

    npm install                       # OP artifacts, solc
    # an anvil binary (Foundry) must be on the PATH, or set ANVIL=/path/to/anvil
    pip install web3 eth-account rlp trie pytest matplotlib numpy z3-solver
    node compile.js                   # compiles contracts/ into build/artifacts.json

## Run

    python3 -m pytest tests -q                 # 38 tests: 19 for the design (with the devnet kit), 19 for the earlier variant
    python3 analysis/incentives_z3.py          # the 37 statements of the incentive analysis, proved with Z3
    python3 experiments/bench_gas.py           # results/gas.json
    python3 experiments/bench_strategies.py    # results/strategies.md
    python3 experiments/bench_game_depth.py    # results/game_depth.json, a dispute carried to depth 73
    python3 experiments/reward_model.py        # results/reward_model.md, results/fig_reward.png

## Not covered

No L2 node, no op-proposer or op-challenger integration, no `step` with a Cannon witness. Outputs are opaque
hashes; a "valid" and an "invalid" root differ only in how the simulated parties treat them, and a game is decided
by which side makes the last move before the clocks end.

In this release the portal keeps the blacklist and the anchor registry adopts a game as soon as it resolves for
the defender, whether or not it is blacklisted. Later releases keep the blacklist in the registry.

## Devnet kit

`kit/` holds what is needed to run the test against an OP devnet with a real L2: preflight, deploy, agents, report.
The kit has been run only against the published contracts on anvil with a stand-in for the rollup node.
