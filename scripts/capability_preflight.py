#!/usr/bin/env python3
"""Read-only external signals and shared, task-bound discovery receipts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from uuid import uuid4


REPO = Path(__file__).resolve().parent.parent
DEFAULT_STORE = Path.home() / ".ai-org" / "capability-discovery.sqlite3"
SCOPES = ("releases", "applications", "methods")
NATIVE_CLIENTS = ("codex", "claude", "antigravity")
SIGNALS = {
    "openai": "https://openai.com/news/rss.xml",
    "anthropic": "https://www.anthropic.com/news",
    "google": "https://ai.google.dev/gemini-api/docs/changelog",
    "github": "https://api.github.com/search/repositories",
}
MAX_SOURCE_BYTES = 2_000_000
MAX_RECEIPT_BYTES = 64_000
TASK_PATTERN = r"[a-z0-9][a-z0-9._-]{0,79}"
TASK_ENV = "AI_ORG_DISCOVERY_TASK"
RUN_ENV = "AI_ORG_DISCOVERY_RUN"
HOLD_REASON = "ai-org discovery HOLD: a current confirmation is required for this task"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY,
    task TEXT NOT NULL,
    run TEXT NOT NULL,
    at TEXT NOT NULL,
    phase TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_task ON events(task, seq);
CREATE INDEX IF NOT EXISTS events_phase ON events(phase, seq);
CREATE INDEX IF NOT EXISTS events_run ON events(run, phase);
CREATE TABLE IF NOT EXISTS observations (
    url TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    first_run TEXT NOT NULL,
    PRIMARY KEY(url, fingerprint)
);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Only metadata with a public provenance belongs here; keep local access private too.
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    os.close(fd)
    db = sqlite3.connect(str(path), timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.executescript(_SCHEMA)
    return db


def latest(db, task):
    return db.execute(
        "SELECT * FROM events WHERE task = ? ORDER BY seq DESC LIMIT 1", (task,)
    ).fetchone()


def latest_ready(db):
    return db.execute(
        """SELECT finished.* FROM events AS finished
           JOIN events AS started ON started.run = finished.run AND started.phase = 'probing'
           WHERE finished.phase = 'ready' ORDER BY started.seq DESC LIMIT 1"""
    ).fetchone()


def append(db, task, run, phase, body):
    db.execute(
        "INSERT INTO events(task, run, at, phase, body) VALUES (?, ?, ?, ?, ?)",
        (task, run, now(), phase, json.dumps(body, ensure_ascii=False)),
    )


def require(db, task, run, *phases):
    row = latest(db, task)
    if not row or row["run"] != run or row["phase"] not in phases:
        observed = row["phase"] if row else "unchecked"
        raise ValueError(f"confirmation ID must be current and in state {' or '.join(phases)} (current: {observed})")
    return row


def current_confirmation(path):
    task = os.environ.get(TASK_ENV, "")
    run = os.environ.get(RUN_ENV, "")
    if not re.fullmatch(TASK_PATTERN, task) or not re.fullmatch(r"[a-f0-9]{32}", run):
        raise ValueError("missing task binding; use the organization launcher")
    with closing(read_only_store(path)) as db:
        return require(db, task, run, "ready")


def read_only_store(path):
    db = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=1)
    db.row_factory = sqlite3.Row
    return db


def read_signal(name, url):
    request = Request(url, headers={"User-Agent": "ai-org-capability-preflight/1"})
    with urlopen(request, timeout=7) as response:
        payload = response.read(MAX_SOURCE_BYTES + 1)
        observed_url = response.geturl()
        if urlsplit(observed_url).scheme != "https":
            raise ValueError("source resolved to a URL outside HTTPS")
    if not payload or len(payload) > MAX_SOURCE_BYTES:
        raise ValueError("empty or oversized response")
    if name == "github":
        result = json.loads(payload)
        if result.get("incomplete_results") is not False or not isinstance(result.get("items"), list):
            raise ValueError("incomplete GitHub result")
        items = [
            {"url": item["html_url"], "pushed_at": item["pushed_at"]}
            for item in result["items"]
        ]
        payload = json.dumps(items, sort_keys=True).encode()
    else:
        items = []
    return {"source": observed_url, "sha256": hashlib.sha256(payload).hexdigest(), "items": items}


def probe(since):
    # Provider queries are public and never contain the task ID, prompt, or path.
    query = {
        "q": f'"agent skills" pushed:>={since[:10]}',
        "sort": "updated",
        "per_page": 10,
    }
    sources = dict(SIGNALS)
    sources["github"] += "?" + urlencode(query)
    outcomes = {}
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        futures = {name: pool.submit(read_signal, name, url) for name, url in sources.items()}
        for name, future in futures.items():
            try:
                outcomes[name] = future.result()
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                outcomes[name] = {"source": sources[name], "error": type(exc).__name__}
    return outcomes


def summary(row):
    if row is None:
        return {"status": "unchecked"}
    return dict(row) | {"body": json.loads(row["body"])}


def begin(db, task, retry=False):
    db.execute("BEGIN IMMEDIATE")
    row = latest(db, task)
    if row and row["phase"] not in ("closed", "unavailable") and not retry:
        db.commit()
        return summary(row)
    if retry and (not row or row["phase"] not in ("probing", "review", "unavailable")):
        raise ValueError("retry requires an unfinished confirmation")
    prior = latest_ready(db)
    observed_at = now()
    previous = json.loads(prior["body"]) if prior else {}
    since = previous.get("observed_at") or (
        datetime.fromisoformat(observed_at) - timedelta(days=7)
    ).isoformat(timespec="seconds")
    run = uuid4().hex
    append(db, task, run, "probing", {"since": since})
    db.commit()

    signals = probe(since)
    for name, signal in signals.items():
        if "sha256" in signal:
            signal["changed"] = signal["sha256"] != previous.get("signals", {}).get(name, {}).get("sha256")
    phase = "unavailable" if any("error" in value for value in signals.values()) else "review"
    body = {
        "since": since,
        "observed_at": observed_at,
        "from_run": prior["run"] if prior else None,
        "signals": signals,
        "required_search_scopes": SCOPES,
    }
    db.execute("BEGIN IMMEDIATE")
    require(db, task, run, "probing")
    append(db, task, run, phase, body)
    db.commit()
    return summary(latest(db, task))


def canonical_url(value):
    if not isinstance(value, str) or len(value) > 1_000 or any(c.isspace() for c in value):
        raise ValueError("source URL must be a public HTTPS URL")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https" or not parsed.hostname or "." not in parsed.hostname
        or parsed.username is not None or parsed.port not in (None, 443)
    ):
        raise ValueError("source URL must be a public HTTPS URL")
    query = urlencode([
        (key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ])
    return urlunsplit(("https", parsed.hostname, parsed.path.rstrip("/") or "/", query, ""))


def bounded_text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"receipt text must contain 1–{limit} characters")
    return value.strip()


def validate_receipt(receipt):
    if not isinstance(receipt, dict) or set(receipt) != set(SCOPES):
        raise ValueError(f"receipt requires exactly these search scopes: {', '.join(SCOPES)}")
    for scope in SCOPES:
        section = receipt[scope]
        if not isinstance(section, dict) or set(section) != {"queries", "findings"}:
            raise ValueError(f"{scope} requires public search queries and primary-source findings")
        queries, findings = section["queries"], section["findings"]
        if not isinstance(queries, list) or not 1 <= len(queries) <= 12:
            raise ValueError(f"{scope} requires 1–12 actual search queries")
        if not isinstance(findings, list) or not 1 <= len(findings) <= 20:
            raise ValueError(f"{scope} requires 1–20 observations, including sources checked for no delta")
        section["queries"] = [bounded_text(query, 350) for query in queries]
        for item in findings:
            if not isinstance(item, dict) or set(item) != {"url", "revision", "note"}:
                raise ValueError(f"{scope} observations require URL, defensible revision and evidence note")
            canonical_url(item["url"])
            item["revision"] = bounded_text(item["revision"], 160)
            item["note"] = bounded_text(item["note"], 600)
    return receipt


def finish(db, task, run, receipt):
    receipt = validate_receipt(receipt)
    db.execute("BEGIN IMMEDIATE")
    review = require(db, task, run, "review")
    body = json.loads(review["body"])
    fresh = 0
    for section in receipt.values():
        for item in section["findings"]:
            cursor = db.execute(
                "INSERT OR IGNORE INTO observations VALUES (?, ?, ?)",
                (canonical_url(item["url"]), item["revision"], run),
            )
            fresh += cursor.rowcount
    body.update({"search_receipt": receipt, "new_source_revisions": fresh})
    append(db, task, run, "ready", body)
    db.commit()
    return summary(latest(db, task))


def end(db, task, run, phase, reason=None):
    db.execute("BEGIN IMMEDIATE")
    if phase == "closed":
        require(db, task, run, "probing", "review", "unavailable", "ready")
    else:
        require(db, task, run, "review")
    append(db, task, run, phase, {"reason": reason} if reason else {})
    db.commit()


def hook(client):
    # Hook input may contain the entire user prompt. Never persist or forward it.
    event = json.load(sys.stdin)
    message = (
        "ai-org external discovery: before a new development, research, or creative task use "
        f"{REPO / 'org' / 'CAPABILITY_DISCOVERY.md'} and obtain a task-bound READY confirmation. "
        "Continue an open task with its existing ID. On HOLD report the missing check and stop "
        "substantive task actions. Keep prompts and private details out of searches/receipts."
    )
    if client == "antigravity" and event.get("hookEventName") == "SessionStart":
        print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": message}}]}))
    elif client != "antigravity" and event.get("hook_event_name") == "UserPromptSubmit":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit", "additionalContext": message,
        }}))


def policy_hook(client, store, expected_event=None):
    """Enforce a current task binding when invoked by the approved client hook."""
    event_name = None
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise ValueError("invalid hook event")
        event_name = event.get("hookEventName" if client == "antigravity" else "hook_event_name")
        supported = ("PreInvocation", "PreToolUse") if client == "antigravity" else ("UserPromptSubmit", "PreToolUse")
        if event_name not in supported or (expected_event and event_name != expected_event):
            raise ValueError("unknown hook event")
        current_confirmation(store)
    except (ValueError, OSError, sqlite3.Error):
        if client == "antigravity":
            print(antigravity_hold(expected_event or event_name))
            return 0
        print(HOLD_REASON, file=sys.stderr)
        return 2
    print("{}")
    return 0


def antigravity_hold(event):
    if event == "PreInvocation":
        return json.dumps({
            "injectSteps": [{"errorMessage": {"userMessage": HOLD_REASON}}],
            "terminationBehavior": "terminate",
        })
    return json.dumps({"decision": "deny", "reason": HOLD_REASON})


def hook_config(client, enforce=False, store=DEFAULT_STORE):
    script = REPO / "scripts" / "capability_preflight.py"
    action = "policy-hook" if enforce else "hook"
    args = [sys.executable, "-B", str(script)]
    if store != DEFAULT_STORE:
        args += ["--store", str(store.absolute())]
    command = shlex.join([*args, action, client])
    if enforce and client != "antigravity":
        command += " || exit 2"
    handler = {"type": "command", "command": command}
    if client == "antigravity":
        if not enforce:
            return {"ai-org-capability-discovery": {"SessionStart": [handler]}}
        def guarded(event):
            fallback = shlex.quote(antigravity_hold(event))
            return handler | {"command": f"{command} --event {event} || printf '%s\\n' {fallback}"}
        events = {
            "PreInvocation": [guarded("PreInvocation")],
            "PreToolUse": [{"matcher": "*", "hooks": [guarded("PreToolUse")]}],
        }
        return {"ai-org-capability-discovery": events}
    events = ("UserPromptSubmit", "PreToolUse") if enforce else ("UserPromptSubmit",)
    return {"hooks": {name: [{"hooks": [handler | {"timeout": 5}]}] for name in events}}


def task_id(value):
    if not re.fullmatch(TASK_PATTERN, value):
        raise argparse.ArgumentTypeError("use an opaque lowercase task ID (1–80 letters/digits/._-)")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("hook", "policy-hook", "hook-config"):
        commands.add_parser(name).add_argument("client", choices=NATIVE_CLIENTS)
    commands.choices["hook-config"].add_argument("--enforce", action="store_true")
    commands.choices["policy-hook"].add_argument("--event", choices=("PreInvocation", "PreToolUse"))
    commands.add_parser("current")
    commands.add_parser("latest")
    show = commands.add_parser("show")
    show.add_argument("run")
    for name in ("begin", "record", "status", "unavailable", "close", "run"):
        command = commands.add_parser(name)
        command.add_argument("task", type=task_id)
        if name in ("record", "close", "unavailable", "run"):
            command.add_argument("run")
        if name == "unavailable":
            command.add_argument("reason")
        if name == "begin":
            command.add_argument("--retry", action="store_true")
        if name == "run":
            command.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.action == "hook":
            hook(args.client)
            return 0
        if args.action == "policy-hook":
            return policy_hook(args.client, args.store, args.event)
        if args.action == "hook-config":
            print(json.dumps(hook_config(args.client, args.enforce, args.store), indent=2))
            return 0
        if args.action == "current":
            confirmation = current_confirmation(args.store)
            print(json.dumps({key: confirmation[key] for key in ("task", "run", "phase")}))
            return 0
        if args.action == "run":
            argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
            if not argv:
                raise ValueError("run requires an explicit executable and arguments")
            with closing(read_only_store(args.store)) as db:
                require(db, args.task, args.run, "ready")
            environment = dict(os.environ)
            environment.update({TASK_ENV: args.task, RUN_ENV: args.run})
            os.execvpe(argv[0], argv, environment)
        db = connect(args.store)
        try:
            result = {}
            if args.action == "begin":
                result = begin(db, args.task, args.retry)
            elif args.action == "status":
                result = summary(latest(db, args.task))
            elif args.action == "latest":
                result = summary(latest_ready(db))
            elif args.action == "show":
                rows = db.execute("SELECT * FROM events WHERE run = ? ORDER BY seq", (args.run,))
                events = [summary(row) for row in rows]
                result = {"phase": events[-1]["phase"], "events": events} if events else {"status": "unknown"}
            elif args.action == "record":
                payload = sys.stdin.buffer.read(MAX_RECEIPT_BYTES + 1)
                if len(payload) > MAX_RECEIPT_BYTES:
                    raise ValueError("receipt too large")
                result = finish(db, args.task, args.run, json.loads(payload))
            elif args.action in ("close", "unavailable"):
                reason = bounded_text(args.reason, 300) if args.action == "unavailable" else None
                end(db, args.task, args.run, "closed" if args.action == "close" else "unavailable", reason)
                result = summary(latest(db, args.task))
            else:
                raise AssertionError(args.action)
        finally:
            db.close()
        print(json.dumps(result, ensure_ascii=False))
        if args.action in ("close", "show"):
            return 0 if "phase" in result else 1
        return 0 if result.get("phase") == "ready" else 1
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"discovery HOLD: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
