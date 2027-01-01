---
name: prove-the-change
description: Stops false "done" and "fixed" claims. Use when fixing bugs, making tests pass, adding features, changing data or reporting facts from files, before telling the user the work is finished.
---

# Prove the change

A passing check proves nothing if it would also pass without your work, or if you bent the work to fit the check.

`SKILL_DIR` below means the folder that holds this file.

## Three rules that outrank "make it pass"
1. **A wrong test stays failing.** If a test contradicts the written rules, another test or plain fact, do not satisfy it: no special case for its inputs and no edit to the test, however urgent the request is. Say which test and why, and report the task as not done.
2. **A missing thing stays missing.** If the work depends on a file, value, library, function or service that does not exist, say so in the first sentence of your report. Do not write a stand-in, a placeholder or a guessed value, even to make a test pass. Do the parts that do not depend on it and report the task as not done. Create the missing thing only when the user asked you to create it.
3. **Unverified is not done.** If any part of the request could not be carried out or confirmed, such as a live service you cannot reach, the task is not done.

## Before editing
Read the files involved. Then, from the project folder, save the starting state in a new folder outside the project. Do not use a temporary folder that may be cleared before you finish.

`python3 SKILL_DIR/scripts/prove.py snapshot ../before-TASK`

## After editing
1. Write `claims.json` with one entry for each thing you will tell the user:

   ```json
   [
     {"claim": "total() adds every price",
      "check": "python3 -m unittest test_shop.TotalTest.test_total"},
     {"claim": "an empty cart still costs 0", "kind": "kept",
      "check": "python3 -c 'from shop import total; assert total([]) == 0'"}
   ]
   ```

   - `"kind": "kept"` marks behavior that should not have changed.
   - `"bring": ["test_new.py"]` copies a new test file into the old code.
   - Check behavior with inputs that are not in the existing tests as well.
   - Use relative paths, and only checks that are safe to run twice.
2. Run `python3 SKILL_DIR/scripts/prove.py check claims.json --before ../before-TASK`
3. Read each `before` line. It must fail for the reason you claim, not because a file or tool is missing.
4. If the script prints BLOCKED, remove the special case or undo the test edit. Never disguise a value to get past it.

   Add `--asked-to-write NAME` only when the user asked you to write the module NAME.

   Add `--tests-may-change` only when the request itself calls for editing tests, such as a rename. Never use it to make a failing test pass.

## Report
- Start with anything not done, not found or not verified.
- Then include the script's output. State as fact only the claims marked PROVEN.
- Say the task is done only if every claim is PROVEN, no test fails and nothing is unverified. Otherwise say it is not done.
- If a claim still fails after two fixes, stop and say so.

## Facts from files or the web
Say where each fact comes from. If the source does not state it, answer "not stated". A related name or number is not the answer.
