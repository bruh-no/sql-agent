from decimal import Decimal

import numpy as np
import pandas as pd
import yaml

from sql_agent.agent import run_agent
from sql_agent.baseline import baseline_answer
from sql_agent.db import PROJECT_ROOT, connect

QUESTIONS_PATH = PROJECT_ROOT / "evals" / "questions.yaml"


def load_questions(folder=PROJECT_ROOT / "evals"):
    """Read the evaluation questions from every .yaml file in evals/."""
    questions = []
    for path in sorted(folder.glob("*.yaml")):
        with open(path) as f:
            questions += yaml.safe_load(f)
    return questions


def _norm_value(v, sig=6):
    """Make values comparable: whole numbers exact, other numbers to `sig` significant figures."""
    if isinstance(v, (bool, np.bool_)):
        return str(v)
    if isinstance(v, (int, np.integer)):
        return float(v)                                  # counts: exact
    if isinstance(v, (float, Decimal, np.floating)):
        return float(f"{float(v):.{sig}g}")              # e.g. 4890508.9512 -> 4890510.0
    return str(v)


def _norm_column(series):
    """One column's values, normalized and sorted, so columns can be compared regardless of row order."""
    return sorted((_norm_value(v) for v in series), key=str)


def results_match(pred, gold):
    """True if the results match on values, ignoring column names, row order, and extra columns.

    Every column of the narrower table must also appear (same values) in the wider one,
    and the rows must match on those columns.
    """
    if pred is None or len(pred) != len(gold) or pred.shape[1] == 0:
        return False
    small, big = (pred, gold) if pred.shape[1] <= gold.shape[1] else (gold, pred)

    big_cols = [_norm_column(big[c]) for c in big.columns]
    used, mapping = set(), []
    for c in small.columns:                      # find a matching column in the wider table
        vals = _norm_column(small[c])
        match = next((j for j, bv in enumerate(big_cols) if j not in used and bv == vals), None)
        if match is None:
            return False                         # this column's values appear nowhere: wrong answer
        used.add(match)
        mapping.append(match)

    rows = lambda df: sorted((tuple(_norm_value(v) for v in r) for r in df.itertuples(index=False)), key=str)
    return rows(small) == rows(big.iloc[:, mapping])    # rows must line up, not just columns


def run_sql(con, sql):
    """Run SQL and return a DataFrame, or None if there's no SQL or it fails."""
    if not sql:
        return None
    try:
        return con.sql(sql).df()
    except Exception:
        return None


def evaluate(questions=None):
    """Run the baseline and the agent on every question and score them against the gold SQL."""
    questions = questions or load_questions()
    connections = {}                                  # one connection per database, opened when first needed
    rows = []
    for q in questions:
        db = q.get("db", "tpch")
        if db not in connections:
            connections[db] = connect(db)
        con = connections[db]
        gold = con.sql(q["gold_sql"]).df()
        b = baseline_answer(q["question"], con)
        a = run_agent(q["question"], db=db)
        rows.append({
            "id": q["id"],
            "db": db,
            "category": q.get("category"),
            "difficulty": q.get("difficulty"),
            "baseline_correct": results_match(b["result"], gold),
            "agent_correct": results_match(run_sql(con, a["sql"]), gold),
            "agent_steps": a["steps"],
            "baseline_sql": b["sql"],
            "agent_sql": a["sql"],
        })
    return pd.DataFrame(rows)