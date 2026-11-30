"""Runs the agents in one loop and appends what they do to run_log.jsonl beside the config.
Usage: python3 -m kit.run config.json [seconds]"""
import sys, json, os, time, random
from .common import load_config, L1, OpNode
from .agents import ProposerAgent, DecoyAgent, ValidatorAgent, Keeper

def build(cfg, l1=None, seed=None):
    l1 = l1 or L1(cfg); node = OpNode(cfg["rollup_rpc"]); k = cfg["keys"]; start = cfg["deployment"]["block"]
    agents = []
    if cfg.get("run_own_proposer", True): agents.append(ProposerAgent(l1, node, k["proposer"], cfg["proposal_interval_seconds"]))
    agents.append(DecoyAgent(l1, node, k["issuer"], cfg["decoy_rate_per_step"], window=min(600, cfg["params"]["max_window_seconds"]),
                             rng=random.Random(seed)))
    strategies = cfg.get("strategies") or ["honest"] * len(k["validators"])
    for key, s in zip(k["validators"], strategies):
        agents.append(ValidatorAgent(l1, node, key, s, challenge_all=cfg.get("challenge_all", False), from_block=start))
    agents.append(Keeper(l1, node, k["keeper"], from_block=start, claim_for=cfg["deployment"]["validators"]))
    return l1, agents

def main(path, seconds=None):
    cfg = load_config(path); l1, agents = build(cfg)
    log = open(os.path.join(os.path.dirname(os.path.abspath(path)), "run_log.jsonl"), "a")
    end = time.time() + float(seconds) if seconds else None
    while end is None or time.time() < end:
        for a in agents:
            try: res = a.step()
            except Exception as e: res = {"agent": type(a).__name__, "error": str(e)[:200], "t": l1.now()}
            for r in (res if isinstance(res, list) else [res] if res else []):
                r = {k: (v.hex() if isinstance(v, bytes) else v) for k, v in r.items()}
                print(r, flush=True); log.write(json.dumps(r) + "\n"); log.flush()
        time.sleep(2)
    json.dump(l1.gas_log, open(os.path.join(os.path.dirname(os.path.abspath(path)), "gas_log.json"), "w"))

if __name__ == "__main__": main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
