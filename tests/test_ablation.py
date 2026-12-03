"""Step 6 ablation helpers (no data files needed)."""
import numpy as np
import pandas as pd
import pytest

from src.models.ablation import out_of_fold, variant_features


def _df():
    return pd.DataFrame({"source": ["lca", "lca", "postings", "postings"],
                         "wage_level": ["I", "II", "entry", "associate"],
                         "years_exp": [np.nan, np.nan, 2.0, np.nan]})


def test_wage_level_dummies_are_source_specific():
    X = variant_features(_df(), pd.DataFrame({"const": 1.0}, index=range(4)), "+wage_level")
    assert X["lca_level_II"].tolist() == [0, 1, 0, 0]
    assert X["post_associate"].tolist() == [0, 0, 0, 1]


def test_years_exp_flag_and_fill():
    X = variant_features(_df(), pd.DataFrame({"const": 1.0}, index=range(4)), "+years_exp")
    assert X["years_exp_stated"].tolist() == [0, 0, 1, 0]
    assert X["years_exp"].tolist() == [0, 0, 2, 0]


def test_unknown_variant_rejected():
    with pytest.raises(ValueError):
        variant_features(_df(), pd.DataFrame({"const": 1.0}, index=range(4)), "+salary")


def test_out_of_fold_covers_every_row_and_is_sorted():
    rng = np.random.default_rng(0)
    n = 1000
    x = rng.uniform(0, 1, n)
    df = pd.DataFrame({"annual_wage": np.exp(11 + x + rng.normal(0, 0.1, n)),
                       "company": [f"C{i % 50}" for i in range(n)]})
    X = pd.DataFrame({"const": 1.0, "x": x})
    p = out_of_fold(df, X)
    assert p.index.equals(df.index) and p.notna().all().all()
    assert (p["p10"] <= p["p50"]).all() and (p["p50"] <= p["p90"]).all()
