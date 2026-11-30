"""PoD-like runner: every validator evaluates the lottery each epoch; winners claim; honest
validators challenge a winner whose trace root is wrong (oracle = true trace root).

Per-epoch record counts, per validator: evaluated / won / claimed / slashed / rewarded.
Because PoD is all-validator, run_challenge records the whole epoch, keyed by the strategy
under test (tb.focus) for matrix classification.
"""
from eth_abi import encode
from eth_hash.auto import keccak
from .state import SortedMerkle
from .harness import ETH


def phi(theta: float, alpha: float) -> int:
    """φ(α) = 1 − (1−θ)^α in 1e18 fixed point."""
    return int((1 - (1 - theta) ** alpha) * 1e18)


def deploy(tb, reward=ETH // 10, sD=ETH // 2, theta=0.9, pool_eth=400, rule=1):
    c = tb._deploy("PoDLike", tb.registry.address, reward, sD, tb.t_resp, rule, value=pool_eth * ETH)
    total = sum(tb.stake(v) for v in tb.validators)
    for v in tb.validators:
        tb._tx(c.functions.setThreshold(v, phi(theta, tb.stake(v) / total)), tb.deployer)
    return c


def pre_commit(tb, chain, epoch):
    """TraceOracle: set the true trace root for the index about to be committed."""
    r = SortedMerkle(chain.true_states[epoch]).root
    tb._tx(tb.contract.functions.setTrueTrace(tb.next_index(), keccak(b"trace" + r)), tb.deployer)


def run_challenge(tb, chain, epoch, cid):
    I = tb.contract.functions.inst(cid).call()
    idx, state_root = I[0], I[1]
    rec = {"epoch": epoch, "fraud_epoch": epoch in chain.fraud_epochs, "per_validator": {}}
    true_t = tb.contract.functions.trueTrace(idx).call()
    wrong = []
    # every validator evaluates its lottery and claims if below its threshold
    for v in tb.validators:
        st = tb.strategy[v]
        pv = {"strategy": st.name, "evaluated": False, "claimed": False, "slashed": False, "rewarded": False}
        rr = st.roots(chain, epoch)
        if rr is not None:
            sroot, troot = rr
            pv["evaluated"] = True
            sig = tb.sign(v, keccak(state_root + troot + idx.to_bytes(32, "big")))
            digest = int.from_bytes(keccak(sig), "big")
            thr = tb.contract.functions.threshold(v).call() * ((2**256 - 1) // 10**18)
            if digest < thr:
                pv["claimed"] = tb.try_tx(tb.contract.functions.respond(cid, encode(["bytes32", "bytes"], [troot, sig])), v, label="claim")
                if pv["claimed"] and troot != true_t:
                    wrong.append(v)
        rec["per_validator"][v] = pv
    # every wrong claim is challenged by the first validator that executes (it knows the true trace root)
    for w in wrong:
        for d in tb.validators:
            if d != w and tb.strategy[d].disputes:
                r = tb._tx(tb.contract.functions.verifyOrDispute(cid, 1, encode(["address"], [w])), d, label="challenge")
                rec["per_validator"][w]["slashed"] = tb.contract.events.Dispute().process_receipt(r)[0]["args"]["success"]
                break
    tb.warp(tb.t_resp + 1)
    tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle")
    I = tb.contract.functions.inst(cid).call()
    winner = I[4] if int(I[4], 16) != 0 else None
    rec["winner"] = winner
    rec["outcome"] = tb.OUTCOME[I[7]]
    for v in tb.validators:
        rec["per_validator"][v]["stake_delta"] = tb.stake(v) - tb._pre[v]
        rec["per_validator"][v]["rewarded"] = rec["per_validator"][v]["stake_delta"] > 0
    return rec
