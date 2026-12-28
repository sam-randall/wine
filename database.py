from dataclasses import dataclass
from typing import Dict, Optional, Any
from openai import OpenAI
from dataclasses import dataclass
import csv 
import io
from pathlib import Path
from sqlmodel import SQLModel, Field
from sqlalchemy import JSON
import os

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
        self.guest_database = GuestDatabase()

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

    def get_csv(self, workspace_id: str, output_path: str) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            cursor = conn.execute(
                """
                SELECT id, workspace_id, first_name, last_name, information
                FROM logged_events
                WHERE workspace_id = ?
                ORDER BY id ASC
                """,
                (workspace_id,),
            )


            with open(output_path, "w", newline="", encoding="utf-8") as csvfile:
                writer = csv.writer(csvfile)

                writer.writerow([
                    "id",
                    "workspace_id",
                    "first_name",
                    "last_name",
                    "information",
                ])

                output = io.StringIO()
                writer = csv.writer(output)

                writer.writerow([
                    "id",
                    "workspace_id",
                    "first_name",
                    "last_name",
                    "information",
                ])

                writer.writerows(cursor)

                return output.getvalue()


    def log(
        self,
        workspace_id: str,
        first_name: str,
        last_name: str,
        information: Dict
    ) -> None:

        if information is None:
            information = {}

        new_guest = GuestDBModel(
            first_name=first_name,
            last_name=last_name,
            title='',
            email='',
            workspace_id=workspace_id
        )

        self.guest_database.add_guest(new_guest, workspace_id)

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


    def retrieve_by_name(
        self,
        workspace_id: str,
        first_name: str,
        last_name: str
    ) -> List[LoggedEvent]:
        # TODO Implement this.
        with closing(sqlite3.connect(self.db_path)) as conn:
                print(first_name, last_name)
                if first_name is not None and last_name is not None:
                    rows = conn.execute("""
                        SELECT workspace_id, first_name, last_name, information
                        FROM logged_events
                        WHERE workspace_id = ?
                        AND first_name = ?
                        AND last_name = ?
                        ORDER BY id
                    """, (workspace_id, first_name, last_name)).fetchall()
                elif first_name is not None:
                    rows = conn.execute("""
                        SELECT workspace_id, first_name, last_name, information
                        FROM logged_events
                        WHERE workspace_id = ?
                        AND first_name = ?
                        ORDER BY id
                    """, (workspace_id, first_name)).fetchall()

                elif last_name is not None:
                    rows = conn.execute("""
                        SELECT workspace_id, first_name, last_name, information
                        FROM logged_events
                        WHERE workspace_id = ?
                        AND last_name = ?
                        ORDER BY id
                    """, (workspace_id, last_name)).fetchall()

                else:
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

    def retrieve_all(
            self
        ) -> List[LoggedEvent]:
            with closing(sqlite3.connect(self.db_path)) as conn:
                rows = conn.execute("""
                    SELECT workspace_id, first_name, last_name, information
                    FROM logged_events
                    ORDER BY id
                """).fetchall()
    
            return [
                LoggedEvent(
                    workspace_id,
                    first_name,
                    last_name,
                    json.loads(information)
                )
                for workspace_id, first_name, last_name, information in rows
            ]


from typing import Optional
from sqlmodel import SQLModel, Field, Session, create_engine, select


class GuestDBModel(SQLModel, table=True):
    __tablename__ = "guests"

    id: Optional[int] = Field(default=None, primary_key=True)
    first_name: Optional[str]
    last_name: Optional[str]
    title: str
    email: str
    workspace_id: str = Field(index=True)


class GuestDatabase:

    def __init__(self, database_url: str = "sqlite:////var/data/guests.db"):
        self.engine = create_engine(
            database_url,
            echo=False,
            connect_args={"check_same_thread": False}
            if database_url.startswith("sqlite")
            else {}
        )

        db_path = Path('/var/data/guests.db')

        if db_path.exists():
            db_path.unlink()

        SQLModel.metadata.create_all(self.engine)

    def retrieve(self, workspace: str) -> list[GuestDBModel]:
        """Retrieve all guests belonging to a workspace."""

        with Session(self.engine) as session:
            statement = select(GuestDBModel).where(
                GuestDBModel.workspace_id == workspace
            )

            return list(session.exec(statement).all())

    def add_guest(
        self,
        guest: GuestDBModel,
        workspace_id: str
    ) -> GuestDBModel:
        """Add a guest to a workspace."""

        with Session(self.engine) as session:
            # Create a new instance to avoid modifying the input object.
            new_guest = GuestDBModel(
                first_name=guest.first_name,
                last_name=guest.last_name,
                title=guest.title,
                email=guest.email,
                workspace_id=workspace_id
            )

            session.add(new_guest)
            session.commit()
            session.refresh(new_guest)

            return new_guest

    def delete_guest(self, guest_id: int, workspace_id: str) -> bool:
        """Delete a guest belonging to a specific workspace."""

        with Session(self.engine) as session:
            statement = select(GuestDBModel).where(
                GuestDBModel.id == guest_id,
                GuestDBModel.workspace_id == workspace_id
            )

            guest = session.exec(statement).first()

            if guest is None:
                return False

            session.delete(guest)
            session.commit()

            return True



class WineDatabase:
    def __init__(self, facts: str):
        self.facts = facts
        self.client = OpenAI()

    def get(self, workspace_id: str, wine_name: str) -> str:
        response = self.client.responses.create(
            model=os.environ.get("OPENAI_MODEL"),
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

class Workspace(SQLModel, table=True):
    __tablename__ = "workspaces"

    id: str = Field(primary_key=True)
    company_name: str
    email: str
    password_hash: str
    information: Dict[str, Any] = Field(default_factory=dict, sa_type=JSON)

class WorkspaceTable:
    def __init__(
        self,
        database_url: str = "sqlite:////var/data/workspaces.db"
    ):
        self.engine = create_engine(
            database_url,
            echo=False,
            connect_args={"check_same_thread": False}
            if database_url.startswith("sqlite")
            else {}
        )

        SQLModel.metadata.drop_all(
            self.engine,
            tables=[Workspace.__table__]
        )

        SQLModel.metadata.create_all(self.engine)

    def get_all(self):
        with Session(self.engine) as session:
            return list(session.exec(select(Workspace)).all())

    def insert(self, data: Workspace):
        with Session(self.engine) as session:
            session.add(data)
            session.commit()
            session.refresh(data)
            return data

    def get_columns(self):
        return ["company_name", "id", "information"]

    def get_company_name(self, workspace_id: str):
        workspace = self.get_workspace(workspace_id)
        return workspace.company_name if workspace else None

    def get_workspace(self, workspace_id: str):
        with Session(self.engine) as session:
            return session.get(Workspace, workspace_id)

    def update_workspace_password(self, workspace_id: str, new_password: str):
        with Session(self.engine) as session:
            workspace = session.get(Workspace, workspace_id)

            if not workspace:
                return False

            workspace.password_hash = new_password

            session.add(workspace)
            session.commit()

            return True
    

@dataclass
class User:
    workspace_ids: List[str]
    first_name: str
    last_name: str
    display_name: str
    email: str
    birthday: str


@dataclass
class GuestProfile:
    first_name: str
    last_name: str
    title: str
    birthday: str
    wine_preferences: str
    most_recent_purchases: str
    number_of_visits_to_winery: int

class UserTable:
    def __init__(self):
        self.data = []

    def get_rows(self):
        return self.data

    def add_user(self, user: User):
        self.data.append(user)

if __name__ == "__main__":
    wt = WorkspaceTable()
    workspace1 = Workspace("Apple", "apple", {})
    workspace2 = Workspace("Dell", "dell", {})
    wt.insert(workspace1)
    wt.insert(workspace2)
    print(wt.get_all())


    sam_user = User(
        ['apple'], "Sam", "Randall", "Sam Randall", "sam.randall5@gmail.com", "03151997"
    )

    shreya_user = User(
        ['dell'], "Shreya", "Narayan", "Shreya Narayan", "shreyanarayan@gmail.com", "08241999"
    )


    ut = UserTable()
    ut.add_user(sam_user)
    ut.add_user(shreya_user)
    print(ut.get_rows())


    for element in ut.get_rows():
        
        company_names = [wt.get_company_name(workspace_id) for workspace_id in element.workspace_ids]
        print(element, company_names)

