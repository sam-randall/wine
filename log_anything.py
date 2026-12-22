

from openai import OpenAI
import os
from dotenv import load_dotenv
from pathlib import Path
from enum import Enum
from pydantic import BaseModel
from fastapi.responses import HTMLResponse
from typing import List

from fastapi import FastAPI
from pydantic import BaseModel
from db_classes import FactDB, ProfileDB, ProfileFactRelationshipDB
from datetime import datetime
from typing import Union
import pandas as pd
from sqlmodel import SQLModel, create_engine

# Initialize FastAPI
app = FastAPI(
    title="My POST API",
    description="A simple API running on Uvicorn",
    version="1.0.0"
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')

class FactKey(Enum):
    WinePreferences = "WinePreferences"
    Address = "Address"
    Email = "Email"

class ProfileAssociatedFact(BaseModel):
    key: Union[str, FactKey]
    value: str


class Profile(BaseModel):
    first_name: str
    last_name: str
    title: str

class Relation(BaseModel):
    relation_type: str
    profile_src: Profile  
    profile_dest: Profile 


class ProfileFactRelationship(BaseModel):
    profile: Profile
    fact: ProfileAssociatedFact
    reference_text: str

class FactStore(BaseModel):
    profile_fact_relationships: List[ProfileFactRelationship] = []
    relationships: List[Relation] = []

def extract(text, available_profiles) -> FactStore:
    client = OpenAI(api_key=os.environ.get('OPENAI_API_KEY'))

    keys_guidelines = """
    Only use the "Address" key in ProfileAssociatedFact if what is provided is a **current** address. Otherwise use another field to represent that information. Do not leave out that information.
    """

    prompt = f"""
    Your job is to extract structured information from unstructured text (specifically identify facts about different people). Parse the user query into facts about different people.
    Extract facts about people. Each fact should be represented as a key-value pair. 
    {keys_guidelines}
    Only include information that is explicitly stated in the text. Include all of the information that is in the text. Do not infer or assume any information that is not present in the text.
    """

    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": text}
    ]
    response = client.responses.parse(
        model=os.environ.get("OPENAI_MODEL"),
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

class CSVFile:
    def __init__(self, filename):
        self.filename = filename

    def upload_to_google_sheets(self, address):
        pass

from sqlmodel import Session, select


class GraphDatabase:

    def __init__(self, database_url="sqlite:////var/data/graph.db", with_empty_database: bool = True):
        Path("/var/data").mkdir(parents=True, exist_ok=True)


        db_path = Path("/var/data/graph.db")

        db_path.parent.mkdir(parents=True, exist_ok=True)

        # Delete existing database

        if with_empty_database:
            if db_path.exists():
                db_path.unlink()

        self.engine = create_engine(
            database_url,
            echo=False,
            connect_args={"check_same_thread": False}
        )

        SQLModel.metadata.create_all(self.engine)

    @property
    def profile_fact_relationships(self):
        with Session(self.engine) as session:
            records = session.exec(
                select(ProfileFactRelationshipDB)
            ).all()

            return [
                ProfileFactRelationship(
                    profile=Profile(
                        first_name=record.profile_first_name,
                        last_name=record.profile_last_name,
                        title=record.profile_title
                    ),
                    fact=ProfileAssociatedFact(
                        key=record.fact_key,
                        value=record.fact_value
                    ),
                    reference_text=record.reference_text
                )
                for record in records
            ]

    def add_profile(self, profile: Profile):
        with Session(self.engine) as session:
            db_profile = ProfileDB(**profile.model_dump())

            session.add(db_profile)
            session.commit()
            session.refresh(db_profile)

            return db_profile

    def add_fact(self, fact: ProfileAssociatedFact):
        with Session(self.engine) as session:
            db_fact = FactDB(
                key=str(fact.key),
                value=fact.value
            )

            session.add(db_fact)
            session.commit()
            session.refresh(db_fact)

            return db_fact
    def add_profile_fact_relationship(
        self,
        relationship: ProfileFactRelationship
    ):
        with Session(self.engine) as session:

            db_relationship = ProfileFactRelationshipDB(
                profile_first_name=relationship.profile.first_name,
                profile_last_name=relationship.profile.last_name,
                profile_title=relationship.profile.title,
                fact_key=str(relationship.fact.key),
                fact_value=relationship.fact.value,
                reference_text=relationship.reference_text
            )

            session.add(db_relationship)
            session.commit()
            session.refresh(db_relationship)

            return db_relationship

    def ingest(self, text, available_profiles):
        response = extract(text, available_profiles)
        for profile in response.profile_fact_relationships:
            self.add_profile(profile.profile)
            self.add_fact(profile.fact)
            self.add_profile_fact_relationship(profile)

        for relationship in response.relationships:
            self.add_relationship(relationship)

        return response

    def add_relationship(self, r):
        pass

    def get_profiles(self) -> list[tuple[str, str]]:
        with Session(self.engine) as session:
            db_relationships = session.exec(
                select(ProfileFactRelationshipDB)
            ).all()

            return [
                (relationship.profile_first_name, relationship.profile_last_name)
                for relationship in db_relationships
            ] 

    def get_all_facts(self):
        return self.facts

    def export_profile_fact_relationships(self, filename):
        response = self.profile_fact_relationships
    
        rows = []
        for profile in response:
            d = {
                "first_name": profile.profile.first_name,
                "last_name": profile.profile.last_name,
                "reference_text": profile.reference_text
            }
    
            if profile.fact.key == FactKey.Address.value:
                d["address"] = profile.fact.value
            elif profile.fact.key == FactKey.Email.value:
                d['email'] = profile.fact.value
            elif profile.fact.key == FactKey.WinePreferences.value:
                d['Wine Preferences'] = profile.fact.value
            else:
                d['other_information'] = {profile.fact.key: profile.fact.value}
    
            rows.append(d)
    
        df = pd.DataFrame(rows)

        df.to_csv(filename)
        print(df)

        return CSVFile(filename)



from fastapi import UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
import pandas as pd
import os
import tempfile

@app.post("/ingest-csv")
async def ingest_csv(file: UploadFile = File(...)):

    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a CSV file."
        )

    try:
        # Read uploaded CSV
        df = pd.read_csv(file.file)

        if "text" not in df.columns:
            raise HTTPException(
                status_code=400,
                detail="CSV must contain a 'text' column."
            )

        # Create a fresh graph database
        gd = GraphDatabase()

        # Ingest every text entry
        texts = df["text"].dropna().astype(str).tolist()

        for i, text in enumerate(texts):
            if text.strip():
                print(f"Ingesting {i + 1}/{len(texts)}")
                gd.ingest(text, {})

        # Create temporary output CSV
        temp = tempfile.NamedTemporaryFile(
            suffix=".csv",
            delete=False
        )
        output_path = temp.name
        temp.close()

        # Export accumulated facts and relationships
        gd.export_profile_fact_relationships(output_path)

        # Return downloadable CSV and clean up afterward
        return FileResponse(
            path=output_path,
            filename="ingested_profiles.csv",
            media_type="text/csv",
            background=BackgroundTask(
                lambda: os.unlink(output_path)
            )
        )

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"CSV ingestion failed: {str(e)}"
        )

    finally:
        await file.close()


@app.get("/", response_class=HTMLResponse)
async def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>CSV Profile Ingestion</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {
                font-family: Arial, sans-serif;
                background: #f4f6f9;
                display: flex;
                justify-content: center;
                align-items: center;
                min-height: 100vh;
                margin: 0;
            }

            .container {
                background: white;
                padding: 40px;
                border-radius: 12px;
                box-shadow: 0 4px 20px rgba(0,0,0,0.08);
                width: 90%;
                max-width: 450px;
                text-align: center;
            }

            h2 { margin-top: 0; }

            input[type="file"] {
                margin: 25px 0;
                width: 100%;
            }

            button {
                background: #2563eb;
                color: white;
                border: none;
                padding: 12px 25px;
                border-radius: 6px;
                cursor: pointer;
                font-size: 16px;
                width: 100%;
            }

            button:disabled {
                background: #94a3b8;
                cursor: not-allowed;
            }

            #status {
                margin-top: 20px;
                font-size: 14px;
            }
        </style>
    </head>

    <body>
        <div class="container">
            <h2>Profile CSV Ingestion</h2>
            <p>Upload a CSV file to extract and process profile information.</p>

            <form id="uploadForm">
                <input
                    type="file"
                    id="csvFile"
                    accept=".csv,text/csv"
                    required
                />

                <button type="submit" id="submitButton">
                    Upload and Process CSV
                </button>
            </form>

            <div id="status"></div>
        </div>

        <script>
            const form = document.getElementById("uploadForm");
            const fileInput = document.getElementById("csvFile");
            const button = document.getElementById("submitButton");
            const status = document.getElementById("status");

            form.addEventListener("submit", async (event) => {
                event.preventDefault();

                const file = fileInput.files[0];

                if (!file) {
                    status.textContent = "Please select a CSV file.";
                    return;
                }

                const formData = new FormData();
                formData.append("file", file);

                button.disabled = true;
                button.textContent = "Processing...";
                status.textContent = "Uploading and processing your CSV...";

                try {
                    const response = await fetch("/ingest-csv", {
                        method: "POST",
                        body: formData
                    });

                    if (!response.ok) {
                        const error = await response.text();
                        throw new Error(error || "CSV processing failed.");
                    }

                    const blob = await response.blob();

                    const disposition = response.headers.get(
                        "Content-Disposition"
                    );

                    let filename = "processed_profiles.csv";

                    if (disposition) {
                        const match = disposition.match(
                            /filename="?([^";]+)"?/i
                        );

                        if (match) filename = match[1];
                    }

                    const url = window.URL.createObjectURL(blob);
                    const link = document.createElement("a");

                    link.href = url;
                    link.download = filename;

                    document.body.appendChild(link);
                    link.click();
                    link.remove();

                    window.URL.revokeObjectURL(url);

                    status.textContent = "Success! Your CSV has been downloaded.";

                } catch (error) {
                    status.textContent = "Error: " + error.message;
                } finally {
                    button.disabled = false;
                    button.textContent = "Upload and Process CSV";
                }
            });
        </script>
    </body>
    </html>
    """

class IngestInput(BaseModel):
    text: str

gd = GraphDatabase()

@app.post("/ingest")
async def ingest(data: IngestInput):
    profiles = gd.get_profiles()
    resp = gd.ingest(data.text, available_profiles = profiles)
    return {
        "status": "success",
        "text": data.text,
        "timestamp": datetime.now().isoformat(),
        "response": resp
    }

@app.get("/get-graph")
async def get_graph():
    return {
        "profiles": gd.profiles,
        "facts": gd.facts,
        "relationships": gd.relationships,
        "profile_fact_relationships": gd.profile_fact_relationships
    }





from collections import defaultdict
from html import escape
import json


def generate_profile_html(profile_fact_relationships):
    """
    Generate a standalone HTML visualization from a list of
    ProfileFactRelationship objects.

    Expected schema:
        relationship.profile.first_name
        relationship.profile.last_name
        relationship.profile.identifier
        relationship.profile.title
        relationship.fact.key
        relationship.fact.value
    """

    profiles = defaultdict(lambda: {
        "profile": None,
        "facts": []
    })

    for relationship in profile_fact_relationships:
        profile = relationship.profile
        fact = relationship.fact

        profile_key = (
            getattr(profile, "identifier", None)
            or f"{profile.first_name} {profile.last_name}"
        )

        profiles[profile_key]["profile"] = profile
        profiles[profile_key]["facts"].append({
            "key": fact.key,
            "value": fact.value
        })

    colors = [
        "#6366f1", "#0891b2", "#059669",
        "#d97706", "#db2777", "#7c3aed"
    ]

    cards = []

    for index, (identifier, data) in enumerate(profiles.items()):
        profile = data["profile"]
        facts = data["facts"]

        first_name = getattr(profile, "first_name", "") or ""
        last_name = getattr(profile, "last_name", "") or ""
        title = getattr(profile, "title", "") or ""

        name = f"{first_name} {last_name}".strip() or identifier
        color = colors[index % len(colors)]

        fact_html = "".join(
            f"""
            <div class="fact">
                <div class="fact-key">{escape(str(f['key']))}</div>
                <div class="fact-value">{escape(str(f['value']))}</div>
            </div>
            """
            for f in facts
        )

        cards.append(f"""
        <article class="profile-card"
                 style="--accent: {color}"
                 data-search="{escape(
                     (name + ' ' + str(identifier) + ' ' +
                      ' '.join(str(f['key']) + ' ' + str(f['value'])
                               for f in facts)).lower(),
                     quote=True
                 )}">

            <div class="profile-header">
                <div class="avatar">
                    {escape(first_name[:1].upper() or "?")}
                </div>
                <div>
                    <h2>{escape(name)}</h2>
                    <div class="identifier">
                        {escape(str(identifier))}
                    </div>
                    {f'<div class="title">{escape(title)}</div>' if title else ''}
                </div>
            </div>

            <div class="facts-heading">
                ASSOCIATED FACTS
                <span>{len(facts)}</span>
            </div>

            <div class="facts">
                {fact_html}
            </div>

        </article>
        """)

    cards_html = "\n".join(cards)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">

<title>Profile Facts Visualization</title>

<style>
* {{
    box-sizing: border-box;
}}

body {{
    margin: 0;
    padding: 40px 24px;
    background: #f4f6fb;
    color: #1e293b;
    font-family: Inter, -apple-system, BlinkMacSystemFont,
                 "Segoe UI", sans-serif;
}}

.container {{
    max-width: 1100px;
    margin: auto;
}}

h1 {{
    font-size: 30px;
    margin-bottom: 8px;
    letter-spacing: -0.8px;
}}

.subtitle {{
    color: #64748b;
    margin-bottom: 30px;
}}

.toolbar {{
    display: flex;
    gap: 12px;
    margin-bottom: 25px;
    align-items: center;
}}

input {{
    flex: 1;
    padding: 13px 16px;
    border: 1px solid #dbe2ed;
    border-radius: 10px;
    font-size: 14px;
    outline: none;
    background: white;
}}

input:focus {{
    border-color: #6366f1;
}}

.stats {{
    color: #64748b;
    font-size: 13px;
    white-space: nowrap;
}}

.profiles {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 22px;
}}

.profile-card {{
    background: white;
    border: 1px solid #e5eaf2;
    border-radius: 16px;
    padding: 24px;
    box-shadow: 0 4px 15px rgba(15, 23, 42, 0.035);
    border-top: 4px solid var(--accent);
    transition: transform 0.2s, box-shadow 0.2s;
}}

.profile-card:hover {{
    transform: translateY(-3px);
    box-shadow: 0 10px 25px rgba(15, 23, 42, 0.08);
}}

.profile-header {{
    display: flex;
    align-items: center;
    gap: 14px;
    margin-bottom: 25px;
}}

.avatar {{
    width: 50px;
    height: 50px;
    border-radius: 14px;
    background: color-mix(in srgb, var(--accent) 13%, white);
    color: var(--accent);
    display: flex;
    justify-content: center;
    align-items: center;
    font-size: 22px;
    font-weight: 700;
}}

h2 {{
    margin: 0 0 5px;
    font-size: 19px;
}}

.identifier {{
    color: #94a3b8;
    font-size: 12px;
}}

.title {{
    color: #64748b;
    font-size: 12px;
    margin-top: 4px;
}}

.facts-heading {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    color: #94a3b8;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    margin-bottom: 12px;
}}

.facts-heading span {{
    background: #f1f5f9;
    padding: 4px 9px;
    border-radius: 20px;
    color: #475569;
}}

.fact {{
    padding: 13px 0;
    border-top: 1px solid #f1f5f9;
}}

.fact-key {{
    color: #64748b;
    font-size: 12px;
    margin-bottom: 5px;
}}

.fact-value {{
    font-size: 14px;
    font-weight: 600;
    color: #1e293b;
    overflow-wrap: anywhere;
}}

.empty {{
    display: none;
    text-align: center;
    padding: 50px;
    color: #94a3b8;
}}

@media(max-width: 600px) {{
    body {{
        padding: 25px 15px;
    }}

    .toolbar {{
        flex-direction: column;
        align-items: stretch;
    }}
}}
</style>
</head>

<body>
<div class="container">

    <h1>Profile Intelligence</h1>
    <div class="subtitle">
        People, preferences and relationship-associated facts
    </div>

    <div class="toolbar">
        <input
            type="search"
            id="search"
            placeholder="Search profiles, facts or values..."
        >
        <div class="stats">
            {len(profiles)} profiles ·
            {sum(len(p["facts"]) for p in profiles.values())} facts
        </div>
    </div>

    <div class="profiles" id="profiles">
        {cards_html}
    </div>

    <div class="empty" id="empty">
        No matching profiles found.
    </div>

</div>

<script>
const search = document.getElementById("search");
const cards = document.querySelectorAll(".profile-card");
const empty = document.getElementById("empty");

search.addEventListener("input", () => {{
    const query = search.value.toLowerCase().trim();
    let visible = 0;

    cards.forEach(card => {{
        const matches = card.dataset.search.includes(query);
        card.style.display = matches ? "" : "none";
        if (matches) visible++;
    }});

    empty.style.display = visible ? "none" : "block";
}});
</script>

</body>
</html>
"""





def main():
    text = "Mr Randall preferes white wine to red. Sam Radall lives in Menlo Park. He was born in 1997. He has visited the winery 3 times and has purchased Chardonnay and Sauvignon Blanc. He usually goes to wineries with his wife and family. He likes to go to wineries about once a month. His, brother Avi, preferes red."


    texts = [
        "Sam Randall likes red wine.",
        "Isabelle likes Cabernet Sauvignon.",
        "Isabelle lives in Menlo Park.",
        "Sam lived in Menlo Park for 6 years. He now lives in Minnesota.",
        "Sam's birthyear is 1997"
    ]
    gd = GraphDatabase()

    for t in texts:
        gd.ingest(t)

    response = gd.export_profile_fact_relationships("test.csv")

    # Generate HTML
    html = generate_profile_html(gd.profile_fact_relationships)

    # Save to file
    with open("profile_visualization.html", "w", encoding="utf-8") as f:
        f.write(html)

    print("Generated profile_visualization.html")

if __name__ == "__main__":
    main()
