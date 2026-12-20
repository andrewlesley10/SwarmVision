// SPDX-License-Identifier: MIT
pragma solidity 0.6.12;

/// @title Swarm learning with no central coordinator.
/// @notice The hospitals are equal peers. Each round they submit the hash of
/// their weights, merge the accepted weights off chain, and vote on the hash of
/// the merged model. A round is finalised when a majority votes for the same
/// hash. No account has special rights after deployment.
contract SwarmLearning {
    enum Phase {SUBMIT, MERGE, DONE}

    address[] private peers;
    mapping(address => bool) public isPeer;
    /// Number of peers that must agree: a strict majority.
    uint256 public quorum;
    uint256 public totalRounds;
    /// How long a silent peer is waited for once a quorum has submitted.
    uint256 public graceSeconds;
    /// Longest a round may stay open for submissions; 0 means no limit. After
    /// this, heartbeats no longer keep the round open for a missing peer.
    uint256 public roundSeconds;
    uint256 public roundStartedAt;
    bytes public model;
    bytes public compileInfo;

    uint256 public currentRound = 1;
    Phase public phase = Phase.SUBMIT;
    /// Counts the repeated votes of the current round after a disagreement.
    uint256 public attempt;
    /// Last time each peer sent any transaction.
    mapping(address => uint256) public lastSeen;
    /// Hash of the agreed global model of each finalised round.
    mapping(uint256 => string) public globalModel;

    mapping(uint256 => address[]) private submitters;
    mapping(uint256 => mapping(address => string)) private submitted;
    mapping(uint256 => mapping(address => bool)) public hasSubmitted;
    mapping(uint256 => mapping(uint256 => mapping(address => bool))) private voted;
    mapping(uint256 => mapping(uint256 => mapping(bytes32 => uint256))) private votes;
    uint256 private voteCount;
    uint256 private leadingVotes;

    event WeightsSubmitted(uint256 indexed round, address indexed peer, string weightsHash);
    event QuorumReached(uint256 indexed round, uint256 accepted);
    event MergeVoted(uint256 indexed round, address indexed peer, string mergedHash);
    event RoundDisputed(uint256 indexed round);
    event RoundFinalised(uint256 indexed round, string mergedHash);
    event Finished();

    modifier onlyPeer() {
        require(isPeer[msg.sender], "Only a registered peer can call this");
        lastSeen[msg.sender] = block.timestamp;
        _;
    }

    constructor(
        address[] memory _peers,
        uint256 _totalRounds,
        uint256 _graceSeconds,
        uint256 _roundSeconds,
        bytes memory _model,
        bytes memory _compileInfo
    ) public {
        require(_peers.length >= 3, "At least three peers are needed");
        require(_totalRounds >= 1, "At least one round is needed");
        for (uint256 i = 0; i < _peers.length; i++) {
            require(!isPeer[_peers[i]], "A peer is listed twice");
            isPeer[_peers[i]] = true;
            lastSeen[_peers[i]] = block.timestamp;
        }
        peers = _peers;
        quorum = _peers.length / 2 + 1;
        totalRounds = _totalRounds;
        graceSeconds = _graceSeconds;
        roundSeconds = _roundSeconds;
        roundStartedAt = block.timestamp;
        model = _model;
        compileInfo = _compileInfo;
    }

    // ------------------------------------------------------------ submitting

    /// A peer that is still training calls this so that it is not left out.
    function heartbeat() external onlyPeer {}

    function submitWeights(string calldata weightsHash) external onlyPeer {
        require(phase == Phase.SUBMIT, "Submissions are closed for this round");
        require(!hasSubmitted[currentRound][msg.sender], "Already submitted this round");
        require(bytes(weightsHash).length > 0, "Empty hash");

        hasSubmitted[currentRound][msg.sender] = true;
        submitted[currentRound][msg.sender] = weightsHash;
        submitters[currentRound].push(msg.sender);
        emit WeightsSubmitted(currentRound, msg.sender, weightsHash);

        if (submitters[currentRound].length == peers.length) {
            _openMerge();
        }
    }

    /// True when a quorum has submitted and either every missing peer has been
    /// silent for longer than the grace period, or the round's time limit has
    /// passed. One submission alone is never enough.
    function canClose() public view returns (bool) {
        if (phase != Phase.SUBMIT || submitters[currentRound].length < quorum) {
            return false;
        }
        if (roundSeconds > 0 && block.timestamp > roundStartedAt + roundSeconds) {
            return true;
        }
        for (uint256 i = 0; i < peers.length; i++) {
            if (
                !hasSubmitted[currentRound][peers[i]] &&
                block.timestamp <= lastSeen[peers[i]] + graceSeconds
            ) {
                return false;
            }
        }
        return true;
    }

    /// Continue the round without the peers that stayed silent.
    function closeSubmissions() external {
        require(isPeer[msg.sender], "Only a registered peer can call this");
        require(canClose(), "The round cannot be closed yet");
        lastSeen[msg.sender] = block.timestamp;
        _openMerge();
    }

    function _openMerge() private {
        phase = Phase.MERGE;
        emit QuorumReached(currentRound, submitters[currentRound].length);
    }

    // ---------------------------------------------------------------- voting

    /// Vote for the hash of the merged model. Honest peers merge the same
    /// accepted weights in the same order, so they vote for the same hash.
    function submitMerged(string calldata mergedHash) external onlyPeer {
        require(phase == Phase.MERGE, "The round is not being merged");
        require(!voted[currentRound][attempt][msg.sender], "Already voted");
        require(bytes(mergedHash).length > 0, "Empty hash");

        voted[currentRound][attempt][msg.sender] = true;
        bytes32 key = keccak256(bytes(mergedHash));
        uint256 count = votes[currentRound][attempt][key] + 1;
        votes[currentRound][attempt][key] = count;
        voteCount += 1;
        if (count > leadingVotes) {
            leadingVotes = count;
        }
        emit MergeVoted(currentRound, msg.sender, mergedHash);

        if (count >= quorum) {
            _finalise(mergedHash);
        } else if (leadingVotes + (peers.length - voteCount) < quorum) {
            // No hash can reach a majority any more: vote again.
            emit RoundDisputed(currentRound);
            attempt += 1;
            voteCount = 0;
            leadingVotes = 0;
        }
    }

    function _finalise(string memory mergedHash) private {
        globalModel[currentRound] = mergedHash;
        emit RoundFinalised(currentRound, mergedHash);
        attempt = 0;
        voteCount = 0;
        leadingVotes = 0;
        if (currentRound == totalRounds) {
            phase = Phase.DONE;
            emit Finished();
        } else {
            currentRound += 1;
            phase = Phase.SUBMIT;
            roundStartedAt = block.timestamp;
        }
    }

    // ----------------------------------------------------------------- views

    function getPeers() external view returns (address[] memory) {
        return peers;
    }

    function hasVoted(address peer) external view returns (bool) {
        return voted[currentRound][attempt][peer];
    }

    function acceptedCount(uint256 round) external view returns (uint256) {
        return submitters[round].length;
    }

    /// The i-th accepted submission of a round, in the order of arrival.
    function acceptedWeights(uint256 round, uint256 index)
        external
        view
        returns (address peer, string memory weightsHash)
    {
        peer = submitters[round][index];
        weightsHash = submitted[round][peer];
    }

    /// Round, phase, submissions and votes so far, and the number of rounds.
    function status()
        external
        view
        returns (
            uint256 round,
            Phase currentPhase,
            uint256 submissions,
            uint256 votesCast,
            uint256 rounds
        )
    {
        return (currentRound, phase, submitters[currentRound].length, voteCount, totalRounds);
    }
}
