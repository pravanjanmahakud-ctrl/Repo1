from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from swing.config import Paths, Settings  # noqa: E402
from swing.data.panel import build_panel  # noqa: E402
from swing.demo import generate_market  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def market() -> dict[str, pd.DataFrame]:
    return generate_market(n_symbols=60, n_days=700, seed=7)


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings()


@pytest.fixture(scope="session")
def panel(market, settings):
    m = market
    return build_panel(m["ohlcv"], m["universe"], settings.data, m["bhav"], m["delivery"], m["fii"])


@pytest.fixture()
def tmp_settings(tmp_path) -> Settings:
    paths = Paths(root=tmp_path, db=tmp_path / "db.sqlite", demo_db=tmp_path / "demo.sqlite",
                  logs=tmp_path / "logs", outputs=tmp_path / "outputs", events_file=tmp_path / "events.yaml")
    return Settings(paths=paths, demo=True)
