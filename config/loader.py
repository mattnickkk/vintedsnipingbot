import os
from pathlib import Path
from typing import Union
import yaml
from config.models import AppConfig


def load_config(config_path: Union[str, Path] = "config.yaml") -> AppConfig:
    """
    Carica e valida il file di configurazione YAML.
    Se il file non esiste, solleva un FileNotFoundError con messaggio esplicativo.
    """
    path = Path(config_path)
    if not path.is_file():
        raise FileNotFoundError(
            f"File di configurazione non trovato: {path.resolve()}. "
            "Assicurati di creare config.yaml partendo dall'esempio fornito."
        )

    with open(path, "r", encoding="utf-8") as f:
        raw_data = yaml.safe_load(f)

    if raw_data is None:
        raw_data = {}

    return AppConfig.model_validate(raw_data)
