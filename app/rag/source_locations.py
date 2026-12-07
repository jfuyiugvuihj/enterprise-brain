"""Canonical page locator for PostgreSQL retrieval hits."""


def source_page_fields(page: object) -> dict:
    if type(page) is int and page > 0:
        return {"locator": {"page": page}}
    return {}
