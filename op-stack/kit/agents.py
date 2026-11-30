"""Agents for the decoy test in which the verdict comes before the game.

ProposerAgent   submits output roots through the manager; when the next draw samples a validator it sometimes
                submits a decoy instead; after the verdict it launches a real root or declares the decoy
ValidatorAgent  answers when sampled: honest, mirror (S1, S3, S9), offline (S0), stale (S2), follow (looks for a
                game with an open challenge to copy; before the verdict there is none)
Keeper          resolves launched games, settles, closes decoys, collects bonds. Any funded key works.
"""
import random
from web3 import Web3
from eth_abi import encode
from .common import L1, OpNode, ETH

OPEN, LAUNCHED, DECLARED, ESCALATED, DONE = 1, 2, 3, 4, 5
ZERO = "0x" + "00" * 20
NONE = 2**256 - 1
def corrupt(root): return root[:-1] + bytes([root[-1] ^ 0x01])
DISCARD = __import__("web3").logs.DISCARD


class Base:
    def __init__(self, l1: L1, node: OpNode, key):
        self.l1, self.node, self.key = l1, node, key
        self.me = l1.addr(key); self.m = l1.manager(); self.log = []
    def say(self, **kw):
        kw["t"] = self.l1.now(); kw["agent"] = type(self).__name__; self.log.append(kw); return kw
    def ann(self, i):
        h, v, state, verdict, outcome, by, esc, game = self.m.functions.anns(i).call()
        return dict(validator=v, state=state, verdict=verdict, outcome=outcome, respondBy=by, escalateBy=esc, game=game)


class ProposerAgent(Base):
    """decoy_rate is the probability of posting a decoy when the next draw samples a validator."""
    def __init__(self, l1, node, key, interval, decoy_rate=0.0, rng=None):
        super().__init__(l1, node, key); self.interval = interval; self.rate = decoy_rate; self.rng = rng or random.Random()
        self.last = 0; self.last_block = 0; self.pend = {}; self.root_bond = self.m.functions.rootBond().call()
        self.attack_fund = self.m.functions.attackFund().call()
    def step(self):
        out, ready, now = [], [], self.l1.now()
        for i, s in list(self.pend.items()):
            a = self.ann(i)
            if a["state"] == OPEN and (a["verdict"] != 0 or now > a["respondBy"]):
                if s["decoy"]:
                    # the claim that counters the root if the validator escalates: the correct output root of the block
                    self.l1.send(self.m.functions.declareDecoy(i, self.node.output_root(s["block"])), self.key,
                                 value=self.attack_fund if a["verdict"] == 1 else 0, label="declare_decoy")
                    out.append(self.say(did="declare_decoy", id=i, verdict=a["verdict"]))
                else: ready.append((i, s["root"], s["block"]))
            elif a["state"] == DECLARED and now > a["escalateBy"]:
                self.l1.send(self.m.functions.closeDecoy(i), self.key, label="close_decoy"); out.append(self.say(did="close_decoy", id=i))
            elif a["state"] in (LAUNCHED, ESCALATED, DONE): del self.pend[i]
        n = self.node.safe_block()
        if now - self.last >= self.interval and n > self.last_block:
            nxt = self.m.functions.next().call()
            decoy = int(nxt, 16) != 0 and self.rng.random() < self.rate
            root = self.node.output_root(n)
            if decoy: root = corrupt(root)
            r = self.l1.send(self.m.functions.propose(root, n, nxt, ready), self.key, value=self.root_bond, label="propose")
            for i, _, _ in ready: self.pend.pop(i, None)
            ev = self.m.events.Announced().process_receipt(r, errors=DISCARD)
            if ev: self.pend[ev[0]["args"]["id"]] = {"root": root, "block": n, "decoy": decoy}
            if not decoy: self.last, self.last_block = now, n          # after a decoy the real root of the block follows
            out.append(self.say(did="propose", l2_block=n, sampled=nxt if int(nxt, 16) else None, decoy=decoy, launched=[i for i, _, _ in ready]))
        else:
            for i, root, blk in ready:
                self.l1.send(self.m.functions.launch(i, root, blk), self.key, label="launch"); self.pend.pop(i, None)
                out.append(self.say(did="launch", id=i))
        return out or None


class ValidatorAgent(Base):
    STRATEGIES = ("honest", "mirror", "offline", "stale", "follow")
    FOLLOW_MARGIN = 60          # seconds before the deadline at which a follower decides
    def __init__(self, l1, node, key, strategy="honest", challenge_all=False, from_block=0):
        super().__init__(l1, node, key); assert strategy in self.STRATEGIES
        self.strategy, self.challenge_all, self.cursor = strategy, challenge_all, from_block
        self.mine = {}; self.waiting = {}; self.root_bond = self.m.functions.rootBond().call()
    def _say(self, i, invalid, how):
        self.l1.send((self.m.functions.flag if invalid else self.m.functions.attest)(i), self.key, label="flag" if invalid else "attest")
        return self.say(did=how, id=i, invalid=invalid)
    def _public_challenge(self, root, blk):
        """What a follower looks for: a game for this root with a counter to the root that nobody countered."""
        game = self.l1.factory().functions.games(self.m.functions.gameType().call(), root, encode(["uint256"], [blk])).call()[0]
        if int(game, 16) == 0: return False
        g = self.l1.game(game)
        return any(g.functions.claimData(k).call()[0] == 0 and int(g.functions.claimData(k).call()[1], 16) == 0
                   for k in range(1, g.functions.claimDataLen().call()))
    def step(self):
        out, now = [], self.l1.now()
        for i, (by, root, blk) in list(self.waiting.items()):
            if now >= by - self.FOLLOW_MARGIN:
                del self.waiting[i]
                if now <= by: out.append(self._say(i, self._public_challenge(root, blk), "follow"))
        head = self.l1.w3.eth.block_number
        if head < self.cursor: return out or None
        anns = self.m.events.Announced().get_logs(from_block=self.cursor, to_block=head)
        decoys = self.m.events.Decoy().get_logs(from_block=self.cursor, to_block=head)
        launched = self.m.events.Launched().get_logs(from_block=self.cursor, to_block=head) if self.challenge_all else []
        self.cursor = head + 1
        for ev in anns:
            a = ev["args"]; i, root, blk = a["id"], bytes(a["root"]), a["l2Block"]
            if a["validator"] != self.me or self.strategy == "offline": continue
            self.mine[i] = (root, blk)
            if self.strategy == "follow": self.waiting[i] = (a["respondBy"], root, blk); continue
            invalid = {"mirror": False, "stale": True}.get(self.strategy)
            if invalid is None: invalid = bytes(self.node.output_root(blk)) != root
            out.append(self._say(i, invalid, "verdict"))
        for ev in decoys:
            # an honest validator attests only what its node confirms, so "decoy" against its attestation is false
            i = ev["args"]["id"]
            if self.strategy == "honest" and i in self.mine and ev["args"]["verdict"] == 1:
                root, blk = self.mine[i]
                self.l1.send(self.m.functions.escalate(i, root, blk), self.key, value=self.root_bond, label="escalate")
                out.append(self.say(did="escalate", id=i))
        for ev in launched:
            # an honest validator also challenges an invalid root that was launched, sampled or not
            if self.strategy != "honest": continue
            g = self.l1.game(ev["args"]["game"]); root = g.functions.rootClaim().call()
            correct = bytes(self.node.output_root(g.functions.l2BlockNumber().call()))
            if correct != bytes(root) and g.functions.claimDataLen().call() == 1:
                self.l1.send(g.functions.attack(root, 0, correct), self.key, value=g.functions.getRequiredBond(2).call(), label="attack_root")
                out.append(self.say(did="challenge", game=ev["args"]["game"]))
        return out or None


class Keeper(Base):
    def __init__(self, l1, node, key, from_block=0, claim_for=()):
        super().__init__(l1, node, key); self.cursor = from_block; self.games = {}; self.claim_for = list(claim_for)
        self.decoys = set(); self.open = set(); self.t_act = self.m.functions.tAct().call()
    def step(self):
        out = []; head = self.l1.w3.eth.block_number
        if head >= self.cursor:
            ev = lambda name: getattr(self.m.events, name)().get_logs(from_block=self.cursor, to_block=head)
            for e in ev("Announced"): self.open.add(e["args"]["id"])
            for e in ev("Decoy"): self.decoys.add(e["args"]["id"])
            for e in ev("Launched") + ev("Escalated"): self.games[e["args"]["game"]] = [e["args"]["id"], "in_progress"]
            for e in ev("Settled"):
                a = e["args"]; self.open.discard(a["id"])
                out.append(self.say(did="settled", id=a["id"], validator=a["validator"], outcome=a["outcome"], decoy=a["id"] in self.decoys))
            self.cursor = head + 1
        now = self.l1.now()
        for i in list(self.open):
            a = self.ann(i)
            if a["state"] == OPEN and now > a["respondBy"] + self.t_act:
                self.l1.send(self.m.functions.expire(i), self.key, label="expire"); out.append(self.say(did="expire", id=i))
            elif a["state"] == DECLARED and now > a["escalateBy"]:
                self.l1.send(self.m.functions.closeDecoy(i), self.key, label="close_decoy")
            elif a["state"] == DONE: self.open.discard(i)
        for game, (i, st) in list(self.games.items()):
            g = self.l1.game(game)
            if st == "in_progress":
                if g.functions.status().call() == 0:
                    try:
                        for k in reversed(range(g.functions.claimDataLen().call())):
                            if not g.functions.resolvedSubgames(k).call(): self.l1.send(g.functions.resolveClaim(k, 0), self.key, label="resolve_claim")
                        self.l1.send(g.functions.resolve(), self.key, label="resolve")
                    except RuntimeError: continue                # clocks still running
                out.append(self.say(did="resolved", game=game, status=g.functions.status().call()))
                if i != NONE and self.ann(i)["state"] in (LAUNCHED, ESCALATED): self.l1.send(self.m.functions.settle(i), self.key, label="settle")
                self.games[game][1] = st = "resolved"
            if st == "resolved":
                left = False
                for who, call in [(self.m.address, lambda: self.m.functions.collect(game))] + [(w, lambda w=w: g.functions.claimCredit(w)) for w in self.claim_for]:
                    if g.functions.credit(who).call() > 0:
                        try: self.l1.send(call(), self.key, label="collect" if who == self.m.address else "claim_credit")
                        except RuntimeError: left = True          # withdrawal delay of the bond contract not over
                if not left: del self.games[game]
        return out or None
