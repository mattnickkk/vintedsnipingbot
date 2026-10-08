import pytest
from config.models import SearchRule
from scraper.models import VintedItem
from scraper.filters import ItemFilter


def make_item(
    item_id=1,
    title="Nike Dunk Low Retro Black White Panda",
    price=50.0,
    brand="Nike",
    size="42",
    condition="Ottimo stato",
    url="https://www.vinted.it/items/1",
    photo_url="https://images.vinted.net/photo.jpg",
    seller_name="mario_rossi"
):
    return VintedItem(
        id=item_id,
        title=title,
        price=price,
        total_price=price + 3.0,
        currency="EUR",
        url=url,
        photo_url=photo_url,
        brand=brand,
        size=size,
        condition=condition,
        seller_name=seller_name
    )


def test_filter_matches_valid_item():
    rule = SearchRule(
        name="Nike Dunk Test",
        keywords=["nike", "dunk"],
        exclude_keywords=["fake", "replica"],
        price_min=30.0,
        price_max=80.0,
        brand="Nike",
        sizes=["42"],
        conditions=["Ottimo"]
    )
    item = make_item()
    assert ItemFilter.matches(item, rule) is True


def test_filter_excludes_forbidden_keyword():
    rule = SearchRule(
        name="Nike Dunk Test",
        keywords=["nike"],
        exclude_keywords=["replica", "scatola vuota"],
        price_min=10.0,
        price_max=100.0
    )
    # Titolo che include 'replica'
    item = make_item(title="Nike Dunk Low replica perfetta 1:1")
    assert ItemFilter.matches(item, rule) is False


def test_filter_price_bounds():
    rule = SearchRule(
        name="Price Test",
        price_min=40.0,
        price_max=90.0
    )
    item_too_cheap = make_item(price=35.0)
    item_too_expensive = make_item(price=95.0)
    item_ok = make_item(price=50.0)

    assert ItemFilter.matches(item_too_cheap, rule) is False
    assert ItemFilter.matches(item_too_expensive, rule) is False
    assert ItemFilter.matches(item_ok, rule) is True


def test_filter_size_matching():
    rule = SearchRule(
        name="Size Test",
        sizes=["42", "42.5"]
    )
    item_42 = make_item(size="42")
    item_43 = make_item(size="43")

    assert ItemFilter.matches(item_42, rule) is True
    assert ItemFilter.matches(item_43, rule) is False


def test_filter_brand_matching():
    rule = SearchRule(
        name="Brand Test",
        brand="Nike"
    )
    item_nike = make_item(brand="Nike")
    item_adidas = make_item(brand="Adidas", title="Adidas Forum Low")

    assert ItemFilter.matches(item_nike, rule) is True
    assert ItemFilter.matches(item_adidas, rule) is False
