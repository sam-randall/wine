# Winery Flask Chatbot

Copy your existing `winery_eval_agent.py` and `winery_demo.sqlite` into this directory. Create a `.env` file:

```env
OPENAI_API_KEY=your_key_here
WINERY_MODEL=gpt-5.1
```

Install dependencies and run:

```bash
pip install -r requirements.txt
python app.py
```

Visit http://127.0.0.1:5000.

`POST /api/chat` accepts `{"message":"..."}` and returns `{"answer":"...", "trace":[...], "sql_queries":[...], "tool_calls":3, "success":true}`. Each assistant message has an expandable **View SQL & results** section showing the actual SQL, returned rows or write counts, and schema inspection results.

The agent has `allow_writes=True`, so requests can change the SQLite database. Work on a copy for testing. The UI keeps messages locally in the browser only; each API call is a standalone question and does not send prior conversation context.
# wine

Passwords (run this command)

```python -c "from werkzeug.security import generate_password_hash; from getpass import getpass; print(generate_password_hash(getpass('Workspace password: ')))"``
