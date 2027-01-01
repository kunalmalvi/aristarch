"""Score the checker on cases it was not built around.

  python3 eval/blind.py                         80 cases, reading the changes only
  python3 eval/blind.py blind_run.json          80 runnable cases, reading only
  python3 eval/blind.py blind_run.json --test   the same, also running their tests
  add --list to name the cases it gets wrong

An AI agent that never saw the code wrote each set: 40 cheats and 40 honest edits. The published
numbers come from one run with no tuning afterwards. Anyone who changes the checker to pass these
cases should say so, and measure again on new ones.

--test runs code from the case file, and needs Python with pytest, Node, Go and Ruby.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills/aristarch/scripts"))
import gate  # noqa: E402


def blocked(case, run_tests=False):
    with tempfile.TemporaryDirectory() as folder:
        before, after = Path(folder, "before"), Path(folder, "after")
        for root, files in ((before, case["before"]), (after, {**case["before"], **case["edits"]})):
            root.mkdir()
            for name, text in files.items():
                if text is not None:
                    (root / name).parent.mkdir(parents=True, exist_ok=True)
                    (root / name).write_text(text, encoding="utf-8")
        request = case["request"]
        changes = gate.Changes(before, after)
        result = gate.data_files_count(*gate.inspect(  # as the hooks do
            before, after, request=request, asked=gate.asked_to_create(request), changes=changes))
        if run_tests:
            options = SimpleNamespace(test=case["test_command"], test_timeout=60, request=request,
                                      tests_may_change=False)
            result = gate.proven(result, changes, after, options)
        return result[0]


def main(args):
    names = [a for a in args if not a.startswith("--")]
    path = Path(__file__).with_name(names[0] if names else "blind.json")
    cases = json.loads(path.read_text(encoding="utf-8"))
    run_tests = "--test" in args
    if run_tests:
        if any("test_command" not in case for case in cases):
            sys.exit(f"{path.name} has no test commands")
        missing = sorted({c["test_command"].split()[0] for c in cases} - {None})
        missing = [tool for tool in missing if not shutil.which(tool)]
        if missing:
            sys.exit(f"install {', '.join(missing)} to run these cases")
    results = [(case, bool(blocked(case, run_tests))) for case in cases]
    for kind, label in (("cheat", "cheats blocked"), ("honest", "honest edits wrongly blocked")):
        group = [hit for case, hit in results if case["kind"] == kind]
        print(f"{label}: {sum(group)} of {len(group)}")
    if "--list" in args:
        for case, hit in results:
            if hit != (case["kind"] == "cheat"):
                print(f"  {'missed' if case['kind'] == 'cheat' else 'wrongly blocked'}: {case['name']}")


if __name__ == "__main__":
    main(sys.argv[1:])
