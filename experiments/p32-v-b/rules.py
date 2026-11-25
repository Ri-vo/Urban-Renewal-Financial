"""Research-only fail-closed rules, not a production matching contract."""


def identity(left, right):
    """Only same-namespace official identifiers establish a direct link."""
    if not left or not right:
        return 'unverified'
    comparisons = [left[k] == right[k] for k in left.keys() & right.keys() if left[k] and right[k]]
    if not comparisons:
        return 'unverified'
    return 'matched' if all(comparisons) else 'conflict'


def editions(rows):
    """Keep conflicts; a changed schedule or edition is never silently summed."""
    seen = {}
    for row in rows:
        key = (row.get('house_id'), row.get('notice_id'))
        if not all(key):
            return 'unverified'
        value = (row.get('date'), row.get('units'))
        if key in seen and seen[key] != value:
            return 'conflict'
        seen[key] = value
    return 'duplicate' if len(seen) < len(rows) else 'distinct_editions'
