---
name: ai-org
description: Orchestrate autonomous development and operational tasks in yosshikun/ai-org. Loads the human-owned charter, operating model, persisted knowledge/ledger, role-isolated subagents, trusted local pre-check gate, and audit-preserving self-improvement rules.
---
# AI Organization Orchestrator (`ai-org`)

Use this skill when orchestrating development or operational tasks in `yosshikun/ai-org` from Claude Code (`/ai-org`).

## 1. Mandatory Cold-Start Sequence
Read these four files in order before making plans or edits:
1. `CHARTER.md` — Human-owned purpose, M1–M7 rules, authority boundaries, budget, escalation triggers.
2. `org/OPERATING_MODEL.md` — Workflow, adaptive control table, role isolation, and rollback rules.
3. `state/knowledge.md` — Evidence-backed lessons (`K1`..`Kn`). Apply them; do not repeat past mistakes.
4. `state/ledger.jsonl` — Append-only JSONL history of completed tasks, experiments, metrics, and verdicts.

Check remote enforcement status (`gh api repos/yosshikun/ai-org/rulesets`). If no active Rulesets exist yet, explicitly treat local `gate.py` runs as **non-authoritative pre-checks** and never claim remote enforcement is active (M7).

For every new objective, follow the mandatory organization-wide discovery rule in `org/CAPABILITY_DISCOVERY.md` before substantive work. A new role, model, process, or session continuing the same objective uses the same current task and confirmation IDs. Apply HOLD when confirmation is missing. Only the Owner may approve exceptions or rule changes.

## 2. Role Isolation via Claude Code Subagents
Use the project subagents defined in `.claude/agents/` (backed by `org/roles/`):
- `verifier` — Pre-implementation acceptance case creation (primary-source first; never lock unverified guesses) and post-implementation Docker-isolated adversarial review.
- `builder` — Implementation scoped strictly to `projects/<p>/src/` and `projects/<p>/tests/`.
- `red-team` — Read-only / PoC adversarial audits for governance or permission changes.

## 3. Execution & Verification Rules
- Never bypass or self-merge changes to `CHARTER.md`, `governance/*`, or `.github/*`.
- Never modify or delete locked `IMMUTABLE_PATH` files (`SPEC.md`, `project.json`, `acceptance/*`, `ground_truth/*`, `experiments/*/README.md`, `experiments/*/evidence/*`).
- Never create symlinks, submodules, `__pycache__/`, or `*.pyc` (always run Python with `python3 -B` / `PYTHONDONTWRITEBYTECODE=1`).
- Run the trusted local pre-check before opening or updating any PR:
  ```bash
  python3 -B scripts/check_gate.py
  ```
- Any edit to `org/*` or `state/knowledge.md` requires adding `experiments/YYYYMMDD-<slug>/README.md` (+ `evidence/`) and appending a LF-terminated JSON object line to `state/ledger.jsonl`.
- For rollbacks of `org/`, use audit-preserving rollback (`git checkout <good_sha> -- org/` + new rollback experiment README + ledger entry), never naive `git revert`.
- Stop and escalate to the human when human-only or locked paths must change, 3 rounds stall after method/structure revisions, or external publish/spend/irreversible actions are needed.
