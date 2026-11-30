// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title IStateProofVerifier — abstraction over the L2 state commitment proof format
/// @notice Production RAT verifies Merkle-Patricia proofs against the OP Stack output root.
///         The testbed swaps in a sorted-leaf Merkle verifier so mechanisms can be compared
///         without a full L2 node; mechanism logic is unchanged. Documented as a simplification.
interface IStateProofVerifier {
    function verifyInclusion(bytes32 root, bytes32 key, bytes calldata proof) external pure returns (bool);
    function verifyNonInclusion(bytes32 root, bytes32 key, bytes calldata proof) external pure returns (bool);
}

/// @title SortedMerkleVerifier — binary Merkle tree over sorted keys
/// @dev Leaf = keccak(key). Node = keccak(left ‖ right). Odd levels duplicate last node.
///      Inclusion proof: abi.encode(uint256 leafIndex, bytes32[] siblings).
///      Non-inclusion proof: abi.encode(bytes32 lKey, uint256 lIdx, bytes32[] lSib,
///                                      bytes32 rKey, uint256 rIdx, bytes32[] rSib, uint256 n)
///      proving two ADJACENT leaves (rIdx == lIdx+1) with lKey < key < rKey,
///      or boundary cases: lIdx==0 && key<lKey (use lKey only, rKey=0), or rIdx==n-1 && key>rKey.
contract SortedMerkleVerifier is IStateProofVerifier {
    function _root(bytes32 leaf, uint256 idx, bytes32[] memory sib) internal pure returns (bytes32 h) {
        h = leaf;
        for (uint256 i = 0; i < sib.length; i++) {
            if (idx & 1 == 1) h = keccak256(abi.encodePacked(sib[i], h));
            else h = keccak256(abi.encodePacked(h, sib[i]));
            idx >>= 1;
        }
    }

    function verifyInclusion(bytes32 root, bytes32 key, bytes calldata proof) external pure returns (bool) {
        (uint256 idx, bytes32[] memory sib) = abi.decode(proof, (uint256, bytes32[]));
        return _root(keccak256(abi.encodePacked(key)), idx, sib) == root;
    }

    function verifyNonInclusion(bytes32 root, bytes32 key, bytes calldata proof) external pure returns (bool) {
        (bytes32 lKey, uint256 lIdx, bytes32[] memory lSib,
         bytes32 rKey, uint256 rIdx, bytes32[] memory rSib, uint256 n, uint8 mode) =
            abi.decode(proof, (bytes32, uint256, bytes32[], bytes32, uint256, bytes32[], uint256, uint8));
        if (mode == 0) { // interior: lKey < key < rKey, adjacent
            if (!(lKey < key && key < rKey && rIdx == lIdx + 1)) return false;
            return _root(keccak256(abi.encodePacked(lKey)), lIdx, lSib) == root
                && _root(keccak256(abi.encodePacked(rKey)), rIdx, rSib) == root;
        } else if (mode == 1) { // key < first leaf
            if (!(lIdx == 0 && key < lKey)) return false;
            return _root(keccak256(abi.encodePacked(lKey)), 0, lSib) == root;
        } else { // key > last leaf
            if (!(rIdx == n - 1 && key > rKey)) return false;
            return _root(keccak256(abi.encodePacked(rKey)), rIdx, rSib) == root;
        }
    }
}
