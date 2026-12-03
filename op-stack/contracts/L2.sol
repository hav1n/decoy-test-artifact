// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

/// @notice The two contracts of the small L2 that the evaluation executes (op/l2.py).
/// L2MessagePasser keeps withdrawals in slot 0 as the L2ToL1MessagePasser of the OP Stack does, so that a storage
/// proof of sentMessages[hash] is what OptimismPortal2 checks.
contract L2MessagePasser {
    mapping(bytes32 => bool) public sentMessages;
    uint256 public nonce;

    function initiateWithdrawal(address target, uint256 gasLimit, bytes calldata data) external payable {
        sentMessages[keccak256(abi.encode(nonce, msg.sender, target, msg.value, gasLimit, data))] = true;
        nonce++;
    }
}

contract L2Token {
    mapping(address => uint256) public balanceOf;

    function mint(uint256 amount) external { balanceOf[msg.sender] += amount; }

    function transfer(address to, uint256 amount) external returns (bool) {
        balanceOf[msg.sender] -= amount; balanceOf[to] += amount; return true;
    }
}
