"""The text a fix card shows, as plain data. app.py renders it; tests check every catalog row."""

FALLBACK = "Follow the steps in Ramp's help article."


def steps(fix_steps) -> list[str]:
    """Numbered steps for a card, or [] when they aren't written yet."""
    text = fix_steps if isinstance(fix_steps, str) else ""
    if "TODO" in text or text.strip().startswith("DRAFT"):
        return []  # unfinished: the card points to Ramp's article instead
    return [s.strip() for s in text.split("|") if s.strip()]


def card_text(row) -> list[str]:
    """Every line of body text on the card: the cause, then the steps or the fallback."""
    s = steps(row.get("fix_steps"))
    body = [f"{i}. {step}" for i, step in enumerate(s, 1)] if s else [FALLBACK]
    return [row["cause"], *body]
