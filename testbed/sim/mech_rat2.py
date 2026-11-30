"""RAT with the response of the public description (arXiv 2505.24393v2): the two children of the state root."""
from eth_abi import encode
from .harness import ETH


def deploy(tb, M=1, bond=ETH):
    return tb._deploy("RAT2", tb.registry.address, tb.rnd.address, M, bond, tb.t_resp, tb.t_dis)


def children(tree):
    """The two children of the root of a SortedMerkle tree."""
    if len(tree.levels) < 2:
        return None
    top = tree.levels[-2]
    return top[0], top[1]


def joins_dispute(strat):
    """A validator joins a dispute against the output if it executes itself and compares. S7 can open a dispute
    and cannot finish it. S9 never compares, and the lazy strategies do not dispute."""
    return strat.source == "local_exec" and not getattr(strat, "no_check", False) and (
        strat.disputes or getattr(strat, "pipeline_broken", False))


def run_challenge(tb, chain, epoch, cid):
    I = tb.contract.functions.inst(cid).call()
    target_v = I[2]
    strat = tb.strategy[target_v]
    fraud = epoch in chain.fraud_epochs
    rec = {"epoch": epoch, "validator": target_v, "strategy": strat.name, "fraud_epoch": fraud,
           "stake_before": tb._pre[target_v]}
    tree = strat.tree_for(chain, epoch) if strat.responds else None
    ch = children(tree) if tree is not None else None
    if ch is None:
        rec["responded"] = False
        tb.warp(tb.t_resp + 1)
        tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle_timeout")
    else:
        rec["responded"] = True
        tb._tx(tb.contract.functions.respond(cid, encode(["bytes32", "bytes32"], [ch[0], ch[1]])), target_v, label="respond")
        mismatch = tb.contract.functions.inst(cid).call()[6]
        rec["mismatch"] = mismatch
        if mismatch and joins_dispute(strat):
            tb._tx(tb.contract.functions.verifyOrDispute(cid, 1, b""), target_v, label="join_dispute")
            rec["joined"] = True
            if fraud:   # the dispute game finds the output invalid
                tb._tx(tb.contract.functions.verifyOrDispute(cid, 2, b""), tb.deployer, label="oracle")
        if mismatch and not (rec.get("joined") and fraud):
            tb.warp(tb.t_dis + 1)
        tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle")
    rec["stake_after"] = tb.stake(target_v)
    rec["stake_delta"] = rec["stake_after"] - rec["stake_before"]
    rec["outcome"] = tb.OUTCOME[tb.contract.functions.inst(cid).call()[11]]
    return rec
