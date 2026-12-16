from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "tpch.duckdb"

DATABASES = {
    "tpch": PROJECT_ROOT / "data" / "tpch.duckdb",
    "kettlebrook": PROJECT_ROOT / "data" / "kettlebrook.duckdb",
}

def connect(db="tpch"):
    """Open a database by name, read-only."""
    return duckdb.connect(str(DATABASES[db]), read_only=True)

def get_schema_text(con):
    """Describe every table as one line: table(col TYPE, col TYPE, ...)."""
    cols = con.sql("""
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        ORDER BY table_name, ordinal_position
    """).df()

    lines = []
    for table, group in cols.groupby("table_name"):
        parts = []
        for name, type in zip(group["column_name"], group["data_type"]):
            parts.append(f"{name} {type}")
        cols_text = ", ".join(parts)
        lines.append(f"{table}({cols_text})")
    return "\n".join(lines)