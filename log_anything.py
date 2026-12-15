

from openai import OpenAI
import os
from dotenv import load_dotenv
from pathlib import Path
from pydantic import BaseModel
from typing import Dict, List

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')

class ProfileAssociatedFact(BaseModel):
    key: str
    value: str


class Profile(BaseModel):
    first_name: str
    last_name: str
    identifier: str
    title: str

class Relation(BaseModel):
    relation_type: str
    profile_src_id: Profile  
    profile_dest_id: Profile 


class ProfileFactRelationship(BaseModel):
    profile: Profile
    fact: ProfileAssociatedFact

class FactStore(BaseModel):
    profile_fact_relationships: List[ProfileFactRelationship] = []
    relationships: List[Relation] = []

def extract(text):
    client = OpenAI(api_key=os.environ.get('OPENAI_API_KEY'))
    prompt = f"""
    You are a helpful assistant that extracts structured information from unstructured text. Parse the user query into facts about different people, and include any relationships between the people.
    Extract facts about people. In the text, you might have multiple Profiles and for each profile you might have multiple facts. Each fact should be represented as a key-value pair. 
    Only include information that is explicitly stated in the text. Do not infer or assume any information that is not present in the text.
    """

    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": text}
    ]
    response = client.responses.parse(
        model="gpt-4.1-mini",
        instructions=prompt,
        input=messages,
        text_format=FactStore,
    )

    # Parsed Pydantic objects
    parsed = response.output_parsed
    return parsed

# Core Idea for the product
# Take in user queries and extract relationships between people and facts about them.
# Building a knowledge graph. 
# Tables: Profile, Fact, Relationship, ProfileFactRelationship
# Table


class GraphDatabase:
    def __init__(self):
        self.profiles = []
        self.facts = []
        self.relationships = []
        self.profile_fact_relationships = []

    def add_profile(self, profile: Profile):
        self.profiles.append(profile)

    def add_fact(self, fact: ProfileAssociatedFact):
        self.facts.append(fact)

    def add_relationship(self, relationship: Relation):
        self.relationships.append(relationship)

    def add_profile_fact_relationship(self, profile_fact_relationship: ProfileFactRelationship):
        self.profile_fact_relationships.append(profile_fact_relationship)

def main():
    text = "Mr Randall preferes white wine to red. He was born in 1997. He has visited the winery 3 times and has purchased Chardonnay and Sauvignon Blanc. He usually goes to wineries with his wife and family. He likes to go to wineries about once a month. His, brother Avi, preferes red."
    response = extract(text)

    gd = GraphDatabase()
    for profile in response.profile_fact_relationships:
        gd.add_profile(profile.profile)
        gd.add_fact(profile.fact)
        gd.add_profile_fact_relationship(profile)

    for relationship in response.relationships:
        gd.add_relationship(relationship)

if __name__ == "__main__":
    main()
