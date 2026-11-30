// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title IAttentionMechanism — plug-in interface for attention mechanisms
/// @notice Every mechanism under comparison (RAT, PoD-like, Decoy, KB-RAT) implements this.
///         The factory hook calls onCommit; validators call respond; anyone calls
///         verifyOrDispute; settle closes the instance. The Meter reads status + events.
interface IAttentionMechanism {
    enum Phase { None, Open, Responded, Disputed, Settled }

    /// Emitted on every challenge instance creation. target = address(0) means "all validators".
    event Challenge(bytes32 indexed challengeId, uint256 indexed outputIndex, address indexed target, uint64 deadline);
    event Response(bytes32 indexed challengeId, address indexed from);
    event Dispute(bytes32 indexed challengeId, address indexed from, uint8 kind, bool success);
    event Settled(bytes32 indexed challengeId, address indexed target, int256 stakeDelta, uint8 outcome);

    /// outcome codes for Settled
    /// 0 = passed (no penalty), 1 = timeout penalty, 2 = slashed by dispute,
    /// 3 = rewarded, 4 = bond seized by claimant (KB-RAT), 5 = decoy revoked

    /// @dev Called by the factory hook when a state commitment is posted.
    function onCommit(uint256 outputIndex, bytes32 stateRoot, bytes32 extra)
        external returns (bool triggered, bytes32 challengeId);

    /// @dev Validator response. Payload is mechanism-specific.
    function respond(bytes32 challengeId, bytes calldata payload) external;

    /// @dev Dispute or verification. kind is mechanism-specific.
    function verifyOrDispute(bytes32 challengeId, uint8 kind, bytes calldata evidence)
        external returns (bool success);

    /// @dev Finalize an instance after its windows elapse.
    function settle(bytes32 challengeId) external;

    function status(bytes32 challengeId) external view returns (
        Phase phase, address target, uint64 deadline, int256 stakeDelta
    );
}
