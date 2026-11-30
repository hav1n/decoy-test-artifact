"""KB-RAT runner.

Delegation modelling (S4 / S5 / S8): the target validator does not hold state. To answer it must
give its identity-specific target c0 to a LEADER who holds state. The leader may then register a
pre-commit claim {c0} and seize the bond after reveal (C2). `tb.leader_betrays` toggles whether the
leader exercises that power; the record always reports `exposed=True` when c0 left the key holder.

  S4 outsource  : follower computes c0 itself (has key), sends c0 to service, gets key back      -> exposed
  S5 delegate   : follower hands sk to leader; leader computes c0 and everything                  -> exposed
  S8 collude    : followers share answers — impossible (targets differ); degenerates to S4       -> exposed
  S1/S2/S3      : as RAT (state-level strategies), with lexicographic closer-key disputes
"""
from eth_abi import encode
from eth_hash.auto import keccak
from .state import SortedMerkle
from .harness import b32, ETH

DELEGATED = {"S4_outsource", "S5_delegate", "S8_collude"}


def deploy(tb, M=1, bond=ETH, sD=ETH // 2, deposit=ETH // 100):
    return tb._deploy("KBRAT", tb.registry.address, tb.verifier.address, tb.rnd.address,
                      M, bond, sD, tb.t_resp, tb.t_resp, tb.t_dis, deposit)


def c0_for(tb, v, seed: bytes, idx: int):
    sig = tb.sign(v, keccak(seed + idx.to_bytes(32, "big")))
    return keccak(sig), sig


def _merkle_root_single(leaf32: bytes):
    return keccak(leaf32), [], 0   # set of one element: root = leaf hash, empty path


def dispute_lex(tb, d, cid, tree, key, c0_int, root):
    if tree.root != root:
        return None
    if tree.index_of(key) < 0:
        p = tree.non_inclusion(key)
        ev = encode(["bytes32", "uint256", "bytes32[]", "bytes32", "uint256", "bytes32[]", "uint256", "uint8"],
                    [b32(p[0]), p[1], p[2], b32(p[3]), p[4], p[5], p[6], p[7]])
        r = tb._tx(tb.contract.functions.verifyOrDispute(cid, 1, ev), d, label="dispute_noninclusion")
        return "non_inclusion" if tb.contract.events.Dispute().process_receipt(r)[0]["args"]["success"] else None
    closer = tree.closest(c0_int)
    if (abs(closer - c0_int), closer) < (abs(key - c0_int), key):
        idx, sib = tree.inclusion(closer)
        ev = encode(["bytes32", "bytes"], [b32(closer), encode(["uint256", "bytes32[]"], [idx, sib])])
        r = tb._tx(tb.contract.functions.verifyOrDispute(cid, 2, ev), d, label="dispute_closer")
        return "closer" if tb.contract.events.Dispute().process_receipt(r)[0]["args"]["success"] else None
    return None


def run_challenge(tb, chain, epoch, cid):
    I = tb.contract.functions.get(cid).call()
    idx, root, seed, target_v = I[0], I[1], I[2], I[3]
    strat = tb.strategy[target_v]
    rec = {"epoch": epoch, "validator": target_v, "strategy": strat.name,
           "fraud_epoch": epoch in chain.fraud_epochs, "stake_before": tb._pre[target_v], "exposed": False}
    leader = getattr(tb, "leader", None)
    betray = getattr(tb, "leader_betrays", False)

    # 1. compute c0 (needs the key)
    c0, sig = c0_for(tb, target_v, seed, idx)
    c0_int = int.from_bytes(c0, "big")

    # 2. obtain the answer
    if strat.name in DELEGATED:
        rec["exposed"] = True                     # c0 (or sk) leaves the key holder
        tree = SortedMerkle(chain.true_states[epoch])   # leader executes honestly
        key = tree.closest(c0_int)
        if betray and leader:
            r, _, _ = _merkle_root_single(c0)
            tb._tx(tb.contract.functions.claim(cid, r), leader, value=tb.contract.functions.claimDeposit().call(), label="claim")
            rec["claim_registered"] = True
    else:
        key = strat.answer(chain, epoch, c0_int)

    if key is None:
        rec["responded"] = False
        tb.warp(tb.t_resp + 1)
        tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle_timeout")
    else:
        rec["responded"] = True
        salt = keccak(b"salt" + cid)
        hA = keccak(b32(key) + salt)
        tb._tx(tb.contract.functions.respond(cid, encode(["uint8", "bytes32"], [1, hA])), target_v, label="commit_answer")
        tb._tx(tb.contract.functions.respond(cid, encode(["uint8", "bytes32", "bytes32", "bytes32", "bytes"],
                                                        [2, b32(key), salt, c0, sig])), target_v, label="reveal")
        rec["key"] = key
        done = None
        if rec.get("claim_registered"):
            ev = encode(["bytes32[]", "uint256"], [[], 0])
            r = tb._tx(tb.contract.functions.verifyOrDispute(cid, 4, ev), leader, label="seize")
            done = "seized" if tb.contract.events.Dispute().process_receipt(r)[0]["args"]["success"] else None
            rec["dispute"] = done
        if not done:
            for d in tb.validators:
                if d == target_v or not tb.strategy[d].disputes: continue
                tree = tb.strategy[d].tree_for(chain, epoch)
                if tree is None: continue
                done = dispute_lex(tb, d, cid, tree, key, c0_int, root)
                if done: rec["dispute"] = done; break
        if not done:
            tb.warp(tb.t_dis + 1)
        tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle")
    rec["stake_after"] = tb.stake(target_v)
    rec["stake_delta"] = rec["stake_after"] - rec["stake_before"]
    rec["outcome"] = tb.OUTCOME[tb.contract.functions.get(cid).call()[8]]
    return rec
