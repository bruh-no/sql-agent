# Text-to-SQL Agent

An LLM agent that answers business questions about a database. It explores the schema, writes and runs SQL, and fixes its own failed queries. I wrote the agent loop from scratch in Python with the Claude API, without an agent framework.

The project asks: **when does an agent beat a single LLM call at writing SQL, and by how much?**

**Status: in progress.** The baseline, agent and evaluation harness work. See the [roadmap](#roadmap) for what's next.

## How it works

| | Baseline | Agent |
|---|---|---|
| **What the model sees** | The full schema and the question | The question and three tools |
| **LLM calls** | One | Up to 10 |
| **Can it look at the data?** | No | Yes |
| **Can it fix a failed query?** | No | Yes, it reads the error and tries again |

The agent has three tools:

- `list_tables`: names every table
- `describe_table`: lists a table's columns and types
- `run_query`: runs SQL and returns up to 20 rows, or the error message

The model chooses which tool to use next, sees the result, and repeats until it gives a final query and a one-sentence answer. Every tool call is saved in a trace for debugging.

### Example

**Question:** How many orders have a status of finished?

1. `list_tables`
2. `describe_table` on `orders`
3. `run_query` to see which values `o_orderstatus` contains (`F`, `O` and `P`)
4. `run_query` to count the orders with status `F`

**Answer:** 72,884 orders. The agent also noted that it took `F` to mean finished, because the data doesn't define the code.

## Evaluation

Each question in [`evals/questions.yaml`](evals/questions.yaml) has a gold SQL query. The grader runs the predicted and gold queries and compares their **results**, not their SQL text, because many different queries can be correct. It:

- ignores column names, row order and extra columns
- requires whole numbers to match exactly
- compares other numbers to 6 significant figures

### Early results

On 11 questions about TPC-H, a public benchmark database:

| | Correct |
|---|---|
| Baseline | 11 / 11 |
| Agent | 10 / 11 |

The agent's one miss had the right logic but rounded revenue to cents, which the grader rejected at the time. I have since changed the grader to compare significant figures, and these results are from before that change.

**TPC-H doesn't separate the two systems.** The baseline even got the questions that depend on coded values it was never shown, such as `1-URGENT`. The model has probably seen this benchmark in training, so the next step is a database it can't have seen.

## Setup

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and an Anthropic API key.

```bash
git clone https://github.com/bruh-no/sql-agent.git
cd sql-agent
uv sync

# Add your API key (.env is ignored by git)
echo "ANTHROPIC_API_KEY=your-key-here" > .env

# Generate the TPC-H database
mkdir -p data
uv run python scripts/make_tpch.py
```

## Usage

Start Python with `uv run python`.

Ask a question:

```python
from sql_agent.agent import run_agent

out = run_agent("How many urgent orders were placed in 1996?")
print(out["answer"])
print(out["trace"])    # every tool call the agent made
```

Run the evaluation, which makes paid API calls:

```python
from sql_agent.evaluate import evaluate

results = evaluate()
print(results[["id", "baseline_correct", "agent_correct", "agent_steps"]])
```

## Limitations

- 11 questions is too few to compare the systems reliably.
- The database connection is read-only, so generated SQL can't change the tables. It doesn't block DuckDB from reading or writing other local files, so only run this on a machine and data you trust.

## Roadmap

- [x] Single-call baseline
- [x] Agent loop with tools and error recovery
- [x] Evaluation harness
- [ ] Synthetic 6-table subscription database with unfamiliar codes and business rules
- [ ] Retrieval (RAG) over a data dictionary
- [ ] Automated verification of the agent's answers
- [ ] Larger question set, with paired statistical tests between versions

## Project structure

```
src/sql_agent/
  agent.py       agent loop
  baseline.py    single-call baseline
  tools.py       tools the agent can call
  evaluate.py    grader and evaluation runner
  db.py          read-only connection and schema text
  llm.py         Claude API wrapper
evals/           questions with gold SQL
scripts/         database setup
notebooks/       exploration
```
