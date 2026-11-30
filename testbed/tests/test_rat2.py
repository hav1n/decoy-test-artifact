"""RAT with the response of the public description: the two children of the state root."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S7, S9, HONEST


def one(strat, fraud=False):
    tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism="rat2", M=1)
    chain = Chain(size=200, churn=0.05, seed=5)
    for _ in range(max(1, strat.lag)): chain.advance()
    tb.strategy[tb.validators[1]] = strat
    e = chain.advance(fraud=fraud)
    idx, trig, cid, root = tb.commit(chain, e, force_target=1)
    assert trig
    return tb.run_challenge(chain, e, cid)


def test_honest_passes_in_an_honest_epoch():
    r = one(HONEST); assert r["outcome"] == "passed" and r["stake_delta"] == 0 and not r["mismatch"]

def test_honest_mismatches_in_a_fraud_epoch_and_is_refunded_after_joining_the_dispute():
    r = one(HONEST, fraud=True); assert r["mismatch"] and r["joined"] and r["outcome"] == "passed" and r["stake_delta"] == 0

def test_mirror_passes_in_a_fraud_epoch():
    r = one(S1, fraud=True); assert r["outcome"] == "passed" and not r["mismatch"]

def test_stale_validator_cannot_answer():
    r = one(S2(10)); assert r["mismatch"] and r["outcome"] == "slashed" and r["stake_delta"] == -ETH

def test_root_only_and_offline_time_out():
    assert one(S3)["outcome"] == "timeout" and one(S0)["outcome"] == "timeout"

def test_no_check_passes_without_fraud_and_is_slashed_in_a_fraud_epoch():
    assert one(S9)["outcome"] == "passed"
    r = one(S9, fraud=True); assert r["mismatch"] and r["outcome"] == "slashed"

def test_no_dispute_joins_and_is_refunded():
    r = one(S7, fraud=True); assert r["outcome"] == "passed"
