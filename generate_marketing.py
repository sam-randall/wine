
from openai import OpenAI
import os
def generate_marketing(data):
    client = OpenAI(api_key=os.environ.get('OPENAI_API_KEY'))
    

    prompt = f"""Generate a personalized email in standard format to a guest that just attended a wine tasting room."""

    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": str(data)}
    ]
    response = client.responses.parse(
        model="gpt-4.1-mini",
        instructions=prompt,
        input=messages,
    )

    return response.output_text