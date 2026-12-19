// SPDX-License-Identifier: MIT
pragma solidity ^0.6.0;
pragma experimental ABIEncoderV2;

import "@openzeppelin/contracts/access/Ownable.sol";

/// @title FederatedLearning
/// @notice Coordinates federated learning rounds between a manager (the
///         contract owner) and a fixed set of collaborators (hospitals).
///         Only references to model weights (IPFS hashes) are stored on chain.
/// @dev State machine: CLOSE -> OPEN -> START -> LEARNING -> CLOSE.
contract FederatedLearning is Ownable {
    enum FL_STATE {
        CLOSE,
        OPEN,
        START,
        LEARNING
    }
    FL_STATE public fl_state;

    address[] public collaborators;
    bytes public model;
    bytes public compile_info;
    bytes public aggregated_weights;
    mapping(address => bytes) public weights;
    uint256 public weights_len;

    // Tracks which collaborator has already called a given function, and how
    // many collaborators have called it in total.
    mapping(address => mapping(string => bool)) public hasCalledFunction;
    mapping(string => uint256) public everyoneHasCalled;

    event StartState();
    event LearningState();
    event CloseState();
    event EveryCollaboratorHasCalledOnlyOnce(string functionName);
    event AggregatedWeightsReady();

    constructor() public {
        fl_state = FL_STATE.CLOSE;
    }

    modifier onlyAuthorized() {
        require(isAuthorized(msg.sender), "Unauthorized user");
        _;
    }

    /// @dev Lets each caller through once per function, and emits an event
    ///      when the last collaborator has called.
    modifier everyCollaboratorHasCalledOnce(string memory functionName) {
        require(
            !hasCalledFunction[msg.sender][functionName],
            "This function can only be called only once per collaborator"
        );
        hasCalledFunction[msg.sender][functionName] = true;

        everyoneHasCalled[functionName]++;
        if (everyoneHasCalled[functionName] == collaborators.length) {
            emit EveryCollaboratorHasCalledOnlyOnce(functionName);
        }

        _;
    }

    function isAuthorized(address _user) public view returns (bool) {
        if (owner() == _user) {
            return true;
        }
        for (uint256 i = 0; i < collaborators.length; i++) {
            if (collaborators[i] == _user) {
                return true;
            }
        }
        return false;
    }

    // ---------------------------------------------------------------- OPEN

    function open() public onlyOwner {
        require(fl_state == FL_STATE.CLOSE);
        fl_state = FL_STATE.OPEN;
    }

    function add_collaborator(address _collaborator) public onlyOwner {
        require(fl_state == FL_STATE.OPEN);
        collaborators.push(_collaborator);
    }

    function send_model(bytes memory _model) public onlyOwner {
        require(fl_state == FL_STATE.OPEN);
        model = _model;
    }

    function send_compile_info(bytes memory _compile_info) public onlyOwner {
        require(fl_state == FL_STATE.OPEN);
        compile_info = _compile_info;
    }

    // --------------------------------------------------------------- START

    function start() public onlyOwner {
        require(fl_state == FL_STATE.OPEN);
        fl_state = FL_STATE.START;
        emit StartState();
    }

    function retrieve_model()
        public
        onlyAuthorized
        everyCollaboratorHasCalledOnce("retrieve_model")
        returns (bytes memory)
    {
        require(fl_state == FL_STATE.START);
        return model;
    }

    function retrieve_compile_info()
        public
        onlyAuthorized
        everyCollaboratorHasCalledOnce("retrieve_compile_info")
        returns (bytes memory)
    {
        require(fl_state == FL_STATE.START);
        return compile_info;
    }

    // ------------------------------------------------------------ LEARNING

    function learning() public onlyOwner {
        require(fl_state == FL_STATE.START);
        fl_state = FL_STATE.LEARNING;
        emit LearningState();
    }

    function send_weights(bytes memory _weights)
        public
        onlyAuthorized
        everyCollaboratorHasCalledOnce("send_weights")
    {
        require(fl_state == FL_STATE.LEARNING);
        weights_len++;
        require(weights_len <= collaborators.length);
        weights[msg.sender] = _weights;
    }

    function retrieve_weights(address _collaborator)
        public
        view
        onlyOwner
        returns (bytes memory)
    {
        require(fl_state == FL_STATE.LEARNING);
        return weights[_collaborator];
    }

    /// @notice Re-arms `send_weights` so collaborators can submit next round.
    function reset_weights() public onlyOwner {
        for (uint256 i = 0; i < collaborators.length; i++) {
            delete hasCalledFunction[collaborators[i]]["send_weights"];
        }
        delete everyoneHasCalled["send_weights"];
    }

    function send_aggregated_weights(bytes memory _weights) public onlyOwner {
        require(fl_state == FL_STATE.LEARNING);
        aggregated_weights = _weights;
        weights_len = 0;

        for (uint256 i = 0; i < collaborators.length; i++) {
            delete weights[collaborators[i]];
        }

        emit AggregatedWeightsReady();
    }

    function retrieve_aggregated_weights()
        public
        onlyAuthorized
        returns (bytes memory)
    {
        require(fl_state == FL_STATE.LEARNING);
        return aggregated_weights;
    }

    // --------------------------------------------------------------- CLOSE

    function close() public onlyOwner {
        fl_state = FL_STATE.CLOSE;
        emit CloseState();
    }

    // --------------------------------------------------------------- views

    function get_state() public view returns (string memory) {
        if (fl_state == FL_STATE.CLOSE) return "CLOSE";
        if (fl_state == FL_STATE.OPEN) return "OPEN";
        if (fl_state == FL_STATE.START) return "START";
        if (fl_state == FL_STATE.LEARNING) return "LEARNING";
        return "No State";
    }

    function get_collaborators() public view returns (address[] memory) {
        return collaborators;
    }

    function get_model() public view onlyAuthorized returns (bytes memory) {
        return model;
    }

    function get_compile_info()
        public
        view
        onlyAuthorized
        returns (bytes memory)
    {
        return compile_info;
    }

    function get_aggregated_weights()
        public
        view
        onlyAuthorized
        returns (bytes memory)
    {
        return aggregated_weights;
    }
}
