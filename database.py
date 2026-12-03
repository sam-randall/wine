from dataclasses import dataclass
from typing import Dict, Optional

@dataclass
class LoggedEvent:
    first_name: Optional[str]
    last_name: Optional[str]
    json_data: Optional[Dict]

class CustomerDatabase:
    def __init__(self, data):
        self.data = data

    def log(self, first_name: str, last_name: str, information: Dict):
        self.data.append(LoggedEvent(first_name, last_name, information))

    def retrieve(self, first_name: str, last_name: str) -> Dict:
        events = [event for event in self.data if event.first_name == first_name or event.last_name == last_name]
        return events