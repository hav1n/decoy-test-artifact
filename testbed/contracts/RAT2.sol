// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IAttentionMechanism.sol";
import "./ValidatorRegistry.sol";
import "./Randomness.sol";

/// @title RAT2 — Randomized Attention Test with the response of the public description (arXiv 2505.24393v2)
/// @notice trigger  : seed mod M == 0
///   target   : validators[seed mod N]   (uniform)
///   response : the two children (L, R) of the posted state root; the contract checks H(L, R) == root
///   match    : the bond is returned
///   mismatch : the bond stays locked. It is returned only if the validator joins a dispute against the output
///              and the output is found invalid. The dispute game is outside the testbed, so its outcome is
///              reported by `oracle`.
///   timeout  : the bond is burned
contract RAT2 is IAttentionMechanism {
    struct Instance {
        uint256 outputIndex; bytes32 stateRoot; address validator;
        uint64 respondBy; uint64 disputeBy; Phase phase;
        bool mismatch; bool joined; bool invalid;
        uint256 bond; int256 stakeDelta; uint8 outcome;
    }

    ValidatorRegistry public immutable registry;
    IRandomness public randomness;
    address public immutable oracle;
    uint256 public immutable M;
    uint256 public immutable bond;
    uint64  public immutable tResp;
    uint64  public immutable tDis;

    mapping(bytes32 => Instance) public inst;
    uint256 public triggered;

    constructor(ValidatorRegistry r, IRandomness rnd, uint256 m, uint256 b, uint64 tr, uint64 td) {
        registry = r; randomness = rnd; oracle = msg.sender; M = m; bond = b; tResp = tr; tDis = td;
    }

    function onCommit(uint256 outputIndex, bytes32 stateRoot, bytes32) external returns (bool, bytes32) {
        bytes32 seed = randomness.seed(outputIndex);
        if (uint256(seed) % M != 0) return (false, bytes32(0));
        address v = registry.selectUniform(seed);
        bytes32 id = keccak256(abi.encodePacked(address(this), outputIndex, seed));
        registry.lock(v, bond);
        Instance storage I = inst[id];
        I.outputIndex = outputIndex; I.stateRoot = stateRoot; I.validator = v;
        I.respondBy = uint64(block.timestamp) + tResp; I.phase = Phase.Open;
        I.bond = bond; I.stakeDelta = -int256(bond);
        triggered++;
        emit Challenge(id, outputIndex, v, I.respondBy);
        return (true, id);
    }

    function respond(bytes32 id, bytes calldata payload) external {
        Instance storage I = inst[id];
        require(I.phase == Phase.Open, "phase");
        require(msg.sender == I.validator, "not target");
        require(block.timestamp <= I.respondBy, "late");
        (bytes32 l, bytes32 r) = abi.decode(payload, (bytes32, bytes32));
        I.phase = Phase.Responded;
        I.disputeBy = uint64(block.timestamp) + tDis;
        if (keccak256(abi.encodePacked(l, r)) == I.stateRoot) {
            registry.unlock(I.validator, I.bond);
            I.stakeDelta = 0;
        } else {
            I.mismatch = true;
        }
        emit Response(id, msg.sender);
    }

    /// kind 1: the target joins a dispute against the output. kind 2: the oracle reports that the output was invalid.
    function verifyOrDispute(bytes32 id, uint8 kind, bytes calldata) external returns (bool ok) {
        Instance storage I = inst[id];
        require(I.phase == Phase.Responded && I.mismatch, "phase");
        require(block.timestamp <= I.disputeBy, "late");
        if (kind == 1) { require(msg.sender == I.validator, "not target"); I.joined = true; ok = true; }
        else if (kind == 2) { require(msg.sender == oracle, "oracle"); I.invalid = true; ok = true; }
        emit Dispute(id, msg.sender, kind, ok);
    }

    function settle(bytes32 id) external {
        Instance storage I = inst[id];
        if (I.phase == Phase.Open) {
            require(block.timestamp > I.respondBy, "open");
            I.outcome = 1;                                   // bond stays out of the stake
        } else if (I.phase == Phase.Responded) {
            if (!I.mismatch) {
                I.outcome = 0;
            } else if (I.joined && I.invalid) {
                registry.unlock(I.validator, I.bond); I.stakeDelta = 0; I.outcome = 0;
            } else {
                require(block.timestamp > I.disputeBy, "dispute window");
                I.outcome = 2;
            }
        } else revert("settled");
        I.phase = Phase.Settled;
        emit Settled(id, I.validator, I.stakeDelta, I.outcome);
    }

    function status(bytes32 id) external view returns (Phase, address, uint64, int256) {
        Instance storage I = inst[id];
        return (I.phase, I.validator, I.phase == Phase.Open ? I.respondBy : I.disputeBy, I.stakeDelta);
    }
}
