"""A 150-tool catalog that looks like 15 connected services, plus 5 agent tasks with mocked tool results.

Every tool has a realistic description and schema (about 200-300 tokens each), so the
full catalog costs what a real multi-server MCP setup would. Tool names are prefixed
by service, as Google's best practices suggest.
"""
import copy

SERVICES = {
    "github": {"res": [("issue", ["title", "body", "labels", "assignee", "state"]),
                       ("pull_request", ["title", "head_branch", "base_branch", "reviewers", "draft"])],
               "label": "GitHub", "scope": "repo"},
    "slack": {"res": [("channel", ["name", "topic", "is_private", "members"]),
                      ("reminder", ["text", "time", "user"])],
              "label": "Slack", "scope": "workspace"},
    "billing": {"res": [("invoice", ["customer_id", "line_items", "currency", "due_date", "status"]),
                        ("customer", ["name", "email", "payment_method", "tax_id"])],
                "label": "Billing", "scope": "account"},
    "finance": {"res": [("ledger_entry", ["account", "amount", "currency", "memo", "posted_date"]),
                        ("budget", ["department", "amount", "period", "owner"])],
                "label": "Finance", "scope": "entity"},
    "docs": {"res": [("document", ["title", "content", "folder", "owners"]),
                     ("comment", ["document_id", "text", "anchor", "resolved"])],
             "label": "Docs", "scope": "workspace"},
    "calendar": {"res": [("event", ["title", "start", "end", "attendees", "location"]),
                         ("calendar", ["name", "timezone", "color", "visibility"])],
                 "label": "Calendar", "scope": "user"},
    "email": {"res": [("draft", ["to", "subject", "body", "cc"]),
                      ("label", ["name", "color", "visibility", "parent"])],
              "label": "Email", "scope": "mailbox"},
    "crm": {"res": [("customer", ["name", "industry", "owner", "tier", "region"]),
                    ("deal", ["name", "amount", "stage", "close_date", "owner"])],
            "label": "CRM", "scope": "org"},
    "support": {"res": [("ticket", ["subject", "description", "priority", "status", "customer_id"]),
                        ("macro", ["name", "actions", "active", "category"])],
                "label": "Support desk", "scope": "helpdesk"},
    "ci": {"res": [("run", ["pipeline", "branch", "commit_sha", "status", "trigger"]),
                   ("pipeline", ["name", "repo", "schedule", "config_path"])],
           "label": "CI", "scope": "project"},
    "jira": {"res": [("issue", ["project", "summary", "description", "issue_type", "priority"]),
                     ("sprint", ["name", "start_date", "end_date", "goal"])],
             "label": "Jira", "scope": "site"},
    "hr": {"res": [("employee", ["name", "title", "manager", "department", "start_date"]),
                   ("time_off_request", ["employee_id", "start_date", "end_date", "type"])],
           "label": "HR", "scope": "company"},
    "drive": {"res": [("file", ["name", "parent_folder", "mime_type", "shared_with"]),
                      ("folder", ["name", "parent_folder", "color", "shared_with"])],
              "label": "Drive", "scope": "drive"},
    "analytics": {"res": [("report", ["name", "metrics", "dimensions", "date_range"]),
                          ("dashboard", ["name", "widgets", "owner", "refresh_interval"])],
                  "label": "Analytics", "scope": "property"},
    "inventory": {"res": [("item", ["sku", "name", "quantity", "warehouse", "reorder_point"]),
                          ("purchase_order", ["supplier", "items", "expected_date", "status"])],
                  "label": "Inventory", "scope": "warehouse"},
}

# Hand-written tools the tasks need, plus near-duplicates, replacing generated ones.
CUSTOM = {
    "slack": [
        ("slack_post_message", "Post a message to a Slack channel as the workspace bot. Supports plain text and "
         "mrkdwn formatting, thread replies, and link unfurling.",
         {"channel": ("string", "Channel name without the # sign, for example 'incidents'."),
          "text": ("string", "Message text. Supports Slack mrkdwn."),
          "thread_ts": ("string", "Optional timestamp of a parent message to reply in its thread."),
          "unfurl_links": ("boolean", "Whether Slack should show link previews.")}, ["channel", "text"]),
        ("slack_search_messages", "Search messages across channels the bot can read. Returns matching messages "
         "with channel, author and timestamp.",
         {"query": ("string", "Search query. Supports from:, in: and before: modifiers."),
          "count": ("integer", "Maximum results to return, 1 to 100.")}, ["query"]),
    ],
    "finance": [
        ("finance_convert_currency", "Convert an amount between two currencies using the treasury team's daily "
         "mid-market rate. Returns the converted amount and the rate used.",
         {"amount": ("number", "Amount to convert."),
          "from_currency": ("string", "ISO 4217 code of the source currency, for example 'USD'."),
          "to_currency": ("string", "ISO 4217 code of the target currency, for example 'EUR'."),
          "date": ("string", "Optional rate date in YYYY-MM-DD. Defaults to today.")},
         ["amount", "from_currency", "to_currency"]),
    ],
    "docs": [
        ("docs_search_documents", "Full-text search over documents in the shared workspace. Returns titles, "
         "links, owners and last-modified times, ranked by relevance.",
         {"query": ("string", "Words to search for in titles and content."),
          "owner": ("string", "Optional owner email to filter by."),
          "limit": ("integer", "Maximum results, 1 to 50.")}, ["query"]),
    ],
    "email": [
        ("email_send_message", "Send an email from the user's mailbox. The message is sent immediately and "
         "saved to Sent. Supports CC, BCC and plain-text or HTML bodies.",
         {"to": ("array", "Recipient email addresses."),
          "subject": ("string", "Subject line."),
          "body": ("string", "Message body."),
          "cc": ("array", "Optional CC addresses."),
          "html": ("boolean", "Set true if body is HTML.")}, ["to", "subject", "body"]),
    ],
    "hr": [
        ("hr_lookup_directory", "Look up a person in the company directory by name. Returns email, title, "
         "team, manager and time zone.",
         {"name": ("string", "Full or partial name."),
          "limit": ("integer", "Maximum results, 1 to 20.")}, ["name"]),
    ],
}

FIELD_DOCS = {
    "title": "Short human-readable title.", "body": "Main text body. Supports Markdown.",
    "labels": "List of label names to apply.", "assignee": "Username or email of the assignee.",
    "state": "Lifecycle state, for example 'open' or 'closed'.", "status": "Current status value.",
    "owner": "Owner's name or email.", "amount": "Monetary amount in the record's currency.",
    "currency": "ISO 4217 currency code.", "name": "Display name.", "email": "Email address.",
    "start": "Start time in ISO 8601 with offset.", "end": "End time in ISO 8601 with offset.",
    "attendees": "List of attendee email addresses.", "customer_id": "ID of the related customer.",
    "priority": "Priority, one of 'low', 'medium', 'high', 'urgent'.",
}


def _ptype(field):
    if field in ("labels", "reviewers", "members", "attendees", "line_items", "owners", "to", "cc",
                 "metrics", "dimensions", "widgets", "actions", "items", "shared_with"):
        return {"type": "array", "items": {"type": "string"}}
    if field in ("amount", "quantity", "reorder_point"):
        return {"type": "number"}
    if field in ("draft", "is_private", "resolved", "active"):
        return {"type": "boolean"}
    return {"type": "string"}


def _prop(field, label):
    p = _ptype(field)
    p["description"] = FIELD_DOCS.get(field, f"The {field.replace('_', ' ')} of the {label} record.")
    return p


def _gen(service, spec):
    label, scope = spec["label"], spec["scope"]
    out = []
    for res, fields in spec["res"]:
        noun = res.replace("_", " ")
        plural = res + ("es" if res.endswith(("s", "sh", "ch")) else "s")
        props = {f: _prop(f, noun) for f in fields}
        idp = {"type": "string", "description": f"Unique ID of the {noun}."}
        scope_p = {"type": "string", "description": f"The {label} {scope} to operate in. Defaults to the "
                   f"connected {scope}."}
        out += [
            (f"{service}_list_{plural}",
             f"List {plural.replace('_', ' ')} in {label}, newest first. Supports filtering by any field, "
             f"sorting, and cursor pagination. Use this to find {noun} IDs before calling other {label} tools.",
             {scope: scope_p, "filter": {"type": "object", "description": "Field-value pairs to match exactly.",
                                         "properties": {f: _ptype(f) for f in fields}},
              "sort": {"type": "string", "enum": ["created_desc", "created_asc", "updated_desc"],
                       "description": "Sort order."},
              "page_size": {"type": "integer", "description": "Results per page, 1 to 100. Default 25."},
              "cursor": {"type": "string", "description": "Cursor from a previous page."}}, []),
            (f"{service}_get_{res}",
             f"Get one {noun} from {label} by ID, with all fields. Optionally expand related records.",
             {"id": idp, scope: scope_p,
              "expand": {"type": "array", "items": {"type": "string"},
                         "description": "Related records to inline in the response."}}, ["id"]),
            (f"{service}_create_{res}",
             f"Create a new {noun} in {label}. Returns the created record with its ID and URL. "
             f"Fails if a required field is missing or a referenced record does not exist.",
             {scope: scope_p, **props}, [fields[0]]),
            (f"{service}_update_{res}",
             f"Update fields on an existing {noun} in {label}. Only the fields you pass are changed. "
             f"Returns the updated record.",
             {"id": idp, **props}, ["id"]),
            (f"{service}_delete_{res}",
             f"Delete a {noun} from {label}. Deletions are soft for 30 days and can be restored by an admin. "
             f"Use dry_run to preview what would be removed.",
             {"id": idp, "reason": {"type": "string", "description": "Why the record is being deleted (audit log)."},
              "dry_run": {"type": "boolean", "description": "Preview only; nothing is deleted."}}, ["id"]),
        ]
    return out


def _decl(name, desc, props, required):
    schema_props = {}
    for k, v in props.items():
        if isinstance(v, tuple):
            t, d = v
            schema_props[k] = {"type": t, "description": d}
            if t == "array":
                schema_props[k]["items"] = {"type": "string"}
        else:
            schema_props[k] = v
    return {"type": "function", "name": name, "description": desc,
            "parameters": {"type": "object", "properties": schema_props, "required": required}}


def build_catalog():
    tools = []
    for service, spec in SERVICES.items():
        gen = _gen(service, spec)
        custom = CUSTOM.get(service, [])
        # replace delete tools first so each service stays at 10 tools
        keep = [g for g in gen if "_delete_" not in g[0]]
        dels = [g for g in gen if "_delete_" in g[0]]
        items = custom + keep + dels
        items = items[:10]
        tools += [_decl(*i) for i in items]
    assert len(tools) == 150, len(tools)
    assert len({t["name"] for t in tools}) == 150
    return tools


# ---------------- Tasks ----------------
# Each task: prompt, the tools it needs, mocked results, and a check on the run.

TASKS = [
    {
        "id": "issue_to_slack",
        "prompt": "Find the open GitHub issue labeled 'p0' in the northwind/fleet-api repo and post its title "
                  "to the #incidents Slack channel.",
        "needs": ["github_list_issues", "slack_post_message"],
        "mocks": {
            "github_list_issues": {"issues": [{"id": "1842", "title": "Fleet API returns 502 on /v2/routes",
                                               "labels": ["p0", "api"], "state": "open"}]},
            "slack_post_message": {"ok": True, "ts": "1732471200.000100"},
        },
        "check": lambda calls, text: any(
            c["name"] == "slack_post_message" and "incidents" in str(c["args"].get("channel", ""))
            and "502" in str(c["args"].get("text", "")) for c in calls),
    },
    {
        "id": "invoice_to_eur",
        "prompt": "What is the total of billing invoice INV-2291 in euros?",
        "needs": ["billing_get_invoice", "finance_convert_currency"],
        "mocks": {
            "billing_get_invoice": {"id": "INV-2291", "total": 12400, "currency": "USD", "status": "open"},
            "finance_convert_currency": {"amount": 11408.0, "currency": "EUR", "rate": 0.92},
        },
        "check": lambda calls, text: "11,408" in text or "11408" in text,
    },
    {
        "id": "meeting_and_agenda",
        "prompt": "Schedule a 30-minute meeting with Dana Kim next Tuesday at 10:00 her time, and email her the "
                  "link to the 'Q4 planning' doc.",
        "needs": ["hr_lookup_directory", "docs_search_documents", "calendar_create_event", "email_send_message"],
        "mocks": {
            "hr_lookup_directory": {"results": [{"name": "Dana Kim", "email": "dana.kim@northwind.example",
                                                 "time_zone": "America/Chicago"}]},
            "docs_search_documents": {"results": [{"title": "Q4 planning", "url": "https://docs.example/d/q4plan"}]},
            "calendar_create_event": {"id": "evt_77", "status": "confirmed"},
            "email_send_message": {"id": "msg_31", "status": "sent"},
        },
        "check": lambda calls, text: (
            any(c["name"] == "calendar_create_event" and "2026-12-01" in str(c["args"].get("start", ""))
                for c in calls)
            and any(c["name"] == "email_send_message" and "q4plan" in str(c["args"].get("body", ""))
                    for c in calls)),
    },
    {
        "id": "crm_owner_tickets",
        "prompt": "Who owns the customer Acme Logistics in the CRM, and how many open support tickets do they have?",
        "needs": ["crm_list_customers", "support_list_tickets"],
        "alt_ok": {"crm_list_customers": ["crm_get_customer"]},
        "mocks": {
            "crm_list_customers": {"customers": [{"id": "cus_118", "name": "Acme Logistics", "owner": "Priya Shah",
                                                  "tier": "gold"}]},
            "crm_get_customer": {"id": "cus_118", "name": "Acme Logistics", "owner": "Priya Shah", "tier": "gold"},
            "support_list_tickets": {"tickets": [
                {"id": "T-1", "customer_id": "cus_118", "customer": "Acme Logistics", "status": "open",
                 "subject": "Robot 14 stops at dock door"},
                {"id": "T-2", "customer_id": "cus_118", "customer": "Acme Logistics", "status": "open",
                 "subject": "Fleet dashboard login loop"},
                {"id": "T-3", "customer_id": "cus_118", "customer": "Acme Logistics", "status": "open",
                 "subject": "Invoice shows wrong site address"}], "total_open": 3},
            "support_get_ticket": {"id": "T-1", "customer_id": "cus_118", "status": "open"},
        },
        "check": lambda calls, text: "Priya" in text and ("3" in text or "three" in text.lower()),
    },
    {
        "id": "failed_build_ticket",
        "prompt": "The nightly build is failing. Create a Jira bug in project OPS that links the latest failed CI run.",
        "needs": ["ci_list_runs", "jira_create_issue"],
        "mocks": {
            "ci_list_runs": {"runs": [{"id": "run_9921", "pipeline": "nightly", "status": "failed",
                                       "url": "https://ci.example/runs/9921"}]},
            "jira_create_issue": {"key": "OPS-412", "url": "https://jira.example/OPS-412"},
        },
        "check": lambda calls, text: any(
            c["name"] == "jira_create_issue" and "OPS" in str(c["args"].get("project", ""))
            and "9921" in str(c["args"]) for c in calls),
    },
]

REQUIRED = sorted({n for t in TASKS for n in t["needs"]})


def subset(n, catalog):
    """Return n tools that always include every tool the tasks need."""
    by_name = {t["name"]: t for t in catalog}
    must = [by_name[n_] for n_ in REQUIRED] + [by_name["crm_get_customer"]]
    rest = [t for t in catalog if t["name"] not in {m["name"] for m in must}]
    # Keep near-duplicates (billing_get_customer, etc.) in the larger sets by taking rest in catalog order
    return must + rest[: max(0, n - len(must))]


def deferred(tools):
    out = [{"type": "tool_search"}]
    for t in tools:
        t = copy.deepcopy(t)
        t["defer_loading"] = True
        out.append(t)
    return out


if __name__ == "__main__":
    import json
    cat = build_catalog()
    print(len(cat), "tools;", len(json.dumps(cat)), "chars;", "required:", REQUIRED)
