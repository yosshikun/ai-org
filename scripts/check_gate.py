#!/usr/bin/env python3
"""Cross-agent local pre-check wrapper for yosshikun/ai-org (NON-AUTHORITATIVE).

Works identically from Antigravity, OpenAI Codex (CLI/Web), Claude Code, Cursor,
or a manual terminal. Always extracts the trusted base commit (`origin/main` or
`main`) into a clean temporary directory via `git archive` and executes THAT
trusted checkout's `governance/gate.py` against the current working tree (RT-24).

Authoritative verdict comes ONLY from GitHub Actions `independent-quality-gate`.
"""
import argparse
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

PINNED_PYTHON_IMAGE = (
    "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)


def run_capture(cmd, cwd=None, timeout=30):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def find_repo_root():
    r = run_capture(["git", "rev-parse", "--show-toplevel"])
    if r.returncode != 0:
        raise RuntimeError("Not inside a git repository.")
    return r.stdout.strip()


def resolve_base_ref(repo_root, requested_ref):
    candidates = [requested_ref] if requested_ref else ["origin/main", "main"]
    for ref in candidates:
        r = run_capture(["git", "-C", repo_root, "rev-parse", "--verify", f"{ref}^{{commit}}"])
        if r.returncode == 0:
            return ref, r.stdout.strip()
    raise RuntimeError(f"Could not resolve base ref from candidates: {candidates}")


def docker_available():
    if not shutil.which("docker"):
        return False, "docker CLI not installed"
    try:
        r = run_capture(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=10)
    except Exception as e:
        return False, str(e)
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip().splitlines()
        return False, msg[-1] if msg else f"exit {r.returncode}"
    return True, f"daemon {r.stdout.strip()}"


def image_present():
    try:
        r = run_capture(["docker", "image", "inspect", PINNED_PYTHON_IMAGE], timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def check_env(repo_root):
    print("== ai-org environment check ==")
    print(f"repo_root: {repo_root}")
    print(f"python3:   {sys.version.split()[0]} (PYTHONDONTWRITEBYTECODE={os.environ.get('PYTHONDONTWRITEBYTECODE', '<unset>')})")

    for tool in ("git", "gh", "docker", "codex", "claude"):
        path = shutil.which(tool)
        print(f"tool/{tool:6s}: {path or 'not found'}")

    ok_docker, docker_msg = docker_available()
    print(f"docker:    {'OK (' + docker_msg + ')' if ok_docker else 'UNAVAILABLE (' + docker_msg + ')'}")
    if ok_docker:
        has_img = image_present()
        print(f"sandbox_image: {'PRESENT' if has_img else 'MISSING (run: bash scripts/setup_env.sh)'}")

    agent_files = [
        "AGENTS.md",
        "CLAUDE.md",
        ".agents/skills/ai-org/SKILL.md",
        ".claude/skills/ai-org/SKILL.md",
        ".claude/settings.json",
        "CHARTER.md",
        "org/OPERATING_MODEL.md",
        "governance/gate.py",
    ]
    missing = [p for p in agent_files if not os.path.isfile(os.path.join(repo_root, p))]
    print(f"agent_files: {'OK (all present)' if not missing else 'MISSING: ' + ', '.join(missing)}")

    if shutil.which("gh"):
        try:
            r = run_capture(["gh", "api", "repos/yosshikun/ai-org/rulesets"], timeout=15)
            if r.returncode == 0:
                import json
                rules = json.loads(r.stdout)
                active = [x.get("name") for x in rules if x.get("enforcement") == "active"]
                print(f"remote_rulesets: {len(rules)} total, active={active}")
            else:
                print("remote_rulesets: unavailable (gh not authenticated or offline)")
        except Exception as e:
            print(f"remote_rulesets: check skipped ({e})")
    return 0


def extract_archive(repo_root, commit_sha, dest_dir):
    r = subprocess.run(
        ["git", "-C", repo_root, "archive", "--format=tar", commit_sha],
        capture_output=True,
        timeout=60,
    )
    if r.returncode != 0:
        raise RuntimeError(f"git archive failed: {r.stderr.decode('utf-8', 'replace')}")
    dest_real = os.path.realpath(dest_dir)
    with tarfile.open(fileobj=io.BytesIO(r.stdout), mode="r:") as tf:
        for member in tf.getmembers():
            target = os.path.realpath(os.path.join(dest_real, member.name))
            if target != dest_real and not target.startswith(dest_real + os.sep):
                raise RuntimeError(f"unsafe tar entry: {member.name}")
            if member.issym() or member.islnk():
                raise RuntimeError(f"symlink/hardlink in base archive: {member.name}")
        if sys.version_info >= (3, 12):
            tf.extractall(dest_real, filter="data")
        else:
            tf.extractall(dest_real)


def main():
    ap = argparse.ArgumentParser(description="Run trusted base governance/gate.py against working tree.")
    ap.add_argument("--base-ref", default=None, help="Trusted base git ref (default: origin/main, fallback: main)")
    ap.add_argument("--sandbox", choices=["docker", "none"], default="docker")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--report", default=None, help="Optional path to write gate-report.json")
    ap.add_argument("--pull-image", action="store_true", help="Pull pinned Docker image if missing")
    ap.add_argument("--check-env", action="store_true", help="Print environment diagnostics and exit")
    args = ap.parse_args()

    try:
        repo_root = find_repo_root()
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    if args.check_env:
        return check_env(repo_root)

    if args.sandbox == "docker":
        ok_docker, docker_msg = docker_available()
        if not ok_docker:
            print(
                f"ERROR: Docker unavailable ({docker_msg}). Start Docker or pass --sandbox none for policy-only/unsandboxed local check.",
                file=sys.stderr,
            )
            return 1
        if not image_present():
            if args.pull_image:
                print(f"Pulling pinned sandbox image: {PINNED_PYTHON_IMAGE}")
                pr = subprocess.run(["docker", "pull", "-q", PINNED_PYTHON_IMAGE], timeout=300)
                if pr.returncode != 0:
                    print("ERROR: failed to pull pinned sandbox image.", file=sys.stderr)
                    return 1
            else:
                print(
                    "ERROR: Pinned sandbox image missing locally. Run `bash scripts/setup_env.sh` or re-run with `--pull-image`.",
                    file=sys.stderr,
                )
                return 1

    try:
        base_ref, base_sha = resolve_base_ref(repo_root, args.base_ref)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    head_r = run_capture(["git", "-C", repo_root, "rev-parse", "HEAD"])
    head_sha = head_r.stdout.strip() if head_r.returncode == 0 else None

    with tempfile.TemporaryDirectory(prefix="ai-org-base-") as tmpdir:
        base_dir = os.path.join(tmpdir, "base")
        os.makedirs(base_dir, exist_ok=True)
        extract_archive(repo_root, base_sha, base_dir)
        trusted_gate = os.path.join(base_dir, "governance", "gate.py")
        if not os.path.isfile(trusted_gate):
            print(f"ERROR: governance/gate.py not found in base ref {base_ref} ({base_sha})", file=sys.stderr)
            return 2

        report_path = os.path.abspath(args.report) if args.report else os.path.join(tmpdir, "gate-report.json")
        cmd = [
            sys.executable,
            "-B",
            trusted_gate,
            "--base",
            base_dir,
            "--pr",
            repo_root,
            "--sandbox",
            args.sandbox,
            "--timeout",
            str(args.timeout),
            "--report",
            report_path,
            "--base-sha",
            base_sha,
        ]
        if head_sha:
            cmd.extend(["--head-sha", head_sha])

        print(f"[local pre-check (non-authoritative)] base={base_ref} ({base_sha[:12]}) sandbox={args.sandbox}", flush=True)
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        res = subprocess.run(cmd, env=env)
        return res.returncode


if __name__ == "__main__":
    sys.exit(main())
