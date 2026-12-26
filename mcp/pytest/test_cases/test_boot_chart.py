"""The start of this server, as systemd has recorded it. Nothing is started again. One part needs no fixture."""

import pytest

from sub_mcp.equipment.capture_svg import time_chart

from conftest import CTResultRecorder
from profilers.boot_chart import missing_program, read_boot

SHOWN = 12


@pytest.mark.ct(
    test_id="CT-PROFILE-009",
    category="timing",
    profiler="systemd-analyze",
    fixture_mode="mock",
    description="Show with systemd-analyze which services were slow when the server started",
    picture="One bar for each of the slowest services, from the moment it began until it was ready. A long bar is slow. Look first at a bar where others begin only after its end: they have waited for it.",
)
def test_start(ct_result: CTResultRecorder) -> None:
    if missing := missing_program():
        pytest.skip(missing)
    end, services = read_boot()
    slowest = sorted(services[:SHOWN], key=lambda service: service.begin)
    ct_result.metrics.update({"ready_after_s": end, "services": len(services)})
    with ct_result.sub_test("The services are known"):
        assert slowest
    ct_result.statistics["slowest"] = ", ".join(f"{service.name} {service.seconds:.1f} s" for service in services[:3])
    picture = time_chart("Start of the server", [(service.name, service.begin, service.seconds) for service in slowest], end)
    with ct_result.sub_test("Ready within 5 minutes", picture):
        assert end < 300
