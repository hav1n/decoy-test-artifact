// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IAttentionMechanism.sol";
import "./ValidatorRegistry.sol";
import "./StateProof.sol";
import "./Randomness.sol";

/// @title KBRAT — key-bound RAT (RAT v2-lite)
/// @notice Changes relative to RAT, each one a named fix:
///   (M1) target c0 := VRF_sk(seed ‖ idx) — identity-specific challenge, computed only by the key holder
///   (C2) pre-commit claim: anyone who registers a set containing c0 BEFORE the validator's commit
///        may seize the bond after reveal => sharing the target (delegation / remote signing) is self-defeating
///   commit–reveal of the answer (front-running protection for the claim rule)
///   (C1) closer-key dispute uses lexicographic (distance, key) order — no tie escape
///   (C3) flat bond B, stake-weighted selection => sybil-neutral exposure
///   (D5) fraud exemption: a validator that opens a fraud challenge on this output is excused
/// @dev VRF ≈ deterministic ECDSA over keccak(seed‖idx), verified by ecrecover (as in PoDLike).
contract KBRAT is IAttentionMechanism {
    struct Instance {
        uint256 outputIndex; bytes32 stateRoot; bytes32 seed; address validator;
        uint64 commitBy; uint64 revealBy; uint64 disputeBy; Phase phase;
        bytes32 hA; bytes32 c0; bytes32 key; bool revealed; bool committed;
        uint256 bond; int256 stakeDelta; uint8 outcome;
        bytes32 claimRoot; address claimant; uint256 claimDeposit;
    }

    ValidatorRegistry public immutable registry;
    IStateProofVerifier public immutable verifier;
    IRandomness public randomness;
    uint256 public immutable M; uint256 public immutable bond; uint256 public immutable sD;
    uint64 public immutable tCommit; uint64 public immutable tReveal; uint64 public immutable tDis;
    uint256 public immutable claimDeposit;
    mapping(bytes32 => Instance) internal inst;
    /// slim getter (full struct exceeds the auto-getter stack limit)
    function get(bytes32 id) external view returns (uint256 outputIndex, bytes32 stateRoot, bytes32 seed, address validator,
                                                    Phase phase, bytes32 key, bytes32 c0, int256 stakeDelta, uint8 outcome, address claimant) {
        Instance storage I = inst[id];
        return (I.outputIndex, I.stateRoot, I.seed, I.validator, I.phase, I.key, I.c0, I.stakeDelta, I.outcome, I.claimant);
    }
    mapping(uint256 => mapping(address => bool)) public fraudChallengeOpened; // D5 exemption input
    uint256 public triggered;

    constructor(ValidatorRegistry r, IStateProofVerifier v, IRandomness rnd, uint256 m, uint256 b, uint256 s,
                uint64 tc, uint64 tr, uint64 td, uint256 dep) {
        registry = r; verifier = v; randomness = rnd; M = m; bond = b; sD = s;
        tCommit = tc; tReveal = tr; tDis = td; claimDeposit = dep;
    }

    function dist(bytes32 a, bytes32 b) public pure returns (uint256) {
        return uint256(a) > uint256(b) ? uint256(a) - uint256(b) : uint256(b) - uint256(a);
    }
    /// lexicographic (distance, key) — C1
    function closerLex(bytes32 cand, bytes32 cur, bytes32 t) public pure returns (bool) {
        uint256 dc = dist(cand, t); uint256 du = dist(cur, t);
        return dc < du || (dc == du && uint256(cand) < uint256(cur));
    }

    function onCommit(uint256 outputIndex, bytes32 stateRoot, bytes32) external returns (bool, bytes32) {
        bytes32 seed = randomness.seed(outputIndex);
        if (uint256(seed) % M != 0) return (false, bytes32(0));
        address v = registry.selectWeighted(seed);
        bytes32 id = keccak256(abi.encodePacked(address(this), outputIndex, seed));
        registry.lock(v, bond);
        Instance storage I = inst[id];
        I.outputIndex = outputIndex; I.stateRoot = stateRoot; I.seed = seed; I.validator = v;
        I.commitBy = uint64(block.timestamp) + tCommit; I.phase = Phase.Open;
        I.bond = bond; I.stakeDelta = -int256(bond);
        triggered++;
        emit Challenge(id, outputIndex, v, I.commitBy);
        return (true, id);
    }

    /// Anyone, BEFORE the validator's commit: register a Merkle root of a set of candidate targets. (C2)
    function claim(bytes32 id, bytes32 setRoot) external payable {
        Instance storage I = inst[id];
        require(I.phase == Phase.Open && !I.committed, "too late");
        require(I.claimant == address(0), "claimed");
        require(msg.value == claimDeposit, "deposit");
        I.claimRoot = setRoot; I.claimant = msg.sender; I.claimDeposit = msg.value;
    }

    /// D5: the target opened a fraud challenge on this output — excuse the test.
    function noteFraudChallenge(uint256 outputIndex, address by) external { fraudChallengeOpened[outputIndex][by] = true; }

    /// Phase 1 payload: abi.encode(uint8 1, bytes32 hA)       hA = keccak(key ‖ salt)
    /// Phase 2 payload: abi.encode(uint8 2, bytes32 key, bytes32 salt, bytes32 c0, bytes vrfSig)
    function respond(bytes32 id, bytes calldata payload) external {
        Instance storage I = inst[id];
        require(msg.sender == I.validator, "not target");
        uint8 step = abi.decode(payload[:32], (uint8));
        if (step == 1) {
            require(I.phase == Phase.Open && !I.committed, "phase");
            require(block.timestamp <= I.commitBy, "late");
            (, bytes32 hA) = abi.decode(payload, (uint8, bytes32));
            I.hA = hA; I.committed = true; I.revealBy = uint64(block.timestamp) + tReveal;
        } else {
            require(I.committed && !I.revealed, "phase");
            require(block.timestamp <= I.revealBy, "late");
            (, bytes32 key, bytes32 salt, bytes32 c0, bytes memory sig) = abi.decode(payload, (uint8, bytes32, bytes32, bytes32, bytes));
            require(keccak256(abi.encodePacked(key, salt)) == I.hA, "commit mismatch");
            bytes32 msgh = keccak256(abi.encodePacked(I.seed, I.outputIndex));
            require(_recover(msgh, sig) == I.validator, "bad vrf");
            require(keccak256(sig) == c0, "c0");
            I.key = key; I.c0 = c0; I.revealed = true; I.phase = Phase.Responded;
            I.disputeBy = uint64(block.timestamp) + tDis;
            registry.unlock(I.validator, I.bond); I.stakeDelta = 0;   // optimistic refund
            emit Response(id, msg.sender);
        }
    }

    /// kind 1: non-inclusion of key. kind 2: abi.encode(closer, proof) with lexicographic order.
    /// kind 4: claimant proves c0 ∈ claimed set: abi.encode(bytes32[] merklePath, uint256 index) => seize bond.
    function verifyOrDispute(bytes32 id, uint8 kind, bytes calldata evidence) external returns (bool ok) {
        Instance storage I = inst[id];
        require(I.phase == Phase.Responded, "phase");
        require(block.timestamp <= I.disputeBy, "late");
        if (kind == 1) {
            ok = verifier.verifyNonInclusion(I.stateRoot, I.key, evidence);
        } else if (kind == 2) {
            (bytes32 closer, bytes memory proof) = abi.decode(evidence, (bytes32, bytes));
            ok = verifier.verifyInclusion(I.stateRoot, closer, proof) && closerLex(closer, I.key, I.c0);
        } else if (kind == 4) {
            require(msg.sender == I.claimant, "not claimant");
            (bytes32[] memory path, uint256 index) = abi.decode(evidence, (bytes32[], uint256));
            bytes32 h = keccak256(abi.encodePacked(I.c0));
            for (uint256 i = 0; i < path.length; i++) {
                h = (index & 1 == 1) ? keccak256(abi.encodePacked(path[i], h)) : keccak256(abi.encodePacked(h, path[i]));
                index >>= 1;
            }
            ok = (h == I.claimRoot);
            if (ok) {
                uint256 s = registry.slashTo(I.validator, I.bond, msg.sender);
                I.stakeDelta -= int256(s); I.phase = Phase.Disputed; I.outcome = 4;
                (bool sent,) = msg.sender.call{value: I.claimDeposit}(""); require(sent);
                emit Dispute(id, msg.sender, kind, true); return true;
            }
        }
        if (ok) {
            uint256 s = registry.slashTo(I.validator, sD, msg.sender);
            I.stakeDelta -= int256(s); I.phase = Phase.Disputed; I.outcome = 2;
        }
        emit Dispute(id, msg.sender, kind, ok);
    }

    function settle(bytes32 id) external {
        Instance storage I = inst[id];
        if (I.phase == Phase.Open) {
            if (fraudChallengeOpened[I.outputIndex][I.validator]) {           // D5 exemption
                registry.unlock(I.validator, I.bond); I.stakeDelta = 0; I.outcome = 0;
            } else {
                require(block.timestamp > (I.committed ? I.revealBy : I.commitBy), "open");
                I.outcome = 1; // bond burned
            }
        } else if (I.phase == Phase.Responded) {
            require(block.timestamp > I.disputeBy, "dispute window");
            I.outcome = 0;
        } else if (I.phase != Phase.Disputed) revert("settled");
        if (I.claimant != address(0) && I.outcome != 4) { // failed/unused claim forfeits deposit (burn)
            I.claimDeposit = 0;
        }
        I.phase = Phase.Settled;
        emit Settled(id, I.validator, I.stakeDelta, I.outcome);
    }

    function status(bytes32 id) external view returns (Phase, address, uint64, int256) {
        Instance storage I = inst[id];
        return (I.phase, I.validator, I.phase == Phase.Open ? I.commitBy : I.disputeBy, I.stakeDelta);
    }

    function _recover(bytes32 h, bytes memory sig) internal pure returns (address) {
        require(sig.length == 65, "siglen");
        bytes32 r; bytes32 s; uint8 v;
        assembly { r := mload(add(sig, 32)) s := mload(add(sig, 64)) v := byte(0, mload(add(sig, 96))) }
        return ecrecover(h, v, r, s);
    }
    receive() external payable {}
}
