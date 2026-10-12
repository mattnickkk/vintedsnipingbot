import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config.loader import load_config
from config.models import AppConfig, SearchRule, BotSettings
from main import VintedSnipingBot, setup_logging

# Inizializza environment e logging
load_dotenv()
setup_logging(os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("vinted_webapp")

# Istanza globale del bot e del task di background
bot_instance: Optional[VintedSnipingBot] = None
bot_task: Optional[asyncio.Task] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestione ciclo di vita: avvia il bot all'avvio del server web e lo spegne al termine."""
    global bot_instance, bot_task
    logger.info("Avvio del server Web App e del motore Sniping Bot...")
    bot_instance = VintedSnipingBot(config_path="config.yaml")

    # Avvia il loop del bot come task asincrono in background
    bot_task = asyncio.create_task(bot_instance.start())

    yield

    logger.info("Chiusura del server Web App e arresto del bot...")
    if bot_instance:
        bot_instance.stop()
    if bot_task:
        bot_task.cancel()
        try:
            await bot_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Vinted Sniping Bot Dashboard", lifespan=lifespan)

# Abilita CORS per facilità di sviluppo
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def save_config_file(config: AppConfig, path: str = "config.yaml") -> None:
    """Salva l'oggetto AppConfig in config.yaml."""
    data = config.model_dump(exclude_none=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, sort_keys=False, allow_unicode=True, indent=2)


# --- ENDPOINT STATO E CONTROLLO BOT ---

@app.get("/api/status")
async def get_status():
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non ancora inizializzato")

    stats = bot_instance.repo.get_stats()
    enabled_count = sum(1 for s in bot_instance.config.searches if s.enabled)

    return {
        "is_running": bot_instance.controller.is_running,
        "is_paused": bot_instance.controller.is_paused,
        "total_items": stats.get("total_items", 0),
        "notified_items": stats.get("notified_items", 0),
        "total_searches": len(bot_instance.config.searches),
        "active_searches": enabled_count,
        "last_checked_at": stats.get("last_checked_at"),
        "telegram_configured": bot_instance.notifier.is_configured
    }


@app.post("/api/bot/pause")
async def pause_bot():
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")
    bot_instance.controller.is_paused = True
    logger.info("Bot messo in pausa tramite interfaccia Web.")
    return {"status": "paused"}


@app.post("/api/bot/resume")
async def resume_bot():
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")
    bot_instance.controller.is_paused = False
    logger.info("Bot ripreso tramite interfaccia Web.")
    return {"status": "resumed"}


# --- ENDPOINT GESTIONE RICERCHE ---

@app.get("/api/searches", response_model=List[SearchRule])
async def list_searches():
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")
    return bot_instance.config.searches


@app.post("/api/searches", response_model=SearchRule)
async def create_search(search: SearchRule):
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")

    # Controlla se il nome esiste già
    for existing in bot_instance.config.searches:
        if existing.name.lower() == search.name.lower():
            raise HTTPException(status_code=400, detail=f"Esiste già una ricerca chiamata '{search.name}'")

    bot_instance.config.searches.append(search)
    save_config_file(bot_instance.config, bot_instance.config_path)
    bot_instance.reload_config()
    logger.info(f"Creata nuova ricerca '{search.name}' tramite interfaccia Web.")
    return search


@app.put("/api/searches/{search_name}", response_model=SearchRule)
async def update_search(search_name: str, updated_rule: SearchRule):
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")

    idx = None
    for i, s in enumerate(bot_instance.config.searches):
        if s.name == search_name:
            idx = i
            break

    if idx is None:
        raise HTTPException(status_code=404, detail=f"Ricerca '{search_name}' non trovata")

    bot_instance.config.searches[idx] = updated_rule
    save_config_file(bot_instance.config, bot_instance.config_path)
    bot_instance.reload_config()
    logger.info(f"Aggiornata ricerca '{search_name}' tramite interfaccia Web.")
    return updated_rule


@app.delete("/api/searches/{search_name}")
async def delete_search(search_name: str):
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")

    initial_len = len(bot_instance.config.searches)
    bot_instance.config.searches = [s for s in bot_instance.config.searches if s.name != search_name]

    if len(bot_instance.config.searches) == initial_len:
        raise HTTPException(status_code=404, detail=f"Ricerca '{search_name}' non trovata")

    save_config_file(bot_instance.config, bot_instance.config_path)
    bot_instance.reload_config()
    # Rimuove anche dal DB
    bot_instance.repo.clear_search_data(search_name)
    logger.info(f"Eliminata ricerca '{search_name}' tramite interfaccia Web.")
    return {"deleted": search_name}


@app.post("/api/searches/{search_name}/toggle")
async def toggle_search(search_name: str):
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")

    for s in bot_instance.config.searches:
        if s.name == search_name:
            s.enabled = not s.enabled
            save_config_file(bot_instance.config, bot_instance.config_path)
            bot_instance.reload_config()
            return {"name": s.name, "enabled": s.enabled}

    raise HTTPException(status_code=404, detail="Ricerca non trovata")


# --- ENDPOINT FEED ANNUNCI ---

@app.get("/api/items")
async def get_items(limit: int = 60, search_name: Optional[str] = None):
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")
    items = bot_instance.repo.get_recent_items(limit=limit, search_name=search_name)
    return items


# --- ENDPOINT CONSOLE LOGS ---

@app.get("/api/logs")
async def get_logs(lines: int = 80):
    log_file = Path("logs/vinted_bot.log")
    if not log_file.is_file():
        return {"logs": ["Nessun log disponibile al momento."]}

    try:
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()
            recent = all_lines[-lines:] if len(all_lines) > lines else all_lines
            return {"logs": [l.strip() for l in recent]}
    except Exception as e:
        return {"logs": [f"Errore lettura log: {e}"]}


# --- ENDPOINT IMPOSTAZIONI ---

class SettingsPayload(BaseModel):
    default_interval_seconds: int
    jitter_seconds: int
    rate_limit_delay_seconds: float
    notify_on_startup: bool
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None


@app.get("/api/settings")
async def get_settings():
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")

    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    masked_token = f"{token[:6]}...{token[-4:]}" if len(token) > 10 else ("Configurato" if token else "")

    return {
        "settings": bot_instance.config.settings.model_dump(),
        "telegram_chat_id": os.getenv("TELEGRAM_CHAT_ID", ""),
        "telegram_bot_token_masked": masked_token,
        "telegram_configured": bot_instance.notifier.is_configured
    }


@app.post("/api/settings")
async def update_settings(payload: SettingsPayload):
    if not bot_instance:
        raise HTTPException(status_code=503, detail="Bot non inizializzato")

    bot_instance.config.settings.default_interval_seconds = payload.default_interval_seconds
    bot_instance.config.settings.jitter_seconds = payload.jitter_seconds
    bot_instance.config.settings.rate_limit_delay_seconds = payload.rate_limit_delay_seconds
    bot_instance.config.settings.notify_on_startup = payload.notify_on_startup
    save_config_file(bot_instance.config, bot_instance.config_path)

    # Aggiorna .env se sono forniti nuovi dati telegram
    env_lines = []
    env_file = Path(".env")
    if env_file.is_file():
        with open(env_file, "r", encoding="utf-8") as f:
            env_lines = f.readlines()

    updated_env = {}
    for line in env_lines:
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.strip().split("=", 1)
            updated_env[k] = v

    if payload.telegram_bot_token and "..." not in payload.telegram_bot_token:
        updated_env["TELEGRAM_BOT_TOKEN"] = payload.telegram_bot_token
        os.environ["TELEGRAM_BOT_TOKEN"] = payload.telegram_bot_token
    if payload.telegram_chat_id:
        updated_env["TELEGRAM_CHAT_ID"] = payload.telegram_chat_id
        os.environ["TELEGRAM_CHAT_ID"] = payload.telegram_chat_id

    with open(env_file, "w", encoding="utf-8") as f:
        for k, v in updated_env.items():
            f.write(f"{k}={v}\n")

    # Ricarica notifiche bot
    bot_instance.notifier = type(bot_instance.notifier)()
    return {"status": "ok"}


# --- FILE STATICI (FRONTEND SPA) ---

static_dir = Path("static")
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def serve_index():
    index_file = Path("static/index.html")
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="Frontend statico non trovato")
    return FileResponse(index_file)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=False)
