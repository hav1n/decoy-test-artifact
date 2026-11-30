// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IAttentionMechanism.sol";
import "./ValidatorRegistry.sol";
import "./Randomness.sol";

interface IHub { function revokeOutput(uint256 idx) external; }

/// @title Drill — dispute drill: a decoy that the sampled validator must defeat in the dispute game
/// @notice Extends the decoy test from detection to dispute capability. A verdict of invalid opens a
///         bisection game against the proposer, who defends the decoy with the trace root it pre-committed.
///         The validator passes only if it narrows the game to one step and proves that step wrong against
///         the input commitment posted with the output. The text below describes the decoy part.
/// @notice The proposer pre-commits pc = H(seed ‖ bodyHash) with a window [lo, hi] of output
///         indices in which the decoy will be posted. Within that window one commitment is a decoy:
///         an invalid batch whose root was computed as if the invalid tx applied. A sampled validator
///         must return a verdict (valid/invalid) plus the fork point. After the verdict window the
///         proposer reveals (seed, bodyHash, idx); the decoy output is revoked. If the proposer does
///         not reveal by the window's end, EVERY output in [lo,hi] is revoked and the proposer slashed.
///         Finality invariant: finalized(idx) ⇒ ¬∃ pre-commit with idx ∈ [lo,hi] ∧ ¬revealed.
/// @dev The verdict is accepted optimistically; the fork point is checked only on dispute (here: against
///      the revealed body, by anyone). Honest validators cannot distinguish decoy from real fraud and
///      report both as invalid — correct behaviour either way.
contract Drill is IAttentionMechanism {
    struct PreCommit { bytes32 pc; uint256 lo; uint256 hi; uint64 revealBy; bool revealed; uint256 idx; bool voided; }
    struct Instance {
        uint256 outputIndex; bytes32 stateRoot; address validator; uint64 respondBy; uint64 disputeBy;
        Phase phase; bool responded; bool verdictInvalid; uint256 forkPoint;
        uint256 bond; int256 stakeDelta; uint8 outcome; bool isDecoy; bool resolved;
    }

    ValidatorRegistry public immutable registry;
    IRandomness public randomness;
    IHub public hub;
    address public proposer;
    uint256 public immutable M; uint256 public immutable bond; uint256 public immutable rV; uint256 public immutable proposerBond;
    uint64 public immutable tResp; uint64 public immutable tDis;

    struct Game {
        bytes32 traceRoot; uint8 depth; uint256 lo; uint256 hi; bytes32 hLo; bytes32 hHi; uint256 mid; bytes32 hMid;
        uint8 turn;      // 0 none, 1 proposer defends, 2 proposer bisects, 3 validator chooses, 4 validator proves one step
        uint64 moveBy;
        uint8 result;    // 0 open, 1 validator won, 2 validator lost, 3 proposer defaulted
    }
    bytes32 public constant H0 = keccak256("drill.h0");
    uint64 public immutable tMove;
    mapping(bytes32 => Game) public games;
    mapping(bytes32 => bytes32) public inputsRoot;   // challengeId -> commitment to the batch inputs (posted with the output)

    PreCommit[] public precommits;
    mapping(bytes32 => Instance) public inst;
    mapping(uint256 => bytes32) public instOf;       // outputIndex -> challengeId
    mapping(uint256 => uint256) public forkOf;       // revealed true fork point per decoy idx
    uint256 public proposerEscrow;
    uint256 public triggered;

    constructor(ValidatorRegistry r, IRandomness rnd, IHub h, address p, uint256 m, uint256 b, uint256 rv, uint256 pb,
                uint64 tr, uint64 td, uint64 tm) {
        registry = r; randomness = rnd; hub = h; proposer = p; M = m; bond = b; rV = rv; proposerBond = pb; tResp = tr; tDis = td; tMove = tm;
    }

    // ---------- proposer side ----------
    function precommitDecoy(bytes32 pc, uint256 lo, uint256 hi, uint64 revealBy) external payable {
        require(msg.sender == proposer, "proposer");
        require(msg.value == proposerBond, "bond");
        require(hi >= lo, "range");
        precommits.push(PreCommit({pc: pc, lo: lo, hi: hi, revealBy: revealBy, revealed: false, idx: 0, voided: false}));
        proposerEscrow += msg.value;
    }

    /// Reveal after the verdict window of idx: proves H(seed‖bodyHash)==pc, marks idx as decoy, revokes it.
    function revealDecoy(uint256 p, bytes32 seed, bytes32 bodyHash, bytes32 traceRoot, uint256 idx, uint256 forkPoint) external {
        PreCommit storage P = precommits[p];
        require(!P.revealed && !P.voided, "done");
        require(keccak256(abi.encodePacked(seed, bodyHash, traceRoot)) == P.pc, "pc");
        require(idx >= P.lo && idx <= P.hi, "idx");
        bytes32 id = instOf[idx];
        Instance storage I = inst[id];
        if (id != bytes32(0)) {
            Game storage G = games[id];
            require(block.timestamp > I.respondBy || G.result != 0, "verdict window open");
            require(G.turn == 0 || G.result != 0, "game running");
            // the proposer must have defended with the trace root it pre-committed
            if (G.traceRoot != bytes32(0)) require(G.traceRoot == traceRoot, "trace root");
        }
        P.revealed = true; P.idx = idx; forkOf[idx] = forkPoint;
        if (id != bytes32(0)) I.isDecoy = true;
        hub.revokeOutput(idx);
        // return proposer bond
        proposerEscrow -= proposerBond; (bool ok,) = proposer.call{value: proposerBond}(""); require(ok);
    }

    /// Anyone, after revealBy without a reveal: revoke the whole window and slash the proposer bond.
    function voidPrecommit(uint256 p) external {
        PreCommit storage P = precommits[p];
        require(!P.revealed && !P.voided, "done");
        require(block.timestamp > P.revealBy, "not yet");
        P.voided = true;
        for (uint256 i = P.lo; i <= P.hi; i++) { try hub.revokeOutput(i) {} catch {} }
        proposerEscrow -= proposerBond; // burned
    }

    /// Finality guard used by the hub: an output inside an unrevealed, unvoided window cannot finalize.
    function canFinalize(uint256 idx) external view returns (bool) {
        for (uint256 p = 0; p < precommits.length; p++) {
            PreCommit storage P = precommits[p];
            if (!P.revealed && !P.voided && idx >= P.lo && idx <= P.hi) return false;
        }
        return true;
    }

    // ---------- attention test ----------
    function onCommit(uint256 outputIndex, bytes32 stateRoot, bytes32 extra) external returns (bool, bytes32) {
        bytes32 seed = randomness.seed(outputIndex);
        if (uint256(seed) % M != 0) return (false, bytes32(0));
        address v = registry.selectUniform(seed);
        bytes32 id = keccak256(abi.encodePacked(address(this), outputIndex, seed));
        registry.lock(v, bond);
        Instance storage I = inst[id];
        I.outputIndex = outputIndex; I.stateRoot = stateRoot; I.validator = v;
        I.respondBy = uint64(block.timestamp) + tResp; I.phase = Phase.Open; I.bond = bond; I.stakeDelta = -int256(bond);
        instOf[outputIndex] = id; triggered++; inputsRoot[id] = extra;
        emit Challenge(id, outputIndex, v, I.respondBy);
        return (true, id);
    }

    /// payload = abi.encode(bool invalid, uint256 forkPoint)
    function respond(bytes32 id, bytes calldata payload) external {
        Instance storage I = inst[id];
        require(I.phase == Phase.Open && msg.sender == I.validator, "phase/target");
        require(block.timestamp <= I.respondBy, "late");
        (bool invalid, uint256 fp) = abi.decode(payload, (bool, uint256));
        I.responded = true; I.verdictInvalid = invalid; I.forkPoint = fp;
        I.phase = Phase.Responded; I.disputeBy = uint64(block.timestamp) + tDis;
        if (invalid) { Game storage G = games[id]; G.turn = 1; G.moveBy = uint64(block.timestamp) + tMove; }
        emit Response(id, msg.sender);
    }

    // ---------- dispute game against the challenged output ----------
    event Move(bytes32 indexed challengeId, uint8 turn, uint256 lo, uint256 hi);

    function _verify(bytes32 root, uint256 idx, bytes32 value, bytes32[] calldata proof) internal pure returns (bool) {
        bytes32 h = keccak256(abi.encodePacked(value));
        for (uint256 i = 0; i < proof.length; i++) {
            h = (idx & 1) == 0 ? keccak256(abi.encodePacked(h, proof[i])) : keccak256(abi.encodePacked(proof[i], h));
            idx >>= 1;
        }
        return h == root;
    }

    /// Proposer answers a verdict of invalid with the root of its trace and the last trace hash.
    function defend(bytes32 id, bytes32 traceRoot, uint8 depth, bytes32 hEnd, bytes32[] calldata proof) external {
        Game storage G = games[id];
        require(msg.sender == proposer && G.turn == 1 && G.result == 0, "turn");
        require(block.timestamp <= G.moveBy, "late");
        uint256 last = (uint256(1) << depth) - 1;
        require(proof.length == depth && _verify(traceRoot, last, hEnd, proof), "proof");
        G.traceRoot = traceRoot; G.depth = depth; G.lo = 0; G.hLo = H0; G.hi = last; G.hHi = hEnd;
        G.turn = 2; G.moveBy = uint64(block.timestamp) + tMove;
        emit Move(id, 2, G.lo, G.hi);
    }

    /// Proposer opens the trace hash at the midpoint.
    function bisect(bytes32 id, bytes32 hMid, bytes32[] calldata proof) external {
        Game storage G = games[id];
        require(msg.sender == proposer && G.turn == 2 && G.result == 0, "turn");
        require(block.timestamp <= G.moveBy, "late");
        uint256 mid = (G.lo + G.hi) / 2;
        require(proof.length == G.depth && _verify(G.traceRoot, mid, hMid, proof), "proof");
        G.mid = mid; G.hMid = hMid; G.turn = 3; G.moveBy = uint64(block.timestamp) + tMove;
        emit Move(id, 3, G.lo, G.hi);
    }

    /// Validator says whether its own trace agrees with the midpoint.
    function choose(bytes32 id, bool agree) external {
        Game storage G = games[id];
        require(msg.sender == inst[id].validator && G.turn == 3 && G.result == 0, "turn");
        require(block.timestamp <= G.moveBy, "late");
        if (agree) { G.lo = G.mid; G.hLo = G.hMid; } else { G.hi = G.mid; G.hHi = G.hMid; }
        G.turn = (G.hi - G.lo == 1) ? 4 : 2; G.moveBy = uint64(block.timestamp) + tMove;
        emit Move(id, G.turn, G.lo, G.hi);
    }

    /// Validator proves the single remaining step wrong: the input at index lo, applied to the agreed
    /// hash, does not give the hash that the proposer claims.
    function oneStep(bytes32 id, bytes32 input, bytes32[] calldata proof) external {
        Game storage G = games[id];
        require(msg.sender == inst[id].validator && G.turn == 4 && G.result == 0, "turn");
        require(block.timestamp <= G.moveBy, "late");
        require(proof.length == G.depth && _verify(inputsRoot[id], G.lo, input, proof), "proof");
        G.result = keccak256(abi.encodePacked(G.hLo, input)) != G.hHi ? 1 : 2;
        emit Move(id, 0, G.lo, G.hi);
    }

    /// Anyone, after a move deadline: the party to move loses the game.
    function timeoutMove(bytes32 id) external {
        Game storage G = games[id];
        require(G.turn != 0 && G.result == 0 && block.timestamp > G.moveBy, "not yet");
        G.result = (G.turn == 1 || G.turn == 2) ? 3 : 2;
        emit Move(id, 0, G.lo, G.hi);
    }

    /// Is idx definitively NOT a decoy (no unrevealed/unvoided pre-commit covers it, and no revealed one named it)?
    function definitelyNotDecoy(uint256 idx) public view returns (bool) {
        for (uint256 p = 0; p < precommits.length; p++) {
            PreCommit storage P = precommits[p];
            if (idx >= P.lo && idx <= P.hi) {
                if (!P.revealed && !P.voided) return false;   // still could be
                if (P.revealed && P.idx == idx) return false; // it is
            }
        }
        return true;
    }

    /// kind 1: after reveal, anyone shows the verdict was wrong for a decoy (said valid, or wrong fork point).
    /// kind 2: false alarm — verdict "invalid" on an output that is definitively not a decoy (stands in for a
    ///         lost fraud challenge; a real fraud would be resolved by the fraud-proof game instead).
    function verifyOrDispute(bytes32 id, uint8 kind, bytes calldata) external returns (bool ok) {
        Instance storage I = inst[id];
        require(I.phase == Phase.Responded, "phase");
        if (kind == 1) {
            require(I.isDecoy, "not revealed as decoy");
            ok = (!I.verdictInvalid) || (I.forkPoint != forkOf[I.outputIndex]);
        } else if (kind == 2) {
            ok = I.verdictInvalid && !I.isDecoy && definitelyNotDecoy(I.outputIndex);
        }
        if (ok) {
            // bond was locked at onCommit; it is burned (not refunded) and a share goes to the disputer
            uint256 share = I.bond / 2;
            registry.unlock(I.validator, I.bond);                 // bring it back...
            registry.slashTo(I.validator, share, msg.sender);     // ...pay disputer half...
            registry.slash(I.validator, I.bond - share);          // ...burn the rest
            I.phase = Phase.Disputed; I.outcome = 2;
        }
        emit Dispute(id, msg.sender, kind, ok);
    }

    function settle(bytes32 id) external {
        Instance storage I = inst[id];
        require(!I.resolved, "settled");
        if (I.phase == Phase.Open) {
            require(block.timestamp > I.respondBy, "open");
            I.outcome = 1; // timeout: bond burned
        } else if (I.phase == Phase.Responded) {
            require(block.timestamp > I.disputeBy, "dispute window");
            if (I.isDecoy) {
                uint8 res = games[id].result;
                if (I.verdictInvalid && I.forkPoint == forkOf[I.outputIndex] && (res == 1 || res == 3)) {
                    registry.unlock(I.validator, I.bond); I.stakeDelta = 0; I.outcome = 0;   // caught the decoy and won the game
                } else {
                    I.outcome = 1; // missed the decoy or did not win the game: bond burned
                }
            } else {
                // not a decoy (or not yet revealed): optimistic acceptance, refund
                registry.unlock(I.validator, I.bond); I.stakeDelta = 0; I.outcome = 0;
            }
        } else if (I.phase != Phase.Disputed) revert("bad");
        I.resolved = true; I.phase = Phase.Settled;
        emit Settled(id, I.validator, I.stakeDelta, I.outcome);
    }

    function status(bytes32 id) external view returns (Phase, address, uint64, int256) {
        Instance storage I = inst[id];
        return (I.phase, I.validator, I.phase == Phase.Open ? I.respondBy : I.disputeBy, I.stakeDelta);
    }
    receive() external payable {}
}
