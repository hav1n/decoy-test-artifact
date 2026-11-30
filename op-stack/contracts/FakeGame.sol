// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

/// Test helper. A contract that claims to be a dispute game that the manager created, with a chosen root,
/// block number and creation time. It is not known to the factory.
contract FakeGame {
    address public gameCreator; uint64 public createdAt; bytes32 public rootClaim; uint256 public l2BlockNumber;
    constructor(address c, uint64 t, bytes32 r, uint256 n) { gameCreator = c; createdAt = t; rootClaim = r; l2BlockNumber = n; }
    function extraData() external view returns (bytes memory) { return abi.encode(l2BlockNumber); }
    function claimDataLen() external pure returns (uint256) { return 2; }
    function status() external pure returns (uint8) { return 0; }
    receive() external payable {}
    /// Tries to pay into the reward pool of the manager while the manager measures what this "game" pays out.
    function claimCredit(address) external {
        (bool ok,) = msg.sender.call{value: address(this).balance}(abi.encodeWithSignature("fundRewards()"));
        require(ok, "reentry refused");
    }
}
