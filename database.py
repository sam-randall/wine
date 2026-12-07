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


class CustomerDatabase:
    def __init__(self, db_path: str = "/var/data/customers.db"):
        self.db_path = db_path

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS logged_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL,
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    information TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_first_name
                    ON logged_events (workspace_id, first_name);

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
                  AND (first_name = ? OR last_name = ?)
                ORDER BY id
            """, (workspace_id, first_name, last_name)).fetchall()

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

    def get(self, wine_name: str) -> str:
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

