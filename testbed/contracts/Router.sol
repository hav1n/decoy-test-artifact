// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IAttentionMechanism.sol";

interface IHubR { function revokeOutput(uint256 idx) external; }

/// @title Router — runs two attention mechanisms on every commitment (here: KB-RAT and Drill)
/// @notice Installed as the hook of the hub. Forwards onCommit to both mechanisms and passes the
///         finality guard and the revocation of the second one through to the hub.
contract Router {
    IAttentionMechanism public a; IAttentionMechanism public b; IHubR public hub; address public owner;
    mapping(uint256 => bytes32) public idA; mapping(uint256 => bytes32) public idB;
    constructor(IHubR h) { hub = h; owner = msg.sender; }
    function set(IAttentionMechanism a_, IAttentionMechanism b_) external { require(msg.sender == owner); a = a_; b = b_; }
    function onCommit(uint256 idx, bytes32 root, bytes32 extra) external returns (bool, bytes32) {
        require(msg.sender == address(hub), "hub");
        (bool ta, bytes32 ia) = a.onCommit(idx, root, extra);
        (bool tb, bytes32 ib) = b.onCommit(idx, root, extra);
        idA[idx] = ia; idB[idx] = ib;
        return (ta || tb, ta ? ia : ib);
    }
    function revokeOutput(uint256 idx) external { require(msg.sender == address(b), "b"); hub.revokeOutput(idx); }
    function canFinalize(uint256 idx) external view returns (bool) {
        (bool ok, bytes memory ret) = address(b).staticcall(abi.encodeWithSignature("canFinalize(uint256)", idx));
        return !(ok && ret.length >= 32) || abi.decode(ret, (bool));
    }
}
