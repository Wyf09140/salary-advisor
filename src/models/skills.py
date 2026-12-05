"""Stage 2: skill-pay associations from job postings. Owner: Pubudu.

Data: all postings rows (source == "postings"; LCA has no skills). A skill column is 1 if the posting
text mentions it, 0 otherwise ("not mentioned" is not "not required").

Model: median (tau = 0.5) linear quantile regression of log(annual_wage) on
  - the Stage 1 controls (log OEWS median + spread for occupation/area, metro-missing, SOC one-hot),
  - seniority: wage_level one-hot (reference "entry"; associate, mid-senior, unknown),
  - every skill with enough support (MIN_SUPPORT postings with it AND without it), jointly.
coef_s = difference in log median wage between otherwise-similar postings that do vs do not mention
skill s. Uplift for a profile = P50 * (exp(coef_s) - 1). This is an ASSOCIATION: skills cluster with
employers, industries and seniority we cannot fully control for; it is not the effect of learning it.

Uncertainty: 95% CIs from a company-cluster bootstrap (resample whole companies).
`python -m src.models.skills` prints the data counts, the coefficient table and a held-out check
(do skills improve P50 prediction on test-fold postings?).
"""
import numpy as np
import pandas as pd

MIN_SUPPORT = 50
SENIORITY = ["associate", "mid-senior", "unknown"]  # reference: entry
SENIORITY_COLS = [f"level_{s}" for s in SENIORITY]


def supported_skills(post: pd.DataFrame, min_support: int = MIN_SUPPORT) -> list[str]:
    """Skill columns with at least min_support postings mentioning them and not mentioning them."""
    cols = [c for c in post.columns if c.startswith("skill_")]
    n = post[cols].sum()
    return [c for c in cols if min_support <= n[c] <= len(post) - min_support]


def skill_design(post: pd.DataFrame, bls: pd.DataFrame, skills: list[str]) -> pd.DataFrame:
    from src.models.features import linear_features
    X = linear_features(post, bls)
    for s, col in zip(SENIORITY, SENIORITY_COLS):
        X[col] = (post["wage_level"] == s).astype(float)
    return pd.concat([X, post[skills].astype(float)], axis=1)


def _fit_median(X: pd.DataFrame, y: pd.Series) -> pd.Series:
    from src.models.train import fit_quantreg
    return fit_quantreg(X, y, taus=(0.5,))[0.5]


def fit_skill_uplift(post: pd.DataFrame, bls: pd.DataFrame, min_support: int = MIN_SUPPORT,
                     n_boot: int = 300, seed: int = 0) -> pd.DataFrame:
    """Per supported skill: support, coef (log points), pct uplift, and 95% company-bootstrap CI."""
    skills = supported_skills(post, min_support)
    X = skill_design(post, bls, skills)
    ok = X.notna().all(axis=1)
    X, post = X[ok], post[ok]
    # drop all-zero columns (e.g. an SOC with no postings) so the fit is identified
    X = X.loc[:, (X != 0).any() | (X.columns == "const")]
    y = np.log(post["annual_wage"])
    coef = _fit_median(X, y)[skills]

    rng = np.random.default_rng(seed)
    companies = post["company"].to_numpy()
    uniq = np.unique(companies)
    pos = {c: np.flatnonzero(companies == c) for c in uniq}
    boots = []
    for _ in range(n_boot):
        idx = np.concatenate([pos[c] for c in rng.choice(uniq, size=len(uniq), replace=True)])
        Xb = X.iloc[idx]
        Xb = Xb.loc[:, (Xb != 0).any() | (Xb.columns == "const")]
        try:
            b = _fit_median(Xb, y.iloc[idx])
        except Exception:  # singular resample: skip
            continue
        boots.append(b.reindex(skills))
    B = pd.DataFrame(boots)
    out = pd.DataFrame({
        "skill": [s.removeprefix("skill_") for s in skills],
        "support": post[skills].sum().astype(int).to_numpy(),
        "coef": coef.to_numpy(),
        "lo": B.quantile(0.025).to_numpy(),
        "hi": B.quantile(0.975).to_numpy(),
    })
    out["pct"] = np.exp(out["coef"]) - 1
    out["ci_excludes_0"] = (out["lo"] > 0) | (out["hi"] < 0)
    return out.sort_values("coef", ascending=False).reset_index(drop=True)


def held_out_check(post: pd.DataFrame, bls: pd.DataFrame, min_support: int = MIN_SUPPORT) -> pd.DataFrame:
    """Fit median models on train-fold postings with and without skills; score test-fold postings."""
    from src.models.evaluate import cluster_bootstrap_ci
    tr, te = post[post["fold"] == "train"], post[post["fold"] == "test"]
    skills = supported_skills(tr, min_support)
    rows = {}
    for name, sk in (("controls only", []), ("controls + skills", skills)):
        Xtr, Xte = skill_design(tr, bls, sk), skill_design(te, bls, sk)
        keep = (Xtr != 0).any() | (Xtr.columns == "const")
        Xtr, Xte = Xtr.loc[:, keep], Xte.loc[:, keep]
        b = _fit_median(Xtr, np.log(tr["annual_wage"]))
        p50 = np.exp(Xte.to_numpy() @ b.to_numpy())
        rows[name] = np.abs(np.log(te["annual_wage"].to_numpy()) - np.log(p50))
    d, lo, hi = cluster_bootstrap_ci(rows["controls + skills"] - rows["controls only"], te["company"])
    return pd.DataFrame({
        "n_test": [len(te)], "companies": [te["company"].nunique()],
        "mae_log_controls": [rows["controls only"].mean()],
        "mae_log_with_skills": [rows["controls + skills"].mean()],
        "delta [95% CI]": [f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}]"],
    })


def load_postings():
    from src.config import PROCESSED
    from src.models.features import bls_quantiles
    from src.models.split import assign_folds
    df = pd.read_parquet(PROCESSED / "train.parquet")
    oews = pd.read_parquet(PROCESSED / "oews.parquet")
    post = df[df["source"] == "postings"]
    post = post.join(assign_folds(post))
    return post, bls_quantiles(post, oews)


def main() -> None:
    post, bls = load_postings()
    sk = [c for c in post.columns if c.startswith("skill_")]
    print(f"Postings with salary: {post.annual_wage.notna().sum():,}; with at least one skill mentioned: "
          f"{int((post[sk].sum(axis=1) > 0).sum()):,}; companies: {post.company.nunique():,}")
    print(f"Seniority: {post.wage_level.value_counts().to_dict()}")
    low = [c.removeprefix('skill_') for c in sk if c not in supported_skills(post)]
    print(f"Skills below the support rule ({MIN_SUPPORT}+ postings with and without): {low}\n")
    tab = fit_skill_uplift(post, bls)
    print("Median log-wage association per skill (all postings, controls for occupation, area, seniority):\n")
    print(tab.to_markdown(index=False, floatfmt=".3f"))
    print("\nHeld-out check: does knowing skills improve P50 on test-fold postings?\n")
    print(held_out_check(post, bls).to_markdown(index=False, floatfmt=".4f"))


if __name__ == "__main__":
    main()
