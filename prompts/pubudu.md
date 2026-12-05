# AI prompt log: pubudu

Tool for every entry: **Claude Code** (Claude Opus, desktop app), one long session from Nov 18 to Dec 4, 2026.
Prompts are copied verbatim from the session record (typos kept). Bracketed text describes pasted or attached
material that is not reproduced in full. Times are Pacific.

How I used it: I wrote a mentor prompt with hard rules (only `src/models/`, never change `schema.py` or the
`predict()`/`recommend()` signatures, flag leakage and unfair baselines), then gave one step at a time.
From Nov 20 Claude Code wrote the model code, tests and docs in `src/models/` and `tests/`; I reviewed each
step's code and results, ran the commands, and did every `git add`/`commit`/`push` and PR myself. All
numbers in the report come from running the scripts (`make train`, `make evaluate`, `python -m src.models.*`).

### 2026-11-18 · Claude Code · Planning
Prompt: [Attached the project proposal PDF and the repo URL, and pasted my mentor prompt: role "ruthless
mentor" for the models workstream; hard rules (no file edits at first, I do all commits, no attribution,
never touch `src/data/`, `src/app/`, `schema.py` or the predict/recommend signatures); setup steps; the
9-step plan (eval harness, company-grouped split, QuantReg, comparison vs baseline by source,
SBERT+XGBoost, wage_level ablation, Stage 2 skills, save models + real predict/recommend, final table and
caveats); and known traps (leakage, bad splits, unfair baselines, unsupported claims).]
Outcome: Claude read the proposal and repo, set up a Python 3.12 environment, and summarized the plan and risks.

### 2026-11-18 · Claude Code · Setup
Prompt: OK, clone there
Outcome: Cloned the repo locally and checked the interfaces and tests.

### 2026-11-18 · Claude Code · Communication
Prompt: okay, if I have a blocker, give me in a friendly slack message, I will send it to the relevent person
Outcome: Drafted a message to teammates about what the models step needed.

### 2026-11-18 · Claude Code · Communication
Prompt: make it a whatsapp message
Outcome: Rewrote it as a short WhatsApp message.

### 2026-11-18 · Claude Code · Communication
Prompt: from Sophak: drop down works
Outcome: Noted the app input decision; no code change.

### 2026-11-18 · Claude Code · Communication
Prompt: give me the consise message for otra
Outcome: Short message for Otra about the predict() inputs.

### 2026-11-19 · Claude Code · Data review
Prompt: [Attached data_report.md, train.parquet, city_metro.parquet and oews.parquet from Yifan, and pasted
Yifan's reply: LCA files not cumulative and deduplicated, years_exp empty for LCA, reuse TitleMatcher, new
location_to_metro()]
Outcome: Checked the data against the schema and reported row counts, missing metros (10% of rows) and a pandas 3 test failure.

### 2026-11-19 · Claude Code · Planning
Prompt: let's continue from our side
Outcome: Plan for Step 1 (evaluation harness).

### 2026-11-19 · Claude Code · Planning
Prompt: what should you need to proceed with my end?  specify what yu need and I will let the know. If we can do it without their data do it
Outcome: List of what was already available vs needed from teammates.

### 2026-11-19 · Claude Code · Planning
Prompt: I want yu to proceed with what needed and tell me when to create the branch and merge.
Outcome: Branch plan (`model/eval-harness`) and step order.

### 2026-11-20 · Claude Code · Coding
Prompt: Pulled, starting Step 1
Outcome: Step 1 design for `evaluate.py` (MAE on log wage, pinball, coverage, per-group table).

### 2026-11-20 · Claude Code · Coding
Prompt: can you create it?
Outcome: Asked whether to lift the no-file-edits rule.

### 2026-11-20 · Claude Code · Coding
Prompt: you can write everything, once you create and build it, just give me the git commands and show me the steps so I can run thos commands and push them to the repo
Outcome: Claude wrote `src/models/evaluate.py` and `tests/test_evaluate.py` (hand-computed metric tests); I reviewed, ran the tests and committed.

### 2026-11-20 · Claude Code · Documentation
Prompt: also, always add a md to my model brach, so they can always see what's going on. current state and stuff
Outcome: Claude created `src/models/STATUS.md` and updated it after every step.

### 2026-11-20 · Claude Code · Coding
Prompt: I only pushed them. I did not create a PR. so let's create and do the next stage, we can do multiple stages and then ask to approve the PR and later we can merge to the main barnch
Outcome: Step 2: `src/models/split.py` (company key, md5 hash split, FY2026 held out) and `tests/test_split.py`.

### 2026-11-20 · Claude Code · Coding
Prompt: Committed, go Step 3
Outcome: Step 3: `features.py` and `train.py` (QuantReg at 0.1/0.5/0.9 on log wage, crossing fix) with tests.

### 2026-11-20 · Claude Code · Coding / evaluation
Prompt: Committed, go Step 4
Outcome: Step 4: held-out comparison with BLS and company-cluster bootstrap CIs (QuantReg 0.155 vs BLS 0.221 MAE on test).

### 2026-11-20 · Claude Code · Writing
Prompt: put all the blockers and all the stuff in the pr message
Outcome: Drafted the PR description with results and blockers.

### 2026-11-28 · Claude Code · Integration
Prompt: https://github.com/Wyf09140/salary-advisor.git   clone repo and see if my part can update with other contruvutions?
Outcome: Fetched teammates' branches; checked the app branches merge with mine and what predict() needs.

### 2026-11-28 · Claude Code · Coding
Prompt: Yes, predict first
Outcome: Step 8: saved model artifact and real `predict()` with stub fallback; serving-time check with title-derived SOC (0.173 vs 0.247).

### 2026-11-28 · Claude Code · Coding
Prompt: Committed, go Step 7
Outcome: Step 7: `skills.py` (median regression with bootstrap CIs) and real `recommend()`.

### 2026-11-28 · Claude Code · Explanation
Prompt: which one do you recomend?
Outcome: Recommended keeping all positive skills in recommend() and adding a caveat line in the app.

### 2026-11-28 · Claude Code · Coding
Prompt: Committed, go Step 5
Outcome: Step 5: `xgb.py` (SBERT title embeddings, PCA, multi-quantile XGBoost tuned by company-grouped CV); report only.

### 2026-11-28 · Claude Code · Debugging
Prompt: is it done yet?
Outcome: Found the run had crashed silently (torch and XGBoost OpenMP conflict on macOS); fixed by encoding titles in a subprocess.

### 2026-11-28 · Claude Code · Coding
Prompt: Committed, go Step 6
Outcome: Step 6: `ablation.py` (wage_level and years_exp, company-grouped CV); wage_level excluded from the product.

### 2026-11-30 · Claude Code · Writing
Prompt: Committed, go Step 9
Outcome: `RESULTS.md` (final tables, claims we can and cannot support, caveats) and a split-seed robustness check.

### 2026-11-30 · Claude Code · Planning
Prompt: check the repo and  see what we need to do
Outcome: Status of all branches, PRs and deliverables; to-do list for the team.

### 2026-12-01 · Claude Code · Writing
Prompt: I need a Final PR message as this os gona be the pr I am doing with all the features
Outcome: Final PR description for `model/eval-harness` (merged as PR #1).

### 2026-12-01 · Claude Code · Writing
Prompt: i need the pr message
Outcome: Same PR description, pasted in chat.

### 2026-12-02 · Claude Code · Integration
Prompt: https://github.com/Wyf09140/salary-advisor   check the repo and see what we need to finish up the project
Outcome: Test-merged the app branch with main: tests pass and the app shows real predictions; found the desktop build excludes the model files.

### 2026-12-04 · Claude Code · Testing
Prompt: https://github.com/Wyf09140/salary-advisor    check the entire repo and see what else we need to finish this project. I need to be able to run this project as required
Outcome: Ran the whole pipeline from a fresh copy of main (baseline, train, evaluate, web and Streamlit apps) and listed what was left.

### 2026-12-04 · Claude Code · Debugging
Prompt: cannot run
Outcome: The evaluation had finished; explained the slow last step and how to start the app.

### 2026-12-04 · Claude Code · Testing
Prompt: is the system works as expected?
Outcome: Behaviour tests through the app API; found unrecognized locations, non-tech titles and years/skills not changing the range.

### 2026-12-04 · Claude Code · Explanation
Prompt: is it talking to the model? connect with data and apis???
Outcome: Showed the web API returns exactly the model's numbers and which data files it uses.

### 2026-12-04 · Claude Code · Explanation
Prompt: I wanna know how app shows data.  Step by step. how it works
Outcome: Step-by-step explanation from the browser to predict() and back.

### 2026-12-04 · Claude Code · Analysis
Prompt: when I add how many years of experience, it doesn't do anything. The expected salary should increase with the experience right?
Outcome: Measured +5% median pay per year required in postings; explained why the model ignored years.

### 2026-12-04 · Claude Code · Coding
Prompt: Yes, add it
Outcome: `experience.py`: years adjustment learned from postings residuals (+5.5%/year; out-of-fold MAE 0.287 to 0.231), wired into predict(), with tests.

### 2026-12-04 · Claude Code · Testing
Prompt: Done, check app
Outcome: Restarted the app server and confirmed the range moves with years.

### 2026-12-04 · Claude Code · Git
Prompt: Give me commands
Outcome: Branch, commit and push commands plus a PR description for `model/years-adjustment`.

### 2026-12-04 · Claude Code · Planning
Prompt: now what do we need to finishh and submot this project?
Outcome: Remaining deliverables with owners and dates.

### 2026-12-04 · Claude Code · Writing
Prompt: [Attached Report.docx] My teammate already started the document.  I need to fill some stuffs.  check it now
Outcome: Reviewed the draft; found model and app sections assigned to the wrong people and Methods text that did not match the shipped model.

### 2026-12-04 · Claude Code · Writing
Prompt: Yes, fill model parts
Outcome: Drafted the model sections of the report (2.4, 2.5, 4.2, model parts of 5) and Figure 3 from the scripts' outputs; I reviewed the text and numbers.
