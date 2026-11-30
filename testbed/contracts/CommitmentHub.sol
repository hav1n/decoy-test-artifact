// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IAttentionMechanism.sol";

/// @title CommitmentHub — stand-in for OP Stack DisputeGameFactory.create()
/// @notice Records state commitments and invokes the attention hook, exactly where the
///         production RAT hooks the factory. Also provides revokeOutput for the Decoy
///         mechanism (the "finality intervention" flag in the taxonomy): only the hook
///         may revoke, and only outputs it was told about.
contract CommitmentHub {
    struct Output { bytes32 root; address proposer; uint64 postedAt; bool revoked; bool finalized; }
    Output[] public outputs;
    IAttentionMechanism public hook;
    address public owner;
    uint64 public immutable disputeWindow;

    event Committed(uint256 indexed idx, bytes32 root, address indexed proposer, bool triggered, bytes32 challengeId);
    event Revoked(uint256 indexed idx);
    event Finalized(uint256 indexed idx);

    constructor(uint64 w) { owner = msg.sender; disputeWindow = w; }
    function setHook(IAttentionMechanism h) external { require(msg.sender == owner, "owner"); hook = h; }

    function commit(bytes32 root, bytes32 extra) external returns (uint256 idx, bool trig, bytes32 cid) {
        idx = outputs.length;
        outputs.push(Output({root: root, proposer: msg.sender, postedAt: uint64(block.timestamp), revoked: false, finalized: false}));
        if (address(hook) != address(0)) (trig, cid) = hook.onCommit(idx, root, extra);
        emit Committed(idx, root, msg.sender, trig, cid);
    }

    function revokeOutput(uint256 idx) external {
        require(msg.sender == address(hook), "hook only");
        require(!outputs[idx].finalized, "finalized");
        outputs[idx].revoked = true;
        emit Revoked(idx);
    }

    /// Anyone may finalize after the window if not revoked. Decoy adds an extra guard via hook.canFinalize.
    function finalize(uint256 idx) external {
        Output storage o = outputs[idx];
        require(!o.revoked, "revoked");
        require(block.timestamp > o.postedAt + disputeWindow, "window");
        if (address(hook) != address(0)) {
            (bool ok, bytes memory ret) = address(hook).staticcall(abi.encodeWithSignature("canFinalize(uint256)", idx));
            if (ok && ret.length >= 32) require(abi.decode(ret, (bool)), "hook blocks finality");
        }
        o.finalized = true;
        emit Finalized(idx);
    }

    function count() external view returns (uint256) { return outputs.length; }
}
