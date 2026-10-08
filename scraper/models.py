from dataclasses import dataclass, field
from typing import Optional, Dict, Any


@dataclass
class VintedItem:
    """Rappresentazione normalizzata di un annuncio Vinted."""
    id: int
    title: str
    price: float
    total_price: Optional[float]
    currency: str
    url: str
    photo_url: Optional[str]
    brand: Optional[str]
    size: Optional[str]
    condition: Optional[str]
    seller_name: Optional[str]
    seller_id: Optional[int] = None
    seller_feedback_count: Optional[int] = None
    seller_rating: Optional[float] = None
    raw_data: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api_dict(cls, data: Dict[str, Any], domain: str = "vinted.it") -> "VintedItem":
        """Costruisce un'istanza normalizzata a partire dal JSON grezzo restituito dall'API di Vinted."""
        item_id = int(data.get("id"))
        title = data.get("title") or ""
        
        # Prezzo dell'oggetto
        price_obj = data.get("price") or {}
        price_amount = float(price_obj.get("amount", 0.0))
        currency = price_obj.get("currency_code", "EUR")

        # Prezzo totale (include la protezione acquirenti di Vinted)
        total_obj = data.get("total_item_price")
        total_price = float(total_obj.get("amount")) if total_obj and total_obj.get("amount") else None

        # Foto principale
        photo = data.get("photo") or {}
        photo_url = photo.get("full_size_url") or photo.get("url")

        # URL completo dell'annuncio
        raw_url = data.get("url") or ""
        if raw_url.startswith("http"):
            full_url = raw_url
        elif raw_url.startswith("/"):
            full_url = f"https://www.{domain}{raw_url}"
        else:
            full_url = f"https://www.{domain}/items/{item_id}"

        # Informazioni dall'item_box (brand, taglia, condizione)
        item_box = data.get("item_box") or {}
        brand = item_box.get("first_line")

        # second_line contiene spesso "Taglia · Condizione" (es. "42 · Ottimo stato")
        second_line = item_box.get("second_line") or ""
        parts = [p.strip() for p in second_line.split("·")]
        size = parts[0] if len(parts) >= 1 and parts[0] else None
        condition = parts[1] if len(parts) >= 2 else (parts[0] if len(parts) == 1 else None)

        # Venditore
        user = data.get("user") or {}
        seller_name = user.get("login")
        seller_id = int(user.get("id")) if user.get("id") else None

        return cls(
            id=item_id,
            title=title,
            price=price_amount,
            total_price=total_price,
            currency=currency,
            url=full_url,
            photo_url=photo_url,
            brand=brand,
            size=size,
            condition=condition,
            seller_name=seller_name,
            seller_id=seller_id,
            raw_data=data
        )
