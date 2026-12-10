"""Minimal SQLite winery agent for repeatable evaluation.

Install: pip install openai
Set OPENAI_API_KEY, then:
    from winery_eval_agent import answer_query
    result = answer_query('Who are the club members visiting today?')

For write scenarios, use a fresh DB copy and allow_writes=True.
"""
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import math
from dotenv import load_dotenv

load_dotenv()

from openai import OpenAI
from database import CustomerDatabase, WineDatabase, LoggedEvent, MessagesDatabase


customer_database = CustomerDatabase()
messages_database = MessagesDatabase()

wine_database = WineDatabase('')

def execute_sql(sql, allow_writes, db_path):
        # Read-only mode is enforced by SQLite, not just by prompting the model.
        try:
            if allow_writes:
                conn = sqlite3.connect(db_path)

                # Deny Deletes.
                conn.set_authorizer(
                    lambda action, arg1, arg2, db_name, trigger_name:
                        sqlite3.SQLITE_DENY
                        if action == sqlite3.SQLITE_DELETE
                        else sqlite3.SQLITE_OK
                )
            else:
                conn = sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True)
            with conn:
                conn.row_factory = sqlite3.Row
                conn.execute('PRAGMA foreign_keys=ON')
                if not allow_writes:
                    conn.execute('PRAGMA query_only=ON')
                cur = conn.execute(sql)
                if cur.description:
                    rows = [dict(r) for r in cur.fetchmany(201)]
                    return {'rows': rows[:200], 'truncated': len(rows) > 200}
                return {'success': True, 'affected_rows': cur.rowcount}
        except sqlite3.Error as exc:
            return {'error': str(exc)}
        finally:
            if 'conn' in locals():
                conn.close()

def sql_literal(value):
    if value is None:
        return "NULL"

    if isinstance(value, bool):
        return "1" if value else "0"

    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Non-finite numeric value")
        return str(value)

    if isinstance(value, (dict, list)):
        value = json.dumps(value)

    if isinstance(value, str):
        if "\x00" in value:
            raise ValueError("Null character in SQL string")
        return "'" + value.replace("'", "''") + "'"

    raise TypeError("Unsupported SQL value type")

DEFAULT_DB = str(Path(__file__).with_name('winery_demo.sqlite'))
TOOLS = [
    {
        'type': 'function', 'name': 'get_schema',
        'description': 'Inspect all SQLite tables, their columns, and foreign keys.',
        'parameters': {'type': 'object', 'properties': {}, 'required': [], 'additionalProperties': False},
        'strict': True,
    },
    {
        'type': 'function', 'name': 'execute_sql',
        'description': 'Execute one SQLite statement; returns rows or affected row count, or an error.',
        'parameters': {
            'type': 'object',
            'properties': {'sql': {'type': 'string', 'description': 'One SQLite statement'}},
            'required': ['sql'], 'additionalProperties': False,
        },
        'strict': True,
    }, {
            'type': 'function', 'name': 'log_information_for_customer',
            'description': 'Log information for the customer.',
            'parameters': {
                'type': 'object',
                'properties': {
                    'first_name': {'type': 'string', 'description': 'First Name of Customer'}, 
                    'last_name': {'type': 'string', 'description': 'Last Name of Customer (after the honorific -- e.g Mr. Mrs., Dr.)'},
                    'information': {
                        'type': 'object',
                        'description': 'Dictionary of customer information to log',
                        'additionalProperties': True
                    }
                },
                'additionalProperties': False,
                'required': ["first_name", "last_name", "information"]
            },
            'strict': False,
    }, {
        'type': 'function', 'name': 'retrieve_information_for_customer',
        'description': 'Retrieve information for the customer.',
        'parameters': {
            'type': 'object',
            'properties': {
                'first_name': {'type': 'string', 'description': 'First Name of Customer'}, 
                'last_name': {'type': 'string', 'description': 'Last Name of Customer (after the honorific -- e.g Mr. Mrs., Dr.)'},
            },
            'additionalProperties': False,
            'required': ["first_name", "last_name"]
        },
        'strict': True,
    }, {
        'type': 'function', 'name': 'get_wine_facts',
        'description': 'Get information on wine.',
        'parameters': {
            'type': 'object',
            'properties': {
                'wine_name': {'type': 'string', 'description': 'Name of Wine'}
            },
            'additionalProperties': False,
            'required': ["wine_name"]
        },
        'strict': True,
    }
]


def answer_query(question: str, 
                 workspace_id: str,
                 *, db_path: str = DEFAULT_DB,
                 model: str = 'gpt-5.1', allow_writes: bool = False,
                 today: str | None = None, max_steps: int = 12) -> dict:
    """Run one question end-to-end and return answer, SQL trace, and errors.

    `today` is a YYYY-MM-DD winery-local date; set explicitly for stable evaluations.
    By default the database is read-only. Set allow_writes=True for mutation tests,
    preferably against a separate temporary copy of the sample DB.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError('question must be a nonempty string')
    if not Path(db_path).is_file():
        raise FileNotFoundError(db_path)
    today = today or datetime.now(ZoneInfo('America/Los_Angeles')).date().isoformat()
    datetime.strptime(today, '%Y-%m-%d')


    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    trace = []
    messages = messages_database.retrieve(workspace_id=workspace_id)
    print("Messages retrieved from database:", messages)
    messages += [{'role': 'user', 'content': f'Winery-local date: {today}\nQuestion: {question}'}]
    instructions = (
        'You are a winery tasting-room assistant that stores and retrieves facts about guests.'
        'External Resy, Tock, and POS actions are not available; do not claim they were performed. Instead, explain why not.'
        'For missing or unverified wine facts, clearly say the database does not establish them. '
        'Name Parsing: Mr. Randall -> last_name=Randall, first_name=None'
        'Name Parsing: Mrs. Isabelle Girard -> last_name=Girard, first_name = Isabelle'
        'Name Parsing: Sam Randall -> last_name = Randall, first_name = Sam'
        'Call log_information_for_customer as many times as you need to, for each person mentioned in the user\'s query'
        'Guidelines: - be concise but consider the following rules:'
        'For retrieval questions (including: "what do we know about <GUEST>?")'
        '- tell the user what information we don’t have about the guest/customer'
        '- don’t tell us about the user’s name'
        '## Not Allowed'
        'Answering non-wine/customer related questions -> steer the conversation back to wine-related questions.'
        'Do not include suggested next actions (at the end or anywhere else in the message.)'
        'No Markdown formatting allowed, e.g **'
        'Updating Carts is not supported and talking about technical details of certain wines is not supported.'
        'If the user asks about them, use the following examples to respond to the user\'s query. [DEMO ONLY]'
        'Don\'t propose tool calls in these cases.'
        'Examples: '
        '1'
            'Query : Tell me about the aromas in Gruner veltiner 2025 verde.'
            'Reply : Tastes like: flowering sweet peas, star jasmine, meyer lemon, apple tart, chalky finish.'
        '2'
            'Query : Update Mr Randall’s cart with one Toscano salami, one estate flight and one Bordeaux flight'
            'Reply : The cart of mr Randall’s has been updated with one Toscano salami, one taste flight and one Bordeaux flight. Click here to access the cart and check out : LINK'
        + ('You may modify the local demo database when it serves the user\'s request.'
           if allow_writes else
           'The database is read-only. For requested modifications, describe the proposed changes but do not claim they happened.')
    )

    def get_schema():
        with sqlite3.connect(db_path) as conn:
            names = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            output = {}
            for name in names:
                quoted = '"' + name.replace('"', '""') + '"'
                output[name] = {
                    'columns': [{'name': r[1], 'type': r[2], 'primary_key': bool(r[5])}
                                for r in conn.execute(f'PRAGMA table_info({quoted})')],
                    'foreign_keys': [{'from': r[3], 'table': r[2], 'to': r[4]}
                                     for r in conn.execute(f'PRAGMA foreign_key_list({quoted})')],
                }
        return output

    try:
        for _ in range(max_steps):
            response = client.responses.create(
                model=model, instructions=instructions, tools=TOOLS, input=messages
            )
            messages.extend(response.output)
            calls = [x for x in response.output if x.type == 'function_call']
            if not calls:
                return {
                    'question': question, 'answer': response.output_text,
                    'sql_queries': [x['sql'] for x in trace if x['tool'] == 'execute_sql'],
                    'tool_calls': len(trace), 'trace': trace, 'success': True, 'error': None,
                }
            for call in calls:
                args = json.loads(call.arguments)
                print("Call", call)
                print("Call", call.name)
                if call.name == 'get_schema':
                    result = get_schema()
                elif call.name == 'execute_sql':
                    result = execute_sql(args['sql'], allow_writes, db_path)
                elif call.name == 'log_information_for_customer':
                    print(f"Log information args: {args}")
                    result = customer_database.log(workspace_id=workspace_id, **args)
                elif call.name == 'retrieve_information_for_customer':
                    result = customer_database.retrieve(workspace_id=workspace_id, **args)
                elif call.name == 'get_wine_facts':
                    result = wine_database.get(**args)
                else:
                    result = {'error': f'Unknown tool: {call.name}'}
                trace.append({'tool': call.name, 'sql': args.get('sql'), 'result': result})
                messages.append({'type': 'function_call_output', 'call_id': call.call_id,
                                 'output': json.dumps(result, default=str)})
        error = f'Maximum agent steps reached ({max_steps})'
    except Exception as exc:
        import traceback
        traceback.print_exc()
        error = f'{type(exc).__name__}: {exc}'
    return {
        'question': question, 'answer': None,
        'sql_queries': [x['sql'] for x in trace if x['tool'] == 'execute_sql'],
        'tool_calls': len(trace), 'trace': trace, 'success': False, 'error': error,
    }


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Ask winery SQLite agent a question')
    parser.add_argument('question', help='Natural language question')
    parser.add_argument('--db', default=DEFAULT_DB)
    parser.add_argument('--model', default='gpt-5.1')
    parser.add_argument('--today', default=None, help='YYYY-MM-DD, for reproducible evals')
    parser.add_argument('--allow-writes', action='store_true')
    args = parser.parse_args()
    print(json.dumps(answer_query(args.question, db_path=args.db, model=args.model,
                                  today=args.today, allow_writes=args.allow_writes), indent=2))
