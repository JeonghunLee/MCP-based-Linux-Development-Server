"""Ask a manufacturer for the price of a circuit board, and put it into the shopping cart: lnxdev-pcb-order

    lnxdev-pcb-order look   board.zip                                  # what is in the files; sends nothing
    lnxdev-pcb-order price  board.zip --quantity 5 --city Seoul --postal-code 04524
    lnxdev-pcb-order cart   board.zip --quantity 5 --days 3 --approved # uploads the design
    lnxdev-pcb-order state  W0002AS1

It cannot pay: you check the shopping cart on the website of PCBWay, and pay there.
"""

import argparse
import base64
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from main_mcp.process_name import show_command

URL = "https://api-partner.pcbway.com/api/Pcb/"
KEY_FILE = Path("~/.config/lnxdev-mcp/pcbway-key")
QUANTITIES = (5, 10, 15, 20, 25, 30, 40, 50, 75, 100, 125, 150, 200, 250, 300, 350, 400, 450, 500, 600, 700, 800, 900, 1000)
LAYERS = (1, 2, 4, 6, 8, 10, 12, 14)
HOLES = (0.15, 0.2, 0.25, 0.3)  # mm; larger ones cost the same as 0.3
COLORS = ("Green", "Red", "Yellow", "Blue", "White", "Black", "Purple", "Matt black", "Matt green")
FINISHES = ("HASL with lead", "HASL lead free", "Immersion gold", "OSP")
CARRIERS = {"dhl": 1, "sf-express": 4, "ems": 6, "e-packet": 7, "china-post": 9, "fedex": 10, "standard": 35}
LARGEST_FILE = 50_000_000


class OrderError(Exception):
    """Something that the person at the terminal can correct."""


@dataclass(frozen=True)
class Board:
    width: float  # mm
    length: float
    layers: int
    smallest_hole: float | None


def read_board(path: Path, size: tuple[float, float] | None = None) -> Board:
    """Read the size, layers, and holes from the files for the factory, so that nobody types them wrong."""
    outline, layers, holes = None, 0, []
    try:
        with zipfile.ZipFile(path) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > LARGEST_FILE:
                raise OrderError(f"{path} is too large for a circuit board.")
            for name in archive.namelist():
                text = archive.read(name).decode("utf-8", errors="replace")
                if "%FSLA" in text:
                    if re.search(r"TF\.FileFunction,Profile", text):
                        outline = size or _outline(text, name)
                    layers += bool(re.search(r"TF\.FileFunction,Copper,", text))
                elif text.lstrip().startswith("M48"):
                    if "METRIC" not in text:
                        raise OrderError(f"{name} must use mm. KiCad: --excellon-units mm.")
                    holes += [float(size) for size in re.findall(r"^T\d+C([\d.]+)", text, re.MULTILINE)]
    except (OSError, zipfile.BadZipFile) as error:
        raise OrderError(f"{path} cannot be read as a ZIP file: {error}") from error
    if not outline:
        raise OrderError(f"{path} has no outline of the board (Edge_Cuts, with its function Profile).")
    if layers not in LAYERS:
        raise OrderError(f"{path} has {layers} copper layers. Possible are {', '.join(map(str, LAYERS))}.")
    return Board(*outline, layers, min(holes, default=None))


def _outline(text: str, name: str) -> tuple[float, float]:
    digits = re.search(r"%FSLAX\d(\d)Y\d(\d)\*%", text)
    if not digits or "%MOMM*%" not in text:
        raise OrderError(f"{name} must use mm.")
    if re.search(r"^(X-?\d+)?(Y-?\d+)?I-?\d+", text, re.MULTILINE):  # an arc can reach further than its ends
        raise OrderError(f"{name} has a round outline. Its size cannot be read, so give --size WIDTHxLENGTH in mm.")
    sizes = []
    for axis, places in zip("XY", digits.groups()):
        values = [int(value) for value in re.findall(rf"^[XY\d-]*?{axis}(-?\d+)[^\n]*D0[123]\*", text, re.MULTILINE)]
        if not values:
            raise OrderError(f"{name} is empty.")
        sizes.append((max(values) - min(values)) / 10 ** int(places))
    return sizes[0], sizes[1]


def specification(board: Board, arguments: argparse.Namespace) -> dict:
    """Return the board in the words of PCBWay."""
    if board.smallest_hole is not None and board.smallest_hole < HOLES[0]:
        raise OrderError(f"The smallest hole is {board.smallest_hole} mm. PCBWay drills {HOLES[0]} mm or more.")
    hole = max(size for size in HOLES if board.smallest_hole is None or size <= board.smallest_hole)
    values = {
        "BoardType": "Single PCB", "DesignInPanel": 1, "Length": board.length, "Width": board.width, "Qty": arguments.quantity,
        "Layers": board.layers, "Material": "FR-4", "FR4Tg": "TG150" if board.layers < 4 else "S1000H TG150", "Thickness": arguments.thickness,
        "MinTrackSpacing": f"{arguments.track}/{arguments.track}mil", "MinHoleSize": hole, "SolderMask": arguments.color,
        "Silkscreen": "Black" if arguments.color == "White" else "White", "SilkSides": 0, "Goldfingers": "No",
        "SurfaceFinish": arguments.finish, "ViaProcess": "Tenting vias", "FinishedCopper": "1 oz Cu", "RemoveProductNo": "No",
    }  # fmt: skip
    if arguments.finish.startswith("HASL"):
        values["AcceptHASLUp"] = "No"  # never a more expensive finish without asking
    if arguments.finish == "Immersion gold":
        values["GoldThickness"] = "1"
    if board.layers >= 4:
        values["InsideThickness"] = "1"
        values["cxipt"] = ",".join(f"L{number}:1" for number in range(1, board.layers + 1))
    return values


def read_key() -> str:
    path = KEY_FILE.expanduser()
    try:
        if os.name == "posix" and path.stat().st_mode & 0o077:
            raise OrderError(f"Other users can read {path}. Type: chmod 600 {path}")
        key = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        raise OrderError(f"There is no key in {path}. Ask PCBWay for access to its API first.") from None
    if not re.fullmatch(r"[!-~]+", key):
        raise OrderError(f"{path} must have only the key.")
    return key


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):  # another address must not get the key
        return None


def ask(call: str, values: dict) -> dict:
    """Send one request, and return the answer of the manufacturer."""
    headers = {"api-key": read_key(), "Content-Type": "application/json", "User-Agent": "lnxdev-pcb-order"}
    request = urllib.request.Request(URL + call, json.dumps(values).encode(), headers)
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=60) as response:
            answer = json.loads(response.read(5_000_000))
    except urllib.error.HTTPError as error:
        raise OrderError(f"PCBWay answered with the error {error.code}. Is the key right?") from error
    except (OSError, http.client.HTTPException, ValueError) as error:
        unknown = " Look into the shopping cart before you try again: the board can be there already." if call == "PlaceOrder" else ""
        raise OrderError(f"No usable answer from PCBWay: {error}.{unknown}") from error
    if not isinstance(answer, dict) or str(answer.get("Status", "")).lower() != "ok":
        raise OrderError(f"PCBWay refused: {(isinstance(answer, dict) and answer.get('ErrorText')) or 'no reason given'}")
    return answer


def show_board(board: Board) -> list[str]:
    hole = "none" if board.smallest_hole is None else f"{board.smallest_hole:g} mm"
    return [f"size {board.width:g} x {board.length:g} mm", f"copper_layers {board.layers}", f"smallest_hole {hole}"]


def price(board: Board, arguments: argparse.Namespace) -> list[str]:
    place = {"Country": arguments.country_name, "CountryCode": arguments.country, "City": arguments.city, "Postalcode": arguments.postal_code}
    answer = ask("PcbQuotation", specification(board, arguments) | place | {"ShipType": CARRIERS[arguments.carrier]})
    offers = sorted(answer.get("priceList") or [], key=lambda offer: offer["Price"])
    if not offers:
        raise OrderError("PCBWay gave no price for this board.")
    lines = [f"days {offer['BuildDays']}: {offer['Price']:.2f}" for offer in offers]
    shipping = answer.get("Shipping") or {}
    if (cost := shipping.get("ShipCost")) is not None:
        lines += [f"shipping {cost:.2f}, {shipping.get('ShipDays')} days", f"lowest_total {offers[0]['Price'] + cost:.2f}"]
    return lines


def cart(board: Board, arguments: argparse.Namespace) -> list[str]:
    if not arguments.approved:
        raise OrderError("This uploads your design to PCBWay. Check the files first, then add --approved.")
    data = base64.b64encode(arguments.files.read_bytes()).decode()
    order = {"DataZipFile": data, "PcbFileName": arguments.files.name, "BuildDays": arguments.days}
    answer = ask("PlaceOrder", specification(board, arguments) | order)
    return [f"order {answer.get('OrderNo')}", f"price {answer.get('Price')}", "Nothing is paid. Check the shopping cart at https://www.pcbway.com, and pay there."]


def state(number: str) -> list[str]:
    answer = ask("QueryOrderProcess", {"OrderNo": number})
    done = {step["Name"]: step["Time"] for step in answer.get("List") or []}
    steps = list(dict.fromkeys([*(answer.get("AllProcess") or []), *done]))
    return [f"finished {len(done)} of {len(steps)} steps", *(f"  [{'x' if step in done else ' '}] {step} {done.get(step, '')}".rstrip() for step in steps)]


def _size(text: str) -> tuple[float, float]:
    if not (match := re.fullmatch(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)", text)):
        raise argparse.ArgumentTypeError("must look like 50x30, in mm")
    return float(match[1]), float(match[2])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lnxdev-pcb-order", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_subparsers(dest="action", required=True)
    files = argparse.ArgumentParser(add_help=False)
    files.add_argument("files", type=Path, help="ZIP file with the Gerber and drill files")
    files.add_argument("--size", type=_size, metavar="WIDTHxLENGTH", help="in mm, for a board with a round outline")
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--quantity", type=int, choices=QUANTITIES, default=5, metavar="NUMBER", help="5, 10, 15, ...")
    options.add_argument("--thickness", type=float, choices=(0.4, 0.6, 0.8, 1.0, 1.2, 1.6, 2.0), default=1.6, help="mm")
    options.add_argument("--track", type=int, choices=(3, 4, 5, 6, 8), default=6, help="smallest track and distance, in mil; 6 mil are 0.15 mm")
    options.add_argument("--color", choices=COLORS, default="Green")
    options.add_argument("--finish", choices=FINISHES, default="HASL lead free", help="surface of the pads")
    actions.add_parser("look", parents=[files], help="show what is in the files; sends nothing")
    ask_price = actions.add_parser("price", parents=[files, options], help="send only size and options, not the design")
    ask_price.add_argument("--country", default="KR", help="two letters")
    ask_price.add_argument("--country-name", default="Korea, South")
    ask_price.add_argument("--city", required=True)
    ask_price.add_argument("--postal-code", required=True)
    ask_price.add_argument("--carrier", choices=CARRIERS, default="dhl")
    put = actions.add_parser("cart", parents=[files, options], help="upload the design into the shopping cart")
    put.add_argument("--days", type=int, required=True, help="days of production, from the answer to price")
    put.add_argument("--approved", action="store_true", help="a person has allowed this upload")
    actions.add_parser("state", help="show how far the production is").add_argument("order", help="order number, such as W0002AS1")
    return parser


def main() -> int:
    arguments = _parser().parse_args()
    show_command()
    try:
        if arguments.action == "state":
            lines = state(arguments.order)
        else:
            board = read_board(arguments.files, arguments.size)
            lines = show_board(board)
            if arguments.action != "look":
                lines += {"price": price, "cart": cart}[arguments.action](board, arguments)
    except OrderError as error:
        print(f"lnxdev-pcb-order: {error}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
