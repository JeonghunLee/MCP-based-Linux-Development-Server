# ct

Only tests (CT): it builds and flashes nothing. Use it to repeat a test of `mcp/pytest/` many times.

```bash
linux-dev-pipeline run ct                                             # all tests, without hardware
linux-dev-pipeline run ct --test-id "CT-FTDI-*" --repeat 10            # one group, 10 times
linux-dev-pipeline run ct --test-id CT-FTDI-001 --fixture-mode hil --repeat 100 --approved   # real hardware
```

Before `--approved`, ask the user. In `hil` mode, the run locks the instrument that `[uses_hil]` in `ct.toml` names.
