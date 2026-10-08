import os
import logging
import html
from typing import Optional, Dict, Any
import httpx
from scraper.models import VintedItem

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Client per l'invio di notifiche e foto su Telegram tramite le Bot API ufficiali."""

    def __init__(self, bot_token: Optional[str] = None, chat_id: Optional[str] = None):
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")
        self.is_configured = bool(self.bot_token and self.chat_id and "ABCdef" not in self.bot_token)

        if not self.is_configured:
            logger.warning(
                "Credenziali Telegram non configurate o impostate al valore di default in .env. "
                "Le notifiche verranno stampate nei log della console."
            )

    def _format_caption(
        self,
        item: VintedItem,
        search_name: str,
        old_price: Optional[float] = None
    ) -> str:
        """Costruisce una didascalia HTML dettagliata ed elegante per il messaggio Telegram."""
        safe_title = html.escape(item.title)
        safe_brand = html.escape(item.brand or "Non specificato")
        safe_size = html.escape(item.size or "Non specificata")
        safe_condition = html.escape(item.condition or "Non specificata")
        safe_seller = html.escape(item.seller_name or "Sconosciuto")

        if old_price is not None and old_price > item.price:
            discount_pct = int(((old_price - item.price) / old_price) * 100)
            header = f"🔥 <b>CALO DI PREZZO RILEVATO! (-{discount_pct}%)</b>"
            price_text = f"<s>{old_price:.2f} {item.currency}</s> ➔ <b>{item.price:.2f} {item.currency}</b>"
        else:
            header = "✨ <b>NUOVO ANNUNCIO SU VINTED!</b>"
            price_text = f"<b>{item.price:.2f} {item.currency}</b>"

        if item.total_price:
            total_text = f" <i>(tot. con protezione: {item.total_price:.2f} {item.currency})</i>"
        else:
            total_text = ""

        caption_lines = [
            header,
            f"🎯 <b>Ricerca:</b> {html.escape(search_name)}",
            f"📦 <b>Articolo:</b> {safe_title}",
            f"💰 <b>Prezzo:</b> {price_text}{total_text}",
            f"🏷️ <b>Brand:</b> {safe_brand}",
            f"📏 <b>Taglia:</b> {safe_size}",
            f"✨ <b>Condizione:</b> {safe_condition}",
            f"👤 <b>Venditore:</b> {safe_seller}",
            f"\n🔗 <a href=\"{item.url}\">Apri subito su Vinted</a>",
        ]

        return "\n".join(caption_lines)

    async def send_item_notification(
        self,
        item: VintedItem,
        search_name: str,
        old_price: Optional[float] = None
    ) -> bool:
        """
        Invia la notifica dell'articolo sul canale/chat Telegram configurato.
        Se presente una foto, invia una sendPhoto; altrimenti invia un sendMessage normale.
        """
        caption = self._format_caption(item, search_name, old_price=old_price)

        if not self.is_configured:
            logger.info(
                f"[SIMULAZIONE TELEGRAM] Notifica per '{search_name}':\n"
                f"Titolo: {item.title}\n"
                f"Prezzo: {item.price} {item.currency} (Old: {old_price})\n"
                f"Link: {item.url}"
            )
            return True

        reply_markup = {
            "inline_keyboard": [
                [
                    {"text": "👉 Visualizza su Vinted", "url": item.url}
                ]
            ]
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                # 1. Prova prima con sendPhoto se l'articolo ha un'immagine valida
                if item.photo_url:
                    photo_payload = {
                        "chat_id": self.chat_id,
                        "photo": item.photo_url,
                        "caption": caption,
                        "parse_mode": "HTML",
                        "reply_markup": reply_markup,
                    }
                    resp = await client.post(
                        f"https://api.telegram.org/bot{self.bot_token}/sendPhoto",
                        json=photo_payload
                    )
                    if resp.status_code == 200:
                        logger.info(f"Notifica foto Telegram inviata con successo per articolo {item.id}")
                        return True
                    else:
                        logger.warning(
                            f"Invio foto fallito (status {resp.status_code}: {resp.text}). "
                            "Tentativo fallback con solo testo..."
                        )

                # 2. Fallback su sendMessage
                msg_payload = {
                    "chat_id": self.chat_id,
                    "text": caption,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                    "reply_markup": reply_markup,
                }
                resp = await client.post(
                    f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
                    json=msg_payload
                )
                if resp.status_code == 200:
                    logger.info(f"Notifica testuale Telegram inviata con successo per articolo {item.id}")
                    return True
                else:
                    logger.error(f"Errore Telegram sendMessage (status {resp.status_code}): {resp.text}")
                    return False

            except Exception as e:
                logger.error(f"Eccezione durante l'invio della notifica Telegram per articolo {item.id}: {e}")
                return False

    async def send_status_message(self, message: str) -> bool:
        """Invia un messaggio di servizio testuale."""
        if not self.is_configured:
            logger.info(f"[SIMULAZIONE TELEGRAM MESSAGGIO]: {message}")
            return True

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                resp = await client.post(
                    f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
                    json={
                        "chat_id": self.chat_id,
                        "text": message,
                        "parse_mode": "HTML"
                    }
                )
                return resp.status_code == 200
            except Exception as e:
                logger.error(f"Errore invio messaggio di stato Telegram: {e}")
                return False
