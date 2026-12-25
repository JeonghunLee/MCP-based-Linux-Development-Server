from linux_dev_mcp.sub_mcp.profiling.system import parse_meminfo


def test_parse_meminfo_converts_kb_and_skips_unitless_fields():
    text = "MemTotal:       2048 kB\nMemAvailable:   1024 kB\nHugePages_Total:       3\n"

    assert parse_meminfo(text) == {"MemTotal": 2048 * 1024, "MemAvailable": 1024 * 1024}
