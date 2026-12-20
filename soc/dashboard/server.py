"""Loopback-only dashboard for the VMware SOC lab. No external dependencies."""
import argparse
import csv
import hmac
import importlib.util
import json
import secrets
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent


class Dashboard:
    def __init__(self, root, engine=None):
        self.root = Path(root).resolve()
        self.db = self.root / "logs" / "soc.sqlite3"
        if not self.db.is_file():
            raise RuntimeError("Base SOC introuvable : " + str(self.db))
        if engine is None:
            spec = importlib.util.spec_from_file_location(
                "lab_soar", self.root / "soar" / "soar.py"
            )
            engine = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(engine)
        self.engine = engine
        self.engine.init_db()
        self.csrf = secrets.token_urlsafe(32)

    def rows(self, con, sql, params=()):
        return [dict(r) for r in con.execute(sql, params).fetchall()]

    def result(self, name):
        path = self.root / "results" / name
        if not path.is_file():
            return None
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                if path.suffix == ".csv":
                    return list(csv.DictReader(stream))
                return json.load(stream)
        except (OSError, ValueError, csv.Error):
            return None

    def snapshot(self, run_id=None):
        with closing(sqlite3.connect(self.db, timeout=5)) as con:
            con.row_factory = sqlite3.Row
            con.execute("BEGIN")
            runs = self.rows(con, """SELECT run_id, COUNT(*) AS total,
                MAX(received_at) AS latest FROM events
                GROUP BY run_id ORDER BY latest DESC, run_id""")
            known = {r["run_id"] for r in runs}
            if run_id and run_id not in known:
                raise ValueError("Execution inconnue")
            selected = run_id or (runs[0]["run_id"] if runs else None)
            events = self.rows(con, """SELECT e.run_id, e.event_id, e.scenario,
                e.observed_at, e.received_at, e.payload_json, e.prediction,
                e.score, e.priority, e.status, a.id AS action_id, a.playbook,
                a.evidence, a.proposed_action, a.decided_at, a.decided_by,
                a.reason, a.result, t.ticket_id
                FROM events e LEFT JOIN soar_actions a
                ON a.run_id=e.run_id AND a.event_id=e.event_id
                LEFT JOIN tickets t ON t.action_id=a.id
                WHERE e.run_id=? ORDER BY e.scenario, e.event_id""", (selected,))
            audit = self.rows(con, """SELECT id,timestamp,source_ip,action,details
                FROM audit ORDER BY id DESC LIMIT 200""")
        stats = {"total": len(events), "alerts": 0, "pending": 0,
                 "approved": 0, "rejected": 0, "high": 0, "medium": 0,
                 "unproposed": 0, "tickets": 0}
        scenarios = {}
        for event in events:
            stats["alerts"] += int(event["prediction"] == 1)
            for key in ("pending", "approved", "rejected"):
                stats[key] += int(event["status"] == key)
            for key in ("high", "medium"):
                stats[key] += int(event["priority"] == key)
            stats["unproposed"] += int(event["prediction"] == 1 and event["action_id"] is None)
            stats["tickets"] += int(event["ticket_id"] is not None)
            scenario = scenarios.setdefault(event["scenario"], {"total": 0, "alerts": 0})
            scenario["total"] += 1
            scenario["alerts"] += int(event["prediction"] == 1)
            for key in ("payload_json", "evidence"):
                try:
                    event[key] = json.loads(event[key]) if event[key] else None
                except (ValueError, TypeError):
                    event[key] = None
        files = {
            "models": "blue_all_models.csv", "selection": "model_selection.json",
            "quality": "data_quality.json", "benchmark": "nsl_kdd_comparison.csv",
            "benchmark_details": "nsl_kdd_benchmark.json",
            "robustness": "robustness_comparison.csv", "qlearning": "qlearning.json",
            "tensorflow": "tensorflow_demo.json", "assistant": "assistant_comparison.csv",
            "replay": "blue_replay_evaluation.csv", "robust_replay": "robustness_replay_evaluation.csv",
        }
        return {"csrf": self.csrf, "run_id": selected, "runs": runs,
                "stats": stats, "scenarios": scenarios, "events": events, "audit": audit,
                "experiments": {k: self.result(v) for k, v in files.items()}}

    def action(self, path, payload):
        if not isinstance(payload, dict):
            raise ValueError("Corps JSON invalide")
        if path == "/api/propose":
            if set(payload) != {"run_id"} or not isinstance(payload["run_id"], str):
                raise ValueError("Execution invalide")
            with closing(sqlite3.connect(self.db, timeout=5)) as con:
                if not con.execute("SELECT 1 FROM events WHERE run_id=? LIMIT 1", (payload["run_id"],)).fetchone():
                    raise ValueError("Execution inconnue")
            self.engine.propose(payload["run_id"])
        elif path == "/api/decide":
            if set(payload) != {"action_id", "decision", "reason"}:
                raise ValueError("Champs de decision invalides")
            action_id, decision, reason = (payload[k] for k in ("action_id", "decision", "reason"))
            if type(action_id) is not int or action_id < 1 or decision not in ("approved", "rejected"):
                raise ValueError("Decision invalide")
            if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 300:
                raise ValueError("Justification obligatoire (300 caracteres maximum)")
            self.engine.decide(action_id, decision, reason.strip())
        else:
            raise ValueError("Endpoint inconnu")
        return {"ok": True}


def make_server(root, port=8765, engine=None):
    dashboard = Dashboard(root, engine)
    assets = {"/": ("index.html", "text/html; charset=utf-8"),
              "/styles.css": ("styles.css", "text/css; charset=utf-8"),
              "/app.js": ("app.js", "text/javascript; charset=utf-8")}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def reply(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def json(self, status, data):
            self.reply(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def allowed_hosts(self):
            return {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

        def check_host(self):
            if self.headers.get("Host") not in self.allowed_hosts():
                self.json(403, {"error": "Hote non autorise"})
                return False
            return True

        def do_GET(self):
            if not self.check_host():
                return
            url = urlsplit(self.path)
            if url.path in assets:
                filename, content_type = assets[url.path]
                self.reply(200, (HERE / filename).read_bytes(), content_type)
            elif url.path == "/api/state":
                try:
                    run_id = parse_qs(url.query).get("run", [None])[0]
                    self.json(200, dashboard.snapshot(run_id))
                except ValueError as error:
                    self.json(400, {"error": str(error)})
                except Exception:
                    self.json(500, {"error": "Lecture SOC impossible; verifier le terminal Debian"})
            else:
                self.json(404, {"error": "Not found"})

        def do_POST(self):
            if not self.check_host():
                return
            if self.path not in ("/api/propose", "/api/decide"):
                self.json(404, {"error": "Not found"})
                return
            origin = self.headers.get("Origin", "")
            token = self.headers.get("X-CSRF-Token", "")
            if origin not in {"http://" + host for host in self.allowed_hosts()} or not token.isascii() or not hmac.compare_digest(token, dashboard.csrf):
                self.json(403, {"error": "Requete locale non autorisee"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 4096 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Corps de requete invalide")
                payload = json.loads(self.rfile.read(length))
                self.json(200, dashboard.action(self.path, payload))
            except ValueError as error:
                self.json(400, {"error": str(error)})
            except Exception:
                self.json(500, {"error": "Operation SOAR impossible; verifier le terminal Debian"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Dashboard SOC local via tunnel SSH")
    parser.add_argument("--root", type=Path, default=HERE.parent)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = make_server(args.root, args.port)
    print(f"Dashboard SOC : http://127.0.0.1:{args.port} (tunnel SSH uniquement)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
