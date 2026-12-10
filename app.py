
import os
import json
import hashlib
import hmac
import sqlite3

from pathlib import Path
from datetime import timedelta
from dataclasses import asdict
from database import MessagesDatabase, CustomerDatabase
from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    session,
    redirect,
    url_for,
    abort,
)

from werkzeug.security import check_password_hash
from dotenv import load_dotenv
from winery_eval_agent import answer_query


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')

app = Flask(__name__)


# ==================================================
# AUTHENTICATION CONFIGURATION
# ==================================================

app.config.update(
    SECRET_KEY=os.environ['SECRET_KEY'],
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_REFRESH_EACH_REQUEST=False,
)

# Render Secret File location.
# Falls back to a local file for development.

WORKSPACE_AUTH_PATH = Path(
    os.getenv(
        'WORKSPACE_AUTH_PATH',
        '/etc/secrets/workspace_auth.json'
        if os.getenv('RENDER')
        else str(BASE_DIR / 'workspace_auth.json')
    )
)

with WORKSPACE_AUTH_PATH.open('r', encoding='utf-8') as f:
    WORKSPACE_PASSWORDS = json.load(f)

if not isinstance(WORKSPACE_PASSWORDS, dict) or not all(
    isinstance(key, str) and isinstance(value, str)
    for key, value in WORKSPACE_PASSWORDS.items()
):
    raise ValueError('Invalid workspace authentication configuration.')


# ==================================================
# EXISTING APPLICATION CONFIGURATION
# ==================================================

DB_PATH = os.getenv(
    'WINERY_DB_PATH',
    str(BASE_DIR / 'winery_demo.sqlite')
)

MODEL = os.getenv('WINERY_MODEL', 'gpt-5.1')

EXAMPLE_QUERIES = [
    'Tell me who are the club members today, and if, yes or no, they have order to pick up.',
    'How many people reserved outside today - how many tables should I prepare',
    'What complimentary glasses of wine can I pour today?',
    'I would like to turn Mr Smith into a wine club member - based on his purchase history, can you give me 3 arguments to convince him',
    'How long do we age our Cabernet Sauvignon? What’s the % of new oak vs old oak?',
    'Mr Girard had a question on malolactic fermentation : what is it ?',
]


# ==================================================
# WORKSPACE AUTHENTICATION HELPERS
# ==================================================

def workspace_auth_token(workspace_id: str) -> str:
    """Generate a session authorization token for a workspace."""

    password_hash = WORKSPACE_PASSWORDS[workspace_id]

    return hmac.new(
        app.config['SECRET_KEY'].encode('utf-8'),
        f'{workspace_id}:{password_hash}'.encode('utf-8'),
        hashlib.sha256,
    ).hexdigest()


def is_workspace_authenticated(workspace_id: str) -> bool:
    """Check whether the current session can access a workspace."""

    if not isinstance(workspace_id, str):
        return False

    if workspace_id not in WORKSPACE_PASSWORDS:
        return False

    authorized = session.get('authorized_workspaces', {})
    stored_token = authorized.get(workspace_id)

    if not isinstance(stored_token, str):
        return False

    return hmac.compare_digest(
        stored_token,
        workspace_auth_token(workspace_id)
    )


# ==================================================
# LOGIN ROUTE
# ==================================================

@app.route('/login', methods=['GET', 'POST'])
def login():

    workspace_id = request.args.get(
        'workspace_id',
        'default_workspace'
    )

    # Deny access to unconfigured workspaces.
    if workspace_id not in WORKSPACE_PASSWORDS:
        print("Unauthorized access attempt to workspace:", workspace_id)
        abort(403)

    # Skip login if already authenticated.
    if is_workspace_authenticated(workspace_id):
        return redirect(
            url_for('index', workspace_id=workspace_id)
        )

    if request.method == 'POST':

        password = request.form.get('password', '')

        if check_password_hash(
            WORKSPACE_PASSWORDS[workspace_id],
            password
        ):
            authorized = session.get(
                'authorized_workspaces', {}
            )

            authorized[workspace_id] = workspace_auth_token(
                workspace_id
            )

            session['authorized_workspaces'] = authorized
            session.permanent = True

            return redirect(
                url_for('index', workspace_id=workspace_id)
            )
        print("Failed login attempt for workspace:", workspace_id)
        return render_template(
            'login.html',
            workspace_id=workspace_id,
            error='Incorrect password.'
        ), 401

    return render_template(
        'login.html',
        workspace_id=workspace_id
    )


# ==================================================
# LOGOUT ROUTE
# ==================================================

@app.post('/logout')
def logout():

    session.clear()

    return redirect(
        url_for(
            'login',
            workspace_id=request.args.get(
                'workspace_id',
                'default_workspace'
            )
        )
    )
customer_database = CustomerDatabase()
messages_database = MessagesDatabase()
# ==================================================
# EXISTING AGENT LOGIC
# ==================================================

def respond_to_user_query(
    user_query: str,
    workspace_id: str
) -> dict:


    messages_database.log(
        workspace_id=workspace_id,
        message=user_query,
        role="user"
    )

    """Return the answer and the actual tool execution trace for the UI."""

    result = answer_query(
        question=user_query,
        workspace_id=workspace_id,
        db_path=DB_PATH,
        model=MODEL,
        allow_writes=True,
        customer_database=customer_database,
        messages_database=messages_database,
    )

    messages_database.log(
        workspace_id=workspace_id,
        message=result.get('answer') if result.get('success') else f"Unable to answer: {result.get('error', 'Unknown error')}",
        role="assistant"
    )
    

    return {
        'answer': result.get('answer') if result.get('success') else f"Unable to answer: {result.get('error', 'Unknown error')}",
        'success': result.get('success', False),
        'trace': result.get('trace', []),
        'sql_queries': result.get('sql_queries', []),
        'tool_calls': result.get('tool_calls', 0),
    }


# ==================================================
# PROTECTED APPLICATION ROUTE
# ==================================================

@app.get('/')
def index():

    workspace_id = request.args.get(
        'workspace_id',
        'default_workspace'
    )

    if workspace_id not in WORKSPACE_PASSWORDS:
        abort(403)

    if not is_workspace_authenticated(workspace_id):
        return redirect(
            url_for('login', workspace_id=workspace_id)
        )

    return render_template(
        'index.html',
        examples=EXAMPLE_QUERIES,
        workspace_id=workspace_id
    )


# ==================================================
# PROTECTED CHAT API
# ==================================================

@app.post('/api/chat')
def chat():

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify({
            'error': 'Invalid request.'
        }), 400

    message = payload.get('message', '')

    workspace_id = payload.get(
        'workspace_id',
        'default_workspace'
    )

    # Verify workspace authentication before calling the agent.
    if not is_workspace_authenticated(workspace_id):
        return jsonify({
            'error': 'Workspace authentication required.'
        }), 401

    if not isinstance(message, str) or not message.strip():
        return jsonify({
            'error': 'Please enter a message.'
        }), 400

    if len(message) > 10000:
        return jsonify({
            'error': 'Message is too long.'
        }), 400

    try:
        return jsonify(
            respond_to_user_query(
                message.strip(),
                workspace_id=workspace_id
            )
        )

    except Exception:
        app.logger.exception('Chat request failed')

        return jsonify({
            'error': 'An internal agent error occurred.'
        }), 500


# ==================================================
# APPLICATION ENTRY POINT
# ==================================================

# ==================================================
# PROTECTED GUESTS API
# ==================================================

@app.get('/api/guests')
def get_guests():

    workspace_id = request.args.get(
        'workspace_id',
        'default_workspace'
    )

    if not is_workspace_authenticated(workspace_id):
        return jsonify({
            'error': 'Workspace authentication required.'
        }), 401

    try:
        db_uri = Path(DB_PATH).resolve().as_uri() + '?mode=ro'

        with sqlite3.connect(db_uri, uri=True) as conn:

            conn.row_factory = sqlite3.Row

            rows = customer_database.retrieve(workspace_id=workspace_id, first_name=None, last_name=None)

            guests = [asdict(row) for row in rows]

        response = jsonify({
            'success': True,
            'workspace_id': workspace_id,
            'count': len(guests),
            'guests': guests
        })

        response.headers['Cache-Control'] = 'no-store'

        return response, 200

    except Exception:
        app.logger.exception('Failed to retrieve guests')

        return jsonify({
            'success': False,
            'error': 'Unable to retrieve guests.'
        }), 500

if __name__ == '__main__':
    app.run(
        host='0.0.0.0',
        port=int(os.environ.get('PORT', 5001)),
        debug=False
    )
