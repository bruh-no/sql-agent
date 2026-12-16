"""Generate the fictional Kettlebrook Coffee database at data/kettlebrook.duckdb.

Kettlebrook sells coffee subscriptions. Accounts subscribe to a plan, receive monthly
shipments, pay invoices, and sometimes open support tickets. The data is random but
reproducible (fixed seed) and has realistic patterns built in, so questions have
interesting answers:
  - paid-search (PDS) customers churn faster than referral (REF) customers
  - failed payments often lead to involuntary churn (CHN_I)
  - carrier C3 delivers late more often
  - churned customers open more tickets, and give lower satisfaction scores

"Today" (the snapshot date) is fixed at 2026-06-30, and no date in the data is later than it.
Run from the project root:  uv run python scripts/make_kettlebrook.py
"""

from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

SEED = 42
N_ACCOUNTS = 5_000
START = date(2024, 1, 1)
SNAPSHOT = date(2026, 6, 30)

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "kettlebrook.duckdb"

rng = np.random.default_rng(SEED)


def add_months(d, months):
    """Same day of month, `months` later (clamped to the 28th to stay valid)."""
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, min(d.day, 28))


# --- plans: 3 tiers x 2 billing cycles; annual = 12 months at 15% off ---------------
monthly_cents = {"T1": 1800, "T2": 2800, "T3": 4200}
plans = []
plan_id = 1
for tier, price in monthly_cents.items():
    plans.append({"plan_id": plan_id, "plan_tier": tier, "billing_cycle": "M", "price_cents": price})
    plan_id += 1
    plans.append({"plan_id": plan_id, "plan_tier": tier, "billing_cycle": "A",
                  "price_cents": int(round(price * 12 * 0.85, -2))})
    plan_id += 1
plan_df = pd.DataFrame(plans)
plan_lookup = {(p["plan_tier"], p["billing_cycle"]): p for p in plans}

# --- accounts ----------------------------------------------------------------------
days_range = (SNAPSHOT - timedelta(days=15) - START).days
signup_days = rng.integers(0, days_range, N_ACCOUNTS)
signup_ts = [datetime.combine(START + timedelta(days=int(d)), datetime.min.time())
             + timedelta(seconds=int(s)) for d, s in zip(signup_days, rng.integers(0, 86_400, N_ACCOUNTS))]
acct_df = pd.DataFrame({
    "acct_id": np.arange(1001, 1001 + N_ACCOUNTS),
    "signup_ts": signup_ts,
    "region_cd": rng.choice(["R1", "R2", "R3", "R4", "R5"], N_ACCOUNTS, p=[0.28, 0.22, 0.20, 0.18, 0.12]),
    "channel_cd": rng.choice(["ORG", "PDS", "REF", "PRT"], N_ACCOUNTS, p=[0.35, 0.30, 0.20, 0.15]),
    "is_test": rng.random(N_ACCOUNTS) < 0.02,
})

# monthly probability of voluntary churn, by acquisition channel
churn_hazard = {"ORG": 0.035, "PDS": 0.065, "REF": 0.025, "PRT": 0.045}
late_prob = {"C1": 0.05, "C2": 0.07, "C3": 0.18}

subs, invoices, shipments, tickets = [], [], [], []
sub_id = inv_id = ship_id = ticket_id = 1

for acct in acct_df.itertuples(index=False):
    if rng.random() < 0.08:                      # 8% sign up but never subscribe
        continue
    start = acct.signup_ts.date() + timedelta(days=int(rng.integers(0, 21)))
    if start > SNAPSHOT:
        continue
    tier = rng.choice(["T1", "T2", "T3"], p=[0.50, 0.35, 0.15])
    cycle = "A" if rng.random() < 0.20 else "M"
    plan = plan_lookup[(tier, cycle)]

    status, end_dt, month = "ACT", None, 0
    while True:
        cycle_start = add_months(start, month)
        if cycle_start > SNAPSHOT:
            break
        # bill on the first month of each billing period
        if cycle == "M" or month % 12 == 0:
            r = rng.random()
            inv_status = "FL" if r < 0.04 else ("RF" if r < 0.06 else "PD")
            paid = None if inv_status == "FL" else min(cycle_start + timedelta(days=int(rng.integers(0, 4))), SNAPSHOT)
            invoices.append({"inv_id": inv_id, "sub_id": sub_id, "issued_dt": cycle_start,
                             "paid_dt": paid, "amt_cents": plan["price_cents"], "status_cd": inv_status})
            inv_id += 1
            if inv_status == "FL" and rng.random() < 0.5:
                status, end_dt = "CHN_I", cycle_start + timedelta(days=int(rng.integers(5, 15)))
                if end_dt > SNAPSHOT:                # cancellation hasn't happened yet "today"
                    status, end_dt = "ACT", None
                break
        # one shipment per active month
        ship_dt = cycle_start + timedelta(days=int(rng.integers(1, 4)))
        if ship_dt <= SNAPSHOT:
            carrier = rng.choice(["C1", "C2", "C3"], p=[0.5, 0.3, 0.2])
            transit = int(rng.integers(6, 13)) if rng.random() < late_prob[carrier] else int(rng.integers(2, 5))
            deliv = ship_dt + timedelta(days=transit)
            shipments.append({"ship_id": ship_id, "sub_id": sub_id, "ship_dt": ship_dt,
                              "deliv_dt": deliv if deliv <= SNAPSHOT else None, "carrier_cd": carrier})
            ship_id += 1
        # voluntary churn at the end of the month
        if rng.random() < churn_hazard[acct.channel_cd]:
            status, end_dt = "CHN_V", add_months(start, month + 1)
            if end_dt > SNAPSHOT:
                status, end_dt = "ACT", None
            break
        month += 1

    if status == "ACT" and rng.random() < 0.05:
        status = "PAU"
    subs.append({"sub_id": sub_id, "acct_id": acct.acct_id, "plan_id": plan["plan_id"],
                 "start_dt": start, "end_dt": end_dt, "status_cd": status})

    # support tickets: more for churned customers, who are also less satisfied
    churned = status.startswith("CHN")
    for _ in range(rng.poisson(1.6 if churned else 0.7)):
        last_day = min(end_dt, SNAPSHOT) if end_dt else SNAPSHOT
        span = max((last_day - start).days, 1)
        opened = datetime.combine(start + timedelta(days=int(rng.integers(0, span))), datetime.min.time()) \
            + timedelta(seconds=int(rng.integers(0, 86_400)))
        closed = opened + timedelta(hours=float(rng.gamma(2.0, 18.0)))
        if closed.date() > SNAPSHOT or rng.random() < 0.04:
            closed = None
        csat = None if (closed is None or rng.random() < 0.4) else \
            int(rng.choice([1, 2, 3, 4, 5], p=[0.2, 0.25, 0.25, 0.2, 0.1] if churned else [0.05, 0.1, 0.2, 0.35, 0.3]))
        tickets.append({"ticket_id": ticket_id, "acct_id": acct.acct_id, "opened_ts": opened,
                        "closed_ts": closed, "cat_cd": rng.choice(["BIL", "SHP", "QLT", "ACC"], p=[0.3, 0.3, 0.25, 0.15]),
                        "csat": csat})
        ticket_id += 1

    sub_id += 1

sub_df = pd.DataFrame(subs)
inv_df = pd.DataFrame(invoices)
ship_df = pd.DataFrame(shipments)
ticket_df = pd.DataFrame(tickets).astype({"csat": "Int64"})

# --- write to DuckDB with explicit types --------------------------------------------
DB_PATH.parent.mkdir(exist_ok=True)
DB_PATH.unlink(missing_ok=True)
con = duckdb.connect(str(DB_PATH))
con.sql("CREATE TABLE plan AS SELECT plan_id::INTEGER AS plan_id, plan_tier, billing_cycle, price_cents::INTEGER AS price_cents FROM plan_df")
con.sql("CREATE TABLE acct AS SELECT acct_id::INTEGER AS acct_id, signup_ts::TIMESTAMP AS signup_ts, region_cd, channel_cd, is_test::BOOLEAN AS is_test FROM acct_df")
con.sql("CREATE TABLE subscription AS SELECT sub_id::INTEGER AS sub_id, acct_id::INTEGER AS acct_id, plan_id::INTEGER AS plan_id, start_dt::DATE AS start_dt, end_dt::DATE AS end_dt, status_cd FROM sub_df")
con.sql("CREATE TABLE invoice AS SELECT inv_id::INTEGER AS inv_id, sub_id::INTEGER AS sub_id, issued_dt::DATE AS issued_dt, paid_dt::DATE AS paid_dt, amt_cents::INTEGER AS amt_cents, status_cd FROM inv_df")
con.sql("CREATE TABLE shipment AS SELECT ship_id::INTEGER AS ship_id, sub_id::INTEGER AS sub_id, ship_dt::DATE AS ship_dt, deliv_dt::DATE AS deliv_dt, carrier_cd FROM ship_df")
con.sql("CREATE TABLE ticket AS SELECT ticket_id::INTEGER AS ticket_id, acct_id::INTEGER AS acct_id, opened_ts::TIMESTAMP AS opened_ts, closed_ts::TIMESTAMP AS closed_ts, cat_cd, csat::INTEGER AS csat FROM ticket_df")

for t in ["acct", "plan", "subscription", "invoice", "shipment", "ticket"]:
    print(f"{t:13} {con.sql(f'SELECT COUNT(*) FROM {t}').fetchall()[0][0]:>7,} rows")
con.close()
print(f"Saved to {DB_PATH}")
