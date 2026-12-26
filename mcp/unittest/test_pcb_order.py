"""The connection to a manufacturer of circuit boards, with an imitated one. Nothing leaves this computer."""

import base64
import json
import os
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from pipeline_runner import pcb_order

EXAMPLE = Path(__file__).resolve().parents[1] / "pytest" / "test_tools" / "pcb" / "example"
PLACE = ["--city", "Example", "--postal-code", "00000"]


@pytest.fixture
def files(tmp_path):
    def pack(**changed):
        path = tmp_path / "board.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for source in EXAMPLE.iterdir():
                text = source.read_text()
                for old, new in changed.get(source.name.split("-")[-1].split(".")[0], []):
                    assert old in text
                    text = text.replace(old, new)
                if text:
                    archive.writestr(source.name, text)
        return path

    return pack


@pytest.fixture
def manufacturer(tmp_path, monkeypatch):
    requests, answers = [], {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path.rsplit("/", 1)[1], self.headers["api-key"], body))
            code, answer = answers[requests[-1][0]]
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "/api/Pcb/Other")
            self.end_headers()
            self.wfile.write(answer if isinstance(answer, bytes) else json.dumps(answer).encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    key = tmp_path / "key"
    key.write_text("made-up-key\n")
    key.chmod(0o600)
    monkeypatch.setattr(pcb_order, "KEY_FILE", key)
    monkeypatch.setattr(pcb_order, "URL", f"http://127.0.0.1:{server.server_port}/api/Pcb/")
    yield requests, answers
    server.shutdown()
    server.server_close()


@pytest.fixture
def run(monkeypatch, capsys):
    monkeypatch.setattr(pcb_order, "show_command", lambda: None)

    def start(*arguments):
        monkeypatch.setattr(sys, "argv", ["lnxdev-pcb-order", *map(str, arguments)])
        code = pcb_order.main()
        output = capsys.readouterr()
        return code, output.out + output.err

    return start


def test_look_sends_nothing(files, manufacturer, run):
    code, output = run("look", files())
    assert (code, output.splitlines()) == (0, ["size 50 x 30 mm", "copper_layers 2", "smallest_hole 1 mm"])
    assert not manufacturer[0]


def test_the_price_needs_no_design(files, manufacturer, run):
    requests, answers = manufacturer
    offers = [{"BuildDays": 1, "Price": 30.0}, {"BuildDays": 3, "Price": 5.0}]
    answers["PcbQuotation"] = 200, {"Status": "ok", "priceList": offers, "Shipping": {"ShipCost": 20.5, "ShipDays": "3-5"}}
    code, output = run("price", files(), *PLACE, "--quantity", 10)
    assert code == 0 and "days 3: 5.00\ndays 1: 30.00\nshipping 20.50, 3-5 days\nlowest_total 25.50" in output
    ((call, key, body),) = requests
    assert (call, key) == ("PcbQuotation", "made-up-key") and "DataZipFile" not in body
    assert (body["Width"], body["Length"], body["Layers"], body["Qty"], body["MinHoleSize"]) == (50, 30, 2, 10, 0.3)


def test_the_cart_needs_approval_and_never_pays(files, manufacturer, run):
    requests, answers = manufacturer
    answers["PlaceOrder"] = 200, {"Status": "ok", "OrderNo": "W1AS1", "Price": 5.0}
    path = files()
    code, output = run("cart", path, "--days", 3)
    assert code == 2 and "--approved" in output and not requests
    code, output = run("cart", path, "--days", 3, "--approved")
    assert code == 0 and "order W1AS1" in output and "Nothing is paid" in output
    assert base64.b64decode(requests[0][2]["DataZipFile"]) == path.read_bytes() and requests[0][2]["BuildDays"] == 3
    assert [call for call, _, _ in requests] == ["PlaceOrder"]
    assert "ConfirmOrder" not in Path(pcb_order.__file__).read_text(encoding="utf-8")


def test_state(manufacturer, run):
    manufacturer[1]["QueryOrderProcess"] = 200, {"Status": "ok", "AllProcess": ["MI", "AOI"], "List": [{"Name": "MI", "Time": "2026-01-01"}]}
    code, output = run("state", "W1AS1")
    assert code == 0 and output == "finished 1 of 2 steps\n  [x] MI 2026-01-01\n  [ ] AOI\n"


@pytest.mark.parametrize("answer, reason", [
    ((200, {"Status": "error", "ErrorText": "wrong size"}), "refused: wrong size"), ((200, []), "refused: no reason"),
    ((401, {}), "error 401"), ((302, {}), "error 302"), ((200, b"<html>"), "No usable answer"), ((200, {"Status": "ok", "priceList": None}), "no price"),
])  # fmt: skip
def test_refused(files, manufacturer, run, answer, reason):
    manufacturer[1]["PcbQuotation"] = answer
    code, output = run("price", files(), *PLACE)
    assert code == 2 and reason in output and len(manufacturer[0]) == 1 and "made-up-key" not in output


def test_a_lost_answer_does_not_lead_to_two_boards(files, manufacturer, run):
    manufacturer[1]["PlaceOrder"] = 200, b""
    assert "can be there already" in run("cart", files(), "--days", 3, "--approved")[1]


def test_the_key_is_protected(files, manufacturer, run):
    if os.name == "posix":
        pcb_order.KEY_FILE.chmod(0o644)
        assert "chmod 600" in run("state", "W1AS1")[1]
    pcb_order.KEY_FILE.unlink()
    code, output = run("state", "W1AS1")
    assert code == 2 and "Ask PCBWay" in output and not manufacturer[0]


def test_wrong_files(files, tmp_path, run):
    assert "round outline" in run("look", files(Edge_Cuts=[("X50000000Y30000000D01*", "X50000000Y30000000I0J15000000D01*")]))[1]
    assert run("look", files(Edge_Cuts=[("X50000000Y30000000D01*", "X50000000Y30000000I0J15000000D01*")]), "--size", "65x30")[1].startswith("size 65 x 30")
    assert "no outline" in run("look", files(Edge_Cuts=[("Profile", "Other")]))[1]
    assert "must use mm" in run("look", files(board=[("METRIC", "INCH")]))[1]
    (tmp_path / "text.zip").write_text("no ZIP")
    assert "cannot be read" in run("look", tmp_path / "text.zip")[1]
    assert "PCBWay drills" in run("price", files(board=[("T1C1.000", "T1C0.100")]), *PLACE)[1]
