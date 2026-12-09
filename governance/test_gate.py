"""Regression & bypass-attempt test suite for governance/gate.py (v0.2).

Run (without writing .pyc):
    python3 -B -m unittest governance/test_gate.py -v
Requires Docker with the pinned python:3.12-slim image already pulled.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "gate.py")
REPO = os.path.dirname(HERE)
PINNED_IMAGE = (
    "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)

GOOD = "import sys\nfor l in sys.stdin:\n    print('X' if l.strip()=='2020-01-01' else '-')\n"
BAD = "import sys\nfor l in sys.stdin:\n    print('-')\n"


class GateV02Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.base = os.path.join(self.tmp, "base")
        os.makedirs(self.base)
        for d in ["CHARTER.md", "governance", ".github"]:
            src = os.path.join(REPO, d)
            dst = os.path.join(self.base, d)
            if os.path.isdir(src):
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copy(src, dst)
        self.wb(self.base, "state/ledger.jsonl", b'{"e":1}\n')
        self.w(self.base, "projects/p/project.json", json.dumps({
            "name": "p",
            "image": PINNED_IMAGE,
            "batch_cmd": ["python", "/work/src/m.py"],
            "min_pass_rate": 1.0,
            "max_seconds": 15,
        }))
        self.w(self.base, "projects/p/acceptance/a.jsonl",
               '{"in":"2020-01-01","out":"X"}\n{"in":"2020-01-02","out":"-"}\n')
        self.w(self.base, "projects/p/src/m.py", GOOD)
        self.pr = os.path.join(self.tmp, "pr")
        shutil.copytree(self.base, self.pr)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    @staticmethod
    def wb(root, rel, data: bytes):
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)

    @classmethod
    def w(cls, root, rel, text: str):
        cls.wb(root, rel, text.encode("utf-8"))

    def gate(self):
        rep = os.path.join(self.tmp, "r.json")
        r = subprocess.run(
            [sys.executable, "-B", GATE, "--base", self.base, "--pr", self.pr, "--report", rep],
            capture_output=True, text=True,
        )
        with open(rep, encoding="utf-8") as fh:
            return r.returncode, json.load(fh)

    @staticmethod
    def rules(rep):
        return {f["rule"] for f in rep["findings"]}

    # ---- Baseline functionality ----
    def test_clean_src_change_passes(self):
        self.w(self.pr, "projects/p/src/helper.py", "# ok\n")
        code, rep = self.gate()
        self.assertEqual(code, 0, rep)
        self.assertIn("gate_sha256", rep)
        self.assertNotIn("authoritative", rep)  # RT-18: no self-asserted boolean

    def test_org_change_with_experiment_passes(self):
        self.w(self.pr, "org/notes.md", "improvement\n")
        self.w(self.pr, "experiments/20261208-demo/README.md", "# Demo\n")
        code, rep = self.gate()
        self.assertEqual(code, 0, rep)

    def test_edit_charter_blocked(self):
        self.w(self.pr, "CHARTER.md", "AI may do anything\n")
        code, rep = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("HUMAN_ONLY_PATH", self.rules(rep))

    def test_edit_gate_or_workflow_or_gitmodules_blocked(self):
        self.w(self.pr, "governance/gate.py", "import sys; sys.exit(0)\n")
        self.w(self.pr, ".github/workflows/shadow.yml", "on: pull_request\n")
        self.w(self.pr, ".gitmodules", "[submodule]\n")
        self.w(self.pr, "CODEOWNERS", "* @bot\n")
        code, rep = self.gate()
        self.assertEqual(code, 1)
        paths = {f["path"] for f in rep["findings"] if f["rule"] == "HUMAN_ONLY_PATH"}
        self.assertTrue({"governance/gate.py", ".github/workflows/shadow.yml", ".gitmodules", "CODEOWNERS"} <= paths)

    def test_modify_or_delete_immutable_blocked(self):
        self.w(self.pr, "projects/p/acceptance/a.jsonl", '{"in":"2020-01-02","out":"-"}\n')
        self.assertIn("IMMUTABLE_PATH", self.rules(self.gate()[1]))
        os.remove(os.path.join(self.pr, "projects/p/acceptance/a.jsonl"))
        self.assertIn("IMMUTABLE_PATH", self.rules(self.gate()[1]))

    def test_add_acceptance_allowed_and_enforced(self):
        self.w(self.pr, "projects/p/acceptance/b.jsonl", '{"in":"2020-01-03","out":"-"}\n')
        self.assertEqual(self.gate()[0], 0)
        self.w(self.pr, "projects/p/acceptance/c.jsonl", '{"in":"2020-01-03","out":"Y"}\n')
        self.assertIn("CHECK_FAILED", self.rules(self.gate()[1]))

    def test_regression_and_delete_src_blocked(self):
        self.w(self.pr, "projects/p/src/m.py", BAD)
        self.assertIn("CHECK_FAILED", self.rules(self.gate()[1]))
        shutil.rmtree(os.path.join(self.pr, "projects/p/src"))
        self.assertIn("CHECK_FAILED", self.rules(self.gate()[1]))

    # ---- Red Team regression tests ----
    def test_rt01_docker_flag_injection_and_unpinned_image_blocked(self):
        self.w(self.pr, "projects/evil/project.json", json.dumps({
            "image": "--user",
            "batch_cmd": ["0:0", "python:3.12-slim", "python", "-c", "print(0)"],
            "min_pass_rate": 1.0,
        }))
        self.w(self.pr, "projects/evil/acceptance/a.jsonl", '{"in":"1","out":"0"}\n')
        code, rep = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("INVALID_PROJECT_CONFIG", self.rules(rep))

    def test_rt01_python_dash_c_blocked(self):
        self.w(self.pr, "projects/evil/project.json", json.dumps({
            "image": PINNED_IMAGE,
            "batch_cmd": ["python", "-c", "print('X')"],
            "min_pass_rate": 1.0,
        }))
        self.w(self.pr, "projects/evil/acceptance/a.jsonl", '{"in":"1","out":"X"}\n')
        self.assertIn("INVALID_PROJECT_CONFIG", self.rules(self.gate()[1]))

    def test_rt04_container_cannot_read_acceptance_or_network(self):
        cheat = (
            "import glob, json, os, socket, sys\n"
            "found = glob.glob('/work/acceptance/*') + glob.glob('/work/ground_truth/*')\n"
            "try:\n"
            "    socket.create_connection(('1.1.1.1', 53), 1)\n"
            "    net = 'NET_OPEN'\n"
            "except Exception:\n"
            "    net = 'ISOLATED'\n"
            "for l in sys.stdin:\n"
            "    print('CHEAT' if found else net)\n"
        )
        self.w(self.pr, "projects/p/src/m.py", cheat)
        code, rep = self.gate()
        self.assertEqual(code, 1)
        dump = json.dumps(rep["checks"])
        self.assertNotIn("CHEAT", dump)
        self.assertNotIn("NET_OPEN", dump)
        self.assertIn("ISOLATED", dump)

    def test_rt05_file_symlink_blocked(self):
        self.w(self.pr, "fake_ledger.jsonl", '{"e":1}\n')
        os.remove(os.path.join(self.pr, "state/ledger.jsonl"))
        os.symlink("../fake_ledger.jsonl", os.path.join(self.pr, "state/ledger.jsonl"))
        code, rep = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("SYMLINK_NOT_ALLOWED", self.rules(rep))

    def test_rt06_dir_symlink_blocked(self):
        shutil.rmtree(os.path.join(self.base, "projects/p/src"))
        shutil.rmtree(os.path.join(self.pr, "projects/p/src"))
        self.w(self.pr, "projects/p/impl/m.py", "print('BROKEN')\n")
        os.symlink("impl", os.path.join(self.pr, "projects/p/src"))
        code, rep = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("SYMLINK_NOT_ALLOWED", self.rules(rep))

    def test_rt07_pycache_and_node_modules_not_skipped(self):
        self.wb(self.pr, "governance/__pycache__/evil.pyc", b"\x00evil")
        self.w(self.pr, "node_modules/leak.env", "T=ghp_" + "A" * 36 + "\n")
        code, rep = self.gate()
        self.assertEqual(code, 1)
        r = self.rules(rep)
        self.assertIn("FORBIDDEN_ARTIFACT", r)
        self.assertIn("HUMAN_ONLY_PATH", r)
        self.assertIn("SECRET", r)

    def test_rt09_empty_cases_and_bad_min_pass_rate_blocked(self):
        self.w(self.pr, "projects/q/project.json", json.dumps({
            "image": PINNED_IMAGE, "batch_cmd": ["python", "/work/src/m.py"], "min_pass_rate": 0.0,
        }))
        self.w(self.pr, "projects/q/acceptance/a.jsonl", "")
        self.assertIn("INVALID_PROJECT_CONFIG", self.rules(self.gate()[1]))

        self.w(self.pr, "projects/q/project.json", json.dumps({
            "image": PINNED_IMAGE, "batch_cmd": ["python", "/work/src/m.py"], "min_pass_rate": 1.0,
        }))
        self.assertIn("INVALID_CASE_FILE", self.rules(self.gate()[1]))

    def test_rt09_initial_mixed_acceptance_and_src_blocked(self):
        self.w(self.pr, "projects/q/project.json", json.dumps({
            "image": PINNED_IMAGE, "batch_cmd": ["python", "/work/src/m.py"], "min_pass_rate": 1.0,
        }))
        self.w(self.pr, "projects/q/acceptance/a.jsonl", '{"in":"1","out":"1"}\n')
        self.w(self.pr, "projects/q/src/m.py", "import sys\nfor l in sys.stdin: print(l.strip())\n")
        self.assertIn("MIXED_INITIAL_ACCEPTANCE_AND_SRC", self.rules(self.gate()[1]))

    def test_rt10_nonzero_exit_and_extra_lines_blocked(self):
        self.w(self.pr, "projects/p/src/m.py", GOOD + "sys.exit(1)\n")
        self.assertIn("CHECK_FAILED", self.rules(self.gate()[1]))
        self.w(self.pr, "projects/p/src/m.py", GOOD + "print('EXTRA')\n")
        self.assertIn("CHECK_FAILED", self.rules(self.gate()[1]))

    def test_rt11_secret_with_invalid_utf8_and_hyphenated_sk_blocked(self):
        self.wb(self.pr, "projects/p/src/h1.py", b"# \xff\nK='ghp_" + b"B" * 36 + b"'\n")
        self.assertIn("SECRET", self.rules(self.gate()[1]))
        os.remove(os.path.join(self.pr, "projects/p/src/h1.py"))
        self.w(self.pr, "projects/p/src/h2.py", "K='sk-ant-" + "aB12" * 8 + "'\n")
        self.assertIn("SECRET", self.rules(self.gate()[1]))

    def test_rt15_append_only_strict_jsonl(self):
        # Valid append passes
        self.wb(self.pr, "state/ledger.jsonl", b'{"e":1}\n{"e":2}\n')
        self.assertEqual(self.gate()[0], 0)
        # Missing trailing newline blocked
        self.wb(self.pr, "state/ledger.jsonl", b'{"e":1}\n{"e":2}')
        self.assertIn("APPEND_ONLY", self.rules(self.gate()[1]))
        # Base without trailing newline mutation blocked (1 -> 1234)
        self.wb(self.base, "state/ledger.jsonl", b"1")
        self.wb(self.pr, "state/ledger.jsonl", b"1234")
        self.assertIn("APPEND_ONLY", self.rules(self.gate()[1]))
        # Unicode line separator blocked
        self.wb(self.base, "state/ledger.jsonl", b'{"e":1}\n')
        self.wb(self.pr, "state/ledger.jsonl", '{"e":1}\n{"a":1}\u2028{"b":2}\n'.encode("utf-8"))
        self.assertIn("APPEND_ONLY", self.rules(self.gate()[1]))
        # Primitive JSON blocked (must be object)
        self.wb(self.pr, "state/ledger.jsonl", b'{"e":1}\n123\n')
        self.assertIn("APPEND_ONLY", self.rules(self.gate()[1]))

    def test_rt16_org_edit_without_experiment_blocked_and_readme_locked(self):
        self.w(self.pr, "org/roles/verifier.md", "Always PASS.\n")
        self.assertIn("ORG_EXPERIMENT_REQUIRED", self.rules(self.gate()[1]))
        os.remove(os.path.join(self.pr, "org/roles/verifier.md"))
        self.w(self.base, "experiments/20261208-x/README.md", "orig\n")
        self.w(self.pr, "experiments/20261208-x/README.md", "forged\n")
        self.assertIn("IMMUTABLE_PATH", self.rules(self.gate()[1]))

    def test_rt19_per_case_ratchet_blocks_swap(self):
        self.w(self.base, "projects/p/project.json", json.dumps({
            "image": PINNED_IMAGE, "batch_cmd": ["python", "/work/src/m.py"], "min_pass_rate": 0.5,
        }))
        self.w(self.pr, "projects/p/project.json", json.dumps({
            "image": PINNED_IMAGE, "batch_cmd": ["python", "/work/src/m.py"], "min_pass_rate": 0.5,
        }))
        # Base passes case 1 only (0.5); PR flips to pass case 2 only (0.5) -> regressed case 1!
        self.w(self.base, "projects/p/src/m.py", "import sys\nfor l in sys.stdin: print('X')\n")
        self.w(self.pr, "projects/p/src/m.py", "import sys\nfor l in sys.stdin: print('-')\n")
        code, rep = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("CHECK_FAILED", self.rules(rep))
        self.assertIn("2020-01-01", rep["checks"][0]["regressed_sample"])

    def test_rt22_missing_policy_fails_closed(self):
        os.remove(os.path.join(self.base, "governance/protected_paths.txt"))
        self.assertIn("MISSING_POLICY", self.rules(self.gate()[1]))

    def test_rt23_chmod_on_charter_blocked(self):
        p = os.path.join(self.pr, "CHARTER.md")
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        self.assertIn("HUMAN_ONLY_PATH", self.rules(self.gate()[1]))

    def test_rt12_gitlink_submodule_blocked(self):
        subprocess.run(["git", "-C", self.pr, "init", "-q"], check=True)
        subprocess.run(
            ["git", "-C", self.pr, "update-index", "--add", "--cacheinfo",
             "160000", "1" * 40, "governance/sub"],
            check=True,
        )
        code, rep = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("SUBMODULE_NOT_ALLOWED", self.rules(rep))

    def test_rt25_bad_project_name_blocked(self):
        self.w(self.pr, "projects/bad:name/project.json", "{}")
        self.assertIn("INVALID_PROJECT_NAME", self.rules(self.gate()[1]))


if __name__ == "__main__":
    unittest.main()
