from pathlib import Path
from datetime import datetime, timezone
from contextlib import closing

import sqlite3
import argparse
import json
import getpass

ROOT = Path(__file__).resolve().parents[1]

DB = ROOT / "logs" / "soc.sqlite3"


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():

    if not DB.is_file():
        raise RuntimeError("Base SOC introuvable")

    connection = sqlite3.connect(DB, timeout=5)

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


# Initialisation des tables SOAR

def init_db():

    with closing(connect()) as con, con:

        con.executescript("""
            CREATE TABLE IF NOT EXISTS soar_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                playbook TEXT NOT NULL,
                evidence TEXT NOT NULL,
                proposed_action TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                decided_at TEXT,
                decided_by TEXT,
                reason TEXT,
                result TEXT,
                UNIQUE(run_id, event_id),
                FOREIGN KEY(run_id, event_id)
                    REFERENCES events(run_id, event_id)
            );

            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id TEXT PRIMARY KEY,
                action_id INTEGER NOT NULL UNIQUE,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(action_id)
                    REFERENCES soar_actions(id)
            );
        """)


def audit(con, action, details):

    con.execute("""
        INSERT INTO audit
        (timestamp, source_ip, action, details)
        VALUES (?, ?, ?, ?)
    """, (
        now(),
        "127.0.0.1",
        action,
        json.dumps(details)
    ))


# Selection du playbook
# Regle de triage independante de la verite terrain

def select_playbook(payload):

    if payload["failed_logins"] >= 4:

        return (
            "authentication",
            "Examiner les journaux d'authentification "
            "et proposer un ticket simule."
        )

    return (
        "network",
        "Examiner les flux reseau, conserver les "
        "observations et proposer un ticket simule."
    )


# Generation des recommandations

def propose(run_id):

    inserted = 0

    with closing(connect()) as con, con:

        con.execute("BEGIN IMMEDIATE")

        events = con.execute("""
            SELECT *
            FROM events
            WHERE run_id = ?
              AND prediction = 1
              AND status = 'pending'
            ORDER BY scenario, event_id
        """, (run_id,)).fetchall()

        for event in events:

            payload = json.loads(
                event["payload_json"]
            )

            playbook, action = select_playbook(
                payload
            )

            evidence = {
                "failed_logins": payload["failed_logins"],
                "connections": payload["connections"],
                "src_bytes": payload["src_bytes"],
                "dst_bytes": payload["dst_bytes"],
                "model_score": event["score"]
            }

            cursor = con.execute("""
                INSERT OR IGNORE INTO soar_actions (
                    run_id,
                    event_id,
                    playbook,
                    evidence,
                    proposed_action,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                event["run_id"],
                event["event_id"],
                playbook,
                json.dumps(evidence),
                action,
                now()
            ))

            if cursor.rowcount == 1:

                inserted += 1

                audit(
                    con,
                    "soar_proposed",
                    {
                        "run_id": run_id,
                        "event_id": event["event_id"],
                        "playbook": playbook,
                        "action_id": cursor.lastrowid
                    }
                )

    print("Alertes examinees :", len(events))
    print("Nouvelles recommandations :", inserted)


# Liste des recommandations

def list_actions(run_id):

    with closing(connect()) as con:

        rows = con.execute("""
            SELECT
                a.id,
                a.event_id,
                e.scenario,
                e.priority,
                a.playbook,
                a.status
            FROM soar_actions a
            JOIN events e
              ON e.run_id = a.run_id
             AND e.event_id = a.event_id
            WHERE a.run_id = ?
            ORDER BY a.id
        """, (run_id,)).fetchall()

    print("ID | EVENEMENT | SCENARIO | PRIORITE | PLAYBOOK | ETAT")

    for row in rows:

        print(" | ".join(
            str(row[key]) for key in row.keys()
        ))

    print("\nTotal :", len(rows))


# Inspection d'une recommandation

def show(action_id):

    with closing(connect()) as con:

        row = con.execute("""
            SELECT
                a.*,
                e.scenario,
                e.priority,
                e.score
            FROM soar_actions a
            JOIN events e
              ON e.run_id = a.run_id
             AND e.event_id = a.event_id
            WHERE a.id = ?
        """, (action_id,)).fetchone()

    if row is None:
        raise ValueError("Recommandation introuvable")

    print(json.dumps(
        dict(row),
        indent=4,
        ensure_ascii=False
    ))


# Validation humaine

def decide(action_id, decision, reason):

    if decision not in ("approved", "rejected"):
        raise ValueError("Decision invalide")

    reason = reason.strip()

    if not reason:
        raise ValueError("Justification obligatoire")

    actor = getpass.getuser()

    with closing(connect()) as con, con:

        con.execute("BEGIN IMMEDIATE")

        action = con.execute("""
            SELECT *
            FROM soar_actions
            WHERE id = ?
        """, (action_id,)).fetchone()

        if action is None:
            raise ValueError("Action introuvable")

        if action["status"] != "pending":
            raise ValueError("Action deja traitee")

        if decision == "approved":

            ticket_id = f"SIM-{action_id:04d}"

            con.execute("""
                INSERT INTO tickets
                VALUES (?, ?, ?, ?)
            """, (
                ticket_id,
                action_id,
                "open_simulated",
                now()
            ))

            result = (
                f"Ticket {ticket_id} cree. "
                "Notification analyste simulee. "
                "Aucune action systeme executee."
            )

        else:

            result = (
                "Recommandation rejetee. "
                "Aucun ticket cree."
            )

        con.execute("""
            UPDATE soar_actions
            SET status = ?,
                decided_at = ?,
                decided_by = ?,
                reason = ?,
                result = ?
            WHERE id = ?
        """, (
            decision,
            now(),
            actor,
            reason,
            result,
            action_id
        ))

        con.execute("""
            UPDATE events
            SET status = ?
            WHERE run_id = ?
              AND event_id = ?
        """, (
            decision,
            action["run_id"],
            action["event_id"]
        ))

        audit(
            con,
            "soar_" + decision,
            {
                "action_id": action_id,
                "actor": actor,
                "reason": reason,
                "result": result
            }
        )

    print("Decision :", decision)
    print("Analyste :", actor)
    print("Resultat :", result)


# Interface CLI

def main():

    init_db()

    parser = argparse.ArgumentParser()

    sub = parser.add_subparsers(
        dest="command",
        required=True
    )

    for command in ["propose", "list"]:

        command_parser = sub.add_parser(command)

        command_parser.add_argument(
            "--run-id",
            default="lab-run-001"
        )

    show_parser = sub.add_parser("show")
    show_parser.add_argument("id", type=int)

    for command in ["approve", "reject"]:

        command_parser = sub.add_parser(command)

        command_parser.add_argument("id", type=int)

        command_parser.add_argument(
            "--reason",
            required=True
        )

    args = parser.parse_args()

    try:

        if args.command == "propose":
            propose(args.run_id)

        elif args.command == "list":
            list_actions(args.run_id)

        elif args.command == "show":
            show(args.id)

        elif args.command == "approve":
            decide(args.id, "approved", args.reason)

        elif args.command == "reject":
            decide(args.id, "rejected", args.reason)

    except ValueError as error:

        print("Erreur :", error)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
