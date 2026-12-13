from dataclasses import dataclass
from typing import Dict, Optional
from openai import OpenAI

@dataclass
class LoggedEvent:
    workspace_id: str
    first_name: Optional[str]
    last_name: Optional[str]
    json_data: Optional[Dict]

import sqlite3
import json

from contextlib import closing
from typing import Dict, List


class MessagesDatabase:
    def __init__(self, db_path: str = "/var/data/messages.db"):
        self.db_path = db_path

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL,
                    message TEXT NOT NULL,
                    role TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_workspace_id
                    ON messages (workspace_id);
            """)

    def log(self, workspace_id: str, message: str, role: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO messages (workspace_id, message, role)
                    VALUES (?, ?, ?)
                """, (workspace_id, message, role))

    def retrieve(self, workspace_id: str) -> List[str]:
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute("""
                SELECT message, role
                FROM messages
                WHERE workspace_id = ?
                ORDER BY id
            """, (workspace_id,)).fetchall()

        return [{"role": row[1], "content": row[0]} for row in rows]

class CustomerDatabase:
    def __init__(self, db_path: str = "/var/data/customers.db"):
        self.db_path = db_path

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS logged_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL,
                    first_name TEXT,
                    last_name TEXT,
                    information TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_last_name
                    ON logged_events (workspace_id, last_name);
            """)

    def log(
        self,
        workspace_id: str,
        first_name: str,
        last_name: str,
        information: Dict
    ) -> None:

        if information is None:
            information = {}

        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO logged_events (
                        workspace_id,
                        first_name,
                        last_name,
                        information
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    workspace_id,
                    first_name,
                    last_name,
                    json.dumps(information)
                ))

    def get_all_workspaces(self) -> List[str]:
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute("""
                SELECT DISTINCT workspace_id
                FROM logged_events
            """).fetchall()

        return [row[0] for row in rows]

    def add_workspace(self, workspace_id: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO logged_events (
                        workspace_id,
                        first_name,
                        last_name,
                        information
                    )
                    VALUES (?, NULL, NULL, '{}')
                """, (workspace_id,))

    def retrieve(
        self,
        workspace_id: str,
        first_name: str,
        last_name: str
    ) -> List[LoggedEvent]:
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute("""
                SELECT workspace_id, first_name, last_name, information
                FROM logged_events
                WHERE workspace_id = ?
                ORDER BY id
            """, (workspace_id,)).fetchall()

        return [
            LoggedEvent(
                workspace_id,
                first_name,
                last_name,
                json.loads(information)
            )
            for workspace_id, first_name, last_name, information in rows
        ]

class WineDatabase:
    def __init__(self, facts: str):
        self.facts = facts
        self.client = OpenAI()

    def get(self, workspace_id: str, wine_name: str) -> str:
        response = self.client.responses.create(
            model="gpt-4.1",
            instructions=(
                "You are a wine database assistant. "
                "Look up the wine using only the provided facts. "
                "If the facts contain insufficient information, "
                "say so. Do not invent information."
            ),
            input=(
                f"Facts:\n{self.facts}\n\n"
                f"User query:\n{wine_name}"
            ),
            temperature=0
        )

        return response.output_text

