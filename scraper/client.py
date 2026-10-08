import logging
import time
import random
from typing import List, Optional, Dict, Any
from curl_cffi import requests
from config.models import SearchRule
from scraper.models import VintedItem
from scraper.url_parser import parse_vinted_url

logger = logging.getLogger(__name__)


class VintedClient:
    """
    Client HTTP per l'API catalogo di Vinted.
    Gestisce la rotazione della sessione TLS, il recupero dei cookie/token e il rate-limiting.
    """

    def __init__(
        self,
        domain: str = "vinted.it",
        rate_limit_delay: float = 3.0,
        max_retries: int = 3
    ):
        self.domain = domain
        self.rate_limit_delay = rate_limit_delay
        self.max_retries = max_retries
        self.session: Optional[requests.Session] = None
        self.token: Optional[str] = None
        self._last_request_time: float = 0.0
        self._user_cache: Dict[int, Dict[str, Any]] = {}
        self._init_session()

    def get_user_profile(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Recupera il profilo del venditore (feedback, rating) con cache in memoria."""
        if not user_id:
            return None
        if user_id in self._user_cache:
            return self._user_cache[user_id]

        try:
            resp = self.session.get(f"https://www.{self.domain}/api/v2/users/{user_id}", timeout=10)
            if resp.status_code == 200:
                user_data = resp.json().get("user", {})
                self._user_cache[user_id] = user_data
                return user_data
        except Exception as e:
            logger.debug(f"Impossibile recuperare profilo venditore {user_id}: {e}")
        return None

    def _init_session(self) -> None:
        """Inizializza una nuova sessione con fingerprint Chrome TLS e recupera i cookie da Vinted."""
        logger.info(f"Inizializzazione sessione TLS per {self.domain}...")
        self.session = requests.Session(impersonate="chrome")
        self.session.headers.update({
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": f"https://www.{self.domain}/",
            "Origin": f"https://www.{self.domain}",
            "Sec-Ch-Ua": '"Chromium";v="130", "Google Chrome";v="130", "Not?A_Brand";v="99"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"macOS"',
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-site",
        })

        try:
            # Visita l'homepage per ricevere i cookie di sessione e il token web
            resp = self.session.get(f"https://www.{self.domain}", timeout=15)
            if resp.status_code == 200:
                self.token = self.session.cookies.get("access_token_web")
                if self.token:
                    self.session.headers["Authorization"] = f"Bearer {self.token}"
                    logger.info("Sessione inizializzata con successo con Bearer token.")
                else:
                    logger.info("Sessione inizializzata con successo (cookie senza token esplicito).")
            else:
                logger.warning(f"Homepage Vinted ha risposto con status {resp.status_code}")
        except Exception as e:
            logger.error(f"Errore durante l'ottenimento dei cookie di sessione da Vinted: {e}")

    def _wait_rate_limit(self) -> None:
        """Applica un ritardo prudente tra le chiamate HTTP successive."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.rate_limit_delay:
            sleep_time = self.rate_limit_delay - elapsed + random.uniform(0.2, 0.8)
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    def search_items(self, rule: SearchRule, per_page: int = 20) -> List[VintedItem]:
        """
        Esegue una ricerca di articoli su Vinted usando i criteri della regola.
        Restituisce una lista di VintedItem.
        """
        endpoint = f"https://api.{self.domain}/svc-catalogue/items"

        # 1. Se è specificato un vinted_url, estrae i parametri ufficiali
        params: Dict[str, Any] = {}
        if rule.vinted_url:
            url_params = parse_vinted_url(rule.vinted_url)
            params.update(url_params)
            logger.debug(f"Parametri estratti da vinted_url per '{rule.name}': {url_params}")

        # 2. Imposta parametri base e override manuali
        if "order" not in params:
            params["order"] = rule.order or "newest_first"
        params["per_page"] = per_page
        params["page"] = 1

        # Parole chiave manuali (se specificate e non già presenti dall'URL)
        if rule.query_text and "search_text" not in params:
            params["search_text"] = rule.query_text

        # Override manuale prezzi se impostati
        if rule.price_min is not None:
            params["price_from"] = rule.price_min
        if rule.price_max is not None:
            params["price_to"] = rule.price_max

        for attempt in range(1, self.max_retries + 1):
            self._wait_rate_limit()

            try:
                logger.debug(f"Richiesta API per '{rule.name}' (tentativo {attempt}): {params}")
                resp = self.session.get(endpoint, params=params, timeout=15)

                if resp.status_code == 200:
                    data = resp.json()
                    raw_items = data.get("items", [])
                    items = [
                        VintedItem.from_api_dict(item_data, domain=self.domain)
                        for item_data in raw_items
                    ]

                    # Arricchimento dati reputazione venditore (se la regola richiede filtri venditore)
                    needs_seller_check = bool(
                        rule.min_seller_feedback_count is not None or rule.min_seller_rating is not None
                    )
                    if needs_seller_check:
                        for item in items:
                            if item.seller_id:
                                profile = self.get_user_profile(item.seller_id)
                                if profile:
                                    item.seller_feedback_count = profile.get("feedback_count")
                                    # feedback_reputation è un valore tra 0 e 1.0 (lo convertiamo in stelle da 1 a 5)
                                    raw_rep = profile.get("feedback_reputation")
                                    if raw_rep is not None:
                                        item.seller_rating = round(float(raw_rep) * 5.0, 1)

                    logger.info(f"Ricerca '{rule.name}': trovati {len(items)} annunci da API.")
                    return items

                elif resp.status_code in (401, 403):
                    logger.warning(
                        f"Ricevuto HTTP {resp.status_code} per '{rule.name}'. "
                        "Re-inizializzo la sessione Vinted..."
                    )
                    time.sleep(attempt * 3.0)
                    self._init_session()

                elif resp.status_code == 429:
                    backoff = (2 ** attempt) * 5 + random.uniform(1.0, 3.0)
                    logger.warning(
                        f"Rate limit (429) ricevuto da Vinted. Backoff di {backoff:.1f}s prima di riprovare..."
                    )
                    time.sleep(backoff)
                    self._init_session()

                else:
                    logger.warning(f"Risposta inaspettata {resp.status_code} da Vinted API: {resp.text[:200]}")
                    time.sleep(2.0)

            except Exception as e:
                logger.error(f"Errore di rete durante la richiesta per '{rule.name}': {e}")
                time.sleep(2.0)

        logger.error(f"Impossibile completare la ricerca per '{rule.name}' dopo {self.max_retries} tentativi.")
        return []
