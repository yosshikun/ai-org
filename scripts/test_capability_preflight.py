"""Regression checks for discovery state transitions, reuse and entry wiring."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import capability_preflight as preflight


RECEIPT = {
    scope: {
        "queries": ["public capability example"],
        "findings": [{
            "url": "https://example.org/research#evidence",
            "revision": "2026-12-14",
            "note": "test observation",
        }],
    }
    for scope in preflight.SCOPES
}
SIGNALS = {"github": {"sha256": "same-hash"}}


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = self.root / "state.sqlite3"

    def call(self, *args, stdin=None, cwd=None, binding=None):
        env = dict(os.environ)
        for key in (preflight.TASK_ENV, preflight.RUN_ENV):
            env.pop(key, None)
        if binding:
            env.update(dict(zip((preflight.TASK_ENV, preflight.RUN_ENV), binding)))
        return subprocess.run(
            [sys.executable, "-B", str(Path(preflight.__file__)), "--store", str(self.store), *args],
            input=stdin, text=True, capture_output=True, cwd=cwd, timeout=15, env=env,
        )

    def test_run_holds_before_review_allows_after_record_and_holds_after_close(self):
        artifact = self.root / "task-side-effect.txt"
        def launch(run):
            return self.call(
                "run", "test-task", run, "--", sys.executable, "-B", "-c",
                "from pathlib import Path; import sys; Path(sys.argv[1]).write_text('ran')",
                str(artifact), cwd=self.root,
            )

        self.assertEqual(launch("unchecked").returncode, 2)
        self.assertFalse(artifact.exists())
        with preflight.connect(self.store) as db, patch.object(preflight, "probe", return_value=copy.deepcopy(SIGNALS)):
            start = preflight.begin(db, "test-task")
        self.assertEqual(start["phase"], "review")
        self.assertEqual(launch(start["run"]).returncode, 2)
        self.assertFalse(artifact.exists())
        stale = self.call("record", "test-task", "stale", stdin=json.dumps(RECEIPT))
        self.assertEqual(stale.returncode, 2)
        partial = self.call("record", "test-task", start["run"], stdin=json.dumps({"releases": RECEIPT["releases"]}))
        self.assertEqual(partial.returncode, 2)
        completed = self.call("record", "test-task", start["run"], stdin=json.dumps(RECEIPT))
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["body"]["new_source_revisions"], 1)
        self.assertEqual(launch(start["run"]).returncode, 0)
        self.assertEqual(artifact.read_text(), "ran")
        self.assertEqual(self.call("close", "test-task", start["run"]).returncode, 0)
        self.assertEqual(self.call("status", "test-task").returncode, 1)
        self.assertEqual(launch(start["run"]).returncode, 2)
        with preflight.connect(self.store) as db, patch.object(preflight, "probe", return_value=copy.deepcopy(SIGNALS)):
            second = preflight.begin(db, "test-task")
            preflight.finish(db, "test-task", second["run"], copy.deepcopy(RECEIPT))
        self.assertEqual(launch(start["run"]).returncode, 2)
        self.assertEqual(launch(second["run"]).returncode, 0)
        history = json.loads(self.call("show", start["run"]).stdout)["events"]
        self.assertEqual([item["phase"] for item in history], ["probing", "review", "ready", "closed"])

    def test_reuses_same_task_and_retains_changed_revision_across_tasks(self):
        with preflight.connect(self.store) as db, patch.object(preflight, "probe", side_effect=lambda _: copy.deepcopy(SIGNALS)) as probe:
            start = preflight.begin(db, "first")
            first = preflight.finish(db, "first", start["run"], copy.deepcopy(RECEIPT))
            self.assertEqual(first["body"]["new_source_revisions"], 1)
            self.assertEqual(preflight.begin(db, "first")["run"], start["run"])
            self.assertEqual(probe.call_count, 1)

            other = preflight.begin(db, "second")
            self.assertEqual(other["body"]["from_run"], start["run"])
            self.assertFalse(other["body"]["signals"]["github"]["changed"])
            findings = copy.deepcopy(RECEIPT)
            findings["releases"]["findings"][0]["url"] = "https://EXAMPLE.org/research/?utm_source=test#other"
            findings["methods"]["findings"][0]["revision"] = "2026-12-15"
            result = preflight.finish(db, "second", other["run"], findings)
            self.assertEqual(result["body"]["new_source_revisions"], 1)
            self.assertEqual(probe.call_count, 2)

    def test_unavailable_source_cannot_be_recorded_as_ready(self):
        with preflight.connect(self.store) as db, patch.object(preflight, "probe", return_value={"github": {"error": "TimeoutError"}}):
            start = preflight.begin(db, "test-task")
        self.assertEqual(start["phase"], "unavailable")
        self.assertEqual(self.call("record", "test-task", start["run"], stdin=json.dumps(RECEIPT)).returncode, 2)
        self.assertEqual(self.call("run", "test-task", start["run"], "--", "true").returncode, 2)
        self.assertEqual(self.call("close", "test-task", start["run"]).returncode, 0)

    def test_corrupt_store_holds(self):
        self.store.write_text("not a database", encoding="utf-8")
        self.assertEqual(self.call("run", "test-task", "unchecked", "--", "true").returncode, 2)

    def test_late_record_does_not_regress_shared_watermark(self):
        with preflight.connect(self.store) as db, patch.object(preflight, "probe", side_effect=lambda _: copy.deepcopy(SIGNALS)):
            first = preflight.begin(db, "first")
            second = preflight.begin(db, "second")
            preflight.finish(db, "second", second["run"], copy.deepcopy(RECEIPT))
            preflight.finish(db, "first", first["run"], copy.deepcopy(RECEIPT))
            next_start = preflight.begin(db, "third")
            self.assertEqual(next_start["body"]["from_run"], second["run"])

    def test_native_formats_never_copy_prompt(self):
        for client, input_key, event, output_key in (
            ("codex", "hook_event_name", "UserPromptSubmit", "hookSpecificOutput"),
            ("claude", "hook_event_name", "UserPromptSubmit", "hookSpecificOutput"),
            ("antigravity", "hookEventName", "SessionStart", "injectSteps"),
        ):
            with self.subTest(client=client):
                config = self.call("hook-config", client)
                self.assertEqual(config.returncode, 0)
                self.assertIn(event, config.stdout)
                response = self.call("hook", client, stdin=json.dumps({
                    input_key: event, "prompt": "PRIVATE", "lastUserInput": "PRIVATE",
                }))
                self.assertEqual(response.returncode, 0)
                self.assertIn(output_key, json.loads(response.stdout))
                self.assertNotIn("PRIVATE", response.stdout)
        self.assertFalse(self.store.exists())

    def test_wrapper_hands_confirmation_to_new_process_and_directory(self):
        with preflight.connect(self.store) as db, patch.object(preflight, "probe", return_value=copy.deepcopy(SIGNALS)):
            first = preflight.begin(db, "handed-task")
            preflight.finish(db, "handed-task", first["run"], copy.deepcopy(RECEIPT))
        subproject = self.root / "subproject"
        subproject.mkdir()
        result = self.call(
            "run", "handed-task", first["run"], "--", sys.executable, "-B",
            str(Path(preflight.__file__)), "--store", str(self.store), "current", cwd=subproject,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "task": "handed-task", "run": first["run"], "phase": "ready",
        })
        self.assertEqual(self.call("current").returncode, 2)
        self.assertEqual(self.call("current", binding=("different-task", first["run"])).returncode, 2)
        self.assertEqual(self.call("close", "handed-task", first["run"]).returncode, 0)
        self.assertEqual(self.call("current", binding=("handed-task", first["run"])).returncode, 2)

    def test_strict_hooks_check_binding_and_use_native_denial_formats(self):
        with preflight.connect(self.store) as db, patch.object(preflight, "probe", return_value=copy.deepcopy(SIGNALS)):
            first = preflight.begin(db, "strict-task")
            preflight.finish(db, "strict-task", first["run"], copy.deepcopy(RECEIPT))
        binding = ("strict-task", first["run"])
        for client, key, event in (
            ("codex", "hook_event_name", "UserPromptSubmit"),
            ("claude", "hook_event_name", "PreToolUse"),
            ("antigravity", "hookEventName", "PreInvocation"),
            ("antigravity", "hookEventName", "PreToolUse"),
        ):
            with self.subTest(client=client, event=event):
                payload = json.dumps({key: event, "prompt": "PRIVATE"})
                handler = ["policy-hook", client]
                if client == "antigravity":
                    handler += ["--event", event]
                allowed = self.call(*handler, stdin=payload, binding=binding)
                self.assertEqual(allowed.returncode, 0, allowed.stderr)
                self.assertEqual(json.loads(allowed.stdout), {})
                rejected = self.call(*handler, stdin=payload)
                malformed = self.call(*handler, stdin="{", binding=binding)
                if client == "antigravity":
                    self.assertEqual(rejected.returncode, 0)
                    decision = (
                        ("terminationBehavior", "terminate") if event == "PreInvocation"
                        else ("decision", "deny")
                    )
                    self.assertEqual(json.loads(rejected.stdout)[decision[0]], decision[1])
                    self.assertEqual(json.loads(malformed.stdout)[decision[0]], decision[1])
                else:
                    self.assertEqual(rejected.returncode, 2)
                    self.assertEqual(malformed.returncode, 2)
                    self.assertIn("HOLD", rejected.stderr)
                self.assertNotIn("PRIVATE", rejected.stdout + rejected.stderr)

    def test_strict_readout_cannot_create_a_missing_store(self):
        result = self.call("current", binding=("some-task", "a" * 32))
        self.assertEqual(result.returncode, 2)
        result = self.call("run", "some-task", "a" * 32, "--", sys.executable, "--version")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.store.exists())

    def test_antigravity_shell_supplies_denial_on_python_start_failure(self):
        with patch.object(sys, "executable", str(self.root / "missing-python")):
            config = preflight.hook_config("antigravity", enforce=True, store=self.store)
        events = config["ai-org-capability-discovery"]
        pre_tool = events["PreToolUse"][0]
        self.assertEqual(pre_tool["matcher"], "*")
        for handler, key, value in (
            (events["PreInvocation"][0], "terminationBehavior", "terminate"),
            (pre_tool["hooks"][0], "decision", "deny"),
        ):
            result = subprocess.run(handler["command"], shell=True, text=True, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)[key], value)


if __name__ == "__main__":
    unittest.main()
