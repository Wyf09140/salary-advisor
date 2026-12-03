"""Step 6 ablation: what if we used inputs predict() does not have? Owner: Pubudu.

Variants of the Stage 1 QuantReg model (same features as the shipped model, plus):
  base        shipped features (OEWS median/spread, metro-missing, SOC one-hot)
  +wage_level LCA Level II vs I, postings associate vs entry (one dummy each)
  +years_exp  years_exp value (0 if missing) + a "years_exp stated" flag

Why wage_level is excluded from the product: predict() never receives it, and for LCA it is the
employer's prevailing-wage level, i.e. which OEWS-based wage floor (~17th vs ~34th percentile)
the offer must clear. It is close to a label of where in the OEWS distribution the wage sits.
years_exp is never stated for LCA, so its "stated" flag mostly identifies postings rows.

Evaluated with 5-fold GroupKFold by company INSIDE the train fold (out-of-fold predictions), so
the ablation does not use the test fold. `python -m src.models.ablation`.
"""
import numpy as np
import pandas as pd

VARIANTS = ("base", "+wage_level", "+years_exp")


def variant_features(df: pd.DataFrame, X: pd.DataFrame, variant: str) -> pd.DataFrame:
    X = X.copy()
    if variant == "+wage_level":
        X["lca_level_II"] = ((df["source"] == "lca") & (df["wage_level"] == "II")).astype(float)
        X["post_associate"] = ((df["source"] == "postings") & (df["wage_level"] == "associate")).astype(float)
    elif variant == "+years_exp":
        X["years_exp_stated"] = df["years_exp"].notna().astype(float)
        X["years_exp"] = df["years_exp"].fillna(0.0).astype(float)
    elif variant != "base":
        raise ValueError(variant)
    return X


def out_of_fold(df: pd.DataFrame, X: pd.DataFrame, n_splits: int = 5) -> pd.DataFrame:
    """Out-of-fold sorted USD quantiles from QuantReg, folds grouped by company."""
    from sklearn.model_selection import GroupKFold
    from src.models.train import fit_quantreg, fix_crossing, predict_quantreg
    y = np.log(df["annual_wage"])
    parts = []
    for tr, va in GroupKFold(n_splits=n_splits).split(X, y, df["company"]):
        Xtr = X.iloc[tr]
        keep = (Xtr != 0).any() | (Xtr.columns == "const")  # drop columns constant at 0 in this fold
        models = fit_quantreg(Xtr.loc[:, keep], y.iloc[tr])
        parts.append(predict_quantreg(models, X.iloc[va].loc[:, keep]))
    fixed, _ = fix_crossing(pd.concat(parts).loc[df.index])
    return fixed


def main() -> None:
    from src.models.evaluate import comparison_table, results_table
    from src.models.features import linear_features
    from src.models.train import load_stage1
    df, _, bls = load_stage1()
    X = linear_features(df, bls)
    train = df[(df["fold"] == "train") & X.notna().all(axis=1)].copy()
    train["eval_fold"] = "cv"
    Xtr = X.loc[train.index]
    preds = {v: out_of_fold(train, variant_features(train, Xtr, v)) for v in VARIANTS}
    print("Step 6 ablation: QuantReg, 5-fold GroupKFold by company inside the train fold (out-of-fold).\n")
    print(results_table(train, preds, by=("source",)).to_markdown(index=False, floatfmt=".4f"))
    for v in VARIANTS[1:]:
        print(f"\n{v} minus base, company-cluster bootstrap 95% CI (negative = better):\n")
        comp = comparison_table(train, preds[v], preds["base"], groups={"cv"})
        print(comp.rename(columns={"cov80_model": f"cov80 {v}", "cov80_baseline": "cov80 base"})
              .to_markdown(index=False))


if __name__ == "__main__":
    main()
