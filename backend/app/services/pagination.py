import math
from collections.abc import Sequence

from app.schemas.common import Page


def make_page[T](
    items: Sequence[T], page: int, page_size: int, total: int, truncated: bool = False
) -> Page[T]:
    return Page[T](
        items=list(items),
        page=page,
        page_size=page_size,
        total=total,
        total_pages=math.ceil(total / page_size) if total else 0,
        truncated=truncated,
    )


def slice_page[T](items: Sequence[T], page: int, page_size: int) -> Sequence[T]:
    start = (page - 1) * page_size
    return items[start : start + page_size]
