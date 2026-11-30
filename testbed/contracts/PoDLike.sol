// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IAttentionMechanism.sol";
import "./ValidatorRegistry.sol";

/// @title PoDLike — Proof-of-Diligence-style bounty mechanism (AFT 2024), testbed port
/// @notice Faithful in structure: every registered watchtower, every commitment, evaluates
///         VRF_sk(stateRoot ‖ traceRoot) and submits a bounty claim iff the digest is below its
///         stake-dependent threshold φ(α) = 1 − (1−θ)^α. Claims can be challenged by anyone who
///         shows the claimed trace root is wrong; successful challenge slashes the claimant.
///         Pure reward: non-responders are not penalized.
/// @dev Simplifications (stated in the paper):
///   * VRF ≈ deterministic ECDSA (RFC6979) over keccak(stateRoot‖traceRoot‖idx), verified by ecrecover;
///     digest = keccak(signature). Unique per key, verifiable, pseudorandom to non-holders.
///   * The challenge "validate()" (L1 re-execution in PoD) is replaced by a trusted TraceOracle
///     that the testbed sets to the true trace root of the epoch.
///   * Every claim below the threshold is recorded and can be challenged. The paper pays every valid claim in its
///     analysis and selects the smallest digest in its deployed BountyManager; `rule` selects between them.
contract PoDLike is IAttentionMechanism {
    struct Claim { bytes32 traceRoot; bytes32 digest; bool exists; bool slashed; }
    struct Instance {
        uint256 outputIndex; bytes32 stateRoot; uint64 deadline; Phase phase;
        address winner; uint256 nClaims; uint256 nSlashed; uint8 outcome;
    }

    ValidatorRegistry public immutable registry;
    uint256 public immutable reward;      // R per instance
    uint256 public immutable sD;          // slash on successful challenge
    uint64  public immutable window;
    uint8   public immutable rule;        // 0 = every valid claim is paid (analysis in the paper), 1 = smallest digest wins (deployed contract), 2 = smallest digest relative to the threshold
    address public owner;
    mapping(address => uint256) public threshold;      // φ(α_i) in 1e18 fixed point, set by deployer
    mapping(uint256 => bytes32) public trueTrace;      // TraceOracle: idx -> true trace root
    mapping(bytes32 => Instance) public inst;
    mapping(bytes32 => mapping(address => Claim)) public claims;
    mapping(bytes32 => address[]) public claimants;
    uint256 public paid;

    constructor(ValidatorRegistry r, uint256 R, uint256 s, uint64 w, uint8 rule_) payable {
        registry = r; reward = R; sD = s; window = w; owner = msg.sender; rule = rule_;
    }
    function setThreshold(address v, uint256 t) external { require(msg.sender == owner); threshold[v] = t; }
    function setTrueTrace(uint256 idx, bytes32 t) external { require(msg.sender == owner); trueTrace[idx] = t; }

    function onCommit(uint256 outputIndex, bytes32 stateRoot, bytes32) external returns (bool, bytes32) {
        bytes32 id = keccak256(abi.encodePacked(address(this), outputIndex, stateRoot));
        Instance storage I = inst[id];
        I.outputIndex = outputIndex; I.stateRoot = stateRoot;
        I.deadline = uint64(block.timestamp) + window; I.phase = Phase.Open;
        emit Challenge(id, outputIndex, address(0), I.deadline);
        return (true, id);
    }

    /// payload = abi.encode(bytes32 traceRoot, bytes sig). Every claim below the threshold is recorded.
    function respond(bytes32 id, bytes calldata payload) external {
        Instance storage I = inst[id];
        require(I.phase == Phase.Open || I.phase == Phase.Responded, "phase");
        require(block.timestamp <= I.deadline, "late");
        require(registry.index(msg.sender) != 0, "not validator");
        require(!claims[id][msg.sender].exists, "dup");
        (bytes32 traceRoot, bytes memory sig) = abi.decode(payload, (bytes32, bytes));
        bytes32 msgh = keccak256(abi.encodePacked(I.stateRoot, traceRoot, I.outputIndex));
        require(_recover(msgh, sig) == msg.sender, "bad sig");
        bytes32 digest = keccak256(sig);
        require(uint256(digest) < (threshold[msg.sender] * (type(uint256).max / 1e18)), "not winning");
        bytes32 score = rule == 2 ? bytes32(uint256(digest) / threshold[msg.sender]) : digest;
        claims[id][msg.sender] = Claim({traceRoot: traceRoot, digest: score, exists: true, slashed: false});
        claimants[id].push(msg.sender);
        I.nClaims++;
        I.phase = Phase.Responded;
        emit Response(id, msg.sender);
    }

    /// kind 1: challenge ANY claim whose trace root differs from the oracle. evidence = abi.encode(address claimant)
    function verifyOrDispute(bytes32 id, uint8 kind, bytes calldata evidence) external returns (bool ok) {
        Instance storage I = inst[id];
        require(I.phase == Phase.Responded, "phase");
        require(block.timestamp <= I.deadline, "late");
        address who = abi.decode(evidence, (address));
        Claim storage c = claims[id][who];
        if (kind == 1) ok = c.exists && !c.slashed && c.traceRoot != trueTrace[I.outputIndex];
        if (ok) {
            registry.slashTo(who, sD, msg.sender);
            c.slashed = true; I.nSlashed++;
        }
        emit Dispute(id, msg.sender, kind, ok);
    }

    /// After the window: the smallest normalized digest among claims that were not slashed wins the reward.
    function settle(bytes32 id) external {
        Instance storage I = inst[id];
        require(block.timestamp > I.deadline, "window");
        require(I.phase == Phase.Open || I.phase == Phase.Responded, "settled");
        address best; bytes32 bestD = bytes32(type(uint256).max);
        address[] storage cs = claimants[id];
        for (uint256 i = 0; i < cs.length; i++) {
            Claim storage c = claims[id][cs[i]];
            if (c.slashed) continue;
            if (rule == 0) { registry.reward{value: reward}(cs[i], reward); paid += reward; if (best == address(0)) best = cs[i]; }
            else if (c.digest < bestD) { bestD = c.digest; best = cs[i]; }
        }
        if (best != address(0)) {
            if (rule != 0) { registry.reward{value: reward}(best, reward); paid += reward; }
            I.winner = best; I.outcome = 3;
        } else {
            I.outcome = I.nSlashed > 0 ? 2 : 0;
        }
        I.phase = Phase.Settled;
        emit Settled(id, best, int256(best != address(0) ? reward : 0), I.outcome);
    }

    function status(bytes32 id) external view returns (Phase, address, uint64, int256) {
        Instance storage I = inst[id];
        return (I.phase, I.winner, I.deadline, int256(0));
    }

    function _recover(bytes32 h, bytes memory sig) internal pure returns (address) {
        require(sig.length == 65, "siglen");
        bytes32 r; bytes32 s; uint8 v;
        assembly { r := mload(add(sig, 32)) s := mload(add(sig, 64)) v := byte(0, mload(add(sig, 96))) }
        return ecrecover(h, v, r, s);
    }
    receive() external payable {}
}
