"""Small shape helpers for stored case data (2026-12-03 code cleanup, owner decision: one shared copy instead of the
same helper written in several modules). They never raise on unexpected input."""


def objects(value):
    """The dict rows of a list (a new list of the same dicts); anything that is not a list gives an empty list."""
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def list_or_empty(value):
    """The list itself (not a copy) when value is a list; anything else gives an empty list."""
    return value if isinstance(value, list) else []
