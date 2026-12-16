from sql_agent.db import connect

MAX_ROWS = 20                       # never send more than this many rows back to the model

_con = None                         # set by use_database() before the agent runs

def use_database(db):
    """Point all the tools at the given database."""
    global _con
    _con = connect(db)                  # one read-only connection, shared by all tools


def list_tables():
    """Return the names of all tables, one per line."""
    tables = _con.sql("SHOW TABLES").df()
    return "\n".join(tables["name"])


def describe_table(table_name):
    """Return one line per column: 'column_name TYPE'."""
    df = _con.execute("""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = ?
        ORDER BY ordinal_position
    """, [table_name]).df()

    if df.empty:
        return f"ERROR: no table named '{table_name}'. Use list_tables to see available tables."

    lines = []
    for name, dtype in zip(df["column_name"], df["data_type"]):
        lines.append(f"{name} {dtype}")

    return "\n".join(lines)


def run_query(sql):
    """Run SQL; return up to MAX_ROWS rows as text, or the error message."""
    try:
        df = _con.sql(sql).df()
    except Exception as e:
        return f"ERROR: {e}"
    
    header = f"{len(df)} rows. First {min(len(df), MAX_ROWS)}:\n"
    return header + df.head(MAX_ROWS).to_string(index=False)

TOOL_DEFINITIONS = [
    {
        "name": "list_tables",
        "description": "List all tables in the database. Use this first if you don't know which tables exist.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "describe_table",
        "description": "Describes all columns and respective datatypes in a specific table. Returns one line per column using 'column name dtype' format. Use this before writing a query that uses a table, so the column names are exact.",
        "input_schema": {
            "type": "object",
            "properties": {
                "table_name": {"type": "string", "description": "Exact name of the table"},
            },
            "required": ["table_name"],
        },
    },
    {
        "name": "run_query",
        "description": "Runs one read-only DuckDB SQL query. Returns the total row count and at most 20 rows. If the query fails, returns the error message as text: read it, fix the query, and try again.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string", "description": "A single read-only DuckDB SQL query"},
            },
            "required": ["sql"],
        },
    },
]

TOOL_FUNCTIONS = {
    "list_tables": list_tables,
    "describe_table": describe_table,
    "run_query": run_query,
}