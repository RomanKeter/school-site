"""Разбиение длинных детских списков тем и навыков на страницы по 12."""

PAGE_SIZE = 12
IN_PROGRESS = frozenset({"learning", "almost", "refresh"})


def page_count(total, size=PAGE_SIZE):
    return max(1, (total + size - 1) // size)


def page_for_index(index, size=PAGE_SIZE):
    if index is None or index < 0:
        return 1
    return index // size + 1


def requested_page(request, default=1):
    raw = request.GET.get("page") if getattr(request, "GET", None) is not None else None
    if raw is None or raw == "":
        post = getattr(request, "POST", None)
        raw = post.get("page") if post is not None else None
    if raw is None or raw == "":
        return default
    try:
        return max(1, int(raw))
    except (TypeError, ValueError):
        return default


def is_htmx(request):
    return request.headers.get("HX-Request") == "true"


DONE_STATUSES = frozenset({"mastered", "known"})


def current_island_index(islands):
    """Индекс текущей или следующей доступной темы: сначала «учу/почти», иначе первая не освоенная."""
    for i, item in enumerate(islands):
        if not item.get("locked") and item.get("status") in IN_PROGRESS:
            return i
    for i, item in enumerate(islands):
        if not item.get("locked") and item.get("status") not in DONE_STATUSES:
            return i
    return 0


def paginate(items, page, size=PAGE_SIZE):
    pages = page_count(len(items), size)
    page = min(max(1, page), pages)
    start = (page - 1) * size
    return {
        "page": page,
        "pages": pages,
        "page_size": size,
        "total": len(items),
        "has_prev": page > 1,
        "has_next": page < pages,
        "prev_page": page - 1 if page > 1 else None,
        "next_page": page + 1 if page < pages else None,
        "show_pager": pages > 1,
        "items": items[start:start + size],
    }
