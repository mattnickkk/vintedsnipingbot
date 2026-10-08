import re
from typing import List, Optional
from config.models import SearchRule
from scraper.models import VintedItem


class ItemFilter:
    """Verifica e applica tutti i filtri definiti in una regola di ricerca."""

    @staticmethod
    def _normalize(text: Optional[str]) -> str:
        """Normalizza una stringa per confronti case-insensitive e senza spazi spuri."""
        return (text or "").lower().strip()

    @classmethod
    def matches(cls, item: VintedItem, rule: SearchRule) -> bool:
        """
        Verifica se l'annuncio rispetta tutti i criteri specificati nella regola.
        Restituisce True se l'annuncio è idoneo, False altrimenti.
        """
        item_title = cls._normalize(item.title)
        item_brand = cls._normalize(item.brand)
        item_size = cls._normalize(item.size)
        item_condition = cls._normalize(item.condition)
        full_text = f"{item_title} {item_brand}"

        # 1. Filtro Prezzo Minimo
        if rule.price_min is not None and item.price < rule.price_min:
            return False

        # 2. Filtro Prezzo Massimo Articolo
        if rule.price_max is not None and item.price > rule.price_max:
            return False

        # 2.1 Filtro Prezzo Totale Massimo (con protezione acquirenti Vinted)
        if rule.max_total_price is not None and item.total_price is not None:
            if item.total_price > rule.max_total_price:
                return False

        # 3. Parole da escludere (se anche solo una è presente nel titolo o brand -> scarta)
        for exc in rule.exclude_keywords:
            exc_clean = cls._normalize(exc)
            if exc_clean and exc_clean in full_text:
                return False

        # 4. Filtro Parole Chiave Obbligatorie (AND - devono essere presenti tutte)
        if rule.all_keywords:
            for kw in rule.all_keywords:
                kw_clean = cls._normalize(kw)
                if kw_clean and kw_clean not in full_text:
                    return False

        # 4.1 Filtro Parole Chiave Alternative (OR - basta che ne sia presente almeno una)
        if rule.any_keywords:
            matched_any = False
            for kw in rule.any_keywords:
                kw_clean = cls._normalize(kw)
                if kw_clean and kw_clean in full_text:
                    matched_any = True
                    break
            if not matched_any:
                return False

        # 4.2 Reputazione e Feedback Venditore (Anti-Scam)
        if rule.min_seller_feedback_count is not None:
            seller_feedbacks = item.seller_feedback_count if item.seller_feedback_count is not None else 0
            if seller_feedbacks < rule.min_seller_feedback_count:
                return False

        if rule.min_seller_rating is not None and item.seller_rating is not None:
            if item.seller_rating < rule.min_seller_rating:
                return False

        # 5. Filtro Brand
        if rule.brand:
            brand_filter = cls._normalize(rule.brand)
            # Rimuove spazi o punteggiatura per confronto robusto (es. "ralph lauren" == "polo ralph lauren")
            if brand_filter not in item_brand and brand_filter not in item_title:
                return False

        # 6. Filtro Taglie (se specificate, almeno una deve combaciare)
        if rule.sizes:
            normalized_sizes = [cls._normalize(s) for s in rule.sizes if s.strip()]
            if normalized_sizes:
                size_matched = False
                for target_size in normalized_sizes:
                    pattern = rf"\b{re.escape(target_size)}\b"
                    if (
                        re.search(pattern, item_size)
                        or target_size == item_size
                        or target_size in item_size
                        or re.search(pattern, item_title)
                    ):
                        size_matched = True
                        break
                if not size_matched:
                    return False

        # 7. Filtro Condizioni Ufficiali Vinted (Mappatura automatica multilingua)
        # L'utente scrive solo in italiano nel config; il bot traduce e riconosce qualsiasi lingua Vinted restituisca!
        if rule.conditions:
            cond_matched = False
            # Testo combinato che Vinted restituisce per la condizione
            combined_cond = f"{item_condition} {cls._normalize(item.raw_data.get('item_box', {}).get('second_line'))} {cls._normalize(item.raw_data.get('item_box', {}).get('accessibility_label'))}"

            # Mappatura delle 5 classi ufficiali di condizione Vinted
            CONDITION_TIERS = {
                "nuovo_con_cartellino": [
                    "nuovo con cartellino", "con cartellino", "neuf avec étiquette",
                    "avec étiquette", "new with tags", "with tags", "nuevo con etiquetas"
                ],
                "nuovo_senza_cartellino": [
                    "nuovo senza cartellino", "senza cartellino", "neuf sans étiquette",
                    "sans étiquette", "new without tags", "without tags", "nuevo sin etiquetas"
                ],
                "ottime_condizioni": [
                    "ottimo", "ottime", "ottime condizioni", "très bon", "tres bon",
                    "très bon état", "tres bon etat", "very good", "muy bueno"
                ],
                "buone_condizioni": [
                    "buono", "buone", "buone condizioni", "bon état", "bon etat",
                    "good", "buen estado"
                ],
                "soddisfacente": [
                    "soddisfacente", "satisfaisant", "fair", "satisfactorio"
                ]
            }

            for user_cond_raw in rule.conditions:
                u_norm = cls._normalize(user_cond_raw)
                if not u_norm:
                    continue

                # Controllo se l'utente ha scritto "Nuovo" generico (accetta sia con che senza cartellino)
                if u_norm == "nuovo":
                    if any(any(alias in combined_cond for alias in CONDITION_TIERS[k]) for k in ("nuovo_con_cartellino", "nuovo_senza_cartellino")):
                        cond_matched = True
                        break

                # Trova quale tier intende l'utente dall'input in italiano
                target_tiers = []
                for tier_name, aliases in CONDITION_TIERS.items():
                    if any(a in u_norm or u_norm in a for a in aliases):
                        target_tiers.append(tier_name)

                # Se l'input corrisponde a uno o più tier, verifica se l'annuncio Vinted ne soddisfa uno
                if target_tiers:
                    for t in target_tiers:
                        if any(alias in combined_cond for alias in CONDITION_TIERS[t]):
                            cond_matched = True
                            break
                else:
                    # Fallback confronto diretto stringa
                    if u_norm in combined_cond or u_norm in item_title:
                        cond_matched = True

                if cond_matched:
                    break

            if not cond_matched:
                return False

        return True
