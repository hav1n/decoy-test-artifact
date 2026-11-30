import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, S7, HONEST


def run(strat, kinds, mech="drill", seed=3):
    tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism=mech, M=1)
    chain = Chain(size=120, churn=0.05, seed=seed)
    for _ in range(max(1, strat.lag)): chain.advance()
    tb.strategy[tb.validators[1]] = strat
    recs = []
    for k in kinds:
        e = chain.advance(fraud=(k == "fraud"), decoy=(k == "decoy"))
        idx, trig, cid, root = tb.commit(chain, e, force_target=1)
        recs.append(tb.run_challenge(chain, e, cid))
    return tb, recs


def test_honest_wins_the_game_and_keeps_its_bond():
    tb, recs = run(HONEST, ["honest", "decoy", "fraud", "decoy"])
    assert [r["outcome"] for r in recs] == ["passed"] * 4
    assert [r["game"] for r in recs] == [None, "won", None, "won"]
    assert all(r["stake_delta"] == 0 for r in recs)
    assert recs[1]["revoked"] and recs[1]["rounds"] >= 6


def test_broken_pipeline_gives_the_right_verdict_and_loses_the_game():
    tb, recs = run(S7, ["honest", "decoy", "decoy"])
    assert recs[0]["outcome"] == "passed"
    for r in recs[1:]:
        assert r["verdict_invalid"] and r["game"] == "lost" and r["outcome"] in ("timeout", "slashed") and r["stake_delta"] < 0


def test_mirror_and_root_only_miss_the_decoy():
    for s in (S1, S3):
        tb, recs = run(s, ["honest", "decoy"])
        assert recs[0]["outcome"] == "passed" and recs[1]["outcome"] in ("timeout", "slashed") and recs[1]["game"] is None


def test_offline_times_out_and_outsourcing_passes():
    tb, recs = run(S0, ["honest", "decoy"]); assert all(r["outcome"] == "timeout" for r in recs)
    tb, recs = run(S4, ["honest", "decoy"]); assert [r["outcome"] for r in recs] == ["passed", "passed"] and recs[1]["game"] == "won"


def test_stale_validator_fails():
    tb, recs = run(S2(10), ["honest", "decoy"])
    assert recs[0]["outcome"] == "slashed" and recs[1]["outcome"] in ("timeout", "slashed")


def test_validator_that_disputes_a_correct_step_loses():
    """A validator that bisects with a wrong trace ends on a step the proposer computed correctly."""
    from sim import mech_drill as R
    tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism="drill", M=1)
    chain = Chain(size=120, churn=0.05, seed=4); chain.advance()
    e = chain.advance(decoy=True)
    idx, trig, cid, root = tb.commit(chain, e, force_target=1)
    v = tb.validators[1]
    from eth_abi import encode
    tb._tx(tb.contract.functions.respond(cid, encode(["bool", "uint256"], [True, chain.fork_points[e]])), v)
    wrong = list(chain.true_states[e]); wrong[0] ^= 1          # trace differs from the first step
    res, _ = R.play(tb, tb.contract, cid, chain, e, v, wrong)
    assert res == 2 or chain.fork_points[e] == 0


def test_composition_with_key_binding():
    for s, want in ((HONEST, False), (S7, True), (S1, True)):
        tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism="combo", M=1)
        tb.leader = tb.validators[4]; tb.leader_betrays = True
        chain = Chain(size=120, churn=0.05, seed=5); chain.advance()
        pen = False
        for k in ["honest", "decoy"]:
            e = chain.advance(decoy=(k == "decoy"))
            idx, trig, cid, root = tb.commit(chain, e, force_target=1)
            r = tb.mech.run_challenge(tb, chain, e, cid, strat=s)
            pen |= r["kb"]["outcome"] in ("timeout", "slashed", "seized") or r["drill"]["outcome"] in ("timeout", "slashed")
        assert pen == want, (s.name, pen)
    # outsourcing passes the drill and is caught by the key-bound part
    tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism="combo", M=1)
    tb.leader = tb.validators[4]; tb.leader_betrays = True
    chain = Chain(size=120, churn=0.05, seed=5); chain.advance()
    e = chain.advance(decoy=True)
    idx, trig, cid, root = tb.commit(chain, e, force_target=1)
    r = tb.mech.run_challenge(tb, chain, e, cid, strat=S4)
    assert r["drill"]["outcome"] == "passed" and r["kb"]["outcome"] == "seized"
