# C-Check

Builds a small C library, a ring buffer as for a UART, and checks it with the tools of Linux: size, unit test,
memory errors, thread errors, and coverage. **An example for the CI of your own C code**: copy the folder and replace `src`.

It needs `gcc`, `make`, and `valgrind`, but no board.

```bash
lnxdev-pipeline run C-Check
```
