"""Models -> App interface. Owner: Pubudu.

predict() uses the trained Stage 1 model in models/quantile_models.pkl (written by `make train`).
If that file is missing or anything in the real path fails, it falls back to the stub numbers
below with a one-time warning, so the app and tests always run. Signatures and return shapes are
the frozen contract in README.md "Interface contracts" and tests/test_interfaces.py.

Prediction-time pipeline (same code as the training data pipeline):
  title    -> SOC     rule_soc(), then TitleMatcher (O*NET, needs data/raw/db_31_0_text.zip);
                      out-of-scope or unmatched titles use DEFAULT_SOC (Software Developers)
  location -> metro   location_to_metro() (needs data/processed/city_metro.parquet + oews.parquet);
                      unknown metro -> state -> national OEWS fallback, exactly as the baseline
  OEWS P10/P50/P90 for (metro, SOC) -> linear features -> QuantReg tau 0.1/0.5/0.9 -> sorted USD
skills and years_exp are not Stage 1 inputs (LCA rows have neither); skills drive recommend().
years_exp, when given, scales P10/P50/P90 by a factor learned from postings (src/models/experience.py,
about +5% per year required, factor 1 at ~1.4 years); bls_median is never adjusted.

recommend() ranks missing skills by their postings-based P50 association (Stage 2, skills.py).
"""
import math
import pickle
import warnings
from functools import lru_cache

import pandas as pd

from src.config import MODELS, SKILLS, SOC_CODES

_STUB_P50 = 120_000.0
MODEL_PATH = MODELS / "quantile_models.pkl"
DEFAULT_SOC = "15-1252"  # Software Developers: largest occupation, used when the title is unmatched


def _stub_predict() -> dict:
    p50 = _STUB_P50
    return {"p10": 0.75 * p50, "p50": p50, "p90": 1.40 * p50, "bls_median": p50}


@lru_cache(maxsize=1)
def _artifact():
    """Loaded model dict, or None if the file is missing."""
    if not MODEL_PATH.exists():
        return None
    with open(MODEL_PATH, "rb") as f:
        return pickle.load(f)


@lru_cache(maxsize=1)
def _matcher():
    from src.data.titles import TitleMatcher
    return TitleMatcher()


@lru_cache(maxsize=4096)
def title_to_soc(title: str) -> str:
    """Project SOC for a job title; DEFAULT_SOC if unmatched or outside the project's occupations."""
    from src.data.titles import rule_soc
    soc = rule_soc(title)
    if soc is None:
        try:
            soc = _matcher().soc(title)
        except FileNotFoundError:  # O*NET zip not available: rules only
            soc = None
    return soc if soc in SOC_CODES else DEFAULT_SOC


def location_to_area(location: str) -> tuple[str | None, str | None]:
    """(metro, state); either may be None, in which case the OEWS lookup falls back."""
    from src.data.geo import location_to_metro
    return location_to_metro(location)


def _model_predict(title: str, location: str, art: dict) -> dict:
    from src.data.baseline import baseline_predictions
    from src.models.features import linear_features
    from src.models.train import fix_crossing, predict_quantreg

    metro, state = location_to_area(location)
    row = pd.DataFrame({"soc_code": [title_to_soc(title)], "metro": [metro], "state": [state]})
    bls = baseline_predictions(row, art["oews"])
    if bls.isna().any(axis=None):
        raise ValueError(f"no OEWS value for {row.iloc[0].to_dict()}")
    X = linear_features(row, bls)[art["columns"]]
    params = {t: pd.Series(p) for t, p in art["params"].items()}
    fixed, _ = fix_crossing(predict_quantreg(params, X))
    out = {k: float(fixed.iloc[0][k]) for k in ("p10", "p50", "p90")}
    out["bls_median"] = float(bls.iloc[0]["p50"])
    return out


_warned = False


def predict(title: str, location: str, skills: list[str], years_exp: float | None) -> dict:
    """Return {"p10", "p50", "p90", "bls_median"} in USD/year, with p10 <= p50 <= p90."""
    global _warned
    art = _artifact()
    if art is not None:
        try:
            from src.models.experience import adjust_prediction
            out = _model_predict(str(title or ""), str(location or ""), art)
            return adjust_prediction(out, art.get("experience"), years_exp)
        except Exception as e:  # never break the app; say why once
            if not _warned:
                warnings.warn(f"predict(): model path failed ({e!r}); using stub numbers")
                _warned = True
    return _stub_predict()


def _stub_recommend(have: set, top_k: int) -> list[tuple[str, float]]:
    missing = [s for s in SKILLS if s not in have]
    return [(s, 5_000.0 - 500.0 * i) for i, s in enumerate(missing[:top_k])]


def recommend(profile: dict, top_k: int = 5) -> list[tuple[str, float]]:
    """Return up to top_k (skill, delta_p50_usd) for skills missing from profile["skills"],
    largest predicted P50 uplift first. Associations, not causal effects.

    delta = P50 from predict() for this profile * (exp(coef) - 1), where coef is the skill's median
    log-wage association in postings (src/models/skills.py). Only skills that pass the support rule
    and have a positive estimate are returned, so fewer than top_k may come back. Placeholder
    numbers are used only when no trained skill table is available."""
    have = {str(s).lower() for s in profile.get("skills", []) or []}
    art = _artifact()
    table = (art or {}).get("skills", {}).get("table")
    if not table:
        return _stub_recommend(have, top_k)
    p50 = predict(profile.get("title", ""), profile.get("location", ""), sorted(have),
                  profile.get("years_exp"))["p50"]
    recs = [(r["skill"], p50 * (math.exp(r["coef"]) - 1)) for r in table
            if r["coef"] > 0 and r["skill"] not in have]
    return sorted(recs, key=lambda t: -t[1])[:top_k]
