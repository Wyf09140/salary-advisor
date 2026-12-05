# Models: final results and caveats (for the report)

Owner: Pubudu · numbers from `make evaluate`, `python -m src.models.xgb`, `python -m src.models.ablation`,
`python -m src.models.skills`, `python -m src.models.evaluate seeds` on the Nov 19 `train.parquet`.

## Setup in one paragraph

Stage 1 predicts P10/P50/P90 of annual wage for early-career software and data roles from inputs a user
can give (job title -> SOC occupation, location -> OEWS metro/state). Models are trained on log wage.
Rows are split by **company** (26,563 employer names collapsed to 20,494 companies; each company is wholly
in train or test, 20% test), and FY2026 LCA filings are a separate **out-of-time** set never used for
training. Baseline: BLS OEWS P10/median/P90 for the same occupation and area. Metrics: MAE on log wage
(P50), pinball loss, 80% interval coverage. Uncertainty: 95% CIs from a bootstrap that resamples whole
companies. The test fold was scored once per model; tuning and ablations used company-grouped CV inside
the train fold.

## Table 1: Stage 1, held out (main result)

MAE on log wage (0.10 ≈ 10% typical error) and P10-P90 coverage (nominal 0.80).

| Rows | n (companies) | BLS median | QuantReg (shipped) | XGBoost + SBERT | Coverage BLS / QR / XGB |
| --- | --- | --- | --- | --- | --- |
| LCA test (unseen companies, FY2025) | 29,972 (3,137) | 0.221 | **0.155** | **0.136** | 0.92 / 0.77 / 0.74 |
| LCA FY2026, companies seen in training | 97,335 (7,177) | 0.195 | 0.142 | 0.117 | 0.98 / 0.82 / 0.75 |
| LCA FY2026, unseen companies | 32,546 (6,802) | 0.194 | 0.159 | 0.149 | 0.97 / 0.78 / 0.68 |
| Postings test ⚠ | 75 (49) | 0.266 | 0.249 | 0.254 | 0.79 / 0.53 / 0.51 |

Differences with company-cluster 95% CIs (negative = first model better):

| Comparison | LCA test | LCA FY2026 unseen | Postings test ⚠ |
| --- | --- | --- | --- |
| QuantReg − BLS | −0.066 [−0.105, −0.030] | −0.035 [−0.070, +0.003] | −0.017 [−0.069, +0.029] |
| XGBoost − BLS | −0.085 [−0.124, −0.050] | −0.045 [−0.077, −0.010] | −0.012 [−0.068, +0.036] |
| XGBoost − QuantReg | −0.019 [−0.022, −0.016] | −0.010 [−0.013, −0.007] | +0.006 [−0.011, +0.018] |

**Accuracy a user gets (serving-time).** Above, LCA rows use the employer-filed SOC. The app derives SOC
from the title (agrees with the filed SOC on 72% of LCA test rows). With title-derived SOC on the same
test rows: BLS 0.247, QuantReg **0.173**. This is the number to quote for the app.

**Robustness to the split.** Re-splitting companies with 4 other seeds: QuantReg − BLS on LCA test ranged
from −0.066 to −0.099 (largest test company: Google 13%, Amazon 31%, Tata 17-19%, Meta 7%). The reported
split is the most conservative of the five.

## Table 2: ablation (company-grouped CV inside the train fold)

| Added input (not available in the app) | LCA ΔMAE [95% CI] | Postings ΔMAE [95% CI] |
| --- | --- | --- |
| `wage_level` (LCA Level I/II, postings entry/associate) | −0.016 [−0.023, −0.008] | +0.060 [+0.034, +0.085] |
| `years_exp` (+ "stated" flag) | 0.000 | −0.012 [−0.023, −0.000] |

`wage_level` would make LCA look ~11% more accurate (pinball at P10 −30%) using an input users do not have
and that encodes the H-1B prevailing-wage floor; it also hurts postings. Excluded.

## Table 2b: years-of-experience adjustment (postings only, shipped in `predict()`)

Stage 1 cannot use years (LCA never states it), so the app's years input is handled by a separate
adjustment: median regression of the Stage 1 residual on years required, over the 718 postings that
state years (431 companies). P10/P50/P90 are multiplied by `exp(a + b·years)`; with no years given,
the prediction is unchanged.

- **+5.5% median pay per extra year required [+3.9%, +6.6%]**; factor 1 at 1.4 years [0.1, 2.3].
- Out-of-fold (5-fold GroupKFold by company):

| Rows | n (companies) | MAE log: Stage 1 → + years | ΔMAE [95% CI] | Coverage |
| --- | --- | --- | --- | --- |
| All postings with years | 718 (431) | 0.287 → **0.231** | **−0.057 [−0.075, −0.040]** | 0.51 → 0.61 |
| Early-career postings with years ⚠ | 189 (131) | 0.248 → 0.229 | −0.020 [−0.044, +0.003] | 0.56 → 0.61 |

## Table 3: Stage 2, skill-pay associations (postings only)

1,338 postings with salary (all seniority levels), 697 companies. Median regression of log wage on skills
jointly, controlling for occupation, area and seniority. Skills need 50+ postings with and without them.

| Skill | % difference in median pay [95% CI] |
| --- | --- |
| machine_learning | **+15.6% [+5.9, +25.5]** |
| spark | **+10.6% [+0.1, +19.4]** |
| nlp | +13.5% [−4.3, +23.0] |
| kubernetes | +9.2% [−1.9, +24.0] |
| linux | +6.8% [−2.6, +12.7] |
| 14 other skills | between −7% and +5%, all CIs include 0 except sql |
| sql | **−4.4% [−9.0, −0.6]** |

Adding skills does not measurably improve P50 prediction on test-fold postings (ΔMAE −0.005
[−0.015, +0.005]).

## Claims we can support

1. On held-out companies, both models beat the BLS median for early-career LCA wages; QuantReg by ~30%
   (MAE 0.155 vs 0.221), XGBoost with title embeddings by ~38% (0.136). With title-derived occupation, as
   in the app, QuantReg still beats BLS (0.173 vs 0.247).
2. The BLS P10-P90 interval is miscalibrated for early-career pay: too high at the top (1-4% of wages above
   P90 vs 10% nominal) and, for LCA, artificially full at the bottom (wage floor).
3. Machine learning and Spark mentions are associated with higher posted pay; SQL with lower. Associations,
   not causal effects.
4. Among postings that state years required, each extra year is associated with ~5.5% higher median pay,
   and adjusting the Stage 1 range for it cuts out-of-fold error on those postings by ~20% (0.287 -> 0.231).

## Claims we cannot support (say so explicitly)

- **Any Stage 1 accuracy claim on postings.** 75 test rows from 49 companies; every CI includes 0.
- **That one more year of a candidate's experience adds 5.5%.** Postings state the years the employer
  requires, and roles requiring more years are also more senior. The years adjustment is untested on LCA,
  and on early-career postings alone its gain is not significant.
- **That the improvement transfers to new companies in a new year** for QuantReg (CI touches 0). XGBoost's
  is significant there but its intervals are too narrow (68% coverage).
- **That learning a skill raises pay.** Skill mentions cluster with employers, industries and seniority.
- **That our intervals are calibrated.** QuantReg ~0.77, XGBoost ~0.74 on LCA test; ~0.5 on postings.

## Caveats and threats to validity

- **Selection: LCA = H-1B sponsored roles only**, with a legal wage floor (Level I/II prevailing wage pegged
  to ~17th/34th OEWS percentile). Models trained mostly on LCA (158k rows vs 366 early-career postings)
  learn that population; this is why postings coverage is ~0.5.
- **LCA coverage of the BLS interval (0.92-0.97) is inflated by the floor**, not evidence BLS is calibrated.
- **FY2026 is a different regime** (wage-weighted H-1B selection); every model scores better on it, so a
  good FY2026 score is not by itself evidence of generalisation.
- **Company dominance:** a few employers hold large shares of rows (Amazon ~8%), so effective sample size
  is the number of companies; CIs reflect this.
- **Occupation from title is noisy:** 28% of LCA titles match no project SOC and default to Software
  Developers in the app.
- **10% of rows have no metro** (county not matched upstream, concentrated in TX/MA/CA/WA/NJ/CT) and use the
  state median, which is too low for them; a `metro_missing` flag partly corrects this.
- **Skills are "mentioned in the posting"**, not required or held; 308 postings mention none of the 22.
- **Postings employers include staffing agencies**, so the company split is imperfect for postings.
- **XGBoost was tuned on a small grid** (best depth at the grid edge) and is not shipped (it would add
  torch/SBERT to the desktop app).
