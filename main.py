import asyncio
import logging
import os
import random
import signal
import sys
import time
from pathlib import Path
from typing import Dict, Optional

from dotenv import load_dotenv

from config.loader import load_config
from config.models import AppConfig, SearchRule
from notifier.commands import TelegramCommandHandler
from notifier.telegram import TelegramNotifier
from scraper.client import VintedClient
from scraper.filters import ItemFilter
from scraper.models import VintedItem
from storage.database import Database
from storage.repository import ItemRepository


def setup_logging(log_level_str: str = "INFO") -> None:
    """Configura il logging su console e su file con formato pulito e leggibile."""
    log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "vinted_bot.log"

    level = getattr(logging, log_level_str.upper(), logging.INFO)

    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"

    # Handler Console
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(logging.Formatter(log_format, date_format))

    # Handler File con rotazione o append
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(logging.Formatter(log_format, date_format))

    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers = [console_handler, file_handler]


logger = logging.getLogger("vinted_bot")


class BotController:
    """Controllore dello stato di esecuzione del bot (utilizzato anche dai comandi Telegram)."""
    def __init__(self):
        self.is_paused: bool = False
        self.is_running: bool = True


class VintedSnipingBot:
    """Orchestratore principale per il monitoraggio periodico di Vinted."""

    def __init__(self, config_path: str = "config.yaml"):
        # 1. Carica ambiente e configurazione
        load_dotenv()
        self.config: AppConfig = load_config(config_path)
        self.controller = BotController()

        # 2. Inizializza componenti
        self.db = Database(self.config.settings.database_path)
        self.repo = ItemRepository(self.db)
        self.client = VintedClient(
            domain=self.config.settings.domain,
            rate_limit_delay=self.config.settings.rate_limit_delay_seconds
        )
        self.notifier = TelegramNotifier()
        self.cmd_handler = TelegramCommandHandler(
            bot_token=os.getenv("TELEGRAM_BOT_TOKEN"),
            chat_id=os.getenv("TELEGRAM_CHAT_ID"),
            config=self.config,
            repository=self.repo,
            bot_controller=self.controller
        )

        self.config_path = config_path
        self._cmd_task: Optional[asyncio.Task] = None
        self._search_tasks: list[asyncio.Task] = []

    def reload_config(self, new_config: Optional[AppConfig] = None) -> None:
        """Ricarica a caldo le ricerche senza fermare il bot o il polling Telegram."""
        if new_config:
            self.config = new_config
        else:
            self.config = load_config(self.config_path)

        # Interrompe solo i vecchi cicli di ricerca
        for t in self._search_tasks:
            t.cancel()
        self._search_tasks.clear()

        if not self.controller.is_running:
            return

        enabled_searches = [s for s in self.config.searches if s.enabled]
        logger.info(f"🔄 Configurazione aggiornata: {len(enabled_searches)} ricerche attive riavviate.")
        for search_rule in enabled_searches:
            task = asyncio.create_task(self._monitor_search_loop(search_rule))
            self._search_tasks.append(task)

    async def _monitor_search_loop(self, rule: SearchRule) -> None:
        """Loop asincrono di monitoraggio dedicato a una singola ricerca."""
        base_interval = rule.check_interval_seconds or self.config.settings.default_interval_seconds
        jitter_max = self.config.settings.jitter_seconds

        logger.info(f"Avviato monitoraggio per '{rule.name}' (intervallo base: {base_interval}s)")

        while self.controller.is_running:
            if self.controller.is_paused:
                await asyncio.sleep(5)
                continue

            try:
                await self._execute_search_cycle(rule)
            except Exception as e:
                logger.error(f"Errore non gestito durante l'esecuzione di '{rule.name}': {e}", exc_info=True)

            # Calcolo attesa con jitter casuale
            jitter = random.uniform(-jitter_max, jitter_max) if jitter_max > 0 else 0
            sleep_duration = max(10.0, base_interval + jitter)
            logger.debug(f"Ricerca '{rule.name}' in attesa per {sleep_duration:.1f}s...")
            await asyncio.sleep(sleep_duration)

    async def _execute_search_cycle(self, rule: SearchRule) -> None:
        """Esegue un singolo passaggio di scraping, filtraggio e notifica per una ricerca."""
        is_initialized = self.repo.is_search_initialized(rule.name)
        should_notify_startup = rule.notify_on_startup or self.config.settings.notify_on_startup
        is_warmup = (not is_initialized) and (not should_notify_startup)

        if is_warmup:
            logger.info(f"🔄 [WARM-UP] Primo avvio per ricerca '{rule.name}'. Raccolta annunci esistenti (senza notifiche)...")
        elif not is_initialized:
            logger.info(f"⚡ [NOTIFICHE IMMEDIATE] Primo avvio con notifiche attive per '{rule.name}'!")

        # 1. Recupera gli annunci da Vinted (in thread executor sincrono)
        loop = asyncio.get_running_loop()
        items = await loop.run_in_executor(None, self.client.search_items, rule)

        self.repo.update_search_checked_time(rule.name)

        if not items:
            if is_warmup:
                self.repo.mark_search_initialized(rule.name)
            return

        new_count = 0
        price_drop_count = 0

        # 2. Elaborazione annunci
        for item in items:
            # Verifica conformità ai filtri della regola
            if not ItemFilter.matches(item, rule):
                logger.debug(f"Articolo {item.id} ('{item.title}') scartato dai filtri per '{rule.name}'")
                continue

            # Processa nel database
            is_new, old_price = self.repo.process_item(
                search_name=rule.name,
                item_id=item.id,
                title=item.title,
                price=item.price,
                total_price=item.total_price,
                currency=item.currency,
                url=item.url,
                photo_url=item.photo_url,
                brand=item.brand,
                size=item.size,
                condition=item.condition,
                seller_name=item.seller_name,
                is_warmup=is_warmup
            )

            # Se siamo nel ciclo normale (non warmup):
            if not is_warmup:
                if is_new:
                    new_count += 1
                    logger.info(f"🚨 NUOVO ANNUNCIO TROVATO: '{item.title}' a {item.price} {item.currency}")
                    sent = await self.notifier.send_item_notification(item, rule.name)
                    if sent:
                        self.repo.mark_item_notified(item.id)
                    # Breve pausa tra notifiche per evitare flood
                    await asyncio.sleep(0.5)

                elif old_price is not None:
                    price_drop_count += 1
                    logger.info(
                        f"🔥 CALO PREZZO: '{item.title}' sceso da {old_price} a {item.price} {item.currency}"
                    )
                    await self.notifier.send_item_notification(item, rule.name, old_price=old_price)
                    await asyncio.sleep(0.5)

        if not is_initialized:
            self.repo.mark_search_initialized(rule.name)
            if is_warmup:
                logger.info(
                    f"✅ [WARM-UP COMPLETATO] Ricerca '{rule.name}' inizializzata. "
                    f"Memorizzati gli annunci attuali. Da adesso riceverai solo nuovi arrivi!"
                )
            else:
                logger.info(
                    f"✅ Ricerca '{rule.name}' inizializzata con notifiche inviate. Da adesso riceverai nuovi arrivi e cali prezzo!"
                )
        else:
            if new_count > 0 or price_drop_count > 0:
                logger.info(
                    f"Riepilogo ciclo '{rule.name}': {new_count} nuovi, {price_drop_count} cali di prezzo."
                )

    async def run_once(self) -> None:
        """Esegue una singola scansione di tutte le ricerche abilitate (utile per test o cron)."""
        logger.info("Avvio modalità scansione singola (dry-run/test)...")
        for rule in self.config.searches:
            if rule.enabled:
                await self._execute_search_cycle(rule)

    async def start(self) -> None:
        """Avvia tutti i worker asincroni del bot."""
        enabled_searches = [s for s in self.config.searches if s.enabled]
        if not enabled_searches:
            logger.warning("Nessuna ricerca abilitata trovata in config.yaml! Il bot rimarrà in idle.")

        logger.info(f"Avvio Vinted Sniping Bot con {len(enabled_searches)} ricerche abilitate.")

        # Avvia il polling dei comandi Telegram in background (se configurato)
        self._cmd_task = asyncio.create_task(self.cmd_handler.start_polling())

        # Avvia un loop asincrono per ogni ricerca attiva
        for search_rule in enabled_searches:
            task = asyncio.create_task(self._monitor_search_loop(search_rule))
            self._search_tasks.append(task)

        # Attende finché il bot è in esecuzione
        while self.controller.is_running:
            await asyncio.sleep(1)

    def stop(self) -> None:
        """Ferma il bot e cancella i task pendenti."""
        logger.info("Arresto in corso...")
        self.controller.is_running = False
        self.cmd_handler.stop()
        if self._cmd_task:
            self._cmd_task.cancel()
        for t in self._search_tasks:
            t.cancel()
        self._search_tasks.clear()


async def main():
    load_dotenv()
    log_level = os.getenv("LOG_LEVEL", "INFO")
    setup_logging(log_level)

    bot = VintedSnipingBot("config.yaml")

    # Gestione segnali di chiusura pulita (Ctrl+C o kill)
    loop = asyncio.get_running_loop()

    def signal_handler():
        logger.info("Segnale di terminazione ricevuto. Chiusura del bot...")
        bot.stop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            # Su piattaforme non POSIX
            pass

    # Se passato flag --once da riga di comando
    if "--once" in sys.argv:
        await bot.run_once()
    else:
        await bot.start()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot terminato.")
