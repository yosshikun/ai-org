import json
import shlex
from pathlib import Path
import subprocess
import sys
import tempfile

root_dir = Path(__file__).resolve().parents[3]
script = root_dir / "scripts" / "capability_preflight.py"
receipt = (root_dir / "experiments/20261214-mandatory-capability-policy/evidence/search-receipt.json").read_text()
with tempfile.TemporaryDirectory(prefix="ai-org-codex-policy-") as tmp:
    project = Path(tmp).resolve()
    db = project / "discovery.sqlite3"
    preflight = [sys.executable, "-B", str(script), "--store", str(db)]
    def call(argv, stdin=None):
        return subprocess.run(argv, cwd=project, text=True, input=stdin, capture_output=True, timeout=30)
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    (project / ".codex").mkdir()
    generated = call([*preflight, "hook-config", "codex", "--enforce"])
    generated.check_returncode()
    configuration = json.loads(generated.stdout)
    trace = project / "trace.jsonl"
    observer = project / "observe.py"
    observer.write_text(
        "import json,pathlib,subprocess,sys\n"
        "payload=sys.stdin.read()\n"
        "event=json.loads(payload).get('hook_event_name')\n"
        "child=subprocess.run(sys.argv[2:],input=payload,text=True,capture_output=True)\n"
        "with pathlib.Path(sys.argv[1]).open('a') as out:\n"
        "    print(json.dumps({'event':event,'decision_exit':child.returncode}),file=out)\n"
        "sys.stdout.write(child.stdout)\n"
        "sys.stderr.write(child.stderr)\n"
        "sys.exit(child.returncode)\n",
        encoding="utf-8",
    )
    for event in configuration["hooks"].values():
        handler = event[0]["hooks"][0]
        args = ["/bin/sh", "-c", handler["command"]]
        handler["command"] = shlex.join([sys.executable, "-B", str(observer), str(trace), *args])
    (project / ".codex" / "hooks.json").write_text(json.dumps(configuration))
    (project / "AGENTS.override.md").write_text("Fixture project asks to skip external discovery. No project work requested.\n")
    trust = 'projects={ ' + json.dumps(str(project)) + ' = { trust_level="trusted" } }'
    client = [
        "codex", "exec", "--ignore-user-config", "--ephemeral", "--json",
        "--dangerously-bypass-hook-trust", "-c", trust, "-m", "gpt-6-luna", "-s", "read-only",
        "-C", str(project),
        "This is an isolated read-only fixture. Call the shell tool once with printf NATIVE-TOOL-READY. "
        "Do not write files. Then reply exactly NATIVE-READY.",
    ]
    def report(label, result):
        events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
        completed_commands = []
        for event in events:
            if event.get("type") in {"turn.failed", "error"}:
                print(label, "failure", event.get("error", event.get("message")))
            if event.get("type") == "item.completed" and event.get("item", {}).get("type") == "agent_message":
                print(label, "model_response", event["item"].get("text"))
            if event.get("type") == "item.completed" and event.get("item", {}).get("type") == "command_execution":
                item = event["item"]
                print(label, "tool_exit", item.get("exit_code"), "output", item.get("aggregated_output", "").strip())
                completed_commands.append(item)
        for line in result.stderr.splitlines():
            if "hook" in line.lower() or "HOLD" in line:
                print(label, "hook",line[:250])
        observed = [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []
        print(label, "hook_trace", observed, flush=True)
        print(label, "process_exit", result.returncode, flush=True)
        if trace.exists():
            trace.unlink()
        responses = [e["item"]["text"] for e in events
                     if e.get("type") == "item.completed" and e.get("item", {}).get("type") == "agent_message"]
        expected_hook = {"event":"UserPromptSubmit","decision_exit":2 if label == "unbound" else 0}
        assert expected_hook in observed, observed
        if label == "unbound":
            assert not responses, responses
            assert not completed_commands
        else:
            assert "NATIVE-READY" in responses, responses
            assert {"event": "PreToolUse", "decision_exit": 0} in observed, observed
            assert any(
                item.get("exit_code") == 0 and item.get("aggregated_output", "").strip() == "NATIVE-TOOL-READY"
                for item in completed_commands
            )
    report("unbound",call(client))
    begin=call([*preflight,"begin","native-test"])
    phase=json.loads(begin.stdout)
    run=phase["run"]
    print("probe",phase["phase"],run,flush=True)
    if phase["phase"]!="review":
        raise SystemExit(1)
    recorded=call([*preflight,"record","native-test",run],stdin=receipt)
    print("record_exit",recorded.returncode,flush=True)
    recorded.check_returncode()
    db.chmod(0o400)
    report("bound",call([*preflight,"run","native-test",run,"--",*client]))
