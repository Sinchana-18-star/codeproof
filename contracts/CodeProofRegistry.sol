// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title CodeProof copyright registry
/// @notice Stores who first registered a project digest, and when. Source code never
///         goes on chain: only its digest and the project's name.
/// @dev Registration takes two steps so it can't be front-run. A plain register(digest)
///      call would show the digest in the public mempool, and a copier could resend it
///      with a higher fee and be mined first. Instead:
///        1. commit(keccak256(abi.encode(digest, owner, salt))) reveals nothing and fixes
///           the time.
///        2. reveal(digest, salt, name) in a later block proves what was committed.
///      A copier who sees the reveal can only commit after it, so the earlier commitment
///      wins even if the copier's reveal is mined first.
contract CodeProofRegistry {
    struct Record {
        address owner;
        address registrant;
        uint64 committedAt;
        uint64 commitBlock;
        string projectName;
    }

    struct Commitment {
        uint64 timestamp;
        uint64 blockNumber;
    }

    uint256 public constant MAX_NAME_LENGTH = 100;

    mapping(bytes32 => Record) private records;
    mapping(bytes32 => Commitment) public commitments;

    event Committed(bytes32 indexed commitment, address indexed sender, uint64 timestamp);
    event ProjectRegistered(
        bytes32 indexed digest,
        address indexed owner,
        uint64 committedAt,
        string projectName
    );
    event OwnershipTransferred(bytes32 indexed digest, address indexed from, address indexed to);

    error EmptyValue();
    error InvalidName();
    error AlreadyCommitted();
    error NoCommitment();
    error RevealTooEarly();
    error AlreadyRegistered(bytes32 digest, address owner, uint64 committedAt);
    error NotOwner();

    /// @notice The commitment a reveal must match. Exposed so clients can check theirs.
    function commitmentFor(bytes32 digest, address owner, bytes32 salt)
        public
        pure
        returns (bytes32)
    {
        return keccak256(abi.encode(digest, owner, salt));
    }

    /// @notice Step 1: records when a hidden commitment was made.
    function commit(bytes32 commitment) external {
        if (commitment == bytes32(0)) revert EmptyValue();
        if (commitments[commitment].timestamp != 0) revert AlreadyCommitted();
        uint64 timestamp = uint64(block.timestamp);
        commitments[commitment] = Commitment(timestamp, uint64(block.number));
        emit Committed(commitment, msg.sender, timestamp);
    }

    /// @notice Step 2: registers the digest to the caller, dated from their commitment.
    function reveal(bytes32 digest, bytes32 salt, string calldata projectName) external {
        if (digest == bytes32(0)) revert EmptyValue();
        uint256 nameLength = bytes(projectName).length;
        if (nameLength == 0 || nameLength > MAX_NAME_LENGTH) revert InvalidName();

        // The commitment includes the sender, so copying someone else's is useless.
        bytes32 key = commitmentFor(digest, msg.sender, salt);
        Commitment memory commitment = commitments[key];
        if (commitment.timestamp == 0) revert NoCommitment();
        if (block.number <= commitment.blockNumber) revert RevealTooEarly();
        delete commitments[key];

        Record storage existing = records[digest];
        if (existing.registrant != address(0) && existing.commitBlock <= commitment.blockNumber) {
            revert AlreadyRegistered(digest, existing.owner, existing.committedAt);
        }

        records[digest] = Record(
            msg.sender, msg.sender, commitment.timestamp, commitment.blockNumber, projectName
        );
        emit ProjectRegistered(digest, msg.sender, commitment.timestamp, projectName);
    }

    /// @notice Hands a registered project to another address.
    function transferOwnership(bytes32 digest, address newOwner) external {
        Record storage record = records[digest];
        if (record.owner != msg.sender) revert NotOwner();
        if (newOwner == address(0)) revert EmptyValue();
        record.owner = newOwner;
        emit OwnershipTransferred(digest, msg.sender, newOwner);
    }

    /// @notice The record for a digest. The owner is the zero address if the digest has
    ///         not been registered.
    function getRecord(bytes32 digest)
        external
        view
        returns (address owner, address registrant, uint64 committedAt, string memory projectName)
    {
        Record storage record = records[digest];
        return (record.owner, record.registrant, record.committedAt, record.projectName);
    }
}
