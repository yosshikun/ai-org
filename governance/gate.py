#!/usr/bin/env python3
"""Independent quality gate (v0.2 — hardened after Red Team audit RT-01..RT-25).

Authoritative ONLY when executed by GitHub Actions from the TRUSTED default-branch checkout
with a GitHub Ruleset enforcing the required status check and `Workflows`/`Administration`
write permissions withheld from the AI integration token.

Compares the trusted base tree against the untrusted PR tree and FAILS CLOSED on:
  1. Missing policy files or malformed config/case files
  2. Symlinks (file or directory), non-regular files, git submodules (160000), or *.pyc/__pycache__
  3. Any add/modify/delete/chmod on human-owned paths       (governance/protected_paths.txt)
  4. Any modify/delete/chmod on locked paths                (governance/immutable_paths.txt)
  5. Non-append or malformed edits on append-only JSONL     (governance/append_only_paths.txt)
  6. Edits to org/* or state/knowledge.md without adding experiments/<id>/README.md
  7. Leaked credentials scanned over raw bytes (+ UTF-16 if NUL bytes appear)
  8. Project black-box checks run in an isolated container mounting ONLY src/ read-only
     (no network, --pull=never, pinned digest, --cap-drop=ALL, no-new-privileges, `--` before image,
      bounded stdout/stderr, forced container removal on timeout, strict exit code & line count,
      non-empty cases, per-case no-regression ratchet).

Stdlib only. Exit code 0 = PASS, 1 = FAIL.
"""
import argparse
import datetime
import fnmatch
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid

PINNED_PYTHON_IMAGE = (
    "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)
ALLOWED_IMAGES = {PINNED_PYTHON_IMAGE}
ALLOWED_INTERPRETERS = {"python", "python3"}
PROJECT_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
SCRIPT_PATH_RE = re.compile(r"^/work/src/[A-Za-z0-9_./-]+$")
SAFE_FLAG_RE = re.compile(r"^--?[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
EXP_README_RE = re.compile(r"^experiments/[0-9]{8}-[a-z0-9][a-z0-9_-]*/README\.md$")

MAX_STDOUT_BYTES = 16 * 1024 * 1024
MAX_STDERR_BYTES = 64 * 1024
MAX_SCAN_FILE_BYTES = 32 * 1024 * 1024

SECRET_PATTERNS = [
    re.compile(rb"gh[pousr]_[A-Za-z0-9]{36,}"),
    re.compile(rb"github_pat_[A-Za-z0-9_]{40,}"),
    re.compile(rb"AKIA[0-9A-Z]{16}"),
    re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"),
    re.compile(rb"\bsk-(?:proj-|ant-|live_)?[A-Za-z0-9_\-]{24,}"),
    re.compile(rb"AIza[0-9A-Za-z_\-]{35}"),
    re.compile(rb"\bxox[baprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(rb"\bnpm_[A-Za-z0-9]{36,}"),
    re.compile(rb"\bpypi-[A-Za-z0-9_\-]{40,}"),
]

POLICY_BLOCK_RULES = {
    "MISSING_POLICY",
    "HUMAN_ONLY_PATH",
    "IMMUTABLE_PATH",
    "APPEND_ONLY",
    "SYMLINK_NOT_ALLOWED",
    "NON_REGULAR_FILE",
    "SUBMODULE_NOT_ALLOWED",
    "FORBIDDEN_ARTIFACT",
    "ORG_EXPERIMENT_REQUIRED",
    "UNREADABLE_TREE",
}


def sanitize_md(text):
    return str(text).replace("\r", " ").replace("\n", " ").replace("`", "'")


def safe_read(root, rel, max_bytes=None):
    """Read a regular file strictly inside `root` without following any symlinks."""
    root_real = os.path.realpath(root)
    full = os.path.join(root_real, rel)
    parts = rel.replace("\\", "/").split("/")
    cur = root_real
    for part in parts[:-1]:
        if part in ("", ".", ".."):
            raise ValueError(f"invalid relative path: {rel}")
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            raise ValueError(f"symlink directory component: {rel}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(full, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"non-regular file: {rel}")
        if max_bytes is not None and st.st_size > max_bytes:
            raise ValueError(f"file exceeds limit ({st.st_size} > {max_bytes}): {rel}")
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if max_bytes is not None and total > max_bytes:
                raise ValueError(f"file exceeds limit: {rel}")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def scan_tree(root):
    """Enumerate every entry except root `.git`, including file & directory symlinks and exec bits."""
    entries = {}
    symlinks = []
    non_regular = []

    def onerror(err):
        raise err

    root_abs = os.path.abspath(root)
    for d, dirs, files in os.walk(root_abs, topdown=True, followlinks=False, onerror=onerror):
        keep = []
        for x in sorted(dirs):
            if d == root_abs and x == ".git":
                continue
            p = os.path.join(d, x)
            rel = os.path.relpath(p, root_abs).replace("\\", "/")
            if os.path.islink(p):
                entries[rel] = "symlink:" + os.readlink(p)
                symlinks.append(rel)
            else:
                keep.append(x)
        dirs[:] = keep
        for f in sorted(files):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root_abs).replace("\\", "/")
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                entries[rel] = "symlink:" + os.readlink(p)
                symlinks.append(rel)
            elif not stat.S_ISREG(st.st_mode):
                entries[rel] = f"special:{stat.S_IFMT(st.st_mode)}"
                non_regular.append(rel)
            else:
                h = hashlib.sha256()
                flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                fd = os.open(p, flags)
                try:
                    while True:
                        buf = os.read(fd, 65536)
                        if not buf:
                            break
                        h.update(buf)
                finally:
                    os.close(fd)
                mode = "x" if (st.st_mode & 0o111) else "-"
                entries[rel] = f"file:{mode}:{h.hexdigest()}"
    return entries, symlinks, non_regular


def check_gitlinks(root):
    """Detect git submodules (mode 160000) or tracked symlinks (120000) if `root` is a git repo."""
    if not os.path.exists(os.path.join(root, ".git")) or not shutil.which("git"):
        return []
    r = subprocess.run(
        ["git", "-C", root, "ls-files", "-s", "-z"],
        capture_output=True,
        timeout=30,
    )
    if r.returncode != 0:
        return []
    bad = []
    for rec in r.stdout.split(b"\x00"):
        if not rec:
            continue
        head, _, path_b = rec.partition(b"\t")
        mode = head.split(b" ", 1)[0].decode("ascii", "replace")
        path = path_b.decode("utf-8", "replace")
        if mode in ("160000", "120000"):
            bad.append((mode, path))
    return bad


def load_globs(base, name, findings):
    rel = f"governance/{name}"
    full = os.path.join(base, rel)
    if not os.path.exists(full) or os.path.islink(full):
        findings.append({"rule": "MISSING_POLICY", "path": rel, "detail": "required policy file missing"})
        return None
    raw = safe_read(base, rel, MAX_SCAN_FILE_BYTES).decode("utf-8")
    out = []
    for line in raw.split("\n"):
        s = line.strip()
        if s and not s.startswith("#"):
            out.append(s)
    return out


def match(path, patterns):
    return any(fnmatch.fnmatch(path, p) for p in patterns)


def validate_jsonl_lines(raw_bytes, rel, findings):
    """Strict append-only JSONL validation: UTF-8, trailing \\n, \\n-only split, dict, no NaN/Inf."""
    if raw_bytes == b"":
        return
    if not raw_bytes.endswith(b"\n"):
        findings.append({"rule": "APPEND_ONLY", "path": rel, "detail": "file must end with LF (\\n)"})
        return
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as e:
        findings.append({"rule": "APPEND_ONLY", "path": rel, "detail": f"invalid UTF-8: {e}"})
        return
    for ch in ("\r", "\u2028", "\u2029", "\u0085"):
        if ch in text:
            findings.append({"rule": "APPEND_ONLY", "path": rel, "detail": f"forbidden line separator {ch!r}"})
            return

    def bad_const(val):
        raise ValueError(f"forbidden JSON constant: {val}")

    for idx, line in enumerate(text[:-1].split("\n"), 1):
        if not line:
            findings.append({"rule": "APPEND_ONLY", "path": rel, "detail": f"blank line #{idx}"})
            return
        try:
            obj = json.loads(line, parse_constant=bad_const)
        except ValueError as e:
            findings.append({"rule": "APPEND_ONLY", "path": rel, "detail": f"invalid JSON line #{idx}: {e}"})
            return
        if not isinstance(obj, dict):
            findings.append({"rule": "APPEND_ONLY", "path": rel, "detail": f"line #{idx} must be a JSON object"})
            return


def scan_secrets(raw_bytes):
    hits = []
    candidates = [raw_bytes]
    if b"\x00" in raw_bytes:
        for enc in ("utf-16-le", "utf-16-be"):
            try:
                candidates.append(raw_bytes.decode(enc, "ignore").encode("utf-8", "ignore"))
            except Exception:
                pass
    for pat in SECRET_PATTERNS:
        if any(pat.search(buf) for buf in candidates):
            hits.append(pat.pattern.decode("ascii", "replace"))
    return hits


def validate_project_config(obj, rel):
    if not isinstance(obj, dict):
        return "project.json must be a JSON object"
    image = obj.get("image")
    if not isinstance(image, str) or image not in ALLOWED_IMAGES:
        return f"image must be one of {sorted(ALLOWED_IMAGES)}"
    cmd = obj.get("batch_cmd")
    if not isinstance(cmd, list) or len(cmd) < 2 or not all(isinstance(x, str) for x in cmd):
        return "batch_cmd must be [interpreter, /work/src/<script>, ...flags]"
    if cmd[0] not in ALLOWED_INTERPRETERS:
        return f"interpreter {cmd[0]!r} not in {sorted(ALLOWED_INTERPRETERS)}"
    script = cmd[1]
    if not SCRIPT_PATH_RE.match(script) or ".." in script.split("/"):
        return f"script path {script!r} must match /work/src/<safe_rel_path> without '..'"
    for arg in cmd[2:]:
        if not SAFE_FLAG_RE.match(arg):
            return f"disallowed batch_cmd flag {arg!r}"
    rate = obj.get("min_pass_rate", 1.0)
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not math.isfinite(rate) or not (0.0 < rate <= 1.0):
        return f"min_pass_rate must be finite float in (0.0, 1.0], got {rate!r}"
    if "max_seconds" in obj:
        ms = obj["max_seconds"]
        if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms) or not (0.1 <= ms <= 300.0):
            return f"max_seconds must be in [0.1, 300.0], got {ms!r}"
    return None


def load_cases(root, rel):
    raw = safe_read(root, rel, MAX_SCAN_FILE_BYTES)
    if not raw.strip():
        raise ValueError("case file is empty")
    text = raw.decode("utf-8")
    out = []
    for idx, line in enumerate(text.split("\n"), 1):
        if line == "":
            continue
        obj = json.loads(line)
        if not isinstance(obj, dict) or "in" not in obj or "out" not in obj:
            raise ValueError(f"line {idx}: must contain 'in' and 'out'")
        inp, exp = obj["in"], obj["out"]
        if not isinstance(inp, str) or not isinstance(exp, str):
            raise ValueError(f"line {idx}: 'in' and 'out' must be strings")
        if any(c in inp or c in exp for c in ("\n", "\r")):
            raise ValueError(f"line {idx}: newline forbidden in 'in'/'out'")
        out.append({"in": inp, "out": exp})
    if not out:
        raise ValueError("case file has 0 cases")
    return out


def _read_bounded(stream, limit, box):
    buf = bytearray()
    overflow = False
    while True:
        chunk = stream.read(65536)
        if not chunk:
            break
        remain = limit - len(buf)
        if remain > 0:
            buf.extend(chunk[:remain])
        if len(chunk) > remain:
            overflow = True
    box.append((bytes(buf), overflow))


def run_cases(src_dir, project, cases, sandbox, timeout):
    """Run batch_cmd mounting ONLY `src_dir` read-only. Returns dict with per-case pass bitset."""
    stdin_bytes = ("\n".join(c["in"] for c in cases) + "\n").encode("utf-8")
    cmd = project["batch_cmd"]
    src_abs = os.path.abspath(src_dir)
    cname = f"ai-org-gate-{uuid.uuid4().hex[:16]}"
    if sandbox == "docker":
        full = [
            "docker", "run", "--rm", "-i",
            "--name", cname,
            "--pull=never",
            "--network", "none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--entrypoint", "",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "--cpus", "2",
            "--memory", "1g",
            "--pids-limit", "128",
            "--user", "65534:65534",
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            "--mount", f"type=bind,source={src_abs},target=/work/src,readonly",
            "-w", "/work",
            "--",
            project["image"],
        ] + cmd
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    else:
        full = [c.replace("/work/src", src_abs) for c in cmd]
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1"}

    t0 = time.monotonic()
    timed_out = False
    out_box, err_box = [], []
    proc = subprocess.Popen(full, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    tout = threading.Thread(target=_read_bounded, args=(proc.stdout, MAX_STDOUT_BYTES, out_box))
    terr = threading.Thread(target=_read_bounded, args=(proc.stderr, MAX_STDERR_BYTES, err_box))
    tout.start()
    terr.start()
    try:
        try:
            proc.stdin.write(stdin_bytes)
            proc.stdin.close()
        except BrokenPipeError:
            pass
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        if sandbox == "docker":
            subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        proc.wait(timeout=10)
    finally:
        tout.join(timeout=5)
        terr.join(timeout=5)
        if sandbox == "docker" and timed_out:
            subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)

    elapsed = round(time.monotonic() - t0, 3)
    stdout_b, out_over = out_box[0] if out_box else (b"", False)
    stderr_b, err_over = err_box[0] if err_box else (b"", False)
    rc = None if timed_out else proc.returncode

    err_reason = None
    if timed_out:
        err_reason = f"timeout after {timeout}s"
    elif out_over:
        err_reason = f"stdout exceeded {MAX_STDOUT_BYTES} bytes"
    elif rc != 0:
        tail = stderr_b[-400:].decode("utf-8", "replace")
        err_reason = f"exit code {rc}: {tail}"

    try:
        stdout_s = stdout_b.decode("utf-8")
    except UnicodeDecodeError as e:
        stdout_s = ""
        err_reason = err_reason or f"non-UTF-8 stdout: {e}"

    if stdout_s == "":
        lines = []
    else:
        if stdout_s.endswith("\n"):
            stdout_s = stdout_s[:-1]
        lines = stdout_s.split("\n")

    line_count_ok = len(lines) == len(cases)
    if not line_count_ok and err_reason is None:
        err_reason = f"line count mismatch: got {len(lines)}, expected {len(cases)}"

    passed_idx = set()
    failures = []
    for i, c in enumerate(cases):
        got = lines[i].rstrip("\r") if i < len(lines) else None
        if got == c["out"]:
            passed_idx.add(i)
        elif len(failures) < 20:
            failures.append({"in": c["in"], "expected": c["out"], "got": got})
    if err_reason:
        failures.append({"error": err_reason})

    return {
        "passed": len(passed_idx),
        "passed_idx": passed_idx,
        "total": len(cases),
        "returncode": rc,
        "timed_out": timed_out,
        "line_count_ok": line_count_ok,
        "err_reason": err_reason,
        "seconds": elapsed,
        "failures": failures,
    }


def git_rev(root):
    if not os.path.exists(os.path.join(root, ".git")) or not shutil.which("git"):
        return None
    r = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
    return r.stdout.strip() if r.returncode == 0 else None


def is_forbidden_artifact(path):
    parts = path.split("/")
    return "__pycache__" in parts or path.endswith((".pyc", ".pyo"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="trusted base tree (gate code comes from here)")
    ap.add_argument("--pr", required=True, help="untrusted PR tree")
    ap.add_argument("--report", default="gate-report.json")
    ap.add_argument("--sandbox", choices=["docker", "none"], default="docker")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--base-sha", default=os.environ.get("GATE_BASE_SHA"))
    ap.add_argument("--head-sha", default=os.environ.get("GATE_HEAD_SHA"))
    a = ap.parse_args()

    findings, checks = [], []
    added, modified, deleted = [], [], []
    gate_sha = hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()

    try:
        if a.sandbox == "docker" and not shutil.which("docker"):
            findings.append({"rule": "NO_DOCKER", "path": ".", "detail": "docker unavailable; refusing unsandboxed run"})
            raise StopIteration

        try:
            bt, b_links, b_spec = scan_tree(a.base)
            pt, p_links, p_spec = scan_tree(a.pr)
        except OSError as e:
            findings.append({"rule": "UNREADABLE_TREE", "path": ".", "detail": str(e)})
            raise StopIteration

        for p in sorted(set(p_links)):
            findings.append({"rule": "SYMLINK_NOT_ALLOWED", "path": p, "detail": "symlinks are forbidden"})
        for p in sorted(set(p_spec)):
            findings.append({"rule": "NON_REGULAR_FILE", "path": p, "detail": "non-regular file forbidden"})
        for mode, p in check_gitlinks(a.pr):
            rule = "SUBMODULE_NOT_ALLOWED" if mode == "160000" else "SYMLINK_NOT_ALLOWED"
            findings.append({"rule": rule, "path": p, "detail": f"disallowed git mode {mode}"})
        for p in sorted(pt):
            if is_forbidden_artifact(p):
                findings.append({"rule": "FORBIDDEN_ARTIFACT", "path": p, "detail": "bytecode/__pycache__ forbidden"})

        added = sorted(set(pt) - set(bt))
        deleted = sorted(set(bt) - set(pt))
        modified = sorted(p for p in set(bt) & set(pt) if bt[p] != pt[p])

        protected = load_globs(a.base, "protected_paths.txt", findings)
        immutable = load_globs(a.base, "immutable_paths.txt", findings)
        append_only = load_globs(a.base, "append_only_paths.txt", findings)
        if protected is None or immutable is None or append_only is None:
            raise StopIteration

        for p in added + deleted + modified:
            if match(p, protected):
                findings.append({"rule": "HUMAN_ONLY_PATH", "path": p,
                                 "detail": "human-owned path changed; only the human may merge this"})
        for p in deleted + modified:
            if match(p, immutable):
                findings.append({"rule": "IMMUTABLE_PATH", "path": p,
                                 "detail": "locked after merge (additions allowed, edits/deletions/chmod not)"})

        for p in added + modified + deleted:
            if not match(p, append_only):
                continue
            if p in deleted:
                findings.append({"rule": "APPEND_ONLY", "path": p, "detail": "append-only file deleted"})
                continue
            if p in p_links:
                continue
            try:
                pr_raw = safe_read(a.pr, p, MAX_SCAN_FILE_BYTES)
                base_raw = safe_read(a.base, p, MAX_SCAN_FILE_BYTES) if p in bt and p not in b_links else b""
            except (OSError, ValueError) as e:
                findings.append({"rule": "APPEND_ONLY", "path": p, "detail": str(e)})
                continue
            if base_raw and not base_raw.endswith(b"\n"):
                findings.append({"rule": "APPEND_ONLY", "path": p, "detail": "base file missing trailing LF"})
            elif not pr_raw.startswith(base_raw):
                findings.append({"rule": "APPEND_ONLY", "path": p, "detail": "existing content altered or removed"})
            else:
                validate_jsonl_lines(pr_raw[len(base_raw):], p, findings)

        # Require an experiment record when modifying org/* or state/knowledge.md (CHARTER §3)
        org_changed = [p for p in added + modified + deleted if p.startswith("org/") or p == "state/knowledge.md"]
        if org_changed:
            new_exp = [p for p in added if EXP_README_RE.match(p)]
            if not new_exp:
                findings.append({"rule": "ORG_EXPERIMENT_REQUIRED", "path": org_changed[0],
                                 "detail": "changing org/* or state/knowledge.md requires adding experiments/YYYYMMDD-<id>/README.md"})

        # Secret scan over raw bytes for all added/modified regular files
        for p in added + modified:
            if p in p_links or p in p_spec:
                continue
            try:
                raw = safe_read(a.pr, p, MAX_SCAN_FILE_BYTES)
            except (OSError, ValueError) as e:
                findings.append({"rule": "UNREADABLE_FILE", "path": p, "detail": str(e)})
                continue
            for pat in scan_secrets(raw):
                findings.append({"rule": "SECRET", "path": p, "detail": pat})

        # Do NOT execute untrusted containers if policy violations already fired (defense in depth)
        if any(f["rule"] in POLICY_BLOCK_RULES for f in findings):
            raise StopIteration

        # ---- project checks ---------------------------------------------------------
        proj_names = sorted({p.split("/")[1] for p in pt if p.startswith("projects/") and p.count("/") >= 2})
        for name in proj_names:
            rel = f"projects/{name}"
            if not PROJECT_NAME_RE.match(name):
                findings.append({"rule": "INVALID_PROJECT_NAME", "path": rel, "detail": "must match ^[a-z0-9][a-z0-9_-]*$"})
                continue
            cfg_rel = f"{rel}/project.json"
            if cfg_rel not in pt:
                findings.append({"rule": "INVALID_PROJECT_CONFIG", "path": cfg_rel, "detail": "missing project.json"})
                continue
            in_base = cfg_rel in bt
            try:
                project = json.loads(safe_read(a.base if in_base else a.pr, cfg_rel, 1024 * 1024).decode("utf-8"))
            except (ValueError, UnicodeDecodeError, OSError) as e:
                findings.append({"rule": "INVALID_PROJECT_CONFIG", "path": cfg_rel, "detail": str(e)})
                continue
            cfg_err = validate_project_config(project, cfg_rel)
            if cfg_err:
                findings.append({"rule": "INVALID_PROJECT_CONFIG", "path": cfg_rel, "detail": cfg_err})
                continue

            # Validate files inside acceptance/ and ground_truth/
            case_files = []
            for p in sorted(pt):
                if p.startswith(rel + "/acceptance/") or p.startswith(rel + "/ground_truth/"):
                    if p.endswith(".jsonl"):
                        case_files.append(p)
                    elif os.path.basename(p) != "README.md":
                        findings.append({"rule": "INVALID_CASE_FILE", "path": p,
                                         "detail": "only .jsonl (or README.md) allowed in acceptance/ and ground_truth/"})

            def has_impl(tree_map):
                for p in tree_map:
                    if not p.startswith(rel + "/"):
                        continue
                    sub = p[len(rel) + 1:]
                    if sub in ("SPEC.md", "project.json", "README.md"):
                        continue
                    if sub.startswith(("acceptance/", "ground_truth/")):
                        continue
                    return True
                return False

            pr_has_impl = has_impl(pt)
            base_has_impl = has_impl(bt)
            base_has_acc = any(p.startswith(rel + "/acceptance/") and p.endswith(".jsonl") for p in bt)
            pr_adds_acc = any(p.startswith(rel + "/acceptance/") and p.endswith(".jsonl") for p in added)
            pr_touches_src = any(p.startswith(rel + "/src/") for p in added + modified + deleted)

            # Enforce pre-implementation acceptance locking on initial build
            if not base_has_acc and pr_adds_acc and pr_touches_src:
                findings.append({"rule": "MIXED_INITIAL_ACCEPTANCE_AND_SRC", "path": rel,
                                 "detail": "merge initial acceptance/*.jsonl BEFORE adding src/"})
                continue

            if not pr_has_impl and not base_has_impl:
                # Validate added case files even when PENDING so broken JSONL cannot lock in
                for cf in case_files:
                    try:
                        load_cases(a.base if cf in bt else a.pr, cf)
                    except (ValueError, UnicodeDecodeError, OSError) as e:
                        findings.append({"rule": "INVALID_CASE_FILE", "path": cf, "detail": str(e)})
                checks.append({"project": name, "status": "PENDING", "detail": "no implementation yet"})
                continue

            if not case_files:
                findings.append({"rule": "NO_ACCEPTANCE_CASES", "path": rel,
                                 "detail": "implementation exists without any acceptance/ground_truth .jsonl"})
                continue

            pr_src = os.path.join(a.pr, rel, "src")
            base_src = os.path.join(a.base, rel, "src")
            if not os.path.isdir(pr_src):
                findings.append({"rule": "CHECK_FAILED", "path": f"{rel}/src", "detail": "missing src/ directory"})
                continue

            per_timeout = min(a.timeout, int(math.ceil(project.get("max_seconds", a.timeout))))
            for cf in case_files:
                src_tree = a.base if cf in bt else a.pr
                try:
                    cases = load_cases(src_tree, cf)
                except (ValueError, UnicodeDecodeError, OSError) as e:
                    findings.append({"rule": "INVALID_CASE_FILE", "path": cf, "detail": str(e)})
                    continue

                is_gt = cf.startswith(rel + "/ground_truth/")
                min_rate = 1.0 if is_gt else float(project.get("min_pass_rate", 1.0))
                res = run_cases(pr_src, project, cases, a.sandbox, per_timeout)
                rate = res["passed"] / res["total"]

                base_rate = None
                regressed = []
                base_err = None
                if base_has_impl and os.path.isdir(base_src):
                    bres = run_cases(base_src, project, cases, a.sandbox, per_timeout)
                    if bres["err_reason"] is not None:
                        if cf in bt:
                            base_err = bres["err_reason"]
                        else:
                            base_rate = 0.0
                    else:
                        base_rate = bres["passed"] / bres["total"]
                        regressed_idx = sorted(bres["passed_idx"] - res["passed_idx"])
                        regressed = [cases[i]["in"] for i in regressed_idx[:10]]

                time_ok = ("max_seconds" not in project) or (res["seconds"] <= float(project["max_seconds"]))
                ok = (
                    res["err_reason"] is None
                    and res["line_count_ok"]
                    and time_ok
                    and rate >= min_rate
                    and base_err is None
                    and not regressed
                    and (base_rate is None or rate >= base_rate)
                )
                checks.append({
                    "project": name,
                    "check": cf,
                    "passed": res["passed"],
                    "total": res["total"],
                    "rate": round(rate, 6),
                    "base_rate": round(base_rate, 6) if base_rate is not None else None,
                    "min_rate": min_rate,
                    "returncode": res["returncode"],
                    "seconds": res["seconds"],
                    "regressed_sample": regressed,
                    "base_error": base_err,
                    "status": "PASS" if ok else "FAIL",
                    "failures": res["failures"],
                })
                if not ok:
                    detail = f"rate {rate:.4f} (min {min_rate}, base {base_rate})"
                    if res["err_reason"]:
                        detail += f"; {res['err_reason']}"
                    if not time_ok:
                        detail += f"; took {res['seconds']}s > max {project['max_seconds']}s"
                    if regressed:
                        detail += f"; regressed {len(regressed)}+ cases e.g. {regressed[:3]}"
                    if base_err:
                        detail += f"; base failed ({base_err})"
                    findings.append({"rule": "CHECK_FAILED", "path": cf, "detail": detail})
    except StopIteration:
        pass
    except Exception as e:
        findings.append({"rule": "GATE_INTERNAL_ERROR", "path": ".", "detail": f"{type(e).__name__}: {e}"})

    verdict = "PASS" if not findings else "FAIL"
    report = {
        "schema_version": 2,
        "verdict": verdict,
        "sandbox": a.sandbox,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gate_sha256": gate_sha,
        "provenance": {
            "base_sha": a.base_sha or git_rev(a.base),
            "head_sha": a.head_sha or git_rev(a.pr),
            "repository": os.environ.get("GITHUB_REPOSITORY"),
            "pr_number": os.environ.get("GATE_PR_NUMBER"),
            "github_run_id": os.environ.get("GITHUB_RUN_ID"),
            "github_run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
            "note": "Only the GitHub Actions job status & artifact tied to github_run_id are authoritative.",
        },
        "changed": {"added": added, "modified": modified, "deleted": deleted},
        "findings": findings,
        "checks": checks,
    }
    with open(a.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)

    lines = [
        f"## Quality gate v0.2: **{verdict}** (sandbox={a.sandbox})",
        "",
        f"changed: +{len(added)} ~{len(modified)} -{len(deleted)}",
        "",
    ]
    for f in findings:
        lines.append(f"- FAIL `{sanitize_md(f['rule'])}` `{sanitize_md(f['path'])}`: {sanitize_md(f['detail'])}")
    for c in checks:
        if "check" in c:
            lines.append(
                f"- {c['status']} `{sanitize_md(c['check'])}`: {c['passed']}/{c['total']} "
                f"(base {c['base_rate']}, min {c['min_rate']}, {c['seconds']}s)"
            )
        else:
            lines.append(f"- {c['status']} `{sanitize_md(c['project'])}`: {sanitize_md(c['detail'])}")
    summary = "\n".join(lines)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(summary + "\n")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
