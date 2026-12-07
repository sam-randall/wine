import os
from pathlib import Path
from flask import Flask, jsonify, render_template, request
from dotenv import load_dotenv
from winery_eval_agent import answer_query

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')
app = Flask(__name__)
DB_PATH = os.getenv('WINERY_DB_PATH', str(BASE_DIR / 'winery_demo.sqlite'))
MODEL = os.getenv('WINERY_MODEL', 'gpt-5.1')

EXAMPLE_QUERIES = [
    'Tell me who are the club members today, and if, yes or no, they have order to pick up.',
    'How many people reserved outside today - how many tables should I prepare',
    'What complimentary glasses of wine can I pour today?',
    'I would like to turn Mr Smith into a wine club member - based on his purchase history, can you give me 3 arguments to convince him',
    'How long do we age our Cabernet Sauvignon? What’s the % of new oak vs old oak?',
    'Mr Girard had a question on malolactic fermentation : what is it ?',
]


def respond_to_user_query(user_query: str, workspace_id: str) -> dict:
    """Return the answer and the actual tool execution trace for the UI."""
    result = answer_query(
        question=user_query,
        workspace_id=workspace_id,
        db_path=DB_PATH,
        model=MODEL,
        allow_writes=True,
    )
    return {
        'answer': result.get('answer') if result.get('success') else f"Unable to answer: {result.get('error', 'Unknown error')}",
        'success': result.get('success', False),
        'trace': result.get('trace', []),
        'sql_queries': result.get('sql_queries', []),
        'tool_calls': result.get('tool_calls', 0),
    }


@app.get('/')
def index():
    return render_template('index.html', examples=EXAMPLE_QUERIES)


@app.post('/api/chat')
def chat():
    payload = request.get_json(silent=True) or {}
    message = payload.get('message', '')

    workspace_id = payload.get('workspace_id', 'default_workspace')
    if not isinstance(message, str) or not message.strip():
        return jsonify({'error': 'Please enter a message.'}), 400
    if len(message) > 10000:
        return jsonify({'error': 'Message is too long.'}), 400
    try:
        return jsonify(respond_to_user_query(message.strip(), workspace_id=workspace_id))
    except Exception as exc:
        app.logger.exception('Chat request failed')
        return jsonify({'error': f'Agent error: {exc}'}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5001)), debug=False)
