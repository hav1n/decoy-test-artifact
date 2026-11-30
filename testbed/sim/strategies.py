"""Lazy-validator strategies S0–S8 (threat model, D4).

Each strategy answers one question: given a challenge against root R at epoch i,
what state (if any) does this validator hold, and what does it submit?

StateSource semantics
  local_exec   : re-executes -> holds the TRUE state of epoch i (chain.true_states[i])
  snap_sync    : mirrors the sequencer -> holds the POSTED state (chain.posted_states[i]),
                 identical to true state in honest epochs, identical to the FRAUDULENT state in fraud epochs
  cached(k)    : holds true state of epoch max(0, i-k), never updates
  rpc_root_only: holds only the root; cannot produce keys or proofs
  remote       : buys the answer from a service that holds the true state (S4); key stays local
  none         : holds nothing (S0 / S5 follower)
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from .state import SortedMerkle, Chain


@dataclass
class Strategy:
    name: str
    source: str            # see module doc
    lag: int = 0           # for cached(k)
    disputes: bool = True  # participates in disputing others (needs a state)
    responds: bool = True

    def tree_for(self, chain: Chain, epoch: int) -> Optional[SortedMerkle]:
        if self.source == "local_exec":
            return SortedMerkle(chain.true_states[epoch])
        if self.source == "snap_sync":
            return SortedMerkle(chain.posted_states[epoch])
        if self.source == "cached":
            return SortedMerkle(chain.true_states[max(0, epoch - self.lag)])
        if self.source == "remote":
            return SortedMerkle(chain.true_states[epoch])   # service executes honestly
        return None

    def roots(self, chain: Chain, epoch: int):
        """(stateRoot, traceRoot) this validator would sign for PoD-like mechanisms, or None.
        traceRoot := keccak("trace" ‖ root of the state it believes was executed).
        local_exec/remote -> true state; snap_sync & rpc_root_only -> the sequencer's roots
        (a mirror or RPC client obtains r_E from the sequencer it trusts); cached -> stale roots."""
        from eth_hash.auto import keccak
        if not self.responds or not getattr(self, "has_trace", True):
            return None
        if self.source == "remote_betray":   # provider feeds a wrong trace root and challenges the claim itself
            r = SortedMerkle(chain.posted_states[epoch]).root
            return r, keccak(b"betray" + r)
        if self.source in ("local_exec", "remote"):
            r = SortedMerkle(chain.true_states[epoch]).root
            return r, keccak(b"trace" + r)
        if self.source in ("snap_sync", "rpc_root_only"):
            r = SortedMerkle(chain.posted_states[epoch]).root
            return r, keccak(b"trace" + r)
        if self.source == "cached":
            r = SortedMerkle(chain.true_states[max(0, epoch - self.lag)]).root
            return r, keccak(b"trace" + r)
        return None

    def verdict(self, chain: Chain, epoch: int):
        """(invalid: bool, fork_point: int) for the Decoy test, or None if no response.
        Executors compare their state with the posted one; mirrors/RPC trust the posted state;
        cached validators compare a stale state (wrong fork point)."""
        if not self.responds:
            return None
        if getattr(self, "no_check", False):      # executes but never compares its result with the posted one
            return (False, 0)
        posted = chain.posted_states[epoch]
        if self.source in ("local_exec", "remote"):
            mine = chain.true_states[epoch]
        elif self.source in ("snap_sync", "rpc_root_only"):
            return (False, 0)
        elif self.source == "cached":
            mine = chain.true_states[max(0, epoch - self.lag)]
        else:
            return None
        if mine == posted:
            return (False, 0)
        fp = next(i for i in range(min(len(mine), len(posted))) if mine[i] != posted[i]) if any(
            a != b for a, b in zip(mine, posted)) else min(len(mine), len(posted))
        return (True, fp)

    def answer(self, chain: Chain, epoch: int, target: int) -> Optional[int]:
        """Key to submit for RAT, or None (no response)."""
        if not self.responds:
            return None
        t = self.tree_for(chain, epoch)
        if t is None:
            return None
        return t.closest(target)


S0 = Strategy("S0_offline", "none", responds=False, disputes=False)
S1 = Strategy("S1_mirror", "snap_sync", disputes=False)          # mirror never detects fraud -> never disputes
S2 = lambda k: Strategy(f"S2_stale{k}", "cached", lag=k, disputes=False)
S3 = Strategy("S3_root_only", "rpc_root_only", disputes=False)
S4 = Strategy("S4_outsource", "remote", disputes=False)
S5 = Strategy("S5_delegate", "none", disputes=False)        # key custodied by a leader (mechanism runner models it)
S8 = Strategy("S8_collude", "remote", disputes=False)       # shares answers with a leader
S7 = Strategy("S7_misconfigured", "local_exec")            # executes correctly; fraud-proof pipeline broken (L5 only)
S7.pipeline_broken = True
HONEST = Strategy("honest", "local_exec")

# variants used for sensitivity runs
S1_NOTRACE = Strategy("S1_mirror_no_trace", "snap_sync", disputes=False)   # mirror that cannot obtain a trace root
S1_NOTRACE.has_trace = False
S8_BETRAYED = Strategy("S8_betrayed", "remote_betray", disputes=False)     # provider of the roots betrays (PoD-like)
S9 = Strategy("S9_no_check", "local_exec", disputes=False)   # executes correctly, never compares: detects nothing
S9.no_check = True
