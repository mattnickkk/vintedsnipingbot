import asyncio
import logging
from typing import Optional, Callable, Dict, Any, List
import httpx
from config.models import AppConfig
from storage.repository import ItemRepository

logger = logging.getLogger(__name__)


class TelegramCommandHandler:
    """
    Gestore asincrono dei comandi Telegram in arrivo (/start, /status, /lista_ricerche, /pause, /resume).
    Esegue un polling leggero su getUpdates filtrando per chat_id autorizzato.
    """

    def __init__(
        self,
        bot_token: Optional[str],
        chat_id: Optional[str],
        config: AppConfig,
        repository: ItemRepository,
        bot_controller: Any
    ):
        self.bot_token = bot_token
        self.chat_id = str(chat_id) if chat_id else None
        self.config = config
        self.repository = repository
        self.bot_controller = bot_controller
        self._running = False
        self._last_update_id = 0

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id and "ABCdef" not in self.bot_token)

    async def start_polling(self) -> None:
        """Avvia il loop di ascolto per i comandi Telegram."""
        if not self.is_configured:
            logger.info("Polling comandi Telegram non avviato: credenziali non configurate.")
            return

        self._running = True
        logger.info("Bot Telegram: ascolto comandi avviato (/status, /lista_ricerche, /pause, /resume).")

        async with httpx.AsyncClient(timeout=30.0) as client:
            while self._running:
                try:
                    resp = await client.get(
                        f"https://api.telegram.org/bot{self.bot_token}/getUpdates",
                        params={"offset": self._last_update_id + 1, "timeout": 15}
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        updates = data.get("result", [])
                        for u in updates:
                            self._last_update_id = max(self._last_update_id, u.get("update_id", 0))
                            await self._handle_update(client, u)
                    elif resp.status_code == 409:
                        # Conflitto webhook o altra istanza
                        await asyncio.sleep(5)
                except httpx.RequestError:
                    await asyncio.sleep(3)
                except Exception as e:
                    logger.error(f"Errore durante polling comandi Telegram: {e}")
                    await asyncio.sleep(3)

    def stop(self) -> None:
        self._running = False

    async def _handle_update(self, client: httpx.AsyncClient, update: Dict[str, Any]) -> None:
        message = update.get("message")
        if not message:
            return

        chat = message.get("chat", {})
        sender_id = str(chat.get("id"))

        # Sicurezza: rispondi solo alla chat autorizzata in .env
        if sender_id != self.chat_id:
            logger.warning(f"Ignorato messaggio da utente non autorizzato: {sender_id}")
            return

        text = (message.get("text") or "").strip()
        command = text.split()[0].lower() if text else ""

        if command in ("/start", "/help"):
            msg = (
                "🤖 <b>Vinted Sniping Bot è attivo!</b>\n\n"
                "Comandi disponibili:\n"
                "• /status - Statistiche del bot e annunci monitorati\n"
                "• /lista_ricerche - Elenco ricerche configurate\n"
                "• /pause - Metti in pausa il monitoraggio\n"
                "• /resume - Riprendi il monitoraggio"
            )
        elif command == "/status":
            stats = self.repository.get_stats()
            is_paused = self.bot_controller.is_paused
            status_badge = "⏸️ In Pausa" if is_paused else "▶️ Attivo"
            msg = (
                f"📊 <b>Stato Vinted Sniping Bot</b>\n\n"
                f"• <b>Stato:</b> {status_badge}\n"
                f"• <b>Ricerche registrate:</b> {stats['total_searches']}\n"
                f"• <b>Totale annunci salvati:</b> {stats['total_items']}\n"
                f"• <b>Notifiche inviate:</b> {stats['notified_items']}\n"
                f"• <b>Ultimo controllo:</b> {stats['last_checked_at']}"
            )
        elif command == "/lista_ricerche":
            lines = ["📋 <b>Ricerche Configurate:</b>\n"]
            for s in self.config.searches:
                status_icon = "🟢" if s.enabled else "🔴"
                price_str = f"€{s.price_min or 0} - €{s.price_max or '∞'}"
                interval = s.check_interval_seconds or self.config.settings.default_interval_seconds
                lines.append(
                    f"{status_icon} <b>{s.name}</b>\n"
                    f"  • Query: <code>{s.query_text or '*'}</code>\n"
                    f"  • Prezzo: {price_str}\n"
                    f"  • Intervallo: ogni {interval}s\n"
                )
            msg = "\n".join(lines)
        elif command in ("/pause", "/stop"):
            self.bot_controller.is_paused = True
            msg = "⏸️ <b>Monitoraggio messo in pausa.</b> Non riceverai nuove notifiche finché non usi /resume."
        elif command in ("/resume", "/continua"):
            self.bot_controller.is_paused = False
            msg = "▶️ <b>Monitoraggio ripreso!</b> Il bot sta controllando nuovamente gli annunci."
        else:
            return

        try:
            await client.post(
                f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
                json={"chat_id": self.chat_id, "text": msg, "parse_mode": "HTML"}
            )
        except Exception as e:
            logger.error(f"Errore invio risposta comando Telegram: {e}")
