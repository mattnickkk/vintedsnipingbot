from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
from storage.database import Database


class ItemRepository:
    """Repository per la gestione della persistenza degli annunci e dello stato delle ricerche."""

    def __init__(self, db: Database):
        self.db = db

    def is_search_initialized(self, search_name: str) -> bool:
        """Verifica se una ricerca ha già effettuato il ciclo di warm-up iniziale."""
        with self.db.get_connection() as conn:
            row = conn.execute(
                "SELECT is_initialized FROM searches_state WHERE search_name = ?",
                (search_name,)
            ).fetchone()
            if row:
                return bool(row["is_initialized"])
            return False

    def mark_search_initialized(self, search_name: str) -> None:
        """Segna la ricerca come inizializzata per abilitare le notifiche future."""
        with self.db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO searches_state (search_name, is_initialized, last_checked_at)
                VALUES (?, 1, CURRENT_TIMESTAMP)
                ON CONFLICT(search_name) DO UPDATE SET
                    is_initialized = 1,
                    last_checked_at = CURRENT_TIMESTAMP
                """,
                (search_name,)
            )
            conn.commit()

    def update_search_checked_time(self, search_name: str) -> None:
        """Aggiorna il timestamp dell'ultimo controllo della ricerca."""
        with self.db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO searches_state (search_name, is_initialized, last_checked_at)
                VALUES (?, 0, CURRENT_TIMESTAMP)
                ON CONFLICT(search_name) DO UPDATE SET
                    last_checked_at = CURRENT_TIMESTAMP
                """,
                (search_name,)
            )
            conn.commit()

    def process_item(
        self,
        search_name: str,
        item_id: int,
        title: str,
        price: float,
        total_price: Optional[float],
        currency: str,
        url: str,
        photo_url: Optional[str],
        brand: Optional[str],
        size: Optional[str],
        condition: Optional[str],
        seller_name: Optional[str],
        is_warmup: bool = False
    ) -> Tuple[bool, Optional[float]]:
        """
        Elabora un annuncio:
        - Se is_warmup=True: memorizza come già visto e già notificato (nessun avviso).
        - Se l'annuncio non esiste nel DB: lo inserisce e ritorna (True, None) [NUOVO].
        - Se l'annuncio esiste già:
          - Se il nuovo prezzo è inferiore al prezzo precedente, aggiorna e ritorna (False, old_price) [CALO PREZZO].
          - Altrimenti ritorna (False, None) [DUPLICATO INVARIATO].
        """
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            existing = cursor.execute(
                "SELECT id, price, last_price FROM items WHERE id = ?",
                (item_id,)
            ).fetchone()

            if existing is None:
                # Annuncio mai visto prima
                notified_flag = 1 if is_warmup else 0
                cursor.execute(
                    """
                    INSERT INTO items (
                        id, search_name, title, price, total_price, currency,
                        url, photo_url, brand, size, condition, seller_name,
                        first_seen_at, last_price, notified
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
                    """,
                    (
                        item_id, search_name, title, price, total_price, currency,
                        url, photo_url, brand, size, condition, seller_name,
                        price, notified_flag
                    )
                )
                conn.commit()
                # Se era warmup, non notifichiamo
                if is_warmup:
                    return False, None
                return True, None

            # Annuncio già presente
            old_last_price = float(existing["last_price"])
            if price < old_last_price:
                # Calo di prezzo rilevato!
                cursor.execute(
                    "UPDATE items SET last_price = ?, price = ?, total_price = ? WHERE id = ?",
                    (price, price, total_price, item_id)
                )
                conn.commit()
                return False, old_last_price

            return False, None

    def mark_item_notified(self, item_id: int) -> None:
        """Segna un annuncio come notificato con successo."""
        with self.db.get_connection() as conn:
            conn.execute("UPDATE items SET notified = 1 WHERE id = ?", (item_id,))
            conn.commit()

    def get_stats(self) -> Dict[str, Any]:
        """Restituisce statistiche generali sul database (usato dal comando /status)."""
        with self.db.get_connection() as conn:
            total_items = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
            notified_items = conn.execute("SELECT COUNT(*) FROM items WHERE notified = 1").fetchone()[0]
            total_searches = conn.execute("SELECT COUNT(*) FROM searches_state").fetchone()[0]
            last_checked = conn.execute(
                "SELECT MAX(last_checked_at) FROM searches_state"
            ).fetchone()[0]
            return {
                "total_items": total_items,
                "notified_items": notified_items,
                "total_searches": total_searches,
                "last_checked_at": last_checked or "Nessun controllo effettuato"
            }

    def get_recent_items(self, limit: int = 60, search_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """Restituisce gli annunci più recenti memorizzati nel database per la dashboard."""
        with self.db.get_connection() as conn:
            if search_name:
                rows = conn.execute(
                    """
                    SELECT id, search_name, title, price, total_price, currency,
                           url, photo_url, brand, size, condition, seller_name,
                           first_seen_at, last_price, notified
                    FROM items
                    WHERE search_name = ?
                    ORDER BY first_seen_at DESC, id DESC
                    LIMIT ?
                    """,
                    (search_name, limit)
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, search_name, title, price, total_price, currency,
                           url, photo_url, brand, size, condition, seller_name,
                           first_seen_at, last_price, notified
                    FROM items
                    ORDER BY first_seen_at DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,)
                ).fetchall()

            return [dict(r) for r in rows]

    def clear_search_data(self, search_name: str) -> None:
        """Rimuove lo stato e gli annunci di una ricerca specifica."""
        with self.db.get_connection() as conn:
            conn.execute("DELETE FROM searches_state WHERE search_name = ?", (search_name,))
            conn.execute("DELETE FROM items WHERE search_name = ?", (search_name,))
            conn.commit()
