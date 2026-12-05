"""predict() with a tiny hand-made model artifact (no data files or O*NET needed)."""
import math
import pickle

import pandas as pd
import pytest

import src.models.predict as P
from src.models.features import LINEAR_COLUMNS

OEWS = pd.DataFrame({
    "AREA": ["41940", "14460"], "AREA_TITLE": ["San Jose-Sunnyvale-Santa Clara, CA", "Boston-Cambridge-Newton, MA-NH"],
    "PRIM_STATE": ["CA", "MA"], "OCC_CODE": ["15-1252", "15-1252"],
    "A_PCT10": [130e3, 95e3], "A_MEDIAN": [200e3, 140e3], "A_PCT90": [239.2e3, 210e3], "P90_TOPCODED": [True, False],
})


def _artifact(tmp_path, shift=(-0.2, 0.0, 0.2)):
    """Model that predicts log(P50_bls) + shift[tau] (all other coefficients 0)."""
    params = {}
    for tau, s in zip((0.1, 0.5, 0.9), shift):
        p = {c: 0.0 for c in LINEAR_COLUMNS}
        p["const"], p["log_bls_p50"] = s, 1.0
        params[tau] = p
    art = {"version": 1, "model": "quantreg", "columns": LINEAR_COLUMNS, "params": params, "oews": OEWS}
    path = tmp_path / "quantile_models.pkl"
    path.write_bytes(pickle.dumps(art))
    return path


@pytest.fixture
def model(tmp_path, monkeypatch):
    def use(shift=(-0.2, 0.0, 0.2)):
        monkeypatch.setattr(P, "MODEL_PATH", _artifact(tmp_path, shift))
        monkeypatch.setattr(P, "title_to_soc", lambda t: "15-1252")
        monkeypatch.setattr(P, "location_to_area",
                            lambda loc: {"San Jose, CA": ("41940", "CA")}.get(loc, (None, None)))
        P._artifact.cache_clear()
    yield use
    P._artifact.cache_clear()


def test_uses_model_and_metro_oews_median(model):
    model()
    r = P.predict("Software Engineer", "San Jose, CA", ["python"], None)
    assert r["bls_median"] == pytest.approx(200e3)
    assert r["p50"] == pytest.approx(200e3)
    assert r["p10"] == pytest.approx(200e3 * math.exp(-0.2))
    assert r["p90"] == pytest.approx(200e3 * math.exp(0.2))


def test_unknown_location_falls_back_to_national_median(model):
    model()
    r = P.predict("Software Engineer", "somewhere", [], None)
    assert r["bls_median"] == pytest.approx(170e3)  # median of the two metros


def test_crossed_quantiles_are_sorted(model):
    model(shift=(0.3, 0.0, -0.3))  # p10 above p90 before sorting
    r = P.predict("Software Engineer", "San Jose, CA", [], 2.0)
    assert r["p10"] <= r["p50"] <= r["p90"]


def test_missing_model_file_uses_stub(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "MODEL_PATH", tmp_path / "nope.pkl")
    P._artifact.cache_clear()
    assert P.predict("x", "y", [], None) == P._stub_predict()
    P._artifact.cache_clear()


def test_title_to_soc_falls_back_to_default_for_out_of_scope(monkeypatch):
    class FakeMatcher:
        def soc(self, title):
            return {"Product Manager": "11-2021", "Data Scientist": "15-2051"}.get(title)
    monkeypatch.setattr(P, "_matcher", lambda: FakeMatcher())
    P.title_to_soc.cache_clear()
    assert P.title_to_soc("Product Manager") == P.DEFAULT_SOC   # outside project SOCs
    assert P.title_to_soc("zzz") == P.DEFAULT_SOC               # unmatched
    assert P.title_to_soc("Data Scientist") == "15-2051"
    P.title_to_soc.cache_clear()


def test_recommend_uses_skill_table(model, monkeypatch, tmp_path):
    model()
    art = pickle.loads(P.MODEL_PATH.read_bytes())
    art["skills"] = {"table": [{"skill": "spark", "coef": 0.10}, {"skill": "python", "coef": 0.05},
                               {"skill": "sql", "coef": -0.04}, {"skill": "aws", "coef": 0.02}]}
    P.MODEL_PATH.write_bytes(pickle.dumps(art))
    P._artifact.cache_clear()
    out = P.recommend({"title": "Software Engineer", "location": "San Jose, CA", "skills": ["Python"]}, top_k=5)
    assert [s for s, _ in out] == ["spark", "aws"]          # owned (case-insensitive) and negative dropped
    assert out[0][1] == pytest.approx(200e3 * (math.exp(0.10) - 1))  # P50 x (exp(coef) - 1)
    assert len(P.recommend({"title": "x", "location": "San Jose, CA", "skills": []}, top_k=2)) == 2


def test_recommend_without_skill_table_uses_stub(model):
    model()  # artifact has no "skills" entry
    out = P.recommend({"title": "SWE", "location": "Boston, MA", "skills": ["python"]}, top_k=3)
    assert out == P._stub_recommend({"python"}, 3)
