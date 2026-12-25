# Test Equipment

Scripts for instruments, one folder or file for each instrument. A pipeline runs them as a `command` and checks the
numbers that they print, such as `voltage = 3.31`, with `values`. List the instrument in `uses`, so that the pipeline
locks it.

Addresses and serial numbers belong to `mcp/configs/` on the server, not into this repository.
