# Steps of the pipeline "PCB-Check", from top to bottom. Its settings are in PCB-Check.toml.

tests() { lnxdev-pytest -q "$MCP_DIR/pytest" --fixture-mode mock --test-id "$1"; }
export -f tests

step diagram bash -c 'tests "CT-PCB-005"'                 # ERC: mistakes in the circuit diagram
step same_design bash -c 'tests "CT-PCB-010"'             # the layout has the parts and connections of the diagram
step layout bash -c 'tests "CT-PCB-006"'                  # DRC: mistakes in the layout
step simulation bash -c 'tests "CT-PCB-008,CT-PCB-002"'   # the circuit does what it should
step tracks bash -c 'tests "CT-PCB-011,CT-PCB-012"'       # impedance of the tracks, and overshoot of a fast signal
step factory bash -c 'tests "CT-PCB-007,CT-PCB-004"'      # the files for the factory are complete and fit together
