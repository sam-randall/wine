
from winery_eval_agent import answer_query

def main():

    response = answer_query("Mr Randall likes white wine", workspace_id="default_workspace")
    trace = response['trace']
    tool_names = [t["tool"] for t in trace]
    print(tool_names)

if __name__ == "__main__":
    main()
