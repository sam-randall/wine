
LOG_INFORMATION_TOOL = {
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
    }

RETRIEVE_INFORMATION_TOOL = {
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
    }

WINE_FACT_TOOL = {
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

TOOLS = [
    LOG_INFORMATION_TOOL, RETRIEVE_INFORMATION_TOOL, WINE_FACT_TOOL
]


TOOL_NAME_TO_FUNCTION = {
    LOG_INFORMATION_TOOL['name'] : customer_database.log,
    RETRIEVE_INFORMATION_TOOL['name']: customer_database.retrieve,
    WINE_FACT_TOOL['name']: wine_database.get
}

def get_action(tool_name: str):
    return TOOL_NAME_TO_FUNCTION[tool_name]

