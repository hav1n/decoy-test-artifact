// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

/// @title ValidatorRegistry — shared stake, selection, slash/reward ledger
/// @notice All mechanisms share this so that stakeDelta is measured uniformly.
///         Supports uniform (index-based) and stake-weighted selection.
contract ValidatorRegistry {
    struct Validator { uint256 stake; bytes32 pk; bool active; }

    address[] public validators;
    mapping(address => Validator) public info;
    mapping(address => uint256) public index; // 1-based; 0 = not registered
    mapping(address => bool) public mechanisms; // authorized to slash/reward
    uint256 public totalStake;
    address public owner;

    event Registered(address indexed v, uint256 stake);
    event Slashed(address indexed v, uint256 amount, address indexed by);
    event Rewarded(address indexed v, uint256 amount, address indexed by);
    event Locked(address indexed v, uint256 amount);
    event Unlocked(address indexed v, uint256 amount);

    modifier onlyMechanism() { require(mechanisms[msg.sender], "not mechanism"); _; }

    constructor() { owner = msg.sender; }

    function authorize(address m, bool ok) external { require(msg.sender == owner, "owner"); mechanisms[m] = ok; }

    function register(bytes32 pk) external payable {
        require(index[msg.sender] == 0, "dup");
        require(msg.value > 0, "stake");
        validators.push(msg.sender);
        index[msg.sender] = validators.length;
        info[msg.sender] = Validator({stake: msg.value, pk: pk, active: true});
        totalStake += msg.value;
        emit Registered(msg.sender, msg.value);
    }

    function count() external view returns (uint256) { return validators.length; }
    function stakeOf(address v) external view returns (uint256) { return info[v].stake; }
    function pkOf(address v) external view returns (bytes32) { return info[v].pk; }

    /// Uniform selection: validators[seed mod N]
    function selectUniform(bytes32 seed) external view returns (address) {
        uint256 n = validators.length;
        require(n > 0, "empty");
        return validators[uint256(seed) % n];
    }

    /// Stake-weighted selection: P[j] = stake_j / totalStake
    function selectWeighted(bytes32 seed) external view returns (address) {
        require(totalStake > 0, "empty");
        uint256 u = uint256(seed) % totalStake;
        uint256 acc = 0;
        for (uint256 i = 0; i < validators.length; i++) {
            acc += info[validators[i]].stake;
            if (acc > u) return validators[i];
        }
        return validators[validators.length - 1];
    }

    /// Lock a bond out of stake (escrow). Reverts if insufficient.
    function lock(address v, uint256 amount) external onlyMechanism {
        require(info[v].stake >= amount, "insufficient");
        info[v].stake -= amount; totalStake -= amount;
        emit Locked(v, amount);
    }
    function unlock(address v, uint256 amount) external onlyMechanism {
        info[v].stake += amount; totalStake += amount;
        emit Unlocked(v, amount);
    }
    /// Slash from stake; returns amount actually slashed.
    function slash(address v, uint256 amount) external onlyMechanism returns (uint256) {
        uint256 a = amount > info[v].stake ? info[v].stake : amount;
        info[v].stake -= a; totalStake -= a;
        emit Slashed(v, a, msg.sender);
        return a;
    }
    /// Slash `from` and credit the slashed amount to `to` (disputer / claimant). Returns amount moved.
    function slashTo(address from, uint256 amount, address to) external onlyMechanism returns (uint256) {
        uint256 a = amount > info[from].stake ? info[from].stake : amount;
        info[from].stake -= a;
        emit Slashed(from, a, msg.sender);
        if (index[to] != 0) { info[to].stake += a; }
        else { totalStake -= a; (bool ok,) = to.call{value: a}(""); require(ok, "xfer"); }
        emit Rewarded(to, a, msg.sender);
        return a;
    }
    /// Credit (reward or seized bond) to a party; mechanism must hold the ETH.
    function reward(address v, uint256 amount) external payable onlyMechanism {
        require(msg.value == amount, "value");
        if (index[v] != 0) { info[v].stake += amount; totalStake += amount; }
        else { (bool ok,) = v.call{value: amount}(""); require(ok, "xfer"); }
        emit Rewarded(v, amount, msg.sender);
    }
}
