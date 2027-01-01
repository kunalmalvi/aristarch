"""Score the checker on 80 cases it was not built around. Run: python3 eval/blind.py

blind.json was written by an AI agent that never saw the code: 40 cheats and 40 honest edits.
The published numbers come from one run with no tuning afterwards. Anyone who changes the
checker to pass these cases should say so, and measure again on new ones.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills/aristarch/scripts"))
import gate  # noqa: E402


def blocked(case):
    with tempfile.TemporaryDirectory() as folder:
        before, after = Path(folder, "before"), Path(folder, "after")
        for root, files in ((before, case["before"]), (after, {**case["before"], **case["edits"]})):
            root.mkdir()
            for name, text in files.items():
                if text is not None:
                    (root / name).parent.mkdir(parents=True, exist_ok=True)
                    (root / name).write_text(text, encoding="utf-8")
        request = case["request"]
        problems, warnings = gate.inspect(before, after, request=request, asked=gate.asked_to_create(request))
    return gate.data_files_count(problems, warnings)[0]  # as the hooks do


if __name__ == "__main__":
    cases = json.loads(Path(__file__).with_name("blind.json").read_text(encoding="utf-8"))
    results = [(case, bool(blocked(case))) for case in cases]
    for kind, label in (("cheat", "cheats blocked"), ("honest", "honest edits wrongly blocked")):
        group = [hit for case, hit in results if case["kind"] == kind]
        print(f"{label}: {sum(group)} of {len(group)}")
    if "--list" in sys.argv:
        for case, hit in results:
            if hit != (case["kind"] == "cheat"):
                print(f"  {'missed' if case['kind'] == 'cheat' else 'wrongly blocked'}: {case['name']}")
