from urllib.parse import urlparse, parse_qs
from typing import Dict, Any


def parse_vinted_url(url: str) -> Dict[str, Any]:
    """
    Estrae e normalizza i parametri di ricerca da qualsiasi URL di catalogo Vinted.
    Supporta parametri singoli e multipli (es. catalog[]=123&brand_ids[]=88&size_ids[]=207,208).
    """
    if not url or not url.strip():
        return {}

    parsed = urlparse(url.strip())
    query_params = parse_qs(parsed.query)
    normalized: Dict[str, Any] = {}

    for key, values in query_params.items():
        if not values:
            continue

        # Rimuove le parentesi quadre '[]' alla fine del parametro (es. 'brand_ids[]' -> 'brand_ids')
        clean_key = key[:-2] if key.endswith("[]") else key

        # Mappatura parametri Vinted: 'catalog' -> 'catalog_ids' se presente
        if clean_key == "catalog":
            clean_key = "catalog_ids"

        # Concatena i valori multipli con virgola (compatibile con l'API Vinted)
        flattened_values = []
        for val in values:
            for sub_val in val.split(","):
                sub_clean = sub_val.strip()
                if sub_clean:
                    flattened_values.append(sub_clean)

        if flattened_values:
            normalized[clean_key] = ",".join(flattened_values)

    return normalized
