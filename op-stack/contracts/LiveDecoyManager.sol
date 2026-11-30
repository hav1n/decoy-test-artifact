// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

import "./ValidatorRegistry.sol";

interface ILiveFactory {
    function create(uint32 gameType, bytes32 rootClaim, bytes calldata extraData) external payable returns (address);
    function games(uint32 gameType, bytes32 rootClaim, bytes calldata extraData) external view returns (address proxy, uint64 timestamp);
}

interface ILiveGame {
    function status() external view returns (uint8);              // 0 in progress, 1 challenger wins, 2 defender wins
    function rootClaim() external view returns (bytes32);
    function l2BlockNumber() external view returns (uint256);
    function extraData() external view returns (bytes memory);
    function claimDataLen() external view returns (uint256);
    function claimData(uint256) external view returns (uint32 parentIndex, address counteredBy, address claimant,
                                                       uint128 bond, bytes32 claim, uint128 position, uint128 clock);
    function attack(bytes32 disputed, uint256 parentIndex, bytes32 claim) external payable;
    function getRequiredBond(uint128 position) external view returns (uint256);
    function claimCredit(address recipient) external;
    function gameCreator() external view returns (address);
    function createdAt() external view returns (uint64);
}

interface IGuardianGate { function blacklist(address game) external; }

/// @title LiveDecoyManager — earlier variant in which a decoy is a live dispute game. Kept for the comparison in the paper.
/// @notice decoy commitment test on the OP Stack fault proof system
/// @notice Works with the unmodified DisputeGameFactory and FaultDisputeGame.
///   * The proposer submits output proposals through `propose`, which creates the dispute game and samples a validator.
///   * A sampled validator states a verdict before a deadline. "Valid" is a call to `attest`. "Invalid" must be backed
///     by a real challenge: the validator points this contract to a claim that counters the root claim in the dispute
///     game. It posts that claim itself, or points to the claim of another party if one is already there (the game
///     accepts a given counter claim only once).
///   * A decoy is a proposal with an invalid root that the proposer registered in advance as a hash. On reveal the
///     game is blacklisted, and if nobody countered the root, this contract counters it with a claim that the proposer
///     supplies. The party that the game rewards for countering the root of a revealed decoy also wins a prize.
///   * Every verdict is judged by the outcome of the game. A validator that attested a proposal whose game is won
///     by the challenger loses its bond, whether the proposal was a decoy or a real fraud.
///   * If the proposer does not reveal in time, the games created in the registered time window are blacklisted
///     through the guardian path of OptimismPortal2 before the finality delay ends, and those that nobody countered
///     are countered from the forfeited deposit.
///   * A proposal that is not sampled writes no storage here. Windows are given in L1 time and membership is read
///     from the game itself (creation time), after the factory confirmed that the game is one of its own.
contract LiveDecoyManager {
    /// One storage slot per sampled proposal. A proposal that is not sampled stores nothing.
    struct Instance {
        address validator; uint64 respondBy;
        uint8 verdict;       // 0 none, 1 valid, 2 invalid
        bool settled; bool decoy;
        uint8 outcome;       // 0 passed, 1 timeout, 2 slashed, 5 void
    }
    /// A pre-commitment covers the proposals created through this contract between tLo and tHi.
    struct PreCommit {
        bytes32 pc; uint64 tLo; uint64 tHi; uint64 revealBy; bool revealed; bool voided; bool prizePaid;
        uint256 deposit; address game;      // game is the decoy, known after the reveal
    }

    uint256 public constant Q_UNIT = 10_000;
    ValidatorRegistry public immutable registry;
    ILiveFactory public immutable factory;
    uint32 public immutable gameType;
    address public immutable proposer;
    address public immutable issuer;       // second key of the proposer that may propose and register decoys, so that
                                           // an unmodified op-proposer and the decoy agent do not share a nonce
    uint256 public immutable q;            // a validator is sampled with probability q / Q_UNIT per proposal
    uint256 public immutable bond;         // locked from the stake of the sampled validator
    uint256 public immutable reward;       // prize for the party that wins the root bond of a revealed decoy
    uint256 public immutable deposit;      // posted by the proposer with a pre-commitment, at least the bond of a counter claim
    uint64  public immutable tVerdict;
    uint64  public immutable maxWindow;    // longest window of a pre-commitment, in seconds
    uint64  public immutable maxReveal;    // latest reveal after the start of the window, below the clock of the game
    IGuardianGate public gate;
    address public owner;

    mapping(address => Instance) public inst;        // game => instance, only if a validator was sampled
    mapping(address => bool) public voidGame;        // game of a void window that was blacklisted here
    PreCommit[] public precommits;
    uint256 public active;                           // id + 1 of the pre-commitment that is neither revealed nor void
    uint256 public burned;                           // bonds of failed validators, which stay locked in the registry
    uint256 public rewardPool;                       // funds for prizes
    uint256 public voidFund;                         // forfeited deposits and what this contract wins in void windows
    uint256 private collecting = 1;                  // 2 while `collect` waits for a game to pay out

    event Proposed(address indexed game, address validator, uint64 respondBy);
    event Underfunded(address indexed game, address validator);
    event Verdict(address indexed game, address validator, bool invalid);
    event Settled(address indexed game, address validator, uint8 outcome);
    event PreCommitted(uint256 indexed p, uint64 tLo, uint64 tHi);
    event Revealed(uint256 indexed p, address game, bool selfChallenged);
    event Voided(uint256 indexed p);
    event Prize(uint256 indexed p, address winner, uint256 amount);

    constructor(ValidatorRegistry r, ILiveFactory f, uint32 gt, address p, uint256 q_, uint256 b, uint256 rw,
                uint256 dep, uint64 tv, uint64 w, uint64 mr, address iss) {
        require(q_ <= Q_UNIT, "q");
        registry = r; factory = f; gameType = gt; proposer = p; q = q_; bond = b; reward = rw; deposit = dep; tVerdict = tv; maxWindow = w; maxReveal = mr; issuer = iss;
        owner = msg.sender;
    }
    function setGate(IGuardianGate g) external { require(msg.sender == owner, "owner"); gate = g; }
    function fundRewards() external payable idle { rewardPool += msg.value; }
    /// `collect` measures what a game pays out by the change of the balance, so no other payment may arrive meanwhile.
    modifier idle() { require(collecting == 1, "collecting"); _; }
    receive() external payable {}          // credits paid out by the bond contract of a game; accounted in `collect`

    /// True if the factory created this game for this contract. A contract that only claims to be such a game fails
    /// the lookup in the factory.
    function _ours(address game) internal view returns (bool) {
        ILiveGame g = ILiveGame(game);
        (address proxy,) = factory.games(gameType, g.rootClaim(), g.extraData());
        return proxy == game && g.gameCreator() == address(this);
    }

    // ---------- proposals ----------
    function propose(bytes32 root, uint256 l2Block) external payable returns (address game) {
        return _propose(root, abi.encode(l2Block));
    }

    /// Same signature as DisputeGameFactory.create, so that an unmodified op-proposer can be pointed at this
    /// contract with --game-factory-address. Every other call is forwarded to the factory by the fallback.
    function create(uint32 gt, bytes32 root, bytes calldata extraData) external payable returns (address game) {
        require(gt == gameType, "game type");
        return _propose(root, extraData);
    }

    function _propose(bytes32 root, bytes memory extraData) internal returns (address game) {
        require(msg.sender == proposer || msg.sender == issuer, "proposer");
        game = factory.create{value: msg.value}(gameType, root, extraData);
        uint256 seed = uint256(keccak256(abi.encodePacked(blockhash(block.number - 1), game)));
        address v; uint64 by;
        if (seed % Q_UNIT < q && registry.count() > 0) {
            v = registry.selectUniform(bytes32(seed / Q_UNIT));
            if (registry.stakeOf(v) >= bond) {
                registry.lock(v, bond);
                by = uint64(block.timestamp) + tVerdict;
                inst[game] = Instance(v, by, 0, false, false, 0);
            } else {
                // every open test locks one bond, so a validator needs free stake for all of them; one that
                // has none left escapes this test, and a deployment should remove it from the registry
                emit Underfunded(game, v); v = address(0);
            }
        }
        emit Proposed(game, v, by);
    }

    // ---------- verdicts ----------
    function attest(address game) external {
        Instance storage P = inst[game];
        require(msg.sender == P.validator && P.verdict == 0 && !P.settled, "state");
        require(block.timestamp <= P.respondBy, "late");
        P.verdict = 1;
        emit Verdict(game, msg.sender, false);
    }

    /// The validator points to a claim that counters the root claim of the game. The claim may be its own or that
    /// of another party: the game accepts a given counter claim only once, so a validator that finds the correct
    /// claim already posted cannot post it again.
    function challenged(address game, uint256 claimIndex) external {
        Instance storage P = inst[game];
        require(msg.sender == P.validator && P.verdict == 0 && !P.settled, "state");
        require(block.timestamp <= P.respondBy, "late");
        require(claimIndex != 0, "root");
        (uint32 parent,,,,,,) = ILiveGame(game).claimData(claimIndex);
        require(parent == 0, "not a counter to the root");
        P.verdict = 2;
        emit Verdict(game, msg.sender, true);
    }

    function timeout(address game) external {
        Instance storage P = inst[game];
        require(P.validator != address(0) && P.verdict == 0 && !P.settled, "state");
        require(block.timestamp > P.respondBy, "open");
        _fail(game, P, 1);
    }

    // ---------- decoys ----------
    function precommit(bytes32 pc, uint64 tLo, uint64 tHi, uint64 revealBy) external payable idle returns (uint256 p) {
        require(msg.sender == proposer || msg.sender == issuer, "proposer");
        require(active == 0, "one at a time");
        // the reveal must come while the root claim of a decoy created at tLo can still be challenged
        require(tLo >= block.timestamp && tHi >= tLo && tHi - tLo <= maxWindow && revealBy >= tHi && revealBy - tLo <= maxReveal, "window");
        require(msg.value == deposit, "deposit");
        precommits.push(PreCommit(pc, tLo, tHi, revealBy, false, false, false, msg.value, address(0)));
        p = precommits.length - 1; active = p + 1;
        emit PreCommitted(p, tLo, tHi);
    }

    function _inWindow(PreCommit storage C, address game) internal view returns (bool) {
        uint64 t = ILiveGame(game).createdAt();
        return t >= C.tLo && t <= C.tHi;
    }

    /// Opens the pre-commitment. counterClaim is the claim with which this contract counters the root of the decoy
    /// if nobody has countered it. The proposer knows the correct one, and its challenger defends it afterwards.
    function reveal(uint256 p, bytes32 salt, address game, bytes32 counterClaim) external idle {
        PreCommit storage C = precommits[p];
        require(!C.revealed && !C.voided, "done");
        require(_ours(game) && _inWindow(C, game), "game");
        ILiveGame g = ILiveGame(game);
        bytes32 root = g.rootClaim();
        require(keccak256(abi.encodePacked(salt, root, g.l2BlockNumber())) == C.pc, "pc");
        Instance storage P = inst[game];
        if (P.validator != address(0)) require(block.timestamp > P.respondBy || P.verdict != 0, "verdict window open");
        C.revealed = true; C.game = game; active = 0;
        uint256 back = C.deposit; C.deposit = 0;
        // the root of a decoy must not stand: if nobody countered it, counter it from the deposit
        bool self = false;
        if (g.claimDataLen() == 1) {
            uint256 need = g.getRequiredBond(2);
            require(back >= need, "deposit below the bond of a counter claim");
            back -= need;
            g.attack{value: need}(root, 0, counterClaim);
            self = true;
        }
        // a revealed decoy is invalid by the admission of its proposer: it is blacklisted at once, so that no
        // withdrawal depends on how the game is played afterwards
        if (address(gate) != address(0)) gate.blacklist(game);
        // The verdict of the sampled validator is judged by the outcome of the game, in `settle`. A proposer that
        // labels a valid proposal as a decoy therefore cannot get a validator slashed: its counter claim is
        // countered by any honest party, the game resolves for the defender, and the validator that attested passes.
        if (P.validator != address(0)) P.decoy = true;
        emit Revealed(p, game, self);
        (bool ok,) = proposer.call{value: back}(""); require(ok, "xfer");
    }

    /// The prize of a revealed decoy goes to the party that the game rewards for countering its root. A validator
    /// that only pointed to the claim of another party is not that party.
    function claimPrize(uint256 p) external idle {
        PreCommit storage C = precommits[p];
        require(C.revealed && !C.prizePaid, "state");
        ILiveGame g = ILiveGame(C.game);
        require(g.status() == 1, "game not won by the challenger");
        (, address winner,,,,,) = g.claimData(0);
        C.prizePaid = true;
        if (winner != address(this) && winner != address(0) && reward > 0 && rewardPool >= reward) {
            rewardPool -= reward;
            (bool ok,) = winner.call{value: reward}("");
            if (ok) emit Prize(p, winner, reward); else rewardPool += reward;
        }
    }

    /// After the reveal deadline of a pre-commitment that was not revealed: the deposit is forfeited and the
    /// window becomes void. Every game of the window can then be blacklisted with `blacklistVoid`.
    function voidWindow(uint256 p) external {
        PreCommit storage C = precommits[p];
        require(!C.revealed && !C.voided && block.timestamp > C.revealBy, "state");
        C.voided = true; active = 0; voidFund += C.deposit; C.deposit = 0;
        emit Voided(p);
    }

    /// Blacklist games of a void window on the portal, release the validators sampled in them, and counter the
    /// root of every game that nobody countered. The decoy is one of these games, and on a release whose anchor
    /// registry does not consult the blacklist it must not resolve for the defender. The bonds come from the
    /// forfeited deposit and from what the caller adds.
    function blacklistVoid(uint256 p, address[] calldata games) external payable idle {
        PreCommit storage C = precommits[p];
        require(C.voided, "not void");
        voidFund += msg.value;
        for (uint256 i = 0; i < games.length; i++) {
            address game = games[i];
            require(_ours(game) && _inWindow(C, game), "game");
            if (!voidGame[game]) {
                voidGame[game] = true;
                if (address(gate) != address(0)) gate.blacklist(game);
                Instance storage P = inst[game];
                if (P.validator != address(0) && !P.settled) {
                    registry.unlock(P.validator, bond); P.settled = true; P.outcome = 5;
                    emit Settled(game, P.validator, 5);
                }
            }
            ILiveGame g = ILiveGame(game);
            if (g.status() == 0 && g.claimDataLen() == 1) {
                uint256 need = g.getRequiredBond(2);
                if (voidFund >= need) {
                    try g.attack{value: need}(g.rootClaim(), 0, keccak256("decoy.void")) { voidFund -= need; } catch {}
                }
            }
        }
    }

    /// Guard for a portal that consults this contract: a revealed decoy, and a game inside a window that is not
    /// revealed, must not be used for withdrawals. The latter holds for an open window and for a void one.
    function canFinalize(address game) external view returns (bool) {
        if (!_ours(game)) return true;
        uint64 t = ILiveGame(game).createdAt();
        for (uint256 i = precommits.length; i > 0; i--) {
            PreCommit storage C = precommits[i - 1];
            if (C.game == game) return false;
            if (t >= C.tLo && t <= C.tHi && !C.revealed) return false;
        }
        return true;
    }

    // ---------- settlement by the outcome of the game ----------
    function settle(address game) external {
        Instance storage P = inst[game];
        require(P.validator != address(0) && !P.settled, "state");
        uint8 st = ILiveGame(game).status();
        require(st != 0, "game in progress");
        if (st == 1) {                       // the proposal was invalid
            if (P.verdict == 2) _pass(game, P); else _fail(game, P, P.verdict == 0 ? 1 : 2);
        } else {                             // the proposal was valid
            if (P.verdict == 1) _pass(game, P);
            else _fail(game, P, P.verdict == 0 ? 1 : 2);     // silent, or a challenge that lost: wrong side of the outcome
        }
    }

    function _pass(address game, Instance storage P) internal {
        registry.unlock(P.validator, bond);
        P.settled = true; P.outcome = 0;
        emit Settled(game, P.validator, 0);
    }
    function _fail(address game, Instance storage P, uint8 outcome) internal {
        P.settled = true; P.outcome = outcome; burned += bond;      // the locked bond is never returned
        emit Settled(game, P.validator, outcome);
    }

    /// Collect what this contract is owed by a game: the root bond of a proposal that stood, or the bonds of a game
    /// that it countered itself. The amount returns to the proposer, except in a void window, where it is forfeited.
    /// The amount is what arrives during the call, so a contract that only poses as a game moves nothing but its own funds.
    function collect(address game) external idle {
        collecting = 2;
        uint256 b = address(this).balance;
        ILiveGame(game).claimCredit(address(this));
        uint256 got = address(this).balance - b;
        collecting = 1;
        if (voidGame[game]) { voidFund += got; }
        else { (bool ok,) = proposer.call{value: got}(""); require(ok, "xfer"); }
    }

    /// Read-only calls that this contract does not know (gameCount, gameAtIndex, initBonds, games, version, ...)
    /// are answered by the factory. A state-changing call forwarded here has this contract as sender and
    /// therefore none of the rights of the factory owner.
    fallback() external payable {
        address f = address(factory);
        assembly {
            calldatacopy(0, 0, calldatasize())
            let ok := staticcall(gas(), f, 0, calldatasize(), 0, 0)
            returndatacopy(0, 0, returndatasize())
            if iszero(ok) { revert(0, returndatasize()) }
            return(0, returndatasize())
        }
    }
}

/// @title GuardianGate — holds the guardian role of the superchain config
/// @notice Forwards every call of the real guardian unchanged and lets the DecoyManager blacklist a game.
///         In a deployment this would be a module of the guardian multisig.
contract GuardianGate is IGuardianGate {
    address public immutable realGuardian; address public immutable manager; address public portal;
    constructor(address g, address m) { realGuardian = g; manager = m; }
    function setPortal(address p) external { require(msg.sender == realGuardian && portal == address(0), "auth"); portal = p; }
    function blacklist(address game) external {
        require(msg.sender == manager, "manager");
        (bool ok,) = portal.call(abi.encodeWithSignature("blacklistDisputeGame(address)", game)); require(ok, "blacklist");
    }
    function exec(address target, bytes calldata data) external returns (bytes memory ret) {
        require(msg.sender == realGuardian, "guardian");
        bool ok; (ok, ret) = target.call(data); require(ok, "exec");
    }
}
