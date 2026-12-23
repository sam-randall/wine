
from openai import OpenAI
import os
def generate_marketing(data):
    client = OpenAI(api_key=os.environ.get('OPENAI_API_KEY'))
    

    prompt = f"""Generate a personalized email in standard format to a guest that just attended a wine tasting room.
    Based on the user's information, provide a wine recommendation and offer a justification.
    """

    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": str(data)}
    ]
    response = client.responses.parse(
        model=os.environ.get("OPENAI_MODEL"),
        instructions=prompt,
        input=messages,
    )

    return response.output_text