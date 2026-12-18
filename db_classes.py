

from typing import Optional
from sqlmodel import SQLModel, Field, Relationship


class ProfileDB(SQLModel, table=True):
    __tablename__ = "profiles"

    id: Optional[int] = Field(default=None, primary_key=True)
    first_name: str
    last_name: str
    title: str


class FactDB(SQLModel, table=True):
    __tablename__ = "facts"

    id: Optional[int] = Field(default=None, primary_key=True)
    key: str
    value: str

class ProfileFactRelationshipDB(SQLModel, table=True):
    __tablename__ = "profile_fact_relationships"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Profile fields
    profile_first_name: str
    profile_last_name: str
    profile_title: str

    # Fact fields
    fact_key: str
    fact_value: str

    # Relationship field
    reference_text: str