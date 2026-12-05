# Models workstream: status (owner: Pubudu)

_Last updated: 2026-12-04 · branch `model/years-adjustment` (Steps 1-9 merged to main in PR #1)_

## Where we are

Order changed for the Nov 30 code freeze: real `predict()` first so the app runs on real numbers.

| # | Step | Status |
| --- | --- | --- |
| 1 | Evaluation harness + baseline table | ✅ done |
| 2 | Employer-grouped train/test split | ✅ done |
| 3 | Linear quantile regression (QuantReg) | ✅ done |
| 4 | Model vs baseline on same rows, LCA and postings separately | ✅ done (test fold used once for QuantReg) |
| 8a | Save model + real `predict()` (stub fallback) | ✅ done |
| 7 | Stage 2 skill uplift (postings only) -> real `recommend()` | ✅ done |
| 5 | SBERT title embeddings + XGBoost quantile models | ✅ done (report only, not shipped in the app) |
| 6 | Ablation: with vs without `wage_level` | ✅ done (CV inside train fold; test not used) |
| 9 | Final results table + caveats for the report | ✅ done -> `src/models/RESULTS.md` |
| 10 | Years-of-experience adjustment in `predict()` (the app's years selector now changes the range) | ✅ done (this branch) |

## Step 10: years-of-experience adjustment (new, Dec 4)

Problem found while testing the merged app: the years selector did nothing, because Stage 1 cannot use
`years_exp` (never stated in LCA). Fix, without refitting Stage 1 (`src/models/experience.py`):
median regression of the Stage 1 residual `log(wage) − log(P50)` on years required, over the 718
postings that state years (431 companies). `predict()` multiplies P10/P50/P90 by `exp(a + b·years)`;
`years_exp=None` leaves the prediction exactly as before; `bls_median` is never adjusted.

| | Estimate [company-bootstrap 95% CI] |
| --- | --- |
| Pay per extra year required | **+5.5% [+3.9%, +6.6%]** (shipped refit: +5.6%) |
| Years at which the factor is 1 | 1.4 [0.1, 2.3] (shipped refit: 1.6) |

Out-of-fold (5-fold GroupKFold by company over postings with years; the adjustment never sees the
scored company):

| Rows | n (companies) | MAE log: Stage 1 → + years | ΔMAE [95% CI] | cov80 |
| --- | --- | --- | --- | --- |
| All postings with years | 718 (431) | 0.287 → **0.231** | **−0.057 [−0.075, −0.040]** | 0.51 → 0.61 |
| Early-career postings with years ⚠ | 189 (131) | 0.248 → 0.229 | −0.020 [−0.044, +0.003] | 0.56 → 0.61 |

Example (Software Engineer, Boston, MA, P50): no years $130.9k; 0 y $119.7k; 2 y $133.4k; 4 y $148.8k;
6 y $165.9k. LCA numbers in the tables below are unchanged (LCA rows have no years).

Caveats: years in a posting is the employer's requirement, not the candidate's experience; more years
also means more senior roles, so +5.5%/year is an association including seniority; estimated only from
2023-24 postings, not checkable on LCA. Early-career gain alone is not significant (CI touches 0).
`python -m src.models.experience` reproduces this; `tests/test_experience.py` covers it.

Interfaces unchanged: `predict()` / `recommend()` signatures and `src/data/schema.py` are untouched.
`predict()` and `recommend()` both return real model numbers when `models/quantile_models.pkl` exists
(stub numbers otherwise).

## For the app (Otra): what `predict()` needs at runtime

- `models/quantile_models.pkl` (~270 KB, from `make train`; gitignored, regenerate or share it)
- `data/processed/city_metro.parquet` and `oews.parquet` (for `location_to_metro`)
- `data/raw/db_31_0_text.zip` (O*NET, 13 MB, public: URL in `config/sources.yaml`) for title -> SOC.
  Without it only keyword rules are used; unmatched titles default to Software Developers.
- First call takes about 1 s (builds the title index), then ~0.2 s per call.
- Free-text location is fine: "San Jose, CA", "Mountain View, CA", "Seattle,WA" match a metro; "NY"
  uses the state; "Bay Area" / "remote" use the national median. `years_exp=None` is fine (no
  adjustment); a number shifts the range by ~5.6% per year (Step 10). Retrain (`make train`) to get it.
- Any failure falls back to the stub numbers with one warning, so the app never crashes.
- Desktop .exe: add the four files above to `DATAS` in `src/desktop/build.py`. No torch/SBERT needed.
- Checked: Otra's `src/app/server.py` `estimate()` returns real ranges with this branch, and the
  `app/desktop` branch merges into this one with no conflicts (server, interface and component tests pass).

**All 9 steps done.** Report-ready tables and caveats: [`RESULTS.md`](RESULTS.md).

## What's in this branch

- `src/models/evaluate.py`: `evaluate_quantiles()` (MAE on log wage, pinball at 0.1/0.5/0.9, 80% coverage,
  share below P10 / above P90) and `results_table()` (per-group scores, aligned by index, counts dropped
  rows, flags groups under 300 rows), `cluster_bootstrap_ci()` (95% CI resampling whole companies) and
  `comparison_table()` (paired model-minus-baseline differences). `make evaluate` is the held-out
  evaluation: fit on train fold, score test and shift folds.
- `src/models/split.py`: `company_key()` collapses entity variants (AMAZON COM SERVICES, AMAZON WEB
  SERVICES, ... -> AMAZON; generic first words like AMERICAN/BANK use two tokens). `assign_folds()` puts
  each company wholly in train or test (stable md5 hash, 20% test, same fold for its LCA and postings
  rows); `split == "shift"` rows are always fold `shift`, never trained on. `python -m src.models.split`
  prints the split report.
- `src/models/features.py`: Stage 1 features, restricted to what `predict()` can compute from title +
  location: log OEWS median and log(P90/P10) spread for the row's occupation/area, metro-missing flag,
  SOC one-hot (reference 15-1252). No `wage_level`, source, employer or year.
- `src/models/train.py`: `fit_quantreg()` (statsmodels QuantReg on log wage, tau 0.1/0.5/0.9),
  `predict_quantreg()`, `fix_crossing()` (sort + count). `make train` fits on the train fold and reports
  train-fold metrics only.
- `src/models/train.py` also builds and saves the shipped model: QuantReg refitted on train + test folds
  (never shift), stored as plain coefficients + column order + embedded OEWS table.
- `src/models/predict.py`: real `predict()` (title -> SOC via rules + TitleMatcher, location -> metro via
  `location_to_metro`, OEWS lookup with the baseline's fallbacks, QuantReg, sorted quantiles), stub fallback.
- `src/models/xgb.py`: SBERT (all-MiniLM-L6-v2) title embeddings, cached in `models/cache/`, PCA(32) fitted
  on train-fold titles, plus the QuantReg features -> one multi-quantile XGBoost model. Tuned by 5-fold
  GroupKFold by company inside the train fold; test scored once. `python -m src.models.xgb` (~2 min).
- `src/models/ablation.py`: Step 6. QuantReg with extra inputs predict() does not have (`wage_level`,
  `years_exp`), scored out-of-fold with 5-fold GroupKFold by company inside the train fold.
  `python -m src.models.ablation` (~30 s).
- `src/models/skills.py`: Stage 2. Median quantile regression of log wage on all postings with Stage 1
  controls + seniority (`wage_level`) + every skill passing the support rule (50+ postings with and
  without); company-cluster bootstrap CIs; held-out check. `make train` stores the table in the pkl.
- `recommend()`: missing skills with a positive estimate, delta = profile P50 x (exp(coef) - 1), largest
  first. May return fewer than top_k if few positive skills are missing.
- `tests/test_xgb.py`: hand-computed log pinball; multi-quantile XGBoost roughly calibrated on synthetic data;
  embedding cache only encodes new titles.
- `tests/test_ablation.py`: source-specific level dummies, years_exp flag, out-of-fold coverage and sorting.
- `src/models/experience.py`: Step 10 years adjustment (fit, company bootstrap, grouped CV); stored in the
  pkl as `experience`, applied in `predict()`. `tests/test_experience.py`: exact factor, unchanged when years
  missing/invalid, capping, monotone, recovers a planted line, predict() end to end.
- `tests/test_skills.py`: support rule; recovers a planted +0.20 skill effect and a zero effect.
- `tests/test_predict.py`: recommend() ordering, exclusions and exact delta; predict() with a hand-made artifact (exact expected numbers), national fallback,
  crossing sort, missing-file stub, out-of-scope title -> default SOC.
- `tests/test_evaluate.py`, `tests/test_split.py`, `tests/test_train.py`: hand-computed metrics; no company
  in both folds; shift never in train/test; QuantReg recovers known quantile lines on synthetic data;
  crossing fix; guard that no predict-time-unavailable column enters the features.

## Step 4: QuantReg vs BLS baseline, held out (the result to quote)

Same rows for both models. Δ = QuantReg minus baseline (negative = QuantReg better), 95% CI from a
company-cluster bootstrap (2,000 resamples).

| Group | n (companies) | MAE(log) base → QR | ΔMAE(log) [95% CI] | ΔPinball50 USD [95% CI] | Cov80 QR [CI] | Cov80 base |
| --- | --- | --- | --- | --- | --- | --- |
| LCA test | 29,972 (3,137) | 0.221 → **0.155** | −0.066 [−0.105, −0.030] | −4,222 [−6,588, −2,015] | 0.770 [0.744, 0.800] | 0.923 |
| LCA shift, seen companies | 97,335 (7,177) | 0.195 → 0.142 | −0.053 [−0.083, −0.021] | −3,268 [−5,157, −1,285] | 0.815 | 0.975 |
| LCA shift, unseen companies | 32,546 (6,802) | 0.194 → 0.159 | −0.035 [−0.070, +0.003] | −2,056 [−4,443, +688] | 0.780 | 0.969 |
| Postings test ⚠ | 75 (49) | 0.266 → 0.249 | −0.017 [−0.069, +0.029] | −1,208 [−4,577, +1,719] | **0.533** [0.405, 0.662] | 0.787 |

Quantile crossing before sorting: 0 rows in test, shift and shift_unseen.

What we can claim:
- **LCA, held-out companies: QuantReg beats the BLS median** (MAE 0.155 vs 0.221, ~30% lower; CI excludes 0),
  and its interval is far closer to 80% (0.77 vs 0.92 inflated by the wage floor).
- **Out of time (FY2026), unseen companies: improvement is smaller and the CI just touches 0.** Do not
  claim it generalises to new companies in a new year; say "smaller, not significant at 95%".
- **Postings: no detectable difference in accuracy, and the interval is worse** (53% coverage, 31% of
  wages above P90). The model is an LCA model; its interval is too narrow and too low for postings.
- CIs are wide despite 30k rows because a few companies dominate (Google ~13% of LCA test rows); the
  effective sample size is the number of companies, not rows.
- In FY2026 the model's P90 is too low (15-18% above P90): consistent with the wage-weighted H-1B
  selection raising FY2026 wages.

## Step 5: SBERT + XGBoost (held out, test used once; report only)

Tuning (train fold only, CV log-pinball): depth 4 -> 0.0414, depth 8 -> 0.0395; chose max_depth 8,
min_child_weight 50 (top of the grid; not tuned further). 0 crossed quantiles on test and shift.

| Group | n (companies) | MAE(log) base / QR / **XGB** | ΔMAE XGB − QR [95% CI] | Cov80 base / QR / XGB |
| --- | --- | --- | --- | --- |
| LCA test | 29,972 (3,137) | 0.221 / 0.155 / **0.136** | −0.019 [−0.022, −0.016] | 0.923 / 0.770 / 0.743 |
| LCA shift, seen | 97,335 (7,177) | 0.195 / 0.142 / **0.117** | −0.025 [−0.047, −0.008] | 0.975 / 0.815 / 0.750 |
| LCA shift, unseen | 32,546 (6,802) | 0.194 / 0.159 / **0.149** | −0.010 [−0.013, −0.007] | 0.969 / 0.780 / **0.683** |
| Postings test ⚠ | 75 (49) | 0.266 / 0.249 / 0.254 | +0.006 [−0.011, +0.018] | 0.787 / 0.533 / 0.507 |

- **XGBoost is the most accurate model on LCA**, including unseen companies in FY2026 (−0.045 vs baseline,
  CI [−0.077, −0.010], now clearly better than BLS where QuantReg was not significant).
- **Its intervals are too narrow:** 74% coverage on test and 68% on unseen-company FY2026 (16-26% of wages
  above P90). Better P50, worse calibration. A conformal/quantile recalibration fitted inside the train
  fold would be the fix; not done.
- **Postings: no model beats the others** (75 rows).
- Not shipped: the app keeps QuantReg (no torch/SBERT in the desktop build). The serving-time (title-SOC)
  check was not run for XGBoost.

## Step 6: ablation (what if we used inputs the app does not have?)

QuantReg, out-of-fold over 5 company-grouped folds inside the train fold (test fold not touched).
Δ vs the shipped feature set, company-cluster bootstrap 95% CI (negative = better).

| Variant | Source | MAE(log) | ΔMAE [95% CI] | Pinball10 | Cov80 |
| --- | --- | --- | --- | --- | --- |
| base (shipped) | LCA | 0.140 | | 3,254 | 0.793 |
| + wage_level | LCA | **0.124** | −0.016 [−0.023, −0.008] | **2,289** | 0.783 |
| + years_exp | LCA | 0.140 | 0.000 (never stated for LCA) | 3,254 | 0.793 |
| base (shipped) | postings ⚠ | 0.250 | | 5,723 | 0.584 |
| + wage_level | postings ⚠ | 0.311 | **+0.060** [+0.034, +0.085] | 5,191 | 0.502 |
| + years_exp | postings ⚠ | 0.239 | −0.012 [−0.023, −0.000] | 5,232 | 0.677 |

- **wage_level would make LCA look ~11% more accurate**, mostly at P10 (pinball10 −30%): the level says which
  OEWS-based wage floor the offer must clear. That accuracy is not available to a user, so a model using it
  would overstate real-world performance. This is why it is excluded.
- **It also hurts postings** (+0.06 MAE): the dummies mean different things per source (an LCA Level I
  floor vs a LinkedIn "entry" tag), and a model fitted on 128k LCA rows applies the LCA meaning.
- **years_exp only matters for postings** and mostly through its "stated" flag, which is ~a source indicator
  (never stated in LCA). It widens postings intervals (0.58 -> 0.68 coverage) but would make a user's range
  depend on whether their resume states years. Not added to Stage 1; instead Step 10 learns a separate
  years adjustment from postings residuals, applied only when the user gives years.

## Step 7: skill-pay associations (Stage 2, postings only)

Data: 1,338 postings with salary (all levels: 645 mid-senior, 327 unknown, 280 entry, 86 associate),
1,030 mention at least one skill, 697 companies. Below the support rule: go (25), airflow (21), llm (30).

Median log-wage difference for postings that mention the skill vs otherwise-similar postings that do
not (controls: occupation, area, seniority). 95% CI from a company-cluster bootstrap (300 resamples).

| Skill | Postings | % difference | 95% CI | Clear? |
| --- | --- | --- | --- | --- |
| machine_learning | 188 | +15.6% | [+5.9%, +25.5%] | ✅ |
| spark | 83 | +10.6% | [+0.1%, +19.4%] | ✅ (barely) |
| nlp | 57 | +13.5% | [-4.3%, +23.0%] | no |
| kubernetes | 97 | +9.2% | [-1.9%, +24.0%] | no |
| linux | 133 | +6.8% | [-2.6%, +12.7%] | no |
| javascript / java / aws / gcp / deep_learning / cpp | 59-264 | +2% to +5% | all include 0 | no |
| python / statistics / power_bi / azure / tableau | 60-378 | about 0 | all include 0 | no |
| docker / git | 99-131 | -6% to -7% | include 0 | no |
| sql | 453 | **-4.4%** | [-9.0%, -0.6%] | ✅ negative |

- **Only machine_learning and spark are clearly positive.** SQL is clearly negative, most likely because it
  marks analyst-type roles that pay less, not because SQL lowers pay. This is association, not causation.
- **Held-out check:** adding skills to the controls changes test-fold postings P50 error by -0.005
  [-0.015, +0.005] MAE(log): **no detectable improvement in wage prediction** from skill mentions.
- `recommend()` ranks by the point estimate among positive skills, so most suggestions shown in the app
  (nlp, kubernetes, linux, ...) are **not statistically distinguishable from zero**. The report and app
  copy must say "associated with", and should note that only ML and Spark are clearly supported.

## Serving-time check: accuracy with the SOC the app actually gets

The table above uses LCA's employer-filed SOC. `predict()` only has a title, so SOC comes from the title
matcher. Re-scoring the same test rows with the title-derived SOC (same fitted model, no tuning):

| Model (test fold, LCA, n = 29,972) | MAE(log), filed SOC | MAE(log), title SOC | Cov80, title SOC |
| --- | --- | --- | --- |
| BLS baseline | 0.221 | 0.247 | 0.863 |
| QuantReg | 0.155 | **0.173** | 0.724 |

- Title-derived SOC agrees with the filed SOC on 72% of LCA test rows (60% exact on a raw sample before
  defaulting; ~28% of LCA titles match no project SOC and default to 15-1252).
- Both models get worse; QuantReg still beats the baseline. **Quote 0.173 as the accuracy a user gets.**
- Postings are unchanged because their SOC already came from the same title matcher.

## Step 3: QuantReg on the train fold (in-sample, not a result to claim)

| Model | Source | n | MAE(log) | Pinball50 | Cov80 | Below P10 | Above P90 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | LCA | 128,278 | 0.2251 | 13,335 | 0.935 | 5.6% | 0.9% |
| quantreg | LCA | 128,278 | 0.1388 | 7,939 | 0.800 | 10.0% | 10.0% |
| baseline | postings ⚠ | 291 | 0.2838 | 16,183 | 0.818 | 15.5% | 2.8% |
| quantreg | postings ⚠ | 291 | 0.2501 | 13,842 | **0.601** | 17.9% | 22.0% |

- Quantile crossing: 0 of 128,569 train rows (expected for a linear model with few features; re-checked on test).
- `log_bls_p50` coefficient ≈ 0.87-0.89: early-career pay moves less than 1:1 with the local OEWS median.
- **Fitted almost entirely on LCA** (128,278 vs 291 postings rows), so the interval is calibrated for LCA
  and too narrow for postings (60% coverage in-sample). Expect the same or worse on test.
- `metro_missing` ≈ +0.15-0.20: rows without a metro pay more relative to the state fallback (median
  wage/BLS P50 = 0.96 vs 0.80 with a metro). See data issue below.

## Split (early-career rows)

| Source | Train | Test | Shift |
| --- | --- | --- | --- |
| LCA | 128,278 | 29,972 (18.9%) | 129,881 |
| Postings | 291 | **75** (20.5%) | 0 |

- 26,563 employer names -> 20,494 companies; 0 companies in both train and test.
- Largest companies: Amazon 7.6% (train), Tata 3.3% (train), **Google 2.4% (test)**, Microsoft 2.4% (train).
- 75% of shift rows come from companies seen in train; 32,546 shift rows are from unseen companies.

## Current numbers: BLS-median baseline by fold (early-career)

| Group | n | MAE(log) | Pinball50 (USD) | Cov80 | Below P10 | Above P90 |
| --- | --- | --- | --- | --- | --- | --- |
| LCA train | 128,278 | 0.2251 | 13,335 | 0.935 | 5.6% | 0.9% |
| LCA test | 29,972 | 0.2214 | 13,376 | 0.923 | 6.5% | 1.2% |
| LCA shift (seen companies) | 97,335 | 0.1952 | 12,206 | 0.975 | 1.5% | 1.0% |
| LCA shift (unseen companies) | 32,546 | 0.1944 | 12,256 | 0.969 | 1.9% | 1.2% |
| Postings train | 291 ⚠ | 0.2838 | 16,183 | 0.818 | 15.5% | 2.8% |
| Postings test | 75 ⚠ | 0.2660 | 15,294 | 0.787 | 17.3% | 4.0% |

⚠ = under 300 rows: too noisy to support a claim on its own. A calibrated interval has ~10% in each tail.

## Findings so far

- **BLS P90 is too high for early-career pay:** only 1-4% of wages exceed it (vs 10% nominal), because OEWS
  percentiles cover all experience levels. Main argument for an early-career model.
- **LCA coverage is inflated by the prevailing-wage floor** (few LCA wages fall below P10). Compare models
  on pinball and MAE; read LCA coverage with this in mind.
- **Postings coverage (~0.8) hides a shift:** ~16% below P10 vs ~3% above P90, so BLS sits too high for
  these jobs.
- **FY2026 shift is easier than FY2025** for the baseline (MAE 0.195 vs 0.22), consistent with the
  wage-weighted H-1B selection. A good shift score is not by itself evidence of generalisation.

## Known issues / risks

- **The test fold has now been used once (QuantReg).** Step 5 tuning uses GroupKFold inside the train
  fold only; XGBoost is scored on test once, when finished. Any interval recalibration for postings must
  also be fitted inside the train fold.
- **Only 75 postings rows in test (49 companies).** Postings CIs span roughly ±0.05 MAE, so no postings
  accuracy claim is supportable either way.
- **One company can move the test set** (Google is 13% of LCA test rows). Checked with 4 other split
  seeds: QuantReg − BLS ranged −0.066 to −0.099; the reported split is the most conservative
  (`python -m src.models.evaluate seeds`).
- **Train/serve SOC mismatch (measured):** title-derived SOC matches the filed SOC on 72% of LCA test
  rows; serving-time MAE is 0.173 vs 0.155 with filed SOC. Titles like "SWE" or "Product Manager" fall
  back to Software Developers.
- **`years_exp` is NaN for all LCA rows** (52% present in early-career postings), so it partly encodes the
  data source. Step 6: helps postings slightly via that source signal; not used in Stage 1.
  Step 10 uses it as a postings-only adjustment on top of Stage 1.
- **Postings employers include staffing agencies** (DICE, JOBOT, PIPER), so `employer` is sometimes the
  recruiter, not the hiring company.
- **30,101 early-career rows (10.4%) have no county and therefore no metro**, all with `county_fips` null,
  concentrated in high-wage states (TX 5.5k, MA 3.9k, CA 3.0k, WA 2.0k, NJ 1.6k, CT 1.6k). They fall back to
  the state median, which is too low for them. Raised with Yifan (CT likely the 2022 planning-region change).
- **macOS: torch + XGBoost in one process crashed silently** (two OpenMP runtimes). `xgb.py` encodes titles in
  a subprocess, then trains without importing torch.
- `tests/test_pipeline.py` fails on pandas 3.x (`load_oews` reads an xlsx straight from a zip stream).
  Data-side fix; does not affect models.

## Needs from others

- Nothing blocking. Yifan: county matching gap (10% of rows, see Known issues).
- Otra: the app sends free-text location (not the dropdown we discussed); that works. To ship the desktop
  .exe, bundle the four runtime files listed under "For the app".
