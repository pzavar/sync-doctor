"""The public link must never look unfinished."""
import pytest

from engine.catalog import load_catalog
from engine.cards import FALLBACK, card_text, steps

CAT = load_catalog()


@pytest.mark.parametrize("row", CAT.to_dict("records"), ids=lambda r: r["id"])
def test_no_card_shows_placeholder_text(row):
    text = " ".join(card_text(row))
    assert "TODO" not in text, "placeholder text would show on the card"
    assert "DRAFT" not in text, "placeholder text would show on the card"


def test_unwritten_steps_fall_back_to_ramps_article():
    for unfinished in ["", "TODO", "DRAFT: TODO", None]:
        assert steps(unfinished) == []
    assert card_text({"cause": "c", "fix_steps": "TODO"}) == ["c", FALLBACK]


def test_written_steps_become_a_numbered_list():
    assert card_text({"cause": "c", "fix_steps": "Open settings | Pick a subsidiary"}) == [
        "c", "1. Open settings", "2. Pick a subsidiary"]
