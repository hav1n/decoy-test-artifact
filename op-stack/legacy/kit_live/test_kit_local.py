"""The devnet kit, end to end, against the published OP contracts on anvil and a mock op-node."""
import sys, os, json, random, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from eth_account import Account
from op.chain import Chain, ETH, DAY
from kit import mock_opnode
from kit.common import load_config
from kit import deploy as kdeploy, preflight, run as krun

Account.enable_unaudited_hdwallet_features()
MN = "test test test test test test test test test test test junk"
key = lambda i: Account.from_mnemonic(MN, account_path=f"m/44'/60'/0'/0/{i}").key.hex()


def test_kit_end_to_end():
    c = Chain(port=8660)
    mock_opnode.State.manual = 5000
    mock_opnode.serve(9660, background=True)
    d = tempfile.mkdtemp()
    cfg = {"l1_rpc": "http://127.0.0.1:8660", "rollup_rpc": "http://127.0.0.1:9660", "factory": c.factory.address, "game_type": 0,
           "keys": {"deployer": key(20), "proposer": key(21), "issuer": key(22), "keeper": key(23), "validators": [key(24), key(25), key(26), key(27)]},
           "params": {"sample_bps": 10000, "bond_eth": 1.0, "reward_eth": 0.0, "deposit_eth": 1.0, "verdict_seconds": 3600,
                      "max_window_seconds": 3600, "max_reveal_seconds": 2 * DAY, "stake_eth": 10.0},
           "proposal_interval_seconds": 900, "decoy_rate_per_step": 1.0, "strategies": ["honest", "mirror", "offline", "follow"],
           "run_own_proposer": True, "challenge_all": True}
    path = os.path.join(d, "config.json"); json.dump(cfg, open(path, "w"))
    assert preflight.main(path)
    kdeploy.main(path)
    cfg = load_config(path)
    from kit.agents import ValidatorAgent
    ValidatorAgent.FOLLOW_MARGIN = 900               # the test advances time in steps of 400 seconds
    l1, agents = krun.build(cfg, seed=1)
    settled = []
    def step(only=None):
        for a in agents:
            if only and type(a).__name__ not in only: continue
            res = a.step()
            for r in (res if isinstance(res, list) else [res] if res else []):
                if r.get("did") == "settled": settled.append(r)
    for rnd in range(90):
        mock_opnode.State.manual += 10
        step()
        c.warp(400)
        if rnd % 15 == 14:
            # Time is about to jump by days. Let every open verdict window close first: no new decoy is started,
            # a registered one is posted and answered, and a follower reaches its deadline.
            decoy = next(a for a in agents if type(a).__name__ == "DecoyAgent")
            rate, decoy.rate = decoy.rate, 0.0
            for _ in range(14):
                mock_opnode.State.manual += 10
                step(only=("ValidatorAgent", "DecoyAgent", "Keeper")); c.warp(400)
            decoy.rate = rate
            c.warp(4 * DAY)                            # let the clocks of the games run out
    vals = cfg["deployment"]["validators"]; strat = dict(zip(vals, cfg["strategies"]))
    by = {}
    for r in settled: by.setdefault((strat[r["validator"]], r["decoy"]), set()).add(r["outcome"])
    print({k: v for k, v in by.items()}, len(settled))
    assert len(settled) >= 10
    assert by.get(("honest", False), {0}) == {0} and by.get(("honest", True), {0}) == {0}
    assert by.get(("follow", False), {0}) == {0} and by.get(("follow", True), {0}) == {0}      # passes behind the honest validator
    assert by.get(("mirror", False), {0}) == {0}
    assert ("mirror", True) not in by or by[("mirror", True)] == {2}
    assert by.get(("offline", False)) == {1}
    assert any(k[1] for k in by), "no decoy was settled"
    reg = l1.registry()
    assert reg.functions.stakeOf(vals[2]).call() < reg.functions.stakeOf(vals[0]).call()      # bonds of open instances are still locked
    c.stop()
