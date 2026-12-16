import re

from sql_agent.db import connect, get_schema_text
from sql_agent.llm import call_llm, get_text

SYSTEM_PROMPT = """You are an expert data analyst who writes DuckDB SQL.
Given a database schema and a question, write ONE read-only SQL query that answers it.
Return only the query, inside a ```sql code block, with no explanation."""


def extract_sql(text):
    """Pull the SQL out of a ```sql ... ``` block; fall back to the whole text."""
    match = re.search(r"```sql\s*(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else text.strip()


def baseline_answer(question, con=None, db = "tpch"):
    """One LLM call: schema + question -> SQL -> run it. No retries."""
    con = con or connect(db)
    schema = get_schema_text(con)

    user_message = f"Database schema:\n{schema}\n\nQuestion: {question}"

    response = call_llm(SYSTEM_PROMPT, [{"role": "user", "content": user_message}])
    sql = extract_sql(get_text(response))

    try:
        result = con.sql(sql).df()
        return {"question": question, "sql": sql, "result": result, "error": None}
    except Exception as e:
        return {"question": question, "sql": sql, "result": None, "error": str(e)}