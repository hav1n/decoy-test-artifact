// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IRandomness { function seed(uint256 outputIndex) external view returns (bytes32); }

/// Production-faithful: keccak(blockhash(n-1) ‖ timestamp ‖ idx) — as in the submitted RAT.
contract BlockhashRandomness is IRandomness {
    function seed(uint256 outputIndex) external view returns (bytes32) {
        return keccak256(abi.encodePacked(blockhash(block.number - 1), block.timestamp, outputIndex));
    }
}

/// Testbed: deterministic seeds so strategy outcomes are reproducible and triggers are forced.
contract MockRandomness is IRandomness {
    mapping(uint256 => bytes32) public seeds;
    bytes32 public defaultSeed;
    function set(uint256 idx, bytes32 s) external { seeds[idx] = s; }
    function setDefault(bytes32 s) external { defaultSeed = s; }
    function seed(uint256 outputIndex) external view returns (bytes32) {
        bytes32 s = seeds[outputIndex];
        return s == bytes32(0) ? keccak256(abi.encodePacked(defaultSeed, outputIndex)) : s;
    }
}
