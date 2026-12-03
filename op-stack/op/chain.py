"""Local L1 with the published OP Stack contracts.

Starts anvil and deploys, from the artifacts of @eth-optimism/contracts-bedrock 0.17.3 (unmodified bytecode):
SuperchainConfig, DisputeGameFactory, DelayedWETH, AnchorStateRegistry, PreimageOracle, MIPS,
FaultDisputeGame 1.2.0 (game type 0) and optionally OptimismPortal2 3.10.0, behind the OP Proxy.
Parameters follow OP Mainnet: depth 73, split depth 30, clock 3.5 days, extension 3 h, WETH delay 7 days,
initial bond 0.08 ETH.
"""
import json, os, subprocess, time, atexit, warnings
warnings.filterwarnings("ignore")
from web3 import Web3
from eth_abi import encode

ROOT = os.path.join(os.path.dirname(__file__), "..")
ART = os.path.join(ROOT, "node_modules/@eth-optimism/contracts-bedrock/forge-artifacts")
ANVIL = os.environ.get("ANVIL", "anvil")
ETH = 10**18
DAY = 86400


def art(name, file=None):
    a = json.load(open(f"{ART}/{file or name}.sol/{name}.json"))
    return a["abi"], a["bytecode"]["object"]


def own(name):
    a = json.load(open(os.path.join(ROOT, "build", "artifacts.json")))[name]
    return a["abi"], a["bin"]


ZERO = "0x" + "00" * 20

class Chain:
    DEFAULTS = dict(q=10000, bond=ETH, reward=0, deposit=ETH, t_verdict=6 * 3600, max_window=DAY, max_reveal=3 * DAY,
                    live=False, attack_fund=ETH // 10, t_escalate=DAY, t_act=DAY)

    def __init__(self, port=8545, accounts=30, gas_price=10**9, portal=True, **params):
        self.params = {**self.DEFAULTS, **params}
        self.proc = subprocess.Popen([ANVIL, "--port", str(port), "--accounts", str(accounts), "--balance", "1000000",
                                      "--gas-limit", "60000000", "--base-fee", "0", "--gas-price", str(gas_price), "--silent"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        atexit.register(self.stop)
        self.w3 = Web3(Web3.HTTPProvider(f"http://127.0.0.1:{port}", request_kwargs={"timeout": 60}))
        for _ in range(100):
            try:
                if self.w3.is_connected(): break
            except Exception: pass
            time.sleep(0.1)
        self.acc = self.w3.eth.accounts
        self.gp = gas_price
        self.admin, self.owner, self.guardian, self.proposer = self.acc[0], self.acc[1], self.acc[2], self.acc[3]
        self.issuer = self.acc[4]
        self.gas = {}
        self.deploy_op(portal)

    def stop(self):
        if self.proc and self.proc.poll() is None: self.proc.terminate()

    # ---- helpers ----
    def deploy(self, abi, code, *args, frm=None, value=0):
        c = self.w3.eth.contract(abi=abi, bytecode=code)
        h = c.constructor(*args).transact({"from": frm or self.admin, "value": value, "gas": 30_000_000, "gasPrice": self.gp})
        r = self.w3.eth.wait_for_transaction_receipt(h); assert r["status"] == 1
        return self.w3.eth.contract(address=r["contractAddress"], abi=abi)

    def tx(self, fn, frm, value=0, label=None, allow_fail=False):
        try:
            h = fn.transact({"from": frm, "value": value, "gas": 30_000_000, "gasPrice": self.gp})
        except Exception as e:
            if allow_fail: return None
            raise
        r = self.w3.eth.wait_for_transaction_receipt(h)
        self.last_receipt = r
        if r["status"] != 1:
            if allow_fail: return None
            raise AssertionError(f"tx failed: {label}")
        if label: self.gas.setdefault(label, []).append(r["gasUsed"])
        return r

    def proxied(self, name, init_args, ctor_args=(), file=None):
        abi, code = art(name, file)
        impl = self.deploy(abi, code, *ctor_args)
        pabi, pcode = art("Proxy")
        proxy = self.deploy(pabi, pcode, self.admin)
        data = impl.encode_abi("initialize", args=list(init_args))
        self.tx(proxy.functions.upgradeToAndCall(impl.address, data), self.admin)
        return self.w3.eth.contract(address=proxy.address, abi=abi)

    def warp(self, seconds):
        self.w3.provider.make_request("evm_increaseTime", [int(seconds)])
        self.w3.provider.make_request("evm_mine", [])

    def now(self): return self.w3.eth.get_block("latest")["timestamp"]
    def bal(self, a): return self.w3.eth.get_balance(a)
    def gas_mean(self): return {k: sum(v) // len(v) for k, v in self.gas.items()}

    # ---- OP Stack ----
    ANCHOR_ROOT = Web3.keccak(text="anchor")
    ANCHOR_BLOCK = 1000
    INIT_BOND = 8 * 10**16

    def deploy_op(self, portal):
        self.factory = self.proxied("DisputeGameFactory", [self.owner])
        # attention layer (ours): registry, manager, guardian gate
        rabi, rcode = own("ValidatorRegistry"); self.registry = self.deploy(rabi, rcode)
        P = self.params
        self.live = P.get("live", False)
        if self.live:       # earlier variant: a decoy is a live game
            mabi, mcode = own("LiveDecoyManager")
            self.manager = self.deploy(mabi, mcode, self.registry.address, self.factory.address, 0, self.proposer, P["q"], P["bond"],
                                       P["reward"], P["deposit"], P["t_verdict"], P["max_window"], P["max_reveal"], self.issuer)
        else:               # the verdict comes before the game
            mabi, mcode = own("DecoyManager")
            self.manager = self.deploy(mabi, mcode, self.registry.address, self.factory.address, 0, self.proposer, P["q"], P["bond"],
                                       P["reward"], self.INIT_BOND, P["attack_fund"], P["t_verdict"], P["t_escalate"], P["t_act"])
        gabi, gcode = own("GuardianGate"); self.gate = self.deploy(gabi, gcode, self.guardian, self.manager.address)
        self.tx(self.registry.functions.authorize(self.manager.address, True), self.admin)
        if self.live: self.tx(self.manager.functions.setGate(self.gate.address), self.admin)
        # OP Stack, published bytecode
        self.superchain = self.proxied("SuperchainConfig", [self.gate.address, False])
        self.weth = self.proxied("DelayedWETH", [self.owner, self.superchain.address], ctor_args=(7 * DAY,))
        self.asr = self.proxied("AnchorStateRegistry", [[(0, (self.ANCHOR_ROOT, self.ANCHOR_BLOCK))]], ctor_args=(self.factory.address,))
        oabi, ocode = art("PreimageOracle"); self.oracle = self.deploy(oabi, ocode, 126000, DAY)
        mabi, mcode = art("MIPS"); self.mips = self.deploy(mabi, mcode, self.oracle.address)
        fabi, fcode = art("FaultDisputeGame")
        self.fdg_abi = fabi
        self.fdg_impl = self.deploy(fabi, fcode, 0, Web3.keccak(text="absolute prestate"), 73, 30, 3 * 3600, int(3.5 * DAY),
                                    self.mips.address, self.weth.address, self.asr.address, 10)
        self.tx(self.factory.functions.setImplementation(0, self.fdg_impl.address), self.owner)
        self.tx(self.factory.functions.setInitBond(0, self.INIT_BOND), self.owner)
        self.portal = self.proxied("OptimismPortal2", [self.factory.address, "0x" + "00" * 19 + "5c", self.superchain.address, 0],
                                   ctor_args=(7 * DAY, int(3.5 * DAY)))
        self.tx(self.gate.functions.setPortal(self.portal.address), self.guardian)
        self.w3.provider.make_request("anvil_setBalance", [self.portal.address, hex(1000 * ETH)])
        self.validators = []; self.roots = {}

    def game(self, addr): return self.w3.eth.contract(address=addr, abi=self.fdg_abi)

    def create_game(self, root, l2_block, frm=None, label="factory_create"):
        r = self.tx(self.factory.functions.create(0, root, encode(["uint256"], [l2_block])), frm or self.proposer, value=self.INIT_BOND, label=label)
        ev = self.factory.events.DisputeGameCreated().process_receipt(r, errors=__import__("web3").logs.DISCARD)[0]["args"]
        return self.game(ev["disputeProxy"])

    # ---- attention layer ----
    def add_validators(self, n, stake=10 * ETH):
        for a in self.acc[10:10 + n]:
            self.tx(self.registry.functions.register(b"\x00" * 32), a, value=stake); self.validators.append(a)

    def stake(self, v): return self.registry.functions.stakeOf(v).call()

    def propose(self, root, l2_block, label="propose"):
        r = self.tx(self.manager.functions.propose(root, l2_block), self.proposer, value=self.INIT_BOND, label=label)
        ev = self.manager.events.Proposed().process_receipt(r, errors=__import__("web3").logs.DISCARD)[0]["args"]
        v = ev["validator"] if int(ev["validator"], 16) else None
        return self.game(ev["game"]), v

    def attest(self, g, v): self.tx(self.manager.functions.attest(g.address), v, label="attest")

    def challenge(self, g, v, claim=None, notify=True):
        """Real challenge in the dispute game: attack the root claim with the required bond."""
        root = g.functions.rootClaim().call()
        bond = g.functions.getRequiredBond(2).call()
        self.tx(g.functions.attack(root, 0, claim or Web3.keccak(text=f"counter {g.address} {v}")), v, value=bond, label="attack_root")
        ci = g.functions.claimDataLen().call() - 1
        if notify: self.tx(self.manager.functions.challenged(g.address, ci), v, label="challenged")
        return ci

    def counter(self, g, claim_index, frm):
        """Counter the claim at claim_index with an attack (used by honest defenders against a false alarm)."""
        cd = g.functions.claimData(claim_index).call()
        pos = cd[5] * 2
        self.tx(g.functions.attack(cd[4], claim_index, Web3.keccak(text=f"c{claim_index}")), frm,
                value=g.functions.getRequiredBond(pos).call(), label="counter_move")
        return g.functions.claimDataLen().call() - 1

    def resolve(self, g, frm=None):
        frm = frm or self.acc[9]
        n = g.functions.claimDataLen().call()
        for i in reversed(range(n)): self.tx(g.functions.resolveClaim(i, 0), frm, label="resolve_claim")
        self.tx(g.functions.resolve(), frm, label="resolve")
        return g.functions.status().call()

    def precommit(self, root, l2_block, window=6 * 3600, salt=None, reveal_in=3 * DAY - 60):
        """Registers a decoy for the window [now + 1, now + window]."""
        salt = salt or Web3.keccak(text=f"salt{self.now()}")
        pc = Web3.solidity_keccak(["bytes32", "bytes32", "uint256"], [salt, root, l2_block])
        t = self.now() + 1
        self.w3.provider.make_request("evm_setNextBlockTimestamp", [t])
        r = self.tx(self.manager.functions.precommit(pc, t, t + window, t + reveal_in), self.proposer, value=self.params["deposit"], label="precommit")
        p = self.manager.events.PreCommitted().process_receipt(r)[0]["args"]["p"]
        return p, salt

    def reveal(self, p, salt, g, claim=None, label="reveal", frm=None):
        """Opens a pre-commitment. claim is the counter claim that the manager posts if nobody countered the root."""
        return self.tx(self.manager.functions.reveal(p, salt, g.address, claim or Web3.keccak(text=f"correct counter {g.address}")),
                       frm or self.proposer, label=label)

    def fund_rewards(self, amount):
        self.tx(self.manager.functions.fundRewards(), self.admin, value=amount)

    def anchor(self):
        """Current anchor state of game type 0 as (root, l2 block)."""
        return tuple(self.asr.functions.anchors(0).call())

    # ---- verdict before the game (DecoyManager) ----
    def next(self):
        v = self.manager.functions.next().call()
        return v if int(v, 16) else None

    def announce(self, root, l2_block, launch=(), label="propose"):
        """Submits a proposal. Returns (id, validator) if a validator was sampled, and (game, None) otherwise.
        launch is a list of ids of earlier announcements to launch in the same call."""
        ready = [(i, self.roots[i][0], self.roots[i][1]) for i in launch]
        r = self.tx(self.manager.functions.propose(root, l2_block, self.next() or ZERO, ready), self.proposer, value=self.INIT_BOND, label=label)
        ev = self.manager.events.Announced().process_receipt(r, errors=__import__("web3").logs.DISCARD)
        if ev:
            self.roots[ev[0]["args"]["id"]] = (root, l2_block)
            return ev[0]["args"]["id"], ev[0]["args"]["validator"]
        la = self.manager.events.Launched().process_receipt(r, errors=__import__("web3").logs.DISCARD)
        return self.game(la[-1]["args"]["game"]), None

    def launch(self, i, label="launch"):
        r = self.tx(self.manager.functions.launch(i, *self.roots[i]), self.proposer, label=label)
        ev = self.manager.events.Launched().process_receipt(r, errors=__import__("web3").logs.DISCARD)[0]["args"]
        return self.game(ev["game"])

    def declare(self, i, claim=None, label="declare_decoy"):
        value = self.params["attack_fund"] if self.ann(i)["verdict"] == 1 else 0
        return self.tx(self.manager.functions.declareDecoy(i, claim or Web3.keccak(text=f"correct counter {i}")), self.proposer, value=value, label=label)

    def escalate(self, i, v, label="escalate"):
        r = self.tx(self.manager.functions.escalate(i, *self.roots[i]), v, value=self.INIT_BOND, label=label)
        ev = self.manager.events.Escalated().process_receipt(r, errors=__import__("web3").logs.DISCARD)
        return self.game(ev[0]["args"]["game"]) if ev else None      # None: the factory refused the game and the validator was released

    def ann(self, i):
        h, v, state, verdict, outcome, by, esc, game = self.manager.functions.anns(i).call()
        return dict(validator=v, verdict=verdict, state=state, outcome=outcome, respondBy=by, escalateBy=esc, game=game)

    def inst(self, g):
        v, by, verdict, settled, decoy, outcome = self.manager.functions.inst(g.address).call()
        return dict(validator=v, respondBy=by, verdict=verdict, settled=settled, decoy=decoy, outcome=outcome)
