"""Keep every test away from the developer's data/raw, data/processed and models/.

src/config.py reads SA_RAW / SA_PROCESSED / SA_MODELS once, at import, and other modules copy the
paths with `from src.config import RAW`. Pytest imports test modules (and so src) at collection,
before any fixture runs. So:

1. At conftest import (before collection) the env vars point at an empty session sandbox, so no
   module ever binds to the real data dirs, whatever is on the machine or in the shell.
2. Before each test, the `sa_paths` fixture gives the test its own empty raw/processed/models dirs,
   patches the path globals in every loaded src module, and clears their lru_caches. monkeypatch
   undoes all of it afterwards, so nothing leaks into the next test even if this one fails.
"""
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

_DIRS = {"RAW": "raw", "PROCESSED": "processed", "MODELS": "models"}

_SANDBOX = Path(tempfile.mkdtemp(prefix="sa-tests-"))
atexit.register(shutil.rmtree, _SANDBOX, ignore_errors=True)
for _name, _sub in _DIRS.items():
    os.environ[f"SA_{_name}"] = str(_SANDBOX / _sub)

import src.config  # noqa: E402  (must come after the env vars above)


def _src_modules():
    return [m for n, m in list(sys.modules.items()) if m is not None and (n == "src" or n.startswith("src."))]


def _clear_caches():
    for mod in _src_modules():
        for obj in list(vars(mod).values()):
            if callable(getattr(obj, "cache_clear", None)) and getattr(obj, "__module__", None) == mod.__name__:
                obj.cache_clear()


@pytest.fixture(autouse=True)
def sa_paths(tmp_path_factory, monkeypatch):
    """This test's own empty data dirs: sa_paths.raw / .processed / .models."""
    base = tmp_path_factory.mktemp("sa")
    dirs = {name: base / sub for name, sub in _DIRS.items()}
    for name, d in dirs.items():
        d.mkdir()
        monkeypatch.setenv(f"SA_{name}", str(d))  # for subprocesses (e.g. src/models/xgb.py)
    for mod in _src_modules():
        for name, d in dirs.items():
            if name in vars(mod):
                monkeypatch.setattr(mod, name, d)
    predict = sys.modules.get("src.models.predict")
    if predict is not None:
        monkeypatch.setattr(predict, "MODEL_PATH", dirs["MODELS"] / "quantile_models.pkl")
        monkeypatch.setattr(predict, "_warned", False)
    _clear_caches()
    yield SimpleNamespace(**{sub: d for (name, sub), d in zip(_DIRS.items(), dirs.values())})
    _clear_caches()
