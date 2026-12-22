"""Local analyst web app: ``python -m cmon.web``.

Standard library only (``http.server``): no third-party packages, no external
network calls, no LLM. The page loads no external fonts or scripts in this mode.

By default it listens on 127.0.0.1 only. ``--host 0.0.0.0`` makes it reachable
from other devices on the same network (for example a phone on office Wi-Fi);
there is no login, so only do that on a trusted network with synthetic data.

``--export FILE`` writes a self-contained HTML preview instead of serving. The
preview embeds the briefing and runs the same workflow rules in the browser,
keeping its incidents in that browser only. It calls nothing unless
``--web-fonts`` is given, which loads the typeface from Google Fonts.

Names are typed in, not authenticated: the four-eyes check compares names and
is a workflow aid for this prototype, not an access control.

``GET /api/incidents/<id>/ledger`` returns the incident's decision-ledger
entries and the verification result of its country's hash chain
(tamper-evident, not tamper-proof). No route changes or deletes ledger
entries: ``PUT``, ``PATCH`` and ``DELETE`` on any incident route, and ``POST``
to a ledger route, get 405 and are recorded in the ledger as
``access_denied``.
"""

from __future__ import annotations

import argparse
import json
import re
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any

from cmon.briefing import build_briefing
from cmon.grouping import group_alerts
from cmon.ledger import LedgerImmutableError
from cmon.models import Alert
from cmon.workflow import IncidentStore, WorkflowError

MAX_BODY = 64 * 1024
_INCIDENT_PATH = re.compile(r"^/api/incidents/(INC-[0-9A-F]{8})/(review|submit|decision)$")
_LEDGER_PATH = re.compile(r"^/api/incidents/(INC-[0-9A-F]{8})/ledger(?:/([0-9]{1,9}))?$")
# Any route under one incident: a change attempt here is recorded before it is refused.
_ANY_INCIDENT_PATH = re.compile(r"^/api/incidents/(INC-[0-9A-F]{8})(?:/.*)?$")
MUTATING = ("PUT", "PATCH", "DELETE")
FONT_LINK = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
             '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
             'family=Schibsted+Grotesk:wght@400;500;700&display=swap">')


def load_alerts(dataset: str, seed: int = 42, incidents: int = 40, related_ratio: float = 0.3) -> list[Alert]:
    if dataset == "shift":
        from cmon.scenario import shift_alerts
        return shift_alerts()
    if dataset == "demo":
        from cmon.demo import demo_alerts
        return demo_alerts()
    if dataset == "synthetic":
        from cmon.synthetic import generate_dataset
        return generate_dataset(incidents, seed=seed, related_ratio=related_ratio).alerts
    raise ValueError(f"unknown dataset: {dataset}")


def make_store(alerts: list[Alert], **kwargs: Any) -> IncidentStore:
    return IncidentStore(build_briefing(group_alerts(alerts)), **kwargs)


def render_page(boot: dict[str, Any], external_fonts: bool = False) -> str:
    html = resources.files("cmon.web").joinpath("index.html").read_text(encoding="utf-8")
    payload = json.dumps(boot, separators=(",", ":")).replace("</", "<\\/")
    tag = f'<script id="cmon-boot" type="application/json">{payload}</script>'
    html = html.replace("<!--CMON_BOOT-->", tag + (FONT_LINK if external_fonts else ""), 1)
    return html


def export_preview(store: IncidentStore, dataset: str, web_fonts: bool = False) -> str:
    """Self-contained preview. With ``web_fonts`` it loads the typeface from Google Fonts
    (a third-party request); without it, it uses the system font and calls nothing."""
    return render_page({"mode": "preview", "dataset": dataset, "state": store.to_state()}, external_fonts=web_fonts)


class App:
    def __init__(self, store: IncidentStore, dataset: str) -> None:
        self.store, self.dataset, self.lock = store, dataset, threading.Lock()

    def handle(self, method: str, path: str, body: dict[str, Any] | None) -> tuple[int, dict[str, Any]]:
        st = self.store
        with self.lock:
            if method == "GET" and path == "/api/state":
                return 200, {**st.to_state(), "dataset": self.dataset}
            ledger = _LEDGER_PATH.match(path)
            if method == "GET" and ledger and ledger.group(2) is None:
                if ledger.group(1) not in st.incidents:
                    return 404, {"error": f"unknown incident: {ledger.group(1)}"}
                return 200, st.incident_ledger(ledger.group(1))
            target = _ANY_INCIDENT_PATH.match(path)
            if (method in MUTATING or (method == "POST" and ledger)) and target:
                return self._refuse(method, path, target.group(1), ledger, body or {})
            if method in MUTATING:
                return 405, {"error": "method not allowed"}
            if method != "POST":
                return 404, {"error": "not found"}
            body = body or {}
            if path == "/api/incidents":
                inc = st.open_incident(body.get("group_ids", []), body.get("analyst", ""))
                return 201, st.incident_to_dict(inc)
            m = _INCIDENT_PATH.match(path)
            if not m:
                return 404, {"error": "not found"}
            incident_id, action = m.groups()
            if action == "review":
                inc = st.review(incident_id, body.get("alert_ids", []), body.get("analyst", ""),
                                reviewed=body.get("reviewed", True))
            elif action == "submit":
                inc = st.submit(incident_id, body.get("analyst", ""), body.get("recommendation", ""),
                                body.get("justification", ""), body.get("note", ""))
            else:
                inc = st.decide(incident_id, body.get("approver", ""), body.get("approve"),
                                body.get("comment", ""))
            return 200, st.incident_to_dict(inc)

    def _refuse(self, method: str, path: str, incident_id: str, ledger: re.Match[str] | None,
                body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if incident_id not in self.store.incidents:
            return 404, {"error": f"unknown incident: {incident_id}"}
        actor = next((body[k] for k in ("actor", "analyst", "approver") if isinstance(body.get(k), str)), "")
        seq = int(ledger.group(2)) if ledger and ledger.group(2) else None
        try:
            self.store.refuse_ledger_change(incident_id, f"{method} {path}", actor, seq)
        except LedgerImmutableError as exc:
            return 405, {"error": str(exc)}
        return 405, {"error": "method not allowed"}  # not reached: refuse_ledger_change always raises


def make_handler(app: App) -> type[BaseHTTPRequestHandler]:
    page = render_page({"mode": "server", "dataset": app.dataset})

    class Handler(BaseHTTPRequestHandler):
        server_version = "CMON"

        def log_message(self, fmt: str, *args: Any) -> None:  # keep the console quiet
            pass

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data: dict[str, Any]) -> None:
            self._send(status, json.dumps(data).encode("utf-8"), "application/json")

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            else:
                self._json(*app.handle("GET", path, None))

        def _mutating(self, method: str) -> None:
            # Always refused. A JSON body, if any, is read only to name the actor in the log.
            body: dict[str, Any] = {}
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if 0 < length <= MAX_BODY:
                    parsed = json.loads(self.rfile.read(length))
                    body = parsed if isinstance(parsed, dict) else {}
            except ValueError:
                pass
            self._json(*app.handle(method, self.path.split("?", 1)[0], body))

        def do_PUT(self) -> None:
            self._mutating("PUT")

        def do_PATCH(self) -> None:
            self._mutating("PATCH")

        def do_DELETE(self) -> None:
            self._mutating("DELETE")

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            if _LEDGER_PATH.match(path):  # refused and recorded whatever the content type
                return self._mutating("POST")
            # JSON only: a cross-site form post cannot set this without a CORS preflight.
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                return self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "send application/json"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._json(400, {"error": "invalid Content-Length"})
            if length < 0:
                return self._json(400, {"error": "invalid Content-Length"})
            if length > MAX_BODY:
                return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large"})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("expected a JSON object")
            except ValueError as exc:
                return self._json(400, {"error": f"invalid JSON: {exc}"})
            try:
                self._json(*app.handle("POST", path, body))
            except WorkflowError as exc:
                self._json(400, {"error": str(exc)})

    return Handler


def serve(store: IncidentStore, dataset: str, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(App(store, dataset)))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="CMON analyst web app (synthetic data only).")
    p.add_argument("--dataset", choices=["shift", "demo", "synthetic"], default="shift")
    p.add_argument("--seed", type=int, default=42, help="synthetic dataset seed")
    p.add_argument("--incidents", type=int, default=40, help="synthetic dataset size")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--export", metavar="FILE", help="write a self-contained HTML preview and exit")
    p.add_argument("--web-fonts", action="store_true",
                   help="with --export: load the typeface from Google Fonts (a third-party request)")
    args = p.parse_args(argv)

    store = make_store(load_alerts(args.dataset, args.seed, args.incidents))
    if args.export:
        with open(args.export, "w", encoding="utf-8") as fh:
            fh.write(export_preview(store, args.dataset, web_fonts=args.web_fonts))
        print(f"Wrote preview to {args.export}")
        return
    httpd = serve(store, args.dataset, args.host, args.port)
    print(f"CMON analyst app ({args.dataset} data): http://{args.host}:{httpd.server_port}/")
    if args.host not in ("127.0.0.1", "localhost"):
        print("Warning: reachable from other devices, with no login. Synthetic data only.")
    print("Press Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
