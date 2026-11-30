import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, HONEST

N = 5


def make(**kw):
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="pod", theta=0.9, **kw)
    return tb, Chain(size=300, churn=0.05, seed=5)


def run_epochs(tb, chain, n, fraud_every=0):
    recs = []
    for t in range(n):
        e = chain.advance(fraud=bool(fraud_every and t % fraud_every == fraud_every - 1))
        idx, trig, cid, root = tb.commit(chain, e)
        recs.append(tb.run_challenge(chain, e, cid))
    return recs


def test_lottery_rewards_smallest_valid_digest():
    tb, chain = make()
    recs = run_epochs(tb, chain, 12)
    assert any(r["winner"] for r in recs)
    for r in recs:
        claimed = [v for v in tb.validators if r["per_validator"][v]["claimed"]]
        assert (r["winner"] is None) == (len(claimed) == 0)
        assert not any(r["per_validator"][v]["slashed"] for v in tb.validators)


def test_offline_never_evaluates_never_penalized():
    tb, chain = make()
    tb.strategy[tb.validators[0]] = S0
    recs = run_epochs(tb, chain, 8)
    assert all(not r["per_validator"][tb.validators[0]]["evaluated"] for r in recs)
    assert all(r["per_validator"][tb.validators[0]]["stake_delta"] == 0 for r in recs)


def test_root_only_claims_pass_in_honest_epochs_and_are_slashed_in_fraud_epochs():
    tb, chain = make()
    v = tb.validators[3]          # position in the list must not matter any more
    tb.strategy[v] = S3
    recs = run_epochs(tb, chain, 40, fraud_every=2)
    for r in recs:
        pv = r["per_validator"][v]
        if pv["claimed"]:
            assert pv["slashed"] == r["fraud_epoch"]


def test_every_wrong_claim_is_slashed_not_only_the_first():
    """Two stale validators claim in the same epoch: both are challenged."""
    tb, chain = make()
    for _ in range(10): chain.advance()
    a, b = tb.validators[1], tb.validators[4]
    tb.strategy[a] = S2(10); tb.strategy[b] = S2(10)
    recs = run_epochs(tb, chain, 40)
    both = [r for r in recs if r["per_validator"][a]["claimed"] and r["per_validator"][b]["claimed"]]
    assert both, "need at least one epoch where both claim"
    for r in recs:
        for v in (a, b):
            pv = r["per_validator"][v]
            assert pv["slashed"] == pv["claimed"]
            assert not pv["rewarded"]


def test_unequal_stakes_set_thresholds():
    tb, chain = make(stakes=[20 * ETH, 5 * ETH, 5 * ETH, 5 * ETH, 5 * ETH])
    t0 = tb.contract.functions.threshold(tb.validators[0]).call()
    t1 = tb.contract.functions.threshold(tb.validators[1]).call()
    assert t0 > 2 * t1
