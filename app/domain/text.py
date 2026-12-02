"""Text normalization shared by the status rules and the API filters."""

import unicodedata


def fold(text: str) -> str:
    """Lowercase and strip accents: "Maintenance Électrique" -> "maintenance electrique"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))
