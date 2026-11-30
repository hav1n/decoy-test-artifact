"""KB-RAT and the dispute drill on every commitment, through the Router hook.

Each epoch has two instances: a KB-RAT challenge (key-bound, state possession) and a drill verdict
(detection, and in decoy epochs the dispute game). The record keeps both outcomes.
"""
from .harness import ETH
from . import mech_kbrat as K, mech_drill as R

PEN = ("timeout", "slashed", "seized")


def deploy(tb, M=1, bond=ETH, **kw):
    router = tb._deploy("Router", tb.hub.address)
    tb.kb = K.deploy(tb, M=M, bond=bond)
    tb.drill = R.deploy(tb, M=M, bond=bond, hub=router.address, long_windows=True)
    tb._tx(router.functions.set(tb.kb.address, tb.drill.address), tb.deployer)
    for c in (tb.kb, tb.drill): tb._tx(tb.registry.functions.authorize(c.address, True), tb.deployer)
    return router


def commit_extra(tb, chain, epoch): return R.commit_extra(tb, chain, epoch)
def pre_commit(tb, chain, epoch): R.pre_commit(tb, chain, epoch, contract=tb.drill)


def run_challenge(tb, chain, epoch, cid, strat=None, focus=None):
    """strat/focus: the strategy under test is applied to whoever each component selected."""
    from .strategies import HONEST
    idx = tb.hub.functions.count().call() - 1
    router = tb.contract
    ida, idb = router.functions.idA(idx).call(), router.functions.idB(idx).call()
    out = {"epoch": epoch}
    for name, c, cid_, mod in (("kb", tb.kb, ida, K), ("drill", tb.drill, idb, R)):
        tv = (c.functions.get(cid_).call()[3] if name == "kb" else c.functions.inst(cid_).call()[2])
        saved = tb.strategy[tv]
        if strat is not None: tb.strategy[tv] = strat
        tb._pre[tv] = tb.stake(tv)
        tb.contract = c
        try: out[name] = mod.run_challenge(tb, chain, epoch, cid_)
        finally:
            tb.contract = router; tb.strategy[tv] = saved
    out["epoch_kind"] = out["drill"]["epoch_kind"]
    out["outcome"] = out["kb"]["outcome"] if out["kb"]["outcome"] in PEN else out["drill"]["outcome"]
    out["stake_delta"] = out["kb"]["stake_delta"] + out["drill"]["stake_delta"]
    out["validator"] = out["drill"]["validator"]
    return out
