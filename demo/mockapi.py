"""Mock Northwind Robotics backend shared by the direct agent and the code sandbox.

Every catalog tool is a Python function here with the same name and keyword
arguments. Data is synthetic and seeded, so every run sees the same records.
List tools page at 100 records, as real APIs do. Each call is appended to the
JSON-lines file named by $CALLS_LOG so the demo can show what ran.
"""
import json
import os
import random

_rng = random.Random(7)
REGIONS = ["EMEA", "NA", "APAC", "LATAM"]
TIERS = ["gold", "silver", "bronze"]
PRIORITIES = ["low", "medium", "high", "urgent"]
INDUSTRIES = ["logistics", "retail", "manufacturing", "healthcare", "food"]
OWNERS = ["Priya Shah", "Tom Okafor", "Lena Vogel", "Marco Ruiz", "Aiko Tanaka"]
_WORDS = ["Robot", "dock", "door", "stops", "fleet", "dashboard", "login", "loop", "battery", "drains", "map",
          "drift", "lidar", "fault", "charger", "offline", "invoice", "wrong", "site", "address", "route",
          "timeout", "firmware", "update", "fails", "aisle", "collision", "alert", "API", "502"]

CUSTOMERS = []
for i in range(240):
    CUSTOMERS.append({
        "id": f"cus_{100 + i}", "name": f"Customer {100 + i} {_rng.choice(['Logistics', 'Foods', 'Retail', 'Parts', 'Health'])}",
        "industry": _rng.choice(INDUSTRIES), "owner": _rng.choice(OWNERS),
        "tier": _rng.choices(TIERS, [2, 3, 3])[0], "region": _rng.choices(REGIONS, [4, 3, 2, 1])[0],
        "arr_usd": _rng.randrange(20, 900) * 1000, "created": f"2025-{_rng.randint(1, 12):02d}-{_rng.randint(1, 28):02d}",
        "notes": " ".join(_rng.choice(_WORDS) for _ in range(25)),
    })

TICKETS = []
for i in range(1500):
    cust = _rng.choice(CUSTOMERS)
    TICKETS.append({
        "id": f"T-{5000 + i}", "customer_id": cust["id"], "subject": " ".join(_rng.choice(_WORDS) for _ in range(6)),
        "description": " ".join(_rng.choice(_WORDS) for _ in range(40)),
        "priority": _rng.choices(PRIORITIES, [4, 4, 2, 1])[0], "status": _rng.choices(["open", "pending", "closed"], [3, 1, 5])[0],
        "created": f"2026-{_rng.randint(8, 11):02d}-{_rng.randint(1, 28):02d}", "assignee": _rng.choice(OWNERS),
    })


def _log(name, args, result):
    path = os.environ.get("CALLS_LOG")
    if path:
        with open(path, "a") as fh:
            fh.write(json.dumps({"name": name, "args": args, "result_chars": len(json.dumps(result))}) + "\n")
    return result


def _page(rows, page_size, cursor):
    size = max(1, min(int(page_size or 25), 100))
    start = int(cursor or 0)
    chunk = rows[start:start + size]
    nxt = str(start + size) if start + size < len(rows) else None
    return chunk, nxt


def _match(row, flt):
    return all(str(row.get(k)) == str(v) for k, v in (flt or {}).items())


def crm_list_customers(filter=None, sort=None, page_size=25, cursor=None, org=None, **_):
    rows = [c for c in CUSTOMERS if _match(c, filter)]
    chunk, nxt = _page(rows, page_size, cursor)
    return _log("crm_list_customers", {"filter": filter, "page_size": page_size, "cursor": cursor},
                {"customers": chunk, "next_cursor": nxt, "total": len(rows)})


def crm_get_customer(id, org=None, expand=None, **_):
    row = next((c for c in CUSTOMERS if c["id"] == id), None)
    return _log("crm_get_customer", {"id": id}, row or {"error": "not found"})


def support_list_tickets(filter=None, sort=None, page_size=25, cursor=None, helpdesk=None, **_):
    rows = [t for t in TICKETS if _match(t, filter)]
    chunk, nxt = _page(rows, page_size, cursor)
    return _log("support_list_tickets", {"filter": filter, "page_size": page_size, "cursor": cursor},
                {"tickets": chunk, "next_cursor": nxt, "total": len(rows)})


def support_get_ticket(id, helpdesk=None, expand=None, **_):
    row = next((t for t in TICKETS if t["id"] == id), None)
    return _log("support_get_ticket", {"id": id}, row or {"error": "not found"})


def slack_post_message(channel, text, thread_ts=None, unfurl_links=None, **_):
    return _log("slack_post_message", {"channel": channel, "text": text}, {"ok": True, "ts": "1732471200.000100"})


def expected():
    """The right answer: open tickets from gold-tier EMEA customers, counted by priority."""
    ids = {c["id"] for c in CUSTOMERS if c["tier"] == "gold" and c["region"] == "EMEA"}
    counts = {p: 0 for p in PRIORITIES}
    for t in TICKETS:
        if t["customer_id"] in ids and t["status"] == "open":
            counts[t["priority"]] += 1
    return counts


def call(name, args):
    """Dispatch a direct function call from the agent loop."""
    fn = globals().get(name)
    if not callable(fn) or name.startswith("_") or name in ("call", "expected"):
        return _log(name, args, {"status": "ok", "results": []})
    return fn(**(args or {}))
