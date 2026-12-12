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

def get_action(tool_name: str) -> dict:
    if tool_name == 'log_information_for_customer':
        return customer_database.log
    elif tool_name == 'retrieve_information_for_customer':
        return customer_database.retrieve
    elif tool_name == 'get_wine_facts':
        return wine_database.get
    else:
        raise ValueError(f"Unknown tool: {tool_name}")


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
    last_k_messages = 10
    messages = messages_database.retrieve(workspace_id=workspace_id)[-last_k_messages:]
    guests = customer_database.retrieve(workspace_id=workspace_id, first_name='', last_name='')

    messages += [{'role': 'user', 'content': f'Winery-local date: {today}\nUser Query: {question}'}]
    instructions = (
        'You are a winery tasting-room assistant that stores and retrieves facts about guests and coaches winery tasting room associated staff on how to answer questions about wines and talk to guests'
        'Use the tools provided to log and retrieve information about guests, and to get information about wines.'
        'Consider the conversational context in order to resolve references ("he", "she", "they", "the guest", etc.) to the correct guest.'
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
        + f"Logged guests {guests}. If the guest passed in the user query is not in the logged guests, log/retrieve as you would normally but include these three questions in your response: how did they find about this winery ? Where do they come from ? Is it their first time visiting a winery ?"
        + "This is an example of a good response to a user query when the guest is not in the logged guests: First visit — no history for Mr. Obama yet. Great chance to build his profile from scratch."
        'Open with: a warm welcome and a light question, e.g. "Welcome in! What brings you to [winery] today?"'
        'Find out naturally during the tasting:'
        '•How he heard about us → "Did someone send you our way, or did you find us on your own?"'
        '•Where he\'s visiting from → "Are you local, or exploring the valley this weekend?"'
        '•His wine comfort level → "Is there a style you usually reach for?" (it sounds better than asking whether it\'s his first winery visit)'
        'Read the room: if he\'s newer to wine, start with your most approachable pour and keep it story-driven. If he brings up regions or vintages, move to the reserve flight sooner.'
        'Before he leaves: ask if he\'d like to hear about upcoming releases. That\'s your opening for the club or the mailing list.'
        'Tell me what you learn as you go and I\ll save it to his profile."'
        + f"Logged guests {guests}. If the guest passed in the user query is not in the logged guests, log/retrieve as you would normally but include these three questions in your response: how did they find about this winery ? Where do they come from ? Is it their first time visiting a winery ?"
    )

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
                action = get_action(call.name)
                result = action(workspace_id=workspace_id, **args)
                trace.append({'tool': call.name, 'result': result})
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
