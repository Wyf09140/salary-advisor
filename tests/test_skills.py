"""Stage 2 skill associations on synthetic postings (no data files needed)."""
import numpy as np
import pandas as pd

from src.models.skills import fit_skill_uplift, supported_skills


def _postings(n=800, seed=0):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "soc_code": "15-1252", "metro": "41940", "state": "CA",
        "wage_level": rng.choice(["entry", "associate", "mid-senior", "unknown"], n),
        "company": [f"C{i}" for i in rng.integers(0, 300, n)],
        "skill_spark": rng.integers(0, 2, n).astype(float),
        "skill_git": rng.integers(0, 2, n).astype(float),
        "skill_rare": (rng.random(n) < 0.02).astype(float),
    })
    # true model: +0.20 log points for spark, 0 for git, +0.3 for mid-senior
    logw = (np.log(120e3) + 0.20 * df.skill_spark + 0.3 * (df.wage_level == "mid-senior")
            + rng.normal(0, 0.1, n))
    df["annual_wage"] = np.exp(logw)
    bls = pd.DataFrame({"p10": 90e3, "p50": 130e3, "p90": 180e3}, index=df.index)
    return df, bls


def test_support_rule_drops_rare_skills():
    df, _ = _postings()
    assert supported_skills(df, 50) == ["skill_spark", "skill_git"]


def test_recovers_planted_skill_association():
    df, bls = _postings()
    tab = fit_skill_uplift(df, bls, n_boot=40).set_index("skill")
    assert abs(tab.loc["spark", "coef"] - 0.20) < 0.03
    assert tab.loc["spark", "lo"] > 0                       # clearly positive
    assert abs(tab.loc["git", "coef"]) < 0.03 and not tab.loc["git", "ci_excludes_0"]
    assert "rare" not in tab.index
