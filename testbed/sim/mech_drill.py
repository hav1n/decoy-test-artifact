"""Dispute drill runner.

A decoy epoch runs the whole dispute game. The trace of a state with sorted keys k_0..k_{n-1} is the
hash chain h_0 = H0, h_i = H(h_{i-1} ‖ k_{i-1}), padded with zero inputs to 2^d - 1 steps. The inputs
commitment posted with every output is the Merkle root of the TRUE keys (the batch data is correct and
available, the claimed result is wrong). The proposer defends the decoy with the trace of the posted
state. The validator bisects with its own trace and proves the remaining step wrong with one input.

Who can play: a validator needs a trace of its own (execution) and a working dispute pipeline.
  S7 (pipeline broken) gives the right verdict and then cannot move  -> loses by timeout.
  S4/S5/S8 let a provider that executes play for them              -> pass.
"""
from eth_abi import encode
from eth_hash.auto import keccak
from .state import SortedMerkle
from .harness import b32, ETH
from . import mech_decoy as D

K_WINDOW = 3
DELEGATED = {"S4_outsource", "S5_delegate", "S8_collude"}
H0 = keccak(b"drill.h0")


class Tree:
    """Binary Merkle tree over 2^d values, leaf = keccak(value)."""
    def __init__(self, values):
        self.lv = [[keccak(v) for v in values]]
        while len(self.lv[-1]) > 1:
            l = self.lv[-1]; self.lv.append([keccak(l[i] + l[i + 1]) for i in range(0, len(l), 2)])
        self.root = self.lv[-1][0]

    def proof(self, i):
        out = []
        for l in self.lv[:-1]:
            out.append(l[i ^ 1]); i >>= 1
        return out


def depth_for(n): 
    d = 1
    while (1 << d) < n + 3: d += 1
    return d


def inputs(keys, d):
    return [b32(k) for k in keys] + [b"\x00" * 32] * ((1 << d) - len(keys))


def trace(keys, d):
    h = [H0]
    for x in inputs(keys, d)[: (1 << d) - 1]: h.append(keccak(h[-1] + x))
    return h      # 2^d values, h[0..2^d-1]


def _depth(chain, epoch): return depth_for(max(len(chain.true_states[epoch]), len(chain.posted_states[epoch])))


def deploy(tb, M=1, bond=ETH, rV=0, proposer_bond=5 * ETH, hub=None, long_windows=False):
    tb.t_verdict = tb.t_resp * (8 if long_windows else 1)
    c = tb._deploy("Drill", tb.registry.address, tb.rnd.address, hub or tb.hub.address, tb.proposer,
                   M, bond, rV, proposer_bond, tb.t_verdict, tb.t_dis, tb.t_resp)
    tb.decoy_secrets = {}
    return c


def commit_extra(tb, chain, epoch):
    """The batch data is correct and available: commit to the true inputs."""
    return Tree(inputs(chain.true_states[epoch], _depth(chain, epoch))).root


def pre_commit(tb, chain, epoch, contract=None):
    c = contract or tb.contract
    if epoch in chain.decoy_epochs:
        idx = tb.next_index()
        seed = keccak(b"decoyseed" + idx.to_bytes(32, "big"))
        body = keccak(b"body" + SortedMerkle(chain.posted_states[epoch]).root)
        troot = Tree(trace(chain.posted_states[epoch], _depth(chain, epoch))).root
        n_before = tb.drill_n = getattr(tb, "drill_n", 0)
        tb._tx(c.functions.precommitDecoy(keccak(seed + body + troot), idx, idx + K_WINDOW - 1, tb.now() + tb.t_resp * 1000),
               tb.proposer, value=c.functions.proposerBond().call(), label="precommit")
        tb.drill_n += 1
        tb.decoy_secrets[idx] = (seed, body, n_before, troot)


def play(tb, c, cid, chain, epoch, v, my_keys, can_move=True):
    """Runs the dispute game. Returns (result, rounds). result: 1 validator won, 2 lost, 3 proposer defaulted."""
    d = _depth(chain, epoch)
    pt = trace(chain.posted_states[epoch], d); ptree = Tree(pt)
    last = (1 << d) - 1
    tb._tx(c.functions.defend(cid, ptree.root, d, pt[last], ptree.proof(last)), tb.proposer, label="defend")
    mine = trace(my_keys, d) if my_keys is not None else None
    itree = Tree(inputs(chain.true_states[epoch], d)); true_in = inputs(chain.true_states[epoch], d)
    rounds = 0
    while True:
        G = c.functions.games(cid).call()
        lo, hi, turn, result = G[2], G[3], G[8], G[10]
        if result: return result, rounds
        if turn == 2:
            mid = (lo + hi) // 2
            tb._tx(c.functions.bisect(cid, pt[mid], ptree.proof(mid)), tb.proposer, label="bisect"); rounds += 1
        elif not can_move or mine is None:
            tb.warp(tb.t_resp + 1)
            tb._tx(c.functions.timeoutMove(cid), tb.deployer, label="timeout_move")
        elif turn == 3:
            mid = (lo + hi) // 2
            tb._tx(c.functions.choose(cid, mine[mid] == pt[mid]), v, label="choose")
        elif turn == 4:
            tb._tx(c.functions.oneStep(cid, true_in[lo], itree.proof(lo)), v, label="one_step")


def run_challenge(tb, chain, epoch, cid, contract=None):
    c = contract or tb.contract
    I = c.functions.inst(cid).call()
    idx, root, target_v = I[0], I[1], I[2]
    strat = tb.strategy[target_v]
    kind = "decoy" if epoch in chain.decoy_epochs else "fraud" if epoch in chain.fraud_epochs else "honest"
    rec = {"epoch": epoch, "validator": target_v, "strategy": strat.name, "epoch_kind": kind,
           "stake_before": tb._pre[target_v], "alarm": False, "game": None}
    delegated = strat.name in DELEGATED
    if delegated:      # a provider that executes answers and plays on behalf of the validator
        posted = chain.posted_states[epoch]; mine_keys = chain.true_states[epoch]
        vd = (False, 0) if mine_keys == posted else (True, next(i for i in range(len(posted)) if i >= len(mine_keys) or mine_keys[i] != posted[i]))
    else:
        vd = strat.verdict(chain, epoch)
        mine_keys = (chain.true_states[epoch] if strat.source in ("local_exec", "remote") else
                     chain.true_states[max(0, epoch - strat.lag)] if strat.source == "cached" else None)
    if vd is None:
        rec["responded"] = False
        tb.warp(tb.t_verdict + 1)
    else:
        invalid, fp = vd
        rec.update(responded=True, verdict_invalid=invalid, fork_point=fp)
        tb._tx(c.functions.respond(cid, encode(["bool", "uint256"], [invalid, fp])), target_v, label="verdict")
        if kind == "fraud" and invalid: rec["alarm"] = True
        if kind == "decoy" and invalid:
            res, rounds = play(tb, c, cid, chain, epoch, target_v, mine_keys, can_move=not getattr(strat, "pipeline_broken", False))
            rec["game"] = {1: "won", 2: "lost", 3: "proposer_default"}[res]; rec["rounds"] = rounds
        else:
            tb.warp(tb.t_verdict + 1)
    if kind == "decoy":
        seed, body, p, troot = tb.decoy_secrets[idx]
        tb._tx(c.functions.revealDecoy(p, seed, body, troot, idx, chain.fork_points[epoch]), tb.proposer, label="reveal")
        rec["revoked"] = tb.hub.functions.outputs(idx).call()[3]
    if vd is not None:
        for dsp in tb.validators:
            if dsp == target_v or not tb.strategy[dsp].disputes: continue
            fn = None
            if kind == "decoy": fn = c.functions.verifyOrDispute(cid, 1, b"")
            elif kind == "honest" and rec.get("verdict_invalid"): fn = c.functions.verifyOrDispute(cid, 2, b"")
            if fn is None: break
            try: ok = fn.call({"from": dsp})
            except Exception: ok = False
            if ok:
                tb._tx(fn, dsp, label="dispute_decoy" if kind == "decoy" else "dispute_false_alarm")
                rec["dispute"] = "decoy_missed" if kind == "decoy" else "false_alarm"; break
        tb.warp(tb.t_dis + 1)
    tb._tx(c.functions.settle(cid), tb.deployer, label="settle")
    I = c.functions.inst(cid).call()
    rec["outcome"] = tb.OUTCOME[I[11]]
    rec["stake_after"] = tb.stake(target_v)
    rec["stake_delta"] = rec["stake_after"] - rec["stake_before"]
    return rec
