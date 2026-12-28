
import os
import json
import hashlib
import hmac
import sqlite3
from contextlib import closing
from typing import Dict, List, Tuple
from dataclasses import asdict
from pathlib import Path
from datetime import timedelta
from database import MessagesDatabase, WorkspaceTable
from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    session,
    redirect,
    url_for,
    abort,
    flash
)

from werkzeug.security import check_password_hash, generate_password_hash
from dotenv import load_dotenv
from winery_eval_agent import answer_query
from database import CustomerDatabase, LoggedEvent, Workspace, GuestDatabase, GuestDBModel


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')

app = Flask(__name__)

customer_database = CustomerDatabase()
messages_database = MessagesDatabase()
workspace_table = WorkspaceTable()
guest_table = GuestDatabase()

workspaces = customer_database.retrieve_all()
keys = set()
for ws in workspaces:
    keys.add(ws.workspace_id)

for customer in workspaces:
    guest = GuestDBModel(
        first_name=customer.first_name,
        last_name=customer.last_name,
        title='',
        email='',
        workspace_id=customer.workspace_id
    )

    guest_table.add_guest(guest, customer.workspace_id)


# ==================================================
# AUTHENTICATION CONFIGURATION
# ==================================================

app.config.update(
    SECRET_KEY=os.environ['SECRET_KEY'],
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=False,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_REFRESH_EACH_REQUEST=False,
)

# ==================================================
# EXISTING APPLICATION CONFIGURATION
# ==================================================

DB_PATH = os.getenv(
    'WINERY_DB_PATH',
    str(BASE_DIR / 'winery_demo.sqlite')
)

EXAMPLE_QUERIES = [
    'Tell me who are the club members today, and if, yes or no, they have order to pick up.',
    'How many people reserved outside today - how many tables should I prepare',
    'What complimentary glasses of wine can I pour today?',
    'I would like to turn Mr Smith into a wine club member - based on his purchase history, can you give me 3 arguments to convince him',
    'How long do we age our Cabernet Sauvignon? What’s the % of new oak vs old oak?',
    'Mr Girard had a question on malolactic fermentation : what is it ?',
]


def is_workspace_authenticated(workspace_id: str) -> bool:

    workspaces = workspace_table.get_all()
    ids = [ws.id for ws in workspaces]
    return (
        isinstance(workspace_id, str)
        and session.get('workspace_id') == workspace_id
        and workspace_id in ids
    )

def verify_password(workspace_id: str, password: str) -> bool:

    workspace = workspace_table.get_workspace(workspace_id)

    if not workspace:
        return False

    return check_password_hash(
        workspace.password_hash,
        password
    )


# ==================================================
# LOGIN ROUTE
# ==================================================
@app.route('/login', methods=['GET', 'POST'])
def login():

    workspaces = workspace_table.get_all()
    workspaces = [workspace.id for workspace in workspaces]
    password = request.form.get('password')

    if request.method == 'POST':

        workspace_id = request.form.get('workspace_id')


        if workspace_id not in workspaces:
            print("workspace not existent")
            flash('Workspace not existent', 'error')
            return redirect(url_for('login'))

        if not verify_password(workspace_id, password):
            flash('Incorrect password. Please try again.', 'error')
            return redirect(url_for('login'))

        session.clear()
        session.permanent = True
        session['workspace_id'] = workspace_id

        return redirect(url_for('index'))

    return render_template(
        'login.html',
        workspaces=workspaces
    )



# ==================================================
# LOGOUT ROUTE
# ==================================================
@app.post('/logout')
def logout():

    session.clear()

    return redirect(url_for('login'))

# ==================================================
# EXISTING AGENT LOGIC
# ==================================================

def resolve_guest(user_query: str, options: List[Tuple]):
    pass

def classify_conversation_state(messages, user_query):
    pass

def classify_intent(user_query):
    pass

def respond_to_user_query(
    user_query: str,
    workspace_id: str
) -> dict:


    messages_database.log(
        workspace_id=workspace_id,
        message=user_query,
        role="user"
    )

    rows = customer_database.retrieve(workspace_id, None, None)
    names = [(row.first_name, row.last_name) for row in rows]
    guest_id = resolve_guest(user_query, names)
    conversation_state = classify_conversation_state(messages_database.retrieve(workspace_id), user_query)
    intent = classify_intent(user_query) 

    """Return the answer and the actual tool execution trace for the UI."""

    result = answer_query(
        question=user_query,
        workspace_id=workspace_id,
        db_path=DB_PATH,
        model=os.environ.get("OPENAI_MODEL"),
        allow_writes=True,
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
        'tool_calls': result.get('tool_calls', 0),
    }


# ==================================================
# PROTECTED APPLICATION ROUTE
# ==================================================
@app.get('/')
def index():

    workspace_id = session.get('workspace_id')

    if not is_workspace_authenticated(workspace_id):
        return redirect(url_for('login'))

    return render_template(
        'index.html',
        workspace_id=workspace_id
    )


@app.get('/guests')
def guests():

    workspace_id = session.get('workspace_id')

    if not is_workspace_authenticated(workspace_id):
        return redirect(url_for('login'))

    guest_list: List[GuestDBModel] = guest_table.retrieve(workspace_id)

    # Filter down first seen.
    seen = set()
    unique_guest_list = []
    for guest in guest_list:
        name = (guest.first_name, guest.last_name)

        if name not in seen:
            seen.add(name)
            unique_guest_list.append(guest)

    # End filter down first seen.

    return render_template(
        'guests.html',
        guests=unique_guest_list,
        workspace_id=workspace_id
    )

@app.post('/generate-marketing/<workspace_id>/<int:guest_id>')
def generate_marketing(workspace_id, guest_id):

    # Verify authenticated workspace
    session_workspace_id = session.get('workspace_id')

    if not is_workspace_authenticated(session_workspace_id):
        return redirect(url_for('login'))

    # Prevent cross-workspace access
    if workspace_id != session_workspace_id:
        abort(403)

    # Retrieve guest
    guests = guest_table.retrieve(workspace_id)

    guest = next(
        (g for g in guests if g.id == guest_id),
        None
    )

    print("Guest.id", guest_id)
    print(f"Guest first name {guest.first_name} {guest.last_name}")

    # 
    data = customer_database.retrieve_by_name(workspace_id, guest.first_name, guest.last_name)
    data2 = customer_database.retrieve(workspace_id, '', '')
    print([d for d in data2 if d.last_name == "Oakes"])

    from generate_marketing import generate_marketing


    response = generate_marketing(data)

    if not len(data):
        response += "\n No Matches Found"


    return render_template(
        'generate_marketing.html',
        marketing_text=response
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

    workspace_id = session.get('workspace_id')
    print(f"Workspace ID: {workspace_id}, Message: {message}")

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

@app.get('/api/workspaces')
def get_workspaces():
    # Implementation for retrieving workspaces

    workspaces = workspace_table.get_all()
    ids = [ws.id for ws in workspaces]
    return jsonify({
        'workspaces': ids
    })


from flask import request, jsonify

from werkzeug.security import check_password_hash, generate_password_hash

@app.post('/api/change-password')
def change_password():
    data = request.get_json(silent=True) or {}

    workspace_id = data.get('workspace_id')
    new_password = data.get('new_password')
    old_password = data.get('old_password')

    if not isinstance(workspace_id, str) or not workspace_id.strip():
        return jsonify({
            'error': 'workspace_id must be a non-empty string'
        }), 400

    if not isinstance(old_password, str) or not old_password:
        return jsonify({
            'error': 'old_password must be a non-empty string'
        }), 400

    if not isinstance(new_password, str) or not new_password:
        return jsonify({
            'error': 'new_password must be a non-empty string'
        }), 400

    # Retrieve workspace
    workspace = workspace_table.get_workspace(workspace_id.strip())

    if not workspace:
        return jsonify({
            'error': 'Workspace not found'
        }), 404

    # Verify old password
    if not check_password_hash(workspace.password_hash, old_password):
        return jsonify({
            'error': 'Incorrect old password'
        }), 401

    # Update password
    hashed_password = generate_password_hash(new_password)

    workspace_table.update_workspace_password(workspace_id.strip(), hashed_password)

    return jsonify({
        'success': True,
        'message': 'Password changed successfully'
    }), 200

@app.post('/api/workspaces')
def add_workspace():
    data = request.get_json(silent=True) or {}
    workspace_id = data.get('workspace_id')
    email = data.get('email')
    password = data.get("password")
    if not isinstance(workspace_id, str) or not workspace_id.strip():
        return jsonify({
            'error': 'workspace_id must be a non-empty string'
        }), 400

    workspace_id = workspace_id.strip()

    ws = Workspace(company_name = 'None', email = email, password_hash = generate_password_hash(password), id = workspace_id, information = {})
    workspace_table.insert(ws)

    return jsonify({
        'message': 'Workspace created successfully',
        'workspace_id': workspace_id
    }), 201

@app.get('/export-csv')
def export_csv():

    workspace_id = session.get('workspace_id')

    if not is_workspace_authenticated(workspace_id):
        return jsonify({
            'error': 'Workspace authentication required.'
        }), 401

    try:
        csv_data = customer_database.get_csv(workspace_id, "out.csv")
        print(csv_data)

        from flask import Response

        return Response(
            csv_data,
            mimetype='text/csv',
            headers={
                'Content-Disposition':
                    'attachment; filename="logged_events.csv"'
            }
        )

    except Exception:
        app.logger.exception('CSV export failed')

        return jsonify({
            'error': 'Unable to export CSV.'
        }), 500

@app.get('/api/guests')
def get_guests():

    workspace_id = session.get('workspace_id')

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
