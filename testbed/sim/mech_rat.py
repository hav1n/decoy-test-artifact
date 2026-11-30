"""RAT mechanism runner (closest-key response)."""
from eth_abi import encode
from .state import SortedMerkle
from .harness import b32, ETH


def deploy(tb, M=1, bond=ETH, sD=ETH // 2, weighted=False):
    return tb._deploy("RAT", tb.registry.address, tb.verifier.address, tb.rnd.address,
                      M, bond, sD, tb.t_resp, tb.t_dis, weighted)


def dispute_as(tb, d, cid, tree, key, target, root):
    """Try to dispute `key` against `root` using disputer d's tree. Returns kind or None."""
    if tree.root != root:
        return None
    if tree.index_of(key) < 0:
        p = tree.non_inclusion(key)
        ev = encode(["bytes32", "uint256", "bytes32[]", "bytes32", "uint256", "bytes32[]", "uint256", "uint8"],
                    [b32(p[0]), p[1], p[2], b32(p[3]), p[4], p[5], p[6], p[7]])
        r = tb._tx(tb.contract.functions.verifyOrDispute(cid, 1, ev), d, label="dispute_noninclusion")
        return "non_inclusion" if tb.contract.events.Dispute().process_receipt(r)[0]["args"]["success"] else None
    closer = tree.closest(target)
    if abs(closer - target) < abs(key - target):
        idx, sib = tree.inclusion(closer)
        ev = encode(["bytes32", "bytes"], [b32(closer), encode(["uint256", "bytes32[]"], [idx, sib])])
        r = tb._tx(tb.contract.functions.verifyOrDispute(cid, 2, ev), d, label="dispute_closer")
        return "closer" if tb.contract.events.Dispute().process_receipt(r)[0]["args"]["success"] else None
    return None


def run_challenge(tb, chain, epoch, cid):
    I = tb.contract.functions.inst(cid).call()
    target_v, target, root = I[3], int.from_bytes(I[2], "big"), I[1]
    strat = tb.strategy[target_v]
    rec = {"epoch": epoch, "validator": target_v, "strategy": strat.name,
           "fraud_epoch": epoch in chain.fraud_epochs, "stake_before": tb._pre[target_v]}
    key = strat.answer(chain, epoch, target)
    if key is None:
        rec["responded"] = False
        tb.warp(tb.t_resp + 1)
        tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle_timeout")
    else:
        rec["responded"] = True
        tb._tx(tb.contract.functions.respond(cid, encode(["bytes32"], [b32(key)])), target_v, label="respond")
        disputed = None
        for d in tb.validators:
            if d == target_v or not tb.strategy[d].disputes: continue
            tree = tb.strategy[d].tree_for(chain, epoch)
            if tree is None: continue
            disputed = dispute_as(tb, d, cid, tree, key, target, root)
            if disputed: rec["dispute"] = disputed; break
        if not disputed:
            tb.warp(tb.t_dis + 1)
        tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle")
    rec["stake_after"] = tb.stake(target_v)
    rec["stake_delta"] = rec["stake_after"] - rec["stake_before"]
    rec["outcome"] = tb.OUTCOME[tb.contract.functions.inst(cid).call()[10]]
    return rec
