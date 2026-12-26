# Steps of the pipeline "Network-Speed", from top to bottom. Its settings are in Network-Speed.toml.

tests() { lnxdev-pytest -q "$MCP_DIR/pytest" --fixture-mode mock --test-id "$1"; }
export -f tests

step start bash -c 'tests "CT-PROFILE-009"'    # which services were slow when the server started
step tcp bash -c 'tests "CT-PROFILE-007"'      # how fast
step udp bash -c 'tests "CT-PROFILE-008"'      # how many packets are lost
