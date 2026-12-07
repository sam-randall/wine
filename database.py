from dataclasses import dataclass
from typing import Dict, Optional
from openai import OpenAI

@dataclass
class LoggedEvent:
    workspace_id: str
    first_name: Optional[str]
    last_name: Optional[str]
    json_data: Optional[Dict]

class CustomerDatabase:
    def __init__(self, data):
        self.data = data

    def log(self, workspace_id: str, first_name: str, last_name: str, information: Dict):
        self.data.append(LoggedEvent(workspace_id, first_name, last_name, information))

    def retrieve(self, workspace_id: str, first_name: str, last_name: str) -> Dict:
        events = [event for event in self.data if event.workspace_id == workspace_id and (event.first_name == first_name or event.last_name == last_name)]
        return events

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

