import pytest
import tempfile
import os
from pathlib import Path
from storage.database import Database
from storage.repository import ItemRepository


@pytest.fixture
def temp_repo():
    """Crea un database temporaneo SQLite isolato per ogni test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        db = Database(db_path)
        repo = ItemRepository(db)
        yield repo


def test_first_run_warmup_prevents_notifications(temp_repo):
    search_name = "Ricerca Test"
    # Prima esecuzione: la ricerca non è inizializzata
    assert temp_repo.is_search_initialized(search_name) is False

    # Annuncio trovato durante il warm-up
    is_new, price_drop = temp_repo.process_item(
        search_name=search_name,
        item_id=101,
        title="Articolo Iniziale",
        price=50.0,
        total_price=53.0,
        currency="EUR",
        url="https://vinted.it/items/101",
        photo_url=None,
        brand="Nike",
        size="42",
        condition="Nuovo",
        seller_name="venditore1",
        is_warmup=True  # Warmup attivo
    )

    # Durante il warmup, is_new deve essere False per non mandare spam
    assert is_new is False
    assert price_drop is None

    # Segna la ricerca come inizializzata
    temp_repo.mark_search_initialized(search_name)
    assert temp_repo.is_search_initialized(search_name) is True


def test_subsequent_run_detects_new_item(temp_repo):
    search_name = "Ricerca Test"
    temp_repo.mark_search_initialized(search_name)

    # Secondo ciclo: arriva un nuovo articolo
    is_new, price_drop = temp_repo.process_item(
        search_name=search_name,
        item_id=202,
        title="Articolo Nuovo",
        price=45.0,
        total_price=48.0,
        currency="EUR",
        url="https://vinted.it/items/202",
        photo_url="https://img.com/2.jpg",
        brand="Nike",
        size="42",
        condition="Ottimo",
        seller_name="venditore2",
        is_warmup=False
    )

    assert is_new is True
    assert price_drop is None

    # Se riprocessiamo lo stesso articolo, non deve essere più considerato nuovo
    is_new_again, price_drop_again = temp_repo.process_item(
        search_name=search_name,
        item_id=202,
        title="Articolo Nuovo",
        price=45.0,
        total_price=48.0,
        currency="EUR",
        url="https://vinted.it/items/202",
        photo_url="https://img.com/2.jpg",
        brand="Nike",
        size="42",
        condition="Ottimo",
        seller_name="venditore2",
        is_warmup=False
    )
    assert is_new_again is False
    assert price_drop_again is None


def test_detects_price_drop(temp_repo):
    search_name = "Ricerca Test"
    temp_repo.mark_search_initialized(search_name)

    # Articolo inserito inizialmente a 80€
    temp_repo.process_item(
        search_name=search_name,
        item_id=303,
        title="Articolo Ribassato",
        price=80.0,
        total_price=84.0,
        currency="EUR",
        url="https://vinted.it/items/303",
        photo_url=None,
        brand="Adidas",
        size="L",
        condition="Nuovo",
        seller_name="venditore3",
        is_warmup=False
    )

    # Successivo ciclo: il venditore abbassa il prezzo a 65€
    is_new, old_price = temp_repo.process_item(
        search_name=search_name,
        item_id=303,
        title="Articolo Ribassato",
        price=65.0,
        total_price=69.0,
        currency="EUR",
        url="https://vinted.it/items/303",
        photo_url=None,
        brand="Adidas",
        size="L",
        condition="Nuovo",
        seller_name="venditore3",
        is_warmup=False
    )

    assert is_new is False
    assert old_price == 80.0
