"""Keeps `position` of rounds/questions 1-based and gap-free."""

from collections.abc import Sequence
from typing import Protocol

from app.errors import unprocessable


class Positioned(Protocol):
    id: int
    position: int


def renumber(items: Sequence[Positioned]) -> None:
    """Assigns positions 1..n following the current order of the list."""
    for index, item in enumerate(items, start=1):
        item.position = index


def apply_order(items: Sequence[Positioned], ordered_ids: list[int]) -> None:
    """Reorders items by a full list of their ids.

    The list must contain every id exactly once, otherwise the request is ambiguous.
    """
    by_id = {item.id: item for item in items}
    if set(ordered_ids) != set(by_id):
        raise unprocessable("invalid_order", "ids must list every item exactly once")
    renumber([by_id[item_id] for item_id in ordered_ids])
