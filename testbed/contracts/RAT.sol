// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IAttentionMechanism.sol";
import "./ValidatorRegistry.sol";
import "./StateProof.sol";
import "./Randomness.sol";

/// @title RAT — Randomized Attention Test, ported behind IAttentionMechanism
/// @notice RAT with a closest-key response. The public description (arXiv 2505.24393v2) asks for the two
///   children of the state root; this contract asks for a key and lets anyone dispute it with a proof.
///   trigger  : seed mod M == 0
///   target   : validators[seed mod N]   (uniform)
///   challenge: closest key to t := seed in the state trie rooted at stateRoot
///   response : key only, bond pre-deducted and refunded on submission (optimistic)
///   disputes : (1) non-inclusion proof of the submitted key
///              (2) a strictly closer included key        [strict — see KBRAT for the tie fix]
///   penalties: timeout => bond burned (c_off); successful dispute => s_D slashed post hoc, paid to disputer
///   No fraud-epoch exemption.
contract RAT is IAttentionMechanism {
    struct Instance {
        uint256 outputIndex; bytes32 stateRoot; bytes32 target; address validator;
        uint64 respondBy; uint64 disputeBy; Phase phase; bytes32 key;
        uint256 bond; int256 stakeDelta; uint8 outcome;
    }

    ValidatorRegistry public immutable registry;
    IStateProofVerifier public immutable verifier;
    IRandomness public randomness;
    uint256 public immutable M;        // 1/pi_a
    uint256 public immutable bond;     // B = c_off
    uint256 public immutable sD;       // dispute slash/reward
    uint64  public immutable tResp;    // seconds
    uint64  public immutable tDis;     // seconds
    bool    public immutable weighted; // selection mode (false = uniform)

    mapping(bytes32 => Instance) public inst;
    uint256 public triggered;

    constructor(ValidatorRegistry r, IStateProofVerifier v, IRandomness rnd,
                uint256 m, uint256 b, uint256 s, uint64 tr, uint64 td, bool w) {
        registry = r; verifier = v; randomness = rnd; M = m; bond = b; sD = s; tResp = tr; tDis = td; weighted = w;
    }

    function dist(bytes32 a, bytes32 b) public pure returns (uint256) {
        return uint256(a) > uint256(b) ? uint256(a) - uint256(b) : uint256(b) - uint256(a);
    }

    function onCommit(uint256 outputIndex, bytes32 stateRoot, bytes32) external returns (bool, bytes32) {
        bytes32 seed = randomness.seed(outputIndex);
        if (uint256(seed) % M != 0) return (false, bytes32(0));
        address v = weighted ? registry.selectWeighted(seed) : registry.selectUniform(seed);
        bytes32 id = keccak256(abi.encodePacked(address(this), outputIndex, seed));
        registry.lock(v, bond);
        inst[id] = Instance({
            outputIndex: outputIndex, stateRoot: stateRoot, target: seed, validator: v,
            respondBy: uint64(block.timestamp) + tResp, disputeBy: 0, phase: Phase.Open, key: 0,
            bond: bond, stakeDelta: -int256(bond), outcome: 0
        });
        triggered++;
        emit Challenge(id, outputIndex, v, uint64(block.timestamp) + tResp);
        return (true, id);
    }

    function respond(bytes32 id, bytes calldata payload) external {
        Instance storage I = inst[id];
        require(I.phase == Phase.Open, "phase");
        require(msg.sender == I.validator, "not target");
        require(block.timestamp <= I.respondBy, "late");
        I.key = abi.decode(payload, (bytes32));
        I.phase = Phase.Responded;
        I.disputeBy = uint64(block.timestamp) + tDis;
        registry.unlock(I.validator, I.bond);   // optimistic refund, no verification
        I.stakeDelta = 0;
        emit Response(id, msg.sender);
    }

    /// kind 1: non-inclusion proof for I.key. kind 2: abi.encode(bytes32 closer, bytes proof)
    function verifyOrDispute(bytes32 id, uint8 kind, bytes calldata evidence) external returns (bool ok) {
        Instance storage I = inst[id];
        require(I.phase == Phase.Responded, "phase");
        require(block.timestamp <= I.disputeBy, "late");
        if (kind == 1) {
            ok = verifier.verifyNonInclusion(I.stateRoot, I.key, evidence);
        } else if (kind == 2) {
            (bytes32 closer, bytes memory proof) = abi.decode(evidence, (bytes32, bytes));
            ok = verifier.verifyInclusion(I.stateRoot, closer, proof)
                 && dist(closer, I.target) < dist(I.key, I.target);
        }
        if (ok) {
            uint256 s = registry.slashTo(I.validator, sD, msg.sender);
            I.stakeDelta -= int256(s);
            I.phase = Phase.Disputed; I.outcome = 2;
        }
        emit Dispute(id, msg.sender, kind, ok);
    }

    function settle(bytes32 id) external {
        Instance storage I = inst[id];
        if (I.phase == Phase.Open) {
            require(block.timestamp > I.respondBy, "open");
            // bond stays locked out of stake => burned (c_off)
            I.outcome = 1;
        } else if (I.phase == Phase.Responded) {
            require(block.timestamp > I.disputeBy, "dispute window");
            I.outcome = 0;
        } else if (I.phase == Phase.Disputed) {
            // already resolved
        } else revert("settled");
        I.phase = Phase.Settled;
        emit Settled(id, I.validator, I.stakeDelta, I.outcome);
    }

    function status(bytes32 id) external view returns (Phase, address, uint64, int256) {
        Instance storage I = inst[id];
        return (I.phase, I.validator, I.phase == Phase.Open ? I.respondBy : I.disputeBy, I.stakeDelta);
    }

    receive() external payable {}
}
