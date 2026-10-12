from urllib.parse import urlparse, parse_qs
from typing import Dict, Any


def parse_vinted_url(url: str) -> Dict[str, Any]:
    """
    Estrae e traduce i parametri da qualsiasi URL del catalogo Vinted
    nel formato esatto richiesto dall'API interna `svc-catalogue/items`.

    Nel frontend web di Vinted i parametri sono:
      catalog[]=79, brand_ids[]=94, size_ids[]=208, status_ids[]=1
    Nell'API interna `svc-catalogue/items` sono strutturati come:
      attribute_ids[catalog]=79, attribute_ids[brand]=94, attribute_ids[size]=208, attribute_ids[status]=1
    """
    if not url or not url.strip():
        return {}

    parsed = urlparse(url.strip())
    query_params = parse_qs(parsed.query)
    normalized: Dict[str, Any] = {}

    # Mappatura dei filtri del browser verso la sintassi interna attribute_ids[...] di Vinted
    ATTRIBUTE_MAPPING = {
        "brand_ids": "attribute_ids[brand]",
        "brand_id": "attribute_ids[brand]",
        "catalog": "attribute_ids[catalog]",
        "catalog_ids": "attribute_ids[catalog]",
        "size_ids": "attribute_ids[size]",
        "size_id": "attribute_ids[size]",
        "status_ids": "attribute_ids[status]",
        "status_id": "attribute_ids[status]",
        "color_ids": "attribute_ids[color]",
        "color_id": "attribute_ids[color]",
        "material_ids": "attribute_ids[material]",
        "pattern_ids": "attribute_ids[pattern]",
    }

    for key, values in query_params.items():
        if not values:
            continue

        # Rimuove le parentesi quadre alla fine se presenti (es. 'brand_ids[]' -> 'brand_ids')
        clean_key = key[:-2] if key.endswith("[]") else key

        # Raggruppa tutti i valori separati da virgola
        flattened_values = []
        for val in values:
            for sub_val in val.split(","):
                sub_clean = sub_val.strip()
                if sub_clean:
                    flattened_values.append(sub_clean)

        if not flattened_values:
            continue

        joined_val = ",".join(flattened_values)

        # Se è un attributo filtrabile, usa il formato attribute_ids[...]
        if clean_key in ATTRIBUTE_MAPPING:
            target_key = ATTRIBUTE_MAPPING[clean_key]
            normalized[target_key] = joined_val
        elif clean_key in ("price_to", "price_from", "search_text", "order", "currency"):
            normalized[clean_key] = joined_val
        else:
            # Mantieni anche altri parametri se non in conflitto
            normalized[clean_key] = joined_val

    return normalized
