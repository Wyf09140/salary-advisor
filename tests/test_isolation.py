"""Guard for conftest.py: no test may see the real data/raw, data/processed or models/ dirs."""
import sys

import src.models.predict as P
from src.config import ROOT

REAL = [ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "models"]


def test_src_paths_point_at_this_tests_tmp_dirs(sa_paths):
    import src.data.clean, src.data.download, src.data.geo, src.data.titles  # noqa: F401,E401
    for name, mod in list(sys.modules.items()):
        if name == "src" or name.startswith("src."):
            for attr in ("RAW", "PROCESSED", "MODELS"):
                if attr in vars(mod):
                    assert getattr(mod, attr) not in REAL, f"{name}.{attr} points at the real dir"
    assert P.MODEL_PATH.parent == sa_paths.models
    assert not any(sa_paths.raw.iterdir())  # empty: tests write their own fixtures
