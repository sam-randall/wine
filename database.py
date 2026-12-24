
from __future__ import annotations

import csv
import os
from datetime import datetime
from io import StringIO
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import JSON, event
from sqlmodel import (
    Field,
    Relationship,
    Session,
    SQLModel,
    create_engine,
    select,
)


# ---------------------------------------------------------------------
# Database models
# ---------------------------------------------------------------------


class Workspace(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

    company_name: str
    password_hash: str
    information: dict[str, Any] = Field(
        default_factory=dict,
        sa_type=JSON,
    )

    guests: list[Guest] = Relationship(
        back_populates="workspace",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )

    events: list[LoggedEvent] = Relationship(
        back_populates="workspace",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )

    messages: list[Message] = Relationship(
        back_populates="workspace",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class Guest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

    name: str
    title: Optional[str] = None
    email: Optional[str] = None

    birthday: Optional[datetime] = None
    wine_profile: Optional[dict[str, Any]] = Field(
        default=None,
        sa_type=JSON,
    )

    workspace_id: int = Field(
        foreign_key="workspace.id",
        index=True,
    )

    workspace: Optional[Workspace] = Relationship(
        back_populates="guests",
    )

    events: list[LoggedEvent] = Relationship(
        back_populates="guest",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class LoggedEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

    timestamp: datetime = Field(default_factory=datetime.utcnow)

    workspace_id: int = Field(
        foreign_key="workspace.id",
        index=True,
    )

    guest_id: int = Field(
        foreign_key="guest.id",
        index=True,
    )

    information: dict[str, Any] = Field(
        default_factory=dict,
        sa_type=JSON,
    )

    workspace: Optional[Workspace] = Relationship(
        back_populates="events",
    )

    guest: Optional[Guest] = Relationship(
        back_populates="events",
    )


class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

    timestamp: datetime = Field(default_factory=datetime.utcnow)

    workspace_id: int = Field(
        foreign_key="workspace.id",
        index=True,
    )

    message: str
    role: str

    workspace: Optional[Workspace] = Relationship(
        back_populates="messages",
    )


# ---------------------------------------------------------------------
# Database interface
# ---------------------------------------------------------------------


class Database:
    def __init__(
        self,
        database_url: str = "sqlite:///database.db",
    ):
        self.database_url = database_url

        # Ensure the parent directory exists for SQLite databases.
        if database_url.startswith("sqlite:///"):
            database_path = database_url.replace(
                "sqlite:///",
                "",
                1,
            )

            if database_path != ":memory:":
                Path(database_path).expanduser().resolve().parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

        connect_args = (
            {"check_same_thread": False}
            if database_url.startswith("sqlite")
            else {}
        )

        self.engine = create_engine(
            database_url,
            echo=False,
            connect_args=connect_args,
        )

        # Enable foreign-key enforcement in SQLite.
        if database_url.startswith("sqlite"):

            @event.listens_for(self.engine, "connect")
            def enable_sqlite_foreign_keys(
                dbapi_connection,
                connection_record,
            ):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        SQLModel.metadata.create_all(self.engine)

    # -----------------------------------------------------------------
    # Session helper
    # -----------------------------------------------------------------

    def get_session(self) -> Session:
        return Session(self.engine)

    # -----------------------------------------------------------------
    # Workspace methods
    # -----------------------------------------------------------------

    def create_workspace(
        self,
        company_name: str,
        password_hash: str,
        information: Optional[dict[str, Any]] = None,
    ) -> Workspace:
        workspace = Workspace(
            company_name=company_name,
            password_hash=password_hash,
            information=information or {},
        )

        with self.get_session() as session:
            session.add(workspace)
            session.commit()
            session.refresh(workspace)
            session.expunge(workspace)

        return workspace

    def get_workspace(
        self,
        workspace_id: int,
    ) -> Optional[Workspace]:
        with self.get_session() as session:
            workspace = session.get(Workspace, workspace_id)

            if workspace is not None:
                session.expunge(workspace)

            return workspace

    def get_workspace_by_company(
        self,
        company_name: str,
    ) -> Optional[Workspace]:
        with self.get_session() as session:
            statement = select(Workspace).where(
                Workspace.company_name == company_name
            )

            workspace = session.exec(statement).first()

            if workspace is not None:
                session.expunge(workspace)

            return workspace

    def update_workspace(
        self,
        workspace_id: int,
        **updates,
    ) -> Optional[Workspace]:
        with self.get_session() as session:
            workspace = session.get(Workspace, workspace_id)

            if workspace is None:
                return None

            for key, value in updates.items():
                if key in {
                    "company_name",
                    "password_hash",
                    "information",
                }:
                    setattr(workspace, key, value)

            session.add(workspace)
            session.commit()
            session.refresh(workspace)
            session.expunge(workspace)

            return workspace

    def delete_workspace(
        self,
        workspace_id: int,
    ) -> bool:
        with self.get_session() as session:
            workspace = session.get(Workspace, workspace_id)

            if workspace is None:
                return False

            session.delete(workspace)
            session.commit()

            return True

    def get_workspaces(self):
        return []

    def add_workspace(self, workspace):
        pass

    # -----------------------------------------------------------------
    # Guest methods
    # -----------------------------------------------------------------

    def create_guest(
        self,
        workspace_id: int,
        name: str,
        title: Optional[str] = None,
        email: Optional[str] = None,
        birthday: Optional[datetime] = None,
        wine_profile: Optional[dict[str, Any]] = None,
    ) -> Guest:
        with self.get_session() as session:
            workspace = session.get(Workspace, workspace_id)

            if workspace is None:
                raise ValueError(
                    f"Workspace {workspace_id} does not exist."
                )

            guest = Guest(
                workspace_id=workspace_id,
                name=name,
                title=title,
                email=email,
                birthday=birthday,
                wine_profile=wine_profile,
            )

            session.add(guest)
            session.commit()
            session.refresh(guest)
            session.expunge(guest)

            return guest

    def get_guest(
        self,
        guest_id: int,
    ) -> Optional[Guest]:
        with self.get_session() as session:
            guest = session.get(Guest, guest_id)

            if guest is not None:
                session.expunge(guest)

            return guest

    def get_guests(
        self,
        workspace_id: int,
    ) -> list[Guest]:
        with self.get_session() as session:
            statement = select(Guest).where(
                Guest.workspace_id == workspace_id
            )

            guests = list(session.exec(statement).all())

            for guest in guests:
                session.expunge(guest)

            return guests

    def search_guests(
        self,
        workspace_id: int,
        query: str,
    ) -> list[Guest]:
        search_term = f"%{query}%"

        with self.get_session() as session:
            statement = select(Guest).where(
                Guest.workspace_id == workspace_id,
                (
                    Guest.name.ilike(search_term)
                    | Guest.email.ilike(search_term)
                ),
            )

            guests = list(session.exec(statement).all())

            for guest in guests:
                session.expunge(guest)

            return guests

    def update_guest(
        self,
        guest_id: int,
        **updates,
    ) -> Optional[Guest]:
        allowed_fields = {
            "name",
            "title",
            "email",
            "birthday",
            "wine_profile",
        }

        with self.get_session() as session:
            guest = session.get(Guest, guest_id)

            if guest is None:
                return None

            for key, value in updates.items():
                if key in allowed_fields:
                    setattr(guest, key, value)

            session.add(guest)
            session.commit()
            session.refresh(guest)
            session.expunge(guest)

            return guest

    def delete_guest(
        self,
        guest_id: int,
    ) -> bool:
        with self.get_session() as session:
            guest = session.get(Guest, guest_id)

            if guest is None:
                return False

            session.delete(guest)
            session.commit()

            return True

    # -----------------------------------------------------------------
    # Logged event methods
    # -----------------------------------------------------------------

    def log_event(
        self,
        workspace_id: int,
        guest_id: int,
        information: Optional[dict[str, Any]] = None,
    ) -> LoggedEvent:
        with self.get_session() as session:
            workspace = session.get(Workspace, workspace_id)
            guest = session.get(Guest, guest_id)

            if workspace is None:
                raise ValueError(
                    f"Workspace {workspace_id} does not exist."
                )

            if guest is None:
                raise ValueError(
                    f"Guest {guest_id} does not exist."
                )

            if guest.workspace_id != workspace_id:
                raise ValueError(
                    "Guest does not belong to the specified workspace."
                )

            logged_event = LoggedEvent(
                workspace_id=workspace_id,
                guest_id=guest_id,
                information=information or {},
            )

            session.add(logged_event)
            session.commit()
            session.refresh(logged_event)
            session.expunge(logged_event)

            return logged_event

    def get_event(
        self,
        event_id: int,
    ) -> Optional[LoggedEvent]:
        with self.get_session() as session:
            logged_event = session.get(
                LoggedEvent,
                event_id,
            )

            if logged_event is not None:
                session.expunge(logged_event)

            return logged_event

    def get_events(
        self,
        workspace_id: int,
        guest_id: Optional[int] = None,
    ) -> list[LoggedEvent]:
        with self.get_session() as session:
            statement = select(LoggedEvent).where(
                LoggedEvent.workspace_id == workspace_id
            )

            if guest_id is not None:
                statement = statement.where(
                    LoggedEvent.guest_id == guest_id
                )

            statement = statement.order_by(
                LoggedEvent.timestamp.desc()
            )

            events = list(session.exec(statement).all())

            for logged_event in events:
                session.expunge(logged_event)

            return events

    def search_events(
        self,
        workspace_id: int,
        query: str,
    ) -> list[LoggedEvent]:
        search_term = f"%{query}%"

        with self.get_session() as session:
            statement = select(LoggedEvent).where(
                LoggedEvent.workspace_id == workspace_id,
                LoggedEvent.information.cast(str).ilike(search_term),
            ).order_by(LoggedEvent.timestamp.desc())

            events = list(session.exec(statement).all())

            for logged_event in events:
                session.expunge(logged_event)

            return events

    def delete_event(
        self,
        event_id: int,
    ) -> bool:
        with self.get_session() as session:
            logged_event = session.get(
                LoggedEvent,
                event_id,
            )

            if logged_event is None:
                return False

            session.delete(logged_event)
            session.commit()

            return True

    # -----------------------------------------------------------------
    # CSV export
    # -----------------------------------------------------------------

    def get_csv(
        self,
        workspace_id: int,
        output_path: Optional[str] = None,
    ) -> str:
        with self.get_session() as session:
            statement = (
                select(LoggedEvent, Guest)
                .join(Guest, LoggedEvent.guest_id == Guest.id)
                .where(LoggedEvent.workspace_id == workspace_id)
                .order_by(LoggedEvent.timestamp.asc())
            )

            results = session.exec(statement).all()

            output = StringIO()
            writer = csv.writer(output)

            writer.writerow([
                "event_id",
                "timestamp",
                "workspace_id",
                "guest_id",
                "guest_name",
                "guest_email",
                "information",
            ])

            for logged_event, guest in results:
                writer.writerow([
                    logged_event.id,
                    logged_event.timestamp.isoformat(),
                    logged_event.workspace_id,
                    logged_event.guest_id,
                    guest.name,
                    guest.email,
                    logged_event.information,
                ])

            csv_data = output.getvalue()

        if output_path is not None:
            with open(
                output_path,
                "w",
                newline="",
                encoding="utf-8",
            ) as file:
                file.write(csv_data)

        return csv_data

    # -----------------------------------------------------------------
    # Message methods
    # -----------------------------------------------------------------

    def log_message(
        self,
        workspace_id: int,
        message: str,
        role: str,
    ) -> Message:
        with self.get_session() as session:
            workspace = session.get(Workspace, workspace_id)

            if workspace is None:
                raise ValueError(
                    f"Workspace {workspace_id} does not exist."
                )

            message_record = Message(
                workspace_id=workspace_id,
                message=message,
                role=role,
            )

            session.add(message_record)
            session.commit()
            session.refresh(message_record)
            session.expunge(message_record)

            return message_record

    def get_messages(
        self,
        workspace_id: int,
        limit: Optional[int] = None,
    ) -> list[Message]:
        with self.get_session() as session:
            statement = (
                select(Message)
                .where(Message.workspace_id == workspace_id)
                .order_by(Message.timestamp.asc())
            )

            if limit is not None:
                statement = statement.limit(limit)

            messages = list(session.exec(statement).all())

            for message in messages:
                session.expunge(message)

            return messages

    def delete_messages(
        self,
        workspace_id: int,
    ) -> int:
        with self.get_session() as session:
            statement = select(Message).where(
                Message.workspace_id == workspace_id
            )

            messages = list(session.exec(statement).all())

            for message in messages:
                session.delete(message)

            session.commit()

            return len(messages)

database = Database()
