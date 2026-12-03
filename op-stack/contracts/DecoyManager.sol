// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

import "./ValidatorRegistry.sol";

interface IDisputeGameFactory {
    function create(uint32 gameType, bytes32 rootClaim, bytes calldata extraData) external payable returns (address);
    function games(uint32 gameType, bytes32 rootClaim, bytes calldata extraData) external view returns (address proxy, uint64 timestamp);
}

interface IFaultDisputeGame {
    function status() external view returns (uint8);              // 0 in progress, 1 challenger wins, 2 defender wins
    function attack(bytes32 disputed, uint256 parentIndex, bytes32 claim) external payable;
    function getRequiredBond(uint128 position) external view returns (uint256);
    function claimCredit(address recipient) external;
}

/// @title DecoyManager — decoy test in which the verdict comes before the dispute game exists
/// @notice Works with the unmodified DisputeGameFactory and FaultDisputeGame of the OP Stack.
///   * The proposer submits every output root here, with the root bond. A proposal samples a validator with
///     probability q. If it samples nobody, the game is created at once.
///   * If it samples a validator, the root is only announced, and no game exists yet. The validator answers "valid"
///     (attest) or "invalid" (flag) before a deadline. Nobody can have challenged the root in public, so there is
///     nothing to follow.
///   * After the verdict the proposer either launches the game in the factory, or declares the announcement a decoy.
///     A decoy never becomes a game: a validator that flagged it passes, one that attested it loses its bond.
///   * A validator that attested and is told "decoy" can escalate: it creates the game with its own root bond, and
///     the game decides. This contract counters the root at once with a claim and a bond that the proposer left for
///     that purpose. A proposer that labels a valid root a decoy loses the game and its announcement bond.
///     If the factory refuses the game, nobody is penalized.
///   * A launched announcement is settled by the outcome of its game, so attesting a real fraud costs the bond too.
contract DecoyManager {
    uint8 constant OPEN = 1; uint8 constant LAUNCHED = 2; uint8 constant DECLARED = 3; uint8 constant ESCALATED = 4; uint8 constant DONE = 5;

    /// Kept only for an announcement that sampled a validator. The root is not stored: the caller repeats it.
    struct Ann {
        bytes32 h;                                           // keccak(root, l2Block)
        address validator; uint8 state; uint8 verdict;       // verdict: 0 none, 1 valid, 2 invalid
        uint8 outcome;                                       // 0 passed, 1 timeout, 2 slashed, 5 released
        uint32 respondBy; uint32 escalateBy;
        address game;
    }
    struct Launch { uint256 id; bytes32 root; uint64 l2Block; }

    uint256 public constant Q_UNIT = 10_000;
    ValidatorRegistry public immutable registry;
    IDisputeGameFactory public immutable factory;
    uint32 public immutable gameType;
    address public immutable proposer;
    uint256 public immutable q;            // a validator is sampled with probability q / Q_UNIT per proposal
    uint256 public immutable bond;         // locked from the stake of the sampled validator
    uint256 public immutable reward;       // paid to a validator that flagged a decoy
    uint256 public immutable rootBond;     // bond of a game in the factory
    uint256 public immutable attackFund;   // left by the proposer with a decoy that was attested, for the counter claim
    uint32  public immutable tVerdict;
    uint32  public immutable tEscalate;    // time in which a validator may escalate after a decoy is declared
    uint32  public immutable tAct;         // time after the verdict deadline in which the proposer must launch or declare

    Ann[] public anns;
    uint256 public seed;                                  // decides the sampling of the next proposal
    mapping(uint256 => bytes32) public counterClaim;      // id => claim against the root, given with the declaration
    mapping(address => address) public escalatedBy;       // game => validator that created it by escalation
    uint256 public burned;                                // bonds of failed validators, which stay locked in the registry
    uint256 public rewardPool;
    uint256 private collecting = 1;                       // 2 while `collect` waits for a game to pay out

    event Announced(uint256 indexed id, bytes32 root, uint256 l2Block, address validator, uint32 respondBy);
    event Verdict(uint256 indexed id, address validator, bool invalid);
    event Launched(uint256 indexed id, address game);     // id is type(uint256).max for a proposal that sampled nobody
    event Decoy(uint256 indexed id, uint8 verdict);
    event Escalated(uint256 indexed id, address game);
    event Settled(uint256 indexed id, address validator, uint8 outcome);

    constructor(ValidatorRegistry r, IDisputeGameFactory f, uint32 gt, address p, uint256 q_, uint256 b, uint256 rw,
                uint256 rootBond_, uint256 attackFund_, uint32 tv, uint32 te, uint32 ta) {
        require(q_ <= Q_UNIT, "q");
        registry = r; factory = f; gameType = gt; proposer = p; q = q_; bond = b; reward = rw;
        rootBond = rootBond_; attackFund = attackFund_; tVerdict = tv; tEscalate = te; tAct = ta;
        seed = uint256(keccak256(abi.encodePacked(blockhash(block.number - 1), address(this))));
    }
    modifier onlyProposer() { require(msg.sender == proposer, "proposer"); _; }
    modifier idle() { require(collecting == 1, "collecting"); _; }
    function fundRewards() external payable idle { rewardPool += msg.value; }
    receive() external payable {}          // credits paid out by the bond contract of a game; accounted in `collect`
    function count() external view returns (uint256) { return anns.length; }

    /// Which validator the next proposal samples, or the zero address. The draw is fixed by the previous proposal,
    /// so the proposer knows it before it chooses a root, and posts a decoy only when a validator is sampled.
    function next() public view returns (address v) {
        if (seed % Q_UNIT < q && registry.count() > 0) {
            v = registry.selectUniform(bytes32(seed / Q_UNIT));
            // every open test locks one bond; a validator without free stake escapes this test
            if (registry.stakeOf(v) < bond) v = address(0);
        }
    }

    // ---------- proposals ----------
    /// The single entry for proposals. If the draw samples nobody, the game is created at once, as without the test.
    /// If it samples a validator, the root is only announced and the game waits for the verdict.
    /// `expect` must equal next(): it protects a decoy against a draw that changed while the call was pending.
    /// The call also launches earlier announcements whose verdict is in.
    function propose(bytes32 root, uint64 l2Block, address expect, Launch[] calldata ready) external payable onlyProposer idle {
        require(msg.value == rootBond, "bond");
        for (uint256 i = 0; i < ready.length; i++) _launch(ready[i].id, ready[i].root, ready[i].l2Block);
        address v = next();
        require(v == expect, "draw changed");
        seed = uint256(keccak256(abi.encodePacked(blockhash(block.number - 1), seed, root)));
        if (v == address(0)) {
            emit Launched(type(uint256).max, _create(root, l2Block, proposer));
            return;
        }
        registry.lock(v, bond);
        uint32 by = uint32(block.timestamp) + tVerdict;
        anns.push(Ann(keccak256(abi.encode(root, l2Block)), v, OPEN, 0, 0, by, 0, address(0)));
        emit Announced(anns.length - 1, root, l2Block, v, by);
    }

    /// Creates the game, or uses the one that another party created first and returns the bond to the payer.
    function _create(bytes32 root, uint64 l2Block, address payer) internal returns (address game) {
        bytes memory extra = abi.encode(uint256(l2Block));
        (game,) = factory.games(gameType, root, extra);
        if (game == address(0)) game = factory.create{value: rootBond}(gameType, root, extra);
        else _pay(payer, rootBond);
    }
    function _open(uint256 id, bytes32 root, uint64 l2Block) internal view returns (Ann storage A) {
        A = anns[id];
        require(A.h == keccak256(abi.encode(root, l2Block)), "root");
    }

    // ---------- verdicts ----------
    function attest(uint256 id) external { _verdict(id, 1); }
    function flag(uint256 id) external { _verdict(id, 2); }
    function _verdict(uint256 id, uint8 v) internal {
        Ann storage A = anns[id];
        require(msg.sender == A.validator && A.verdict == 0 && A.state == OPEN, "state");
        require(block.timestamp <= A.respondBy, "late");
        A.verdict = v;
        emit Verdict(id, msg.sender, v == 2);
    }
    function _answered(Ann storage A) internal view returns (bool) {
        return A.verdict != 0 || block.timestamp > A.respondBy;
    }

    // ---------- after the verdict: launch, or declare a decoy ----------
    function launch(uint256 id, bytes32 root, uint64 l2Block) external onlyProposer idle { _launch(id, root, l2Block); }

    function _launch(uint256 id, bytes32 root, uint64 l2Block) internal {
        Ann storage A = _open(id, root, l2Block);
        require(A.state == OPEN && _answered(A), "state");
        A.state = LAUNCHED;                       // before any payment leaves this contract
        address game = _create(root, l2Block, proposer);
        emit Launched(id, game);
        A.game = game;
        if (A.verdict == 0) _fail(id, A, 1);     // silent
    }

    /// The proposer declares that the announced root is invalid and was a test. A decoy never becomes a game.
    /// `claim` is the claim with which this contract counters the root if the validator escalates.
    function declareDecoy(uint256 id, bytes32 claim) external payable onlyProposer idle {
        Ann storage A = anns[id];
        require(A.state == OPEN && _answered(A), "state");
        emit Decoy(id, A.verdict);
        if (A.verdict == 1) {
            // the validator said valid: it may let the game decide
            require(msg.value == attackFund, "attack fund");
            A.state = DECLARED; A.escalateBy = uint32(block.timestamp) + tEscalate; counterClaim[id] = claim;
            return;
        }
        require(msg.value == 0, "value");
        if (A.verdict == 2) {
            _pass(id, A);
            if (reward > 0 && rewardPool >= reward) { rewardPool -= reward; _pay(A.validator, reward); }
        } else _fail(id, A, 1);
        _pay(proposer, rootBond);
    }

    /// The validator that attested insists that the root is valid: it creates the game with its own root bond.
    /// The factory refuses a game whose block is not above the anchor state. No game can then decide between the
    /// proposer and the validator, so the escalation releases the validator and returns all funds.
    function escalate(uint256 id, bytes32 root, uint64 l2Block) external payable idle {
        Ann storage A = _open(id, root, l2Block);
        require(A.state == DECLARED && msg.sender == A.validator && block.timestamp <= A.escalateBy, "state");
        require(msg.value == rootBond, "bond");
        bytes memory extra = abi.encode(uint256(l2Block));
        (address game,) = factory.games(gameType, root, extra);
        A.state = ESCALATED;                      // before any payment leaves this contract
        if (game != address(0)) _pay(msg.sender, rootBond);
        else {
            try factory.create{value: rootBond}(gameType, root, extra) returns (address created) { game = created; }
            catch {
                // a call that ran out of gas leaves at most 1/64 of its gas, so this excludes a refusal that the
                // caller forced by sending too little gas
                require(gasleft() > 200_000, "gas");
                registry.unlock(A.validator, bond); A.state = DONE; A.outcome = 5;
                emit Settled(id, A.validator, 5);
                _pay(msg.sender, rootBond); _pay(proposer, rootBond + attackFund);
                return;
            }
        }
        A.game = game; escalatedBy[game] = A.validator;
        IFaultDisputeGame g = IFaultDisputeGame(game);
        uint256 need = g.getRequiredBond(2);
        uint256 left = attackFund;
        if (need <= left) {
            try g.attack{value: need}(root, 0, counterClaim[id]) { left -= need; } catch {}     // the claim may be there already
        }
        emit Escalated(id, game);
        if (left > 0) _pay(proposer, left);
    }

    /// No escalation in time: the decoy stands and the validator that attested it loses its bond.
    function closeDecoy(uint256 id) external idle {
        Ann storage A = anns[id];
        require(A.state == DECLARED && block.timestamp > A.escalateBy, "state");
        _fail(id, A, 2);
        _pay(proposer, rootBond + attackFund);
    }

    /// The proposer neither launched nor declared in time: the validator is released and the bond returns.
    function expire(uint256 id) external idle {
        Ann storage A = anns[id];
        require(A.state == OPEN && block.timestamp > uint256(A.respondBy) + tAct, "state");
        if (A.verdict == 0) { _fail(id, A, 1); _pay(proposer, rootBond); }
        else {
            // The proposer saw a verdict and then neither launched nor declared. It forfeits the root bond to the
            // validator, so that an announcement cannot be used to read a verdict for free.
            address v = A.validator;
            registry.unlock(v, bond); A.state = DONE; A.outcome = 5; emit Settled(id, v, 5);
            _pay(v, rootBond);
        }
    }

    // ---------- settlement by the outcome of the game ----------
    function settle(uint256 id) external idle {
        Ann storage A = anns[id];
        require(A.state == LAUNCHED || A.state == ESCALATED, "state");
        uint8 st = IFaultDisputeGame(A.game).status();
        require(st != 0, "game in progress");
        if (A.state == ESCALATED) {
            // the game decided between the proposer ("decoy") and the validator ("valid")
            if (st == 2) { address v = A.validator; _pass(id, A); _pay(v, rootBond); }     // the announcement bond compensates the validator
            else { _fail(id, A, 2); _pay(proposer, rootBond); }
            return;
        }
        if ((st == 1) == (A.verdict == 2)) _pass(id, A); else _fail(id, A, 2);
    }

    function _pass(uint256 id, Ann storage A) internal {
        registry.unlock(A.validator, bond); A.state = DONE; A.outcome = 0;
        emit Settled(id, A.validator, 0);
    }
    function _fail(uint256 id, Ann storage A, uint8 outcome) internal {
        A.state = DONE; A.outcome = outcome; burned += bond;      // the locked bond is never returned
        emit Settled(id, A.validator, outcome);
    }
    function _pay(address to, uint256 amount) internal { (bool ok,) = to.call{value: amount}(""); require(ok, "xfer"); }

    /// Collect what a game owes this contract, which created it. It goes to the proposer, except for an escalated
    /// game that the defender won, where the root bond belongs to the validator that posted it.
    function collect(address game) external idle {
        collecting = 2;
        uint256 b = address(this).balance;
        IFaultDisputeGame(game).claimCredit(address(this));
        uint256 got = address(this).balance - b;
        collecting = 1;
        address v = escalatedBy[game];
        _pay(v != address(0) && IFaultDisputeGame(game).status() == 2 ? v : proposer, got);
    }
}
