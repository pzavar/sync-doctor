"""Protects the catalog, the file that gets edited most."""
import pytest

from engine.catalog import load_catalog
from engine.matcher import match_rule

CAT = load_catalog()
RULE_ROWS = CAT[CAT["regex"].notna()]


@pytest.mark.parametrize("row", RULE_ROWS.to_dict("records"), ids=lambda r: r["id"])
def test_example_matches_its_own_row(row):
    m = match_rule(row["example_error"], CAT)
    assert m is not None, "pattern does not match its own example"
    assert m.catalog_id == row["id"], f"{m.catalog_id} matched first. Check catalog order."


# Rows that cover more than one error message. The catalog holds one example per row,
# so the extra messages are pinned here.
EXTRA_CASES = [
    # Merged from the old SUB-004 row. Same broken setting: entity not linked to a subsidiary.
    # Source: https://support.ramp.com/netsuite-sync-error-bill-has-no-entity-or-subsidiary
    ("Bill has no Entity or Subsidiary", "SUB-001"),
    # PER-001's example now quotes the general closed-period article. This older wording,
    # shown for edits to bills that already synced, must still match.
    # Source: https://support.ramp.com/netsuite-sync-error-the-accounting-period-is-closed-in-your-accounting-provider-please-open-the-period-or-change-the-accounting-date-to-fall-within-an-open-period
    ("The accounting period is closed in your accounting provider. Please open the period "
     "or change the accounting date to fall within an open period.", "PER-001"),
]


@pytest.mark.parametrize("raw_error, expected", EXTRA_CASES)
def test_extra_messages_match_their_row(raw_error, expected):
    m = match_rule(raw_error, CAT)
    assert m is not None and m.catalog_id == expected


def _app_dict(name):
    """Read a dict literal from app.py without running the Streamlit app."""
    import ast
    from pathlib import Path
    tree = ast.parse(Path(__file__).parents[1].joinpath("app.py").read_text())
    node = next(n for n in tree.body if isinstance(n, ast.Assign)
                and getattr(n.targets[0], "id", None) == name)
    return ast.literal_eval(node.value)


@pytest.mark.parametrize("label,text", _app_dict("EXAMPLES").items())
def test_diagnose_examples_match_a_rule(label, text):
    # Every example offered without the AI must get an answer from the rules.
    assert match_rule(text, CAT) is not None, f"'{label}' matches no rule"


@pytest.mark.parametrize("label,text", _app_dict("AI_EXAMPLES").items())
def test_ai_examples_need_the_ai(label, text):
    # The AI examples exist to show a reworded error, so no rule should catch them.
    assert match_rule(text, CAT) is None, f"'{label}' is matched by a rule"
