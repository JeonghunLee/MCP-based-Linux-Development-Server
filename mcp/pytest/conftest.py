"""Common part of the board tests: loads fixtures/, checks the ct marker, selects mock or hil, and records results.

Markers, fixtures, and classes have the same names as in the project AI-driven-CI-CT, so that tests can move between them.
"""

import importlib
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

from sub_mcp.boards.known_tests import SINGLE, names_of, parts_of
from sub_mcp.equipment.capture_vcd import Waves
from test_equipments.bench import missing_limit
from test_equipments.settings import instrument

MODES = ("mock", "hil")
FIELDS = ("test_id", "category", "fixture_mode")
RESULT = pytest.StashKey["CTResultRecorder"]()
RESULTS = pytest.StashKey[list]()
LEFT_OUT = pytest.StashKey[list]()  # tests of a group that cannot run now, and why
registry: dict[str, dict] = {}  # FIXTURE_META of each file in fixtures/
single_parts: dict[str, dict] = {}  # PARTS of single_parts.py: what a test can use without a fixture


@dataclass
class CTResultRecorder:
    metrics: dict[str, float] = field(default_factory=dict)  # what the interfaces have measured
    statistics: dict[str, float] = field(default_factory=dict)  # what the equipment has measured
    sub_tests: list[dict[str, str]] = field(default_factory=list)

    @contextmanager
    def sub_test(self, name: str, capture: str | Waves = "") -> Iterator[None]:
        """Record the checks in this block as one sub test, with an optional SVG picture or waveform."""
        waves = capture if isinstance(capture, Waves) else Waves(capture)
        entry = {"name": name, "status": "FAIL", "svg": waves.svg, "vcd": waves.vcd}
        self.sub_tests.append(entry)
        yield
        entry["status"] = "PASS"


def pytest_addoption(parser):
    parser.addoption("--fixture-mode", choices=MODES, help="instead of the mode in the ct marker")
    parser.addoption("--test-id", help="run only this TEST ID, or a group such as CT-UART-*; several with commas")


def pytest_configure(config):
    config.addinivalue_line("markers", "ct(test_id, category, fixture_id, fixture_mode): test of a board. With a single part, name it instead of fixture_id, such as profiler=")
    config.stash[RESULTS], config.stash[LEFT_OUT] = [], []
    registry.clear()
    for path in sorted(Path(__file__).with_name("fixtures").glob("fixture_*.py")):
        module = importlib.import_module(f"fixtures.{path.stem}")
        meta = getattr(module, "FIXTURE_META", {})
        number = path.stem.split("_")[1]
        if meta.get("fixture_id") != f"FIXTURE-{number}" or set(meta.get("modes", {})) != set(MODES):
            raise pytest.UsageError(f"{path.name} needs FIXTURE_META with FIXTURE-{number} and the modes mock and hil.")
        if len(names_of(meta)) < 2:
            raise pytest.UsageError(f"{path.name} combines nothing: a fixture needs two or more functions. Use single_parts.py for one.")
        registry[meta["fixture_id"]] = meta
        config.pluginmanager.register(module, f"fixtures.{path.stem}")
    module = importlib.import_module("single_parts")
    single_parts.update(module.PARTS)
    config.pluginmanager.register(module, "single_parts")


def _mode(item) -> str:
    return item.config.getoption("--fixture-mode") or item.get_closest_marker("ct").kwargs["fixture_mode"]


def _problem(item, known: set[str]) -> str:
    """Return what is wrong with a test, or ""."""
    marker = item.get_closest_marker("ct").kwargs
    if missing := [name for name in FIELDS if not marker.get(name)]:
        return f"the ct marker needs {', '.join(missing)}"
    if marker["test_id"] in known:
        return f"{marker['test_id']} is used twice"
    if marker["fixture_mode"] not in MODES:
        return "fixture_mode must be mock or hil"
    fixture = marker.get("fixture_id")
    if len([name for name in ("fixture_id", *SINGLE) if marker.get(name)]) != 1:
        return f"the ct marker needs either fixture_id, or one of {', '.join(SINGLE)}"
    if not fixture:
        field = next(name for name in SINGLE if marker.get(name))
        if single_parts.get(marker[field], {}).get("field") != field:
            return f"{field} {marker[field]} is not in single_parts.py"
        return f"{item.path.name} has no fixture, so its name must not begin with test_fixture_" if item.path.name.startswith("test_fixture_") else ""
    if fixture not in registry:
        return f"{fixture} is not in fixtures/"
    number = fixture.removeprefix("FIXTURE-")
    if not re.match(rf"test_fixture_{number}_", item.path.name) or f"fixture_{number}" not in item.fixturenames:
        return f"the name of the file, the fixture of the test, and {fixture} need the same number"
    return ""


def pytest_collection_modifyitems(config, items):
    known: set[str] = set()
    for item in items:
        if item.get_closest_marker("ct"):
            if problem := _problem(item, known):
                raise pytest.UsageError(f"{item.nodeid}: {problem}.")
            known.add(item.get_closest_marker("ct").kwargs["test_id"])
    if wanted := config.getoption("--test-id"):
        items[:] = [
            item for item in items
            if (marker := item.get_closest_marker("ct"))
            and any(fnmatchcase(marker.kwargs["test_id"], name) for name in wanted.split(","))
        ]  # fmt: skip
        if ("*" in wanted or "," in wanted) and config.getoption("--fixture-mode") == "hil":
            _leave_out(config, items)
        if not items:
            why = "; ".join(config.stash[LEFT_OUT])
            raise pytest.UsageError(f"Nothing to run: {why}." if why else f"There is no test with the TEST ID {wanted}.")
    for item in items:  # never use mock instead of hil without saying so
        if marker := item.get_closest_marker("ct"):
            meta, mode = parts_of(marker.kwargs, registry, single_parts), _mode(item)
            if not meta["modes"][mode].get("enabled"):
                raise pytest.UsageError(f"{item.nodeid}: {meta['fixture_id'] or marker.kwargs['test_id']} has no {mode} mode.")


def _leave_out(config, items):
    """Remove the tests of a group that have no hil mode, need wires, or need outputs that the settings do not allow."""
    keep = []
    for item in items:
        marker = item.get_closest_marker("ct").kwargs
        meta = parts_of(marker, registry, single_parts)
        kind = meta.get("instrument")
        if not meta["modes"]["hil"].get("enabled"):
            config.stash[LEFT_OUT].append(f"{marker['test_id']} has no hil mode yet")
        elif wiring := marker.get("wiring"):
            config.stash[LEFT_OUT].append(f"{marker['test_id']} needs wires: {wiring}")
        elif marker.get("needs") and (missing := missing_limit(marker["needs"])):
            config.stash[LEFT_OUT].append(f"{marker['test_id']} needs {missing}")
        elif marker.get("outputs") and kind and not instrument(kind)[1].allow_outputs:
            config.stash[LEFT_OUT].append(f"{marker['test_id']} needs allow_outputs = true: it drives {marker['outputs']}")
        else:
            keep.append(item)
    items[:] = keep


def effective_fixture_mode(request: pytest.FixtureRequest) -> str:
    """Return "mock" or "hil" for a fixture: --fixture-mode, or else the mode in the ct marker."""
    return _mode(request.node)


@pytest.fixture
def ct_result(request) -> CTResultRecorder:
    return request.node.stash.setdefault(RESULT, CTResultRecorder())


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    marker = item.get_closest_marker("ct")
    if not marker or report.when == "teardown" and report.passed or report.when == "setup" and report.passed:
        return
    result, meta = item.stash.get(RESULT, CTResultRecorder()), parts_of(marker.kwargs, registry, single_parts)
    item.config.stash[RESULTS].append(
        {
            "test_id": marker.kwargs["test_id"],
            "category": marker.kwargs["category"],
            "status": {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP"}[report.outcome],
            "mode": _mode(item),
            "fixture_id": meta["fixture_id"],
            "interfaces": meta["interfaces"],
            "equipments": meta["equipments"],
            "tools": meta.get("tools", []) + meta.get("profilers", []),
            "seconds": round(report.duration, 3),
            "ended": datetime.now().astimezone().isoformat(timespec="seconds"),
            "metrics": result.metrics,
            "statistics": result.statistics,
            "sub_tests": result.sub_tests,
        }
    )


def pytest_terminal_summary(terminalreporter, config):
    """Print the measured numbers, so that a step of a pipeline can check them with --min and --max."""
    for reason in config.stash[LEFT_OUT]:
        terminalreporter.write_line(f"NOT RUN {reason}")
    for result in config.stash[RESULTS]:
        terminalreporter.write_line(f"{result['status']} {result['test_id']} {result['mode'].upper()}")
        for name, value in {**result["metrics"], **result["statistics"]}.items():
            terminalreporter.write_line(f"  {name} {value}")


def pytest_sessionfinish(session):
    """In a pipeline, save each result in the folder of the run."""
    if folder := os.environ.get("RUN_DIR"):
        for result in session.config.stash[RESULTS]:
            path = Path(folder) / "test" / f"{result['test_id']}.json"
            path.parent.mkdir(exist_ok=True)
            for number, entry in enumerate(result["sub_tests"], 1):
                if svg := entry.pop("svg"):
                    entry["capture"] = f"{result['test_id']}-{number}.svg"
                    path.with_name(entry["capture"]).write_text(svg, encoding="utf-8")
                if waves := entry.pop("vcd"):
                    entry["waveform"] = f"{result['test_id']}-{number}.vcd"
                    path.with_name(entry["waveform"]).write_text(waves, encoding="ascii")
            path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
