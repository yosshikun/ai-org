"""Exercise the proposed CLI against current sources from two working directories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time


HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[2] / "scripts" / "capability_preflight.py"
RECEIPT = (HERE / "search-receipt.json").read_text(encoding="utf-8")


def main():
    with tempfile.TemporaryDirectory(prefix="ai-org-discovery-run-") as tmp:
        root = Path(tmp)
        (root / "project-a").mkdir()
        (root / "project-b").mkdir()
        store = root / "shared.sqlite3"
        marker = root / "launch"

        def command(*args, cwd="project-a", stdin=None):
            start = time.monotonic()
            out = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "--store", str(store), *args],
                input=stdin, capture_output=True, text=True, timeout=25, cwd=root / cwd,
            )
            value = json.loads(out.stdout) if out.stdout else {}
            print(
                f"{cwd} {args[0]} exit={out.returncode} phase={value.get('phase', '—')} "
                f"seconds={time.monotonic() - start:.3f}", flush=True,
            )
            return out.returncode, value

        def launch(task, run, cwd):
            return command(
                "run", task, run, "--", sys.executable, "-B", "-c",
                "from pathlib import Path;import sys;Path(sys.argv[1]).touch()", str(marker), cwd=cwd,
            )[0]

        rc, before = command("begin", "pilot-a")
        assert rc == 1 and before["phase"] == "review", before
        signals = before["body"]["signals"]
        assert len(signals) == 4 and all("sha256" in signal for signal in signals.values())
        run = before["run"]
        print("live sources:", ",".join(signals), "run_id:", run, flush=True)
        assert launch("pilot-a", run, "project-a") == 2 and not marker.exists()
        rc, after = command("record", "pilot-a", run, stdin=RECEIPT)
        assert rc == 0 and after["body"]["new_source_revisions"] == 13
        assert command("begin", "pilot-a", cwd="project-b")[1]["run"] == run
        assert launch("pilot-a", run, "project-b") == 0 and marker.exists()
        assert launch("pilot-b", run, "project-b") == 2
        rc, second = command("begin", "pilot-b", cwd="project-b")
        assert rc == 1 and second["phase"] == "review" and second["body"]["from_run"] == run
        assert launch("pilot-b", second["run"], "project-b") == 2
        assert command("close", "pilot-a", run, cwd="project-b")[0] == 0
        assert launch("pilot-a", run, "project-a") == 2
        history = command("show", run)[1]["events"]
        assert [event["phase"] for event in history] == ["probing", "review", "ready", "closed"]
        print("shared confirmation reused; separate task and closed task held; 13 first-seen revisions; history reconciled")


if __name__ == "__main__":
    main()
