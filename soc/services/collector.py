from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from datetime import datetime, timezone

import json
import sqlite3
import hmac
import re

import pandas as pd
import joblib

ROOT = Path(__file__).resolve().parents[1]

HOST = "192.168.56.20"
PORT = 18081
AUTHORIZED_IP = "192.168.56.2"

MAX_BODY = 65536
MAX_EVENTS = 60

DB = ROOT / "logs" / "soc.sqlite3"

TOKEN = (
    ROOT / "config" / "collector.token"
).read_text().strip()

MODEL = joblib.load(
    ROOT / "models" / "random_forest.joblib"
)

POSITIVE_INDEX = list(MODEL.classes_).index(1)

FEATURES = [
    "duration_s",
    "src_bytes",
    "dst_bytes",
    "failed_logins",
    "connections",
    "packets",
    "protocol"
]

EXPECTED = set(
    ["event_id", "timestamp"] + FEATURES
)

def now():
    return datetime.now(timezone.utc).isoformat()


# Initialisation de la base SQLite

with sqlite3.connect(DB) as connection:

    connection.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            run_id TEXT NOT NULL,
            event_id TEXT NOT NULL,
            scenario TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            received_at TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            prediction INTEGER NOT NULL,
            score REAL NOT NULL,
            priority TEXT NOT NULL,
            status TEXT NOT NULL,
            PRIMARY KEY (run_id, event_id)
        );

        CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            source_ip TEXT NOT NULL,
            action TEXT NOT NULL,
            details TEXT NOT NULL
        );
    """)


def audit(source, action, details):

    with sqlite3.connect(DB) as connection:

        connection.execute("""
            INSERT INTO audit
            (timestamp, source_ip, action, details)
            VALUES (?, ?, ?, ?)
        """, (
            now(),
            source,
            action,
            details
        ))


# Validation des donnees recues

def validate(payload):

    if not isinstance(payload, dict):
        raise ValueError("Format JSON invalide")

    if set(payload) != {"run_id", "scenario", "events"}:
        raise ValueError("Structure du lot invalide")

    run_id = payload["run_id"]
    scenario = payload["scenario"]
    events = payload["events"]

    if not isinstance(run_id, str):
        raise ValueError("Run ID invalide")

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", run_id):
        raise ValueError("Run ID invalide")

    if not isinstance(scenario, str):
        raise ValueError("Scenario invalide")

    if scenario not in {"S01", "S02"}:
        raise ValueError("Scenario inconnu")

    if not isinstance(events, list):
        raise ValueError("Liste invalide")

    if not 1 <= len(events) <= MAX_EVENTS:
        raise ValueError("Taille du lot invalide")

    ids = set()

    for event in events:

        if not isinstance(event, dict):
            raise ValueError("Evenement invalide")

        if set(event) != EXPECTED:
            raise ValueError("Champs invalides")

        event_id = event["event_id"]

        if not isinstance(event_id, str):
            raise ValueError("Identifiant invalide")

        if not re.fullmatch(
            r"[A-Za-z0-9_-]{1,80}",
            event_id
        ):
            raise ValueError("Identifiant invalide")

        if event_id in ids:
            raise ValueError("Doublon dans le lot")

        ids.add(event_id)

        try:

            timestamp = datetime.fromisoformat(
                event["timestamp"]
            )

            if timestamp.tzinfo is None:
                raise ValueError()

        except (ValueError, TypeError):
            raise ValueError("Timestamp invalide")

        duration = event["duration_s"]

        if type(duration) not in (int, float):
            raise ValueError("Duree invalide")

        if not 0 <= duration <= 1000000000:
            raise ValueError("Duree invalide")

        for name in FEATURES[1:-1]:

            value = event[name]

            if type(value) is not int:
                raise ValueError("Compteur invalide")

            if not 0 <= value <= 1000000000:
                raise ValueError("Compteur invalide")

        if event["connections"] < 1:
            raise ValueError("Connexions invalides")

        if event["packets"] < event["connections"]:
            raise ValueError("Paquets invalides")

        if event["protocol"] not in [
            "tcp", "udp", "icmp"
        ]:
            raise ValueError("Protocole invalide")

    return run_id, scenario, events


# Detection et stockage

def process(run_id, scenario, events):

    frame = pd.DataFrame(
        events,
        columns=FEATURES
    )

    predictions = MODEL.predict(frame)

    scores = MODEL.predict_proba(
        frame
    )[:, POSITIVE_INDEX]

    inserted = 0
    duplicates = 0
    alerts = 0

    with sqlite3.connect(DB) as connection:

        for event, prediction, score in zip(
            events,
            predictions,
            scores
        ):

            content = json.dumps(
                event,
                sort_keys=True,
                separators=(",", ":")
            )

            existing = connection.execute("""
                SELECT scenario, payload_json
                FROM events
                WHERE run_id = ? AND event_id = ?
            """, (
                run_id,
                event["event_id"]
            )).fetchone()

            if existing:

                if existing != (scenario, content):
                    raise ValueError(
                        "Retransmission conflictuelle"
                    )

                duplicates += 1
                continue

            prediction = int(prediction)
            score = float(score)

            if prediction == 1:

                priority = (
                    "high" if score >= 0.8
                    else "medium"
                )

                status = "pending"
                alerts += 1

            else:

                priority = "normal"
                status = "normal"

            connection.execute("""
                INSERT INTO events
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id,
                event["event_id"],
                scenario,
                event["timestamp"],
                now(),
                content,
                prediction,
                score,
                priority,
                status
            ))

            inserted += 1

    return {
        "run_id": run_id,
        "scenario": scenario,
        "received": len(events),
        "inserted": inserted,
        "duplicates": duplicates,
        "new_alerts": alerts
    }


# Serveur HTTP

class Collector(BaseHTTPRequestHandler):

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def reply(self, status, data):

        body = json.dumps(data).encode()

        self.send_response(status)

        self.send_header(
            "Content-Type",
            "application/json"
        )

        self.send_header(
            "Content-Length",
            str(len(body))
        )

        self.end_headers()
        self.wfile.write(body)

    def reject(self, status, message):

        audit(
            self.client_address[0],
            "rejected",
            message
        )

        self.reply(status, {
            "error": message
        })

    def do_GET(self):

        if self.path == "/health":

            self.reply(200, {
                "status": "online",
                "model": "random_forest"
            })

        else:

            self.reply(404, {
                "error": "Not found"
            })

    def do_POST(self):

        if self.path != "/ingest":

            self.reject(404, "Endpoint inconnu")
            return

        if self.client_address[0] != AUTHORIZED_IP:

            self.reject(403, "Source non autorisee")
            return

        auth = self.headers.get("Authorization", "")

        if not hmac.compare_digest(
            auth,
            "Bearer " + TOKEN
        ):

            self.reject(401, "Authentification refusee")
            return

        if self.headers.get_content_type() != "application/json":

            self.reject(400, "Content-Type invalide")
            return

        try:

            length = int(
                self.headers.get("Content-Length", "0")
            )

            if not 1 <= length <= MAX_BODY:

                self.reject(413, "Taille invalide")
                return

            body = self.rfile.read(length)

            payload = json.loads(body)

            run_id, scenario, events = validate(payload)

            result = process(
                run_id,
                scenario,
                events
            )

            audit(
                self.client_address[0],
                "ingest",
                json.dumps(result)
            )

            self.reply(200, result)

            print(result, flush=True)

        except ValueError as error:

            self.reject(400, str(error))

        except Exception:

            self.reject(500, "Erreur interne")


print(f"Collecteur SOC actif : {HOST}:{PORT}")
print(f"Source autorisee : {AUTHORIZED_IP}")
print(f"Base SQLite : {DB}")

HTTPServer(
    (HOST, PORT),
    Collector
).serve_forever()
