from pathlib import Path
import argparse
import csv
import json
from http.client import HTTPConnection

ROOT = Path(__file__).resolve().parent.parent

TOKEN = (
    ROOT / "config" / "collector.token"
).read_text().strip()

HOST = "192.168.56.20"
PORT = 18081

def load_events(scenario):

    file = (
        ROOT / "scenarios" /
        f"{scenario}_observations.csv"
    )

    events = []

    with file.open() as stream:

        for row in csv.DictReader(stream):

            row["duration_s"] = float(
                row["duration_s"]
            )

            for column in [
                "src_bytes",
                "dst_bytes",
                "failed_logins",
                "connections",
                "packets"
            ]:

                row[column] = int(row[column])

            events.append(row)

    return events


def send(payload, authenticated=True):

    headers = {
        "Content-Type": "application/json"
    }

    if authenticated:

        headers["Authorization"] = "Bearer " + TOKEN

    connection = HTTPConnection(
        HOST,
        PORT,
        timeout=10,
        source_address=("192.168.56.2", 0)
    )

    try:

        connection.request(
            "POST",
            "/ingest",
            body=json.dumps(payload),
            headers=headers
        )

        response = connection.getresponse()

        body = json.loads(response.read())

        print("HTTP :", response.status)
        print(json.dumps(body, indent=2))

        return response.status

    finally:

        connection.close()


parser = argparse.ArgumentParser()

parser.add_argument(
    "--run-id",
    default="lab-run-001"
)

parser.add_argument(
    "--check-rejections",
    action="store_true"
)

args = parser.parse_args()

if args.check_rejections:

    event = load_events("S01")[0]

    payload = {
        "run_id": "validation-check",
        "scenario": "S01",
        "events": [event]
    }

    print("=== TEST SANS JETON ===")

    if send(payload, authenticated=False) != 401:
        raise RuntimeError("Test inattendu")

    event["protocol"] = "invalid"

    print("\n=== TEST DONNEES INVALIDES ===")

    if send(payload) != 400:
        raise RuntimeError("Test inattendu")

else:

    for scenario in ["S01", "S02"]:

        print(f"\n=== REPLAY {scenario} ===")

        payload = {
            "run_id": args.run_id,
            "scenario": scenario,
            "events": load_events(scenario)
        }

        if send(payload) != 200:
            raise RuntimeError("Envoi echoue")
