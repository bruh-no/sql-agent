from sql_agent.baseline import extract_sql
from sql_agent.llm import call_llm, get_text
from sql_agent.tools import TOOL_DEFINITIONS, TOOL_FUNCTIONS, use_database

AGENT_PROMPT = """You are an expert data analyst answering questions about a DuckDB database.
Use the tools to find the relevant tables and columns, then write a query and test it with run_query.
If a query fails or the result looks wrong, fix it and try again.
When you are confident, give your final answer: the final SQL in a ```sql code block,
then one sentence stating the answer."""


def run_agent(question, db = "tpch", max_steps=10):
    """Let the model use tools in a loop until it gives a final answer (or runs out of steps)."""
    use_database(db)
    messages = [{"role": "user", "content": f"Question: {question}"}]
    trace = []                                   # a record of every tool call, for debugging

    for step in range(max_steps):
        response = call_llm(AGENT_PROMPT, messages, tools=TOOL_DEFINITIONS)
        messages.append({"role": "assistant", "content": response.content})

        # 1. Done? If the model didn't ask for a tool, this is its final answer.
        if response.stop_reason != "tool_use":
            final_text = get_text(response)
            return {"question": question, "answer": final_text, "sql": extract_sql(final_text),
                    "steps": step + 1, "trace": trace}

        # 2. Run every tool the model asked for, and collect the results.
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                function = TOOL_FUNCTIONS[block.name]
                output = function(**block.input)          # e.g. run_query(sql="SELECT ...")
                trace.append({"tool": block.name, "input": block.input, "output": output})
                tool_results.append({"type":"tool_result", "tool_use_id": block.id, "content":output})   # a tool_result block for this request

        # 3. Send all the results back as the next user message.
        messages.append({"role": "user", "content": tool_results})

    return {"question": question, "answer": None, "sql": None,
            "steps": max_steps, "trace": trace, "error": "hit the step limit"}