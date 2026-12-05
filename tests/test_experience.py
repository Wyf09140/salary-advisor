"""Years-of-experience adjustment (no data files needed)."""
import math
import pickle

import numpy as np
import pandas as pd
import pytest

import src.models.predict as P
from src.models.experience import MAX_YEARS, adjust_prediction, bootstrap_adjustment, fit_adjustment
from tests.test_predict import model  # noqa: F401  (fixture with a tiny hand-made artifact)

ADJ = {"intercept": -0.1, "slope": 0.05}  # factor 1 at 2 years
PRED = {"p10": 80e3, "p50": 100e3, "p90": 130e3, "bls_median": 120e3}


def test_adjust_scales_quantiles_not_bls():
    out = adjust_prediction(PRED, ADJ, 4)
    f = math.exp(-0.1 + 0.05 * 4)
    assert out["p50"] == pytest.approx(100e3 * f)
    assert out["p10"] == pytest.approx(80e3 * f) and out["p90"] == pytest.approx(130e3 * f)
    assert out["bls_median"] == 120e3


def test_factor_is_one_at_reference_years():
    assert adjust_prediction(PRED, ADJ, 2)["p50"] == pytest.approx(100e3)


@pytest.mark.parametrize("years", [None, float("nan"), "abc"])
def test_missing_or_invalid_years_leaves_prediction_unchanged(years):
    assert adjust_prediction(PRED, ADJ, years) == PRED


def test_no_adjustment_in_artifact_leaves_prediction_unchanged():
    assert adjust_prediction(PRED, None, 5) == PRED


def test_years_are_capped():
    assert adjust_prediction(PRED, ADJ, 50)["p50"] == pytest.approx(adjust_prediction(PRED, ADJ, MAX_YEARS)["p50"])
    assert adjust_prediction(PRED, ADJ, -3)["p50"] == pytest.approx(adjust_prediction(PRED, ADJ, 0)["p50"])


def test_more_years_never_lowers_pay_when_slope_positive():
    p = [adjust_prediction(PRED, ADJ, y)["p50"] for y in range(0, 8)]
    assert all(a < b for a, b in zip(p, p[1:]))


def test_fit_recovers_known_line():
    rng = np.random.default_rng(0)
    years = rng.integers(0, 9, 2000).astype(float)
    resid = -0.08 + 0.06 * years + rng.laplace(0, 0.05, 2000)
    a, b = fit_adjustment(years, resid)
    assert a == pytest.approx(-0.08, abs=0.01) and b == pytest.approx(0.06, abs=0.005)


def test_bootstrap_reports_reference_and_ci():
    rng = np.random.default_rng(1)
    years = rng.integers(0, 9, 600).astype(float)
    resid = -0.1 + 0.05 * years + rng.normal(0, 0.1, 600)
    est = bootstrap_adjustment(years, resid, [f"C{i % 60}" for i in range(600)], n_boot=50)
    assert est["slope_lo"] < est["slope"] < est["slope_hi"]
    assert est["ref_years"] == pytest.approx(2.0, abs=0.5)


def test_predict_applies_artifact_adjustment(model):  # noqa: F811
    model()
    art = pickle.loads(P.MODEL_PATH.read_bytes())
    art["experience"] = ADJ
    P.MODEL_PATH.write_bytes(pickle.dumps(art))
    P._artifact.cache_clear()
    base = P.predict("Software Engineer", "San Jose, CA", [], None)
    five = P.predict("Software Engineer", "San Jose, CA", [], 5)
    assert base["p50"] == pytest.approx(200e3)                       # no years: unchanged
    assert five["p50"] == pytest.approx(200e3 * math.exp(-0.1 + 0.25))
    assert five["bls_median"] == base["bls_median"]
    assert five["p10"] <= five["p50"] <= five["p90"]
