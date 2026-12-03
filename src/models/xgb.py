"""Stage 1 with SBERT title embeddings + XGBoost quantile regression. Owner: Pubudu.

Report-only model: evaluated against the baseline and QuantReg, NOT shipped in the app (SBERT
would add torch and ~90 MB to the desktop build for a gain that has to be shown first).

Features: the QuantReg features (log OEWS median + spread, metro-missing, SOC one-hot) plus the
first N_PCA principal components of all-MiniLM-L6-v2 embeddings of the job title. Still only
inputs predict() could compute; no wage_level, source, employer or year.
  - Embeddings are cached in models/cache/title_embeddings.parquet (keyed by normalized title).
  - PCA is fitted on train-fold titles only.
Target: log(annual_wage); one multi-quantile XGBoost model (objective reg:quantileerror,
quantile_alpha = [0.1, 0.5, 0.9]); crossing fixed by sorting and counted.
Tuning: small grid, 5-fold GroupKFold by company INSIDE the train fold, scored by mean pinball loss
on log wage. The test fold is scored once, after the configuration is fixed.

`python -m src.models.xgb` runs tuning, the final fit and the one-time held-out evaluation.
"""
import itertools
import time

import numpy as np
import pandas as pd

SBERT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
N_PCA = 32
TAUS = np.array([0.1, 0.5, 0.9])
BASE_PARAMS = {"objective": "reg:quantileerror", "quantile_alpha": TAUS, "tree_method": "hist",
               "learning_rate": 0.05, "n_estimators": 400, "subsample": 0.8,
               "colsample_bytree": 0.8, "n_jobs": -1, "random_state": 0}
GRID = {"max_depth": [4, 8], "min_child_weight": [5, 50]}


def norm_title(t: pd.Series) -> pd.Series:
    return t.fillna("").astype(str).str.strip().str.lower()


def title_embeddings(titles: pd.Series, cache=None) -> pd.DataFrame:
    """Embedding per row (384 columns), computing only titles missing from the cache."""
    from src.config import MODELS
    cache = cache or MODELS / "cache" / "title_embeddings.parquet"
    keys = norm_title(titles)
    have = pd.read_parquet(cache) if cache.exists() else pd.DataFrame()
    todo = [k for k in keys.unique() if k not in have.index]
    if todo:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(SBERT_MODEL)
        emb = model.encode(todo, batch_size=256, show_progress_bar=False, normalize_embeddings=True)
        new = pd.DataFrame(emb, index=pd.Index(todo, name="title"),
                           columns=[f"e{i}" for i in range(emb.shape[1])])
        have = pd.concat([have, new])
        cache.parent.mkdir(parents=True, exist_ok=True)
        have.to_parquet(cache)
    out = have.loc[keys.to_numpy()]
    out.index = titles.index
    return out


def xgb_features(df: pd.DataFrame, bls: pd.DataFrame, emb: pd.DataFrame, pca) -> pd.DataFrame:
    from src.models.features import linear_features
    X = linear_features(df, bls).drop(columns="const")
    comps = pca.transform(emb.loc[df.index].to_numpy())
    return pd.concat([X, pd.DataFrame(comps, index=df.index, columns=[f"title_pc{i}" for i in range(comps.shape[1])])], axis=1)


def fit_xgb(X: pd.DataFrame, y_log: pd.Series, **params):
    from xgboost import XGBRegressor
    model = XGBRegressor(**{**BASE_PARAMS, **params})
    model.fit(X.to_numpy(), y_log.to_numpy())
    return model


def predict_xgb(model, X: pd.DataFrame) -> pd.DataFrame:
    """Raw (unsorted) USD quantiles."""
    p = np.exp(model.predict(X.to_numpy()))
    return pd.DataFrame(p, index=X.index, columns=["p10", "p50", "p90"])


def log_pinball(y_log: np.ndarray, pred_log: np.ndarray) -> float:
    d = y_log[:, None] - pred_log
    return float(np.mean(np.maximum(TAUS * d, (TAUS - 1) * d)))


def tune(X: pd.DataFrame, y_log: pd.Series, groups: pd.Series, n_splits: int = 5) -> pd.DataFrame:
    """Grid search with GroupKFold by company; returns mean/sd CV log-pinball per configuration."""
    from sklearn.model_selection import GroupKFold
    folds = list(GroupKFold(n_splits=n_splits).split(X, y_log, groups))
    rows = []
    for values in itertools.product(*GRID.values()):
        params = dict(zip(GRID, values))
        scores = []
        for tr, va in folds:
            m = fit_xgb(X.iloc[tr], y_log.iloc[tr], **params)
            scores.append(log_pinball(y_log.iloc[va].to_numpy(), m.predict(X.iloc[va].to_numpy())))
        rows.append({**params, "cv_log_pinball": np.mean(scores), "sd": np.std(scores)})
        print(f"  {params}: {rows[-1]['cv_log_pinball']:.5f} ± {rows[-1]['sd']:.5f}", flush=True)
    return pd.DataFrame(rows).sort_values("cv_log_pinball").reset_index(drop=True)


def main() -> None:
    from sklearn.decomposition import PCA
    from src.models.evaluate import comparison_table, results_table
    from src.models.train import fix_crossing, load_stage1, predict_quantreg, train_linear

    t0 = time.time()
    df, oews, bls = load_stage1()
    df["eval_fold"] = df["fold"].where(~((df["fold"] == "shift") & ~df["shift_seen"]), "shift_unseen")
    # Encode missing titles in a separate process: on macOS, torch and XGBoost each load their own
    # OpenMP runtime, and using both in one process crashed silently after encoding.
    import subprocess
    import sys
    subprocess.run([sys.executable, "-c", "import pandas as pd; from src.config import PROCESSED; "
                    "from src.models.xgb import title_embeddings; "
                    "title_embeddings(pd.read_parquet(PROCESSED / 'train.parquet', columns=['title'])['title'])"],
                   check=True)
    emb = title_embeddings(df["title"])  # now fully cached: no torch import here
    train = df[df["fold"] == "train"]
    pca = PCA(n_components=N_PCA, random_state=0).fit(emb.loc[train.index].to_numpy())
    print(f"Title embeddings: {len(emb):,} rows, PCA({N_PCA}) on train-fold titles explains "
          f"{pca.explained_variance_ratio_.sum():.1%} of variance.")
    X = xgb_features(df, bls, emb, pca)
    ok = X.notna().all(axis=1) & bls.notna().all(axis=1)
    tr = train.index[ok.loc[train.index].to_numpy()]
    y = np.log(df["annual_wage"])

    print("\nTuning (5-fold GroupKFold by company, train fold only):")
    cv = tune(X.loc[tr], y.loc[tr], df.loc[tr, "company"])
    best = {k: (int(v) if float(v).is_integer() else v) for k, v in cv.iloc[0][list(GRID)].items()}
    print(f"Chosen: {best}")
    model = fit_xgb(X.loc[tr], y.loc[tr], **best)

    # ---- one-time held-out evaluation ----
    held = df[(df["fold"] != "train") & ok]
    raw = predict_xgb(model, X.loc[held.index])
    xg, _ = fix_crossing(raw)
    qr_models, Xl = train_linear(df, bls)
    qr, _ = fix_crossing(predict_quantreg(qr_models, Xl.loc[held.index]))
    print("\nQuantile crossing before sorting (XGBoost):")
    for f, g in held.groupby("eval_fold"):
        _, n = fix_crossing(raw.loc[g.index])
        print(f"  {f:13s} {n:,} of {len(g):,} rows ({n / len(g):.2%})")
    preds = {"baseline": bls.loc[held.index], "quantreg": qr, "xgboost": xg}
    print("\nHeld-out metrics (pinball in USD; cov80 nominal 0.80):\n")
    print(results_table(held, preds, by=("source", "eval_fold")).to_markdown(index=False, floatfmt=".4f"))
    groups = {"test", "shift", "shift_unseen"}
    print("\nXGBoost minus baseline, company-cluster bootstrap 95% CI:\n")
    print(comparison_table(held, xg, bls, groups).to_markdown(index=False))
    print("\nXGBoost minus QuantReg, company-cluster bootstrap 95% CI (negative = XGBoost better):\n")
    print(comparison_table(held, xg, qr, groups).rename(columns={"cov80_baseline": "cov80_quantreg"})
          .to_markdown(index=False))
    print(f"\nTotal time {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
