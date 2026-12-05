"""Years-of-experience adjustment for predict(). Owner: Pubudu.

Why a separate step: the Stage 1 model cannot learn from years_exp because LCA rows (99% of the data)
never have it. Job postings do (about half state "N years required"), so the adjustment is learned
from postings, on top of the Stage 1 model, without refitting it.

Model: for postings with years stated,
    r = log(annual_wage) - log(Stage 1 P50)          (what the Stage 1 model gets wrong)
    median regression  r ~ a + b * min(years, MAX_YEARS)
predict() then multiplies P10/P50/P90 by exp(a + b * years). The factor is 1 at
REF = -a / b years, so the adjustment is a shift relative to "a typical posting", estimated, not
assumed. The same factor is applied to all three quantiles (a shift on the log scale).
If years_exp is not given, predict() is unchanged.

Caveats (also in RESULTS.md): years in a posting is the employer's REQUIREMENT, not the candidate's
experience; postings that require more years are also more senior, so b is an association that
includes seniority; it is estimated from postings only (2023-24) and cannot be checked on LCA.

Evaluation: 5-fold GroupKFold by company over postings with years stated. a and b are fitted on the
other folds' companies, so every scored posting is from a company the adjustment never saw. The
Stage 1 model used for r is the train-fold fit from `make evaluate`.
`python -m src.models.experience`.
"""
import math

import numpy as np
import pandas as pd

MAX_YEARS = 10.0  # cap: few postings above, and the app's selector stops at "6+"


def clip_years(years) -> np.ndarray:
    return np.clip(np.asarray(years, float), 0.0, MAX_YEARS)


def fit_adjustment(years, resid) -> tuple[float, float]:
    """(a, b) of the median regression resid ~ a + b * clipped years."""
    from statsmodels.regression.quantile_regression import QuantReg
    X = np.column_stack([np.ones(len(resid)), clip_years(years)])
    a, b = QuantReg(np.asarray(resid, float), X).fit(q=0.5, max_iter=5000).params
    return float(a), float(b)


def log_factor(adj: dict, years) -> np.ndarray:
    return adj["intercept"] + adj["slope"] * clip_years(years)


def adjust_prediction(pred: dict, adj: dict | None, years_exp) -> dict:
    """Scale p10/p50/p90 by the experience factor; unchanged if years or the adjustment is missing."""
    if adj is None or years_exp is None:
        return pred
    try:
        y = float(years_exp)
    except (TypeError, ValueError):
        return pred
    if not math.isfinite(y):
        return pred
    f = math.exp(float(log_factor(adj, y)))
    return {**pred, **{k: pred[k] * f for k in ("p10", "p50", "p90")}}


def stage1_p50(post: pd.DataFrame, bls: pd.DataFrame, params: dict) -> pd.Series:
    """Stage 1 P10/P50/P90 (sorted) for postings rows, from QuantReg params {tau: Series}."""
    from src.models.features import linear_features
    from src.models.train import fix_crossing, predict_quantreg
    X = linear_features(post, bls)
    ok = X.notna().all(axis=1)
    pred, _ = fix_crossing(predict_quantreg(params, X[ok]))
    return pred


def bootstrap_adjustment(years, resid, companies, n_boot: int = 300, seed: int = 0) -> dict:
    """Point estimate plus company-cluster bootstrap 95% CIs for slope (% per year) and REF."""
    years, resid, companies = (np.asarray(v) for v in (years, resid, companies))
    a, b = fit_adjustment(years, resid)
    rng = np.random.default_rng(seed)
    uniq = np.unique(companies)
    pos = {c: np.flatnonzero(companies == c) for c in uniq}
    slopes, refs = [], []
    for _ in range(n_boot):
        idx = np.concatenate([pos[c] for c in rng.choice(uniq, size=len(uniq), replace=True)])
        try:
            ab, bb = fit_adjustment(years[idx], resid[idx])
        except Exception:
            continue
        slopes.append(bb)
        if bb > 0:
            refs.append(-ab / bb)
    lo, hi = np.quantile(slopes, [0.025, 0.975])
    rlo, rhi = np.quantile(refs, [0.025, 0.975]) if refs else (np.nan, np.nan)
    return {"intercept": a, "slope": b, "slope_lo": float(lo), "slope_hi": float(hi),
            "ref_years": -a / b if b > 0 else float("nan"), "ref_lo": float(rlo), "ref_hi": float(rhi),
            "max_years": MAX_YEARS, "n": int(len(resid)), "companies": int(len(uniq))}


def load_years_postings(params: dict | None = None):
    """Postings with years stated and salary, their Stage 1 predictions and residuals.

    params: Stage 1 QuantReg params; default = the train-fold fit (as in `make evaluate`).
    """
    from src.models.skills import load_postings
    post, bls = load_postings()
    if params is None:
        from src.models.train import load_stage1, train_linear
        df, _, bls1 = load_stage1()
        params, _ = train_linear(df, bls1)
    post = post[post["years_exp"].notna()]
    pred = stage1_p50(post, bls.loc[post.index], params)
    post = post.loc[pred.index]
    resid = np.log(post["annual_wage"]) - np.log(pred["p50"])
    return post, pred, resid


def cross_validate(post: pd.DataFrame, pred: pd.DataFrame, resid: pd.Series, n_splits: int = 5) -> pd.DataFrame:
    """Out-of-fold adjusted predictions (columns p10/p50/p90), folds grouped by company."""
    from sklearn.model_selection import GroupKFold
    out = []
    for tr, va in GroupKFold(n_splits=n_splits).split(post, resid, post["company"]):
        a, b = fit_adjustment(post["years_exp"].iloc[tr], resid.iloc[tr])
        f = np.exp(log_factor({"intercept": a, "slope": b}, post["years_exp"].iloc[va]))
        out.append(pred.iloc[va].mul(f, axis=0))
    return pd.concat(out).loc[post.index]


def main() -> None:
    from src.models.evaluate import comparison_table, results_table
    post, pred, resid = load_years_postings()
    print(f"Postings with years stated and salary: {len(post):,} from {post.company.nunique():,} companies "
          f"(early career: {int(post.early_career.sum()):,}).")
    print("\nMedian Stage 1 residual (log actual - log P50) by years required:\n")
    by = pd.DataFrame({"years": clip_years(post["years_exp"]).round(), "resid": resid})
    print(by.groupby("years")["resid"].agg(n="size", median="median").to_markdown(floatfmt=".3f"))

    est = bootstrap_adjustment(post["years_exp"], resid, post["company"])
    pct = lambda v: f"{(math.exp(v) - 1) * 100:+.1f}%"
    print(f"\nFitted on all {est['n']} postings: {pct(est['slope'])} per year "
          f"[{pct(est['slope_lo'])}, {pct(est['slope_hi'])}], factor = 1 at {est['ref_years']:.1f} years "
          f"[{est['ref_lo']:.1f}, {est['ref_hi']:.1f}] (company bootstrap 95% CI).")

    adj = cross_validate(post, pred, resid)
    ev = post.assign(eval_fold="cv")
    groups = {"all postings with years": ev, "early career only": ev[ev["early_career"]]}
    for name, g in groups.items():
        print(f"\n{name}: 5-fold GroupKFold by company (out-of-fold).\n")
        t = results_table(g, {"stage1": pred.loc[g.index], "stage1 + years": adj.loc[g.index]}, by=("source",))
        print(t.to_markdown(index=False, floatfmt=".4f"))
        comp = comparison_table(g, adj.loc[g.index], pred.loc[g.index], groups={"cv"})
        print("\nstage1 + years minus stage1, company-cluster bootstrap 95% CI (negative = better):\n")
        print(comp.rename(columns={"cov80_model": "cov80 +years", "cov80_baseline": "cov80 stage1"})
              .to_markdown(index=False))


if __name__ == "__main__":
    main()
