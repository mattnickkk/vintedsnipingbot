import pytest
import tempfile
import yaml
from config.models import AppConfig, SearchRule
from config.loader import load_config


def test_valid_config_loading():
    raw_yaml = """
    settings:
      default_interval_seconds: 45
      jitter_seconds: 10
      database_path: "data/test.db"
    searches:
      - name: "Test Search"
        keywords: ["nintendo"]
        price_min: 10
        price_max: 50
    """
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        f.write(raw_yaml)
        f.flush()
        cfg = load_config(f.name)

    assert cfg.settings.default_interval_seconds == 45
    assert len(cfg.searches) == 1
    assert cfg.searches[0].name == "Test Search"
    assert cfg.searches[0].price_min == 10.0


def test_duplicate_search_name_raises():
    raw_yaml = """
    searches:
      - name: "Stesso Nome"
        keywords: ["item1"]
      - name: "stesso nome"
        keywords: ["item2"]
    """
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
        f.write(raw_yaml)
        f.flush()
        with pytest.raises(Exception):
            load_config(f.name)
