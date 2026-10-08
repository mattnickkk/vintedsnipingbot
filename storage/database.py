import sqlite3
from pathlib import Path
from typing import Optional


class Database:
    """Gestione connessione SQLite con supporto a Write-Ahead Logging (WAL)."""

    def __init__(self, db_path: str = "data/vinted_bot.db"):
        self.db_path = Path(db_path)
        self._ensure_directory()
        self.init_db()

    def _ensure_directory(self) -> None:
        """Crea la directory padre del file database se non esiste."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def get_connection(self) -> sqlite3.Connection:
        """Restituisce una connessione SQLite configurata con row_factory e WAL mode."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        # Abilita foreign keys e modalità WAL per maggiore concorrenza
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def init_db(self) -> None:
        """Inizializza lo schema del database con tabelle e indici necessari."""
        with self.get_connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS searches_state (
                    search_name TEXT PRIMARY KEY,
                    is_initialized INTEGER NOT NULL DEFAULT 0,
                    last_checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS items (
                    id INTEGER PRIMARY KEY,
                    search_name TEXT NOT NULL,
                    title TEXT NOT NULL,
                    price REAL NOT NULL,
                    total_price REAL,
                    currency TEXT DEFAULT 'EUR',
                    url TEXT NOT NULL,
                    photo_url TEXT,
                    brand TEXT,
                    size TEXT,
                    condition TEXT,
                    seller_name TEXT,
                    first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_price REAL NOT NULL,
                    notified INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_items_search_name ON items (search_name);
                CREATE INDEX IF NOT EXISTS idx_items_first_seen ON items (first_seen_at);
                """
            )
            conn.commit()
