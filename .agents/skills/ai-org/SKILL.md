---
name: ai-org
description: Orchestrate autonomous development and operational tasks in yosshikun/ai-org across Antigravity, OpenAI Codex, Claude Code, and compatible agents. Enforces the cold-start sequence, role isolation, trusted local pre-check gate, and audit-preserving self-improvement rules.
---
# AI Organization Orchestrator (`ai-org`)

Use this skill when working inside the `yosshikun/ai-org` repository with any Agent Skills-compatible coding agent (OpenAI Codex CLI, Claude Code, Antigravity, Cursor, Gemini CLI, etc.).

## 1. Mandatory Cold-Start Sequence
Read these four files in order before making plans or edits:
1. `CHARTER.md` — Human-owned purpose, M1–M7 rules, authority boundaries, budget, escalation triggers.
2. `org/OPERATING_MODEL.md` — Workflow, adaptive control table, role isolation, and rollback rules.
3. `state/knowledge.md` — Evidence-backed lessons (`K1`..`Kn`). Apply them; do not repeat past mistakes.
4. `state/ledger.jsonl` — Append-only JSONL history of completed tasks, experiments, metrics, and verdicts.

Check remote enforcement status (`gh api repos/yosshikun/ai-org/rulesets`). If no active Rulesets exist yet, explicitly treat local `gate.py` runs as **non-authoritative pre-checks** and never claim remote enforcement is active (M7).

For every new objective, follow the mandatory organization-wide discovery rule in `org/CAPABILITY_DISCOVERY.md` before substantive work. A new role, model, process, or session continuing the same objective uses the same current task and confirmation IDs. Apply HOLD when confirmation is missing. Only the Owner may approve exceptions or rule changes.

## 2. Standard Execution Discipline
- **Respect protected & locked paths:**
  - Never modify `CHARTER.md`, `governance/*`, `.github/*`, `.gitmodules`, `.gitattributes`, or `CODEOWNERS` directly for self-merge (human-only).
  - Never modify or delete locked `projects/*/SPEC.md`, `project.json`, `acceptance/*`, `ground_truth/*`, `experiments/*/README.md`, or `experiments/*/evidence/*`.
  - Append only valid LF-terminated JSON objects to `state/ledger.jsonl`.
  - Never create symlinks, git submodules, `__pycache__/`, or `*.pyc`.
- **Isolate roles in fresh contexts:**
  - Follow `org/roles/verifier.md` for pre-implementation acceptance cases (verify primary sources; never lock unverified parametric guesses into `IMMUTABLE_PATH`) and post-implementation Docker-isolated adversarial review.
  - Follow `org/roles/builder.md` scoped strictly to `projects/<p>/src/` and `projects/<p>/tests/`.
  - Follow `org/roles/red_team.md` for governance/permission changes and periodic audits.
- **Run the trusted local pre-check gate before opening or updating a PR:**
  ```bash
  python3 -B scripts/check_gate.py
  ```
  (This extracts the trusted `origin/main` or `main` commit into a clean temporary directory and runs that trusted `governance/gate.py` against the working tree with Docker isolation.)
- **Self-improvement & audit-preserving rollback:**
  - Any change to `org/*` or `state/knowledge.md` MUST add `experiments/YYYYMMDD-<slug>/README.md` (with raw evidence in `evidence/`) and append a JSON object line to `state/ledger.jsonl`.
  - To roll back a degraded `org/` change without violating `IMMUTABLE_PATH`, never run naive `git revert`: run `git checkout <good_sha> -- org/`, add `experiments/YYYYMMDD-rollback-<id>/README.md`, append to `state/ledger.jsonl`, and pass `python3 -B scripts/check_gate.py`.
- **Escalate to the human** when human-only or locked paths need modification, requirements conflict, 3 rounds stall after method/structure changes, or external publish/spend/irreversible actions are required.
