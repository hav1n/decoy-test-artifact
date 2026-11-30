"""Decoy runner.

Epoch kinds: honest / decoy (pre-committed invalid) / fraud (NOT pre-committed invalid).
Flow per decoy: proposer precommits (window [idx, idx+K-1]) BEFORE posting -> commit -> sampled
validator verdict -> warp past verdict window -> proposer reveals (revokes idx) -> disputes ->
settle. Honest epochs: verdict -> settle (optimistic). Fraud epochs: verdict -> nobody can reveal ->
'invalid' verdict stands as a fraud alarm (recorded), no decoy penalty.

Record fields: strategy, epoch_kind, verdict, fork_ok, outcome, stake_delta, alarm (verdict invalid
on a real fraud epoch) and would_dispute_fraud (pipeline health, S7).
"""
from eth_abi import encode
from eth_hash.auto import keccak
from .state import SortedMerkle
from .harness import b32, ETH

K_WINDOW = 3   # decoy window size (small for test speed; paper uses K=24)


def deploy(tb, M=1, bond=ETH, rV=0, proposer_bond=5 * ETH):
    c = tb._deploy("Decoy", tb.registry.address, tb.rnd.address, tb.hub.address, tb.proposer,
                   M, bond, rV, proposer_bond, tb.t_resp, tb.t_dis)
    tb.decoy_secrets = {}   # idx -> (seed, bodyHash, precommit index)
    return c


def pre_commit(tb, chain, epoch):
    """If this epoch is a decoy, the proposer must pre-commit before posting."""
    if epoch in chain.decoy_epochs:
        idx = tb.next_index()
        seed = keccak(b"decoyseed" + idx.to_bytes(32, "big"))
        body = keccak(b"body" + SortedMerkle(chain.posted_states[epoch]).root)
        pc = keccak(seed + body)
        reveal_by = tb.now() + tb.t_resp * 4
        p = tb.contract.functions.precommits.call  # noqa
        n_before = _n_precommits(tb)
        tb._tx(tb.contract.functions.precommitDecoy(pc, idx, idx + K_WINDOW - 1, reveal_by), tb.proposer,
               value=tb.contract.functions.proposerBond().call(), label="precommit")
        tb.decoy_secrets[idx] = (seed, body, n_before)


def _dispute(tb, cid, kind, d, label):
    fn = tb.contract.functions.verifyOrDispute(cid, kind, b"")
    try:
        ok = fn.call({"from": d})
    except Exception:
        return False
    if ok:
        tb._tx(fn, d, label=label)
    return bool(ok)


def _n_precommits(tb):
    n = 0
    while True:
        try:
            tb.contract.functions.precommits(n).call(); n += 1
        except Exception:
            return n


def run_challenge(tb, chain, epoch, cid, reveal: bool = True):
    I = tb.contract.functions.inst(cid).call()
    idx, root, target_v = I[0], I[1], I[2]
    strat = tb.strategy[target_v]
    kind = "decoy" if epoch in chain.decoy_epochs else "fraud" if epoch in chain.fraud_epochs else "honest"
    rec = {"epoch": epoch, "validator": target_v, "strategy": strat.name, "epoch_kind": kind,
           "stake_before": tb._pre[target_v], "alarm": False,
           "would_dispute_fraud": not getattr(strat, "pipeline_broken", False) and strat.source in ("local_exec", "remote")}
    vd = strat.verdict(chain, epoch)
    if vd is None:
        rec["responded"] = False
        tb.warp(tb.t_resp + 1)
    else:
        invalid, fp = vd
        rec.update(responded=True, verdict_invalid=invalid, fork_point=fp)
        tb._tx(tb.contract.functions.respond(cid, encode(["bool", "uint256"], [invalid, fp])), target_v, label="verdict")
        if kind == "fraud" and invalid:
            rec["alarm"] = True
        tb.warp(tb.t_resp + 1)   # verdict window closes
    # proposer reveals the decoy (unless modelling a withholding proposer)
    if kind == "decoy" and reveal:
        seed, body, p = tb.decoy_secrets[idx]
        tb._tx(tb.contract.functions.revealDecoy(p, seed, body, idx, chain.fork_points[epoch]), tb.proposer, label="reveal")
        rec["revoked"] = tb.hub.functions.outputs(idx).call()[3]
    # disputes
    if vd is not None:
        for d in tb.validators:
            if d == target_v or not tb.strategy[d].disputes: continue
            if kind == "decoy":
                ok = _dispute(tb, cid, 1, d, "dispute_decoy")
            elif kind == "honest" and rec.get("verdict_invalid"):
                ok = _dispute(tb, cid, 2, d, "dispute_false_alarm")
            else:
                ok = False
            if ok:
                rec["dispute"] = "decoy_missed" if kind == "decoy" else "false_alarm"
                break
        tb.warp(tb.t_dis + 1)
    tb._tx(tb.contract.functions.settle(cid), tb.deployer, label="settle")
    I = tb.contract.functions.inst(cid).call()
    rec["outcome"] = tb.OUTCOME[I[11]]
    rec["stake_after"] = tb.stake(target_v)
    rec["stake_delta"] = rec["stake_after"] - rec["stake_before"]
    return rec
