import logging
import time
import random
from typing import List, Optional, Dict, Any
from curl_cffi import requests
from config.models import SearchRule
from scraper.models import VintedItem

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
        self._init_session()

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
        
        # Costruisce i parametri query supportati dall'API di Vinted
        params: Dict[str, Any] = {
            "search_text": rule.query_text,
            "order": rule.order or "newest_first",
            "per_page": per_page,
            "page": 1,
        }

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
