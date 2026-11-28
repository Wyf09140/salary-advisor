"""XGBoost Stage 1 helpers (no SBERT download or data files needed)."""
import sys
import types

import numpy as np
import pandas as pd
import pytest

from src.models import xgb


def test_log_pinball_by_hand():
    # one row, y = 0; predictions (log) = [-1, 0, 1]
    # tau 0.1: d = 1 -> 0.1 ; tau 0.5: d = 0 -> 0 ; tau 0.9: d = -1 -> 0.1  -> mean 0.2/3
    assert xgb.log_pinball(np.array([0.0]), np.array([[-1.0, 0.0, 1.0]])) == pytest.approx(0.2 / 3)


def test_multi_quantile_fit_is_roughly_calibrated():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"x": rng.uniform(0, 1, 6000)})
    y = pd.Series(1 + X["x"] + rng.normal(0, 0.2, 6000))
    m = xgb.fit_xgb(X.iloc[:4000], y.iloc[:4000], max_depth=3, n_estimators=200)
    p = m.predict(X.iloc[4000:].to_numpy())
    yt = y.iloc[4000:].to_numpy()
    cov = np.mean((yt >= p[:, 0]) & (yt <= p[:, 2]))
    assert 0.72 < cov < 0.88
    assert np.mean(p[:, 0] <= p[:, 2]) > 0.95


def test_title_embeddings_cache_only_encodes_new_titles(tmp_path, monkeypatch):
    calls = []

    class FakeModel:
        def __init__(self, name):
            pass

        def encode(self, titles, **kw):
            calls.append(list(titles))
            return np.array([[len(t), 1.0] for t in titles])

    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeModel))
    cache = tmp_path / "emb.parquet"
    a = xgb.title_embeddings(pd.Series(["Data Scientist", " data scientist ", "SWE"], index=[5, 6, 7]), cache)
    assert list(a.index) == [5, 6, 7] and a.loc[5, "e0"] == a.loc[6, "e0"] == 14
    b = xgb.title_embeddings(pd.Series(["swe", "QA Engineer"]), cache)
    assert calls == [["data scientist", "swe"], ["qa engineer"]]   # cached titles not re-encoded
    assert b.iloc[0]["e0"] == 3
