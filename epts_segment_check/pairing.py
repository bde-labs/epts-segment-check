from decimal import Decimal, InvalidOperation, localcontext
from .rules import TOLERANCE

_TOLERANCE = Decimal(str(TOLERANCE))
_TOLERANCE_EXP = _TOLERANCE.as_tuple().exponent

def _as_decimal(value):
    if isinstance(value, Decimal):
        return value
    return Decimal(value if isinstance(value, str) else str(value))

def _within_tolerance(center, value):
    c_tup = center.as_tuple()
    low_exp = min(c_tup.exponent, _TOLERANCE_EXP)
    high_exp = max(c_tup.exponent + len(c_tup.digits), 0)
    needed_prec = max(28, high_exp - low_exp + 4)
    with localcontext() as ctx:
        ctx.prec = needed_prec
        return (center - _TOLERANCE) <= value <= (center + _TOLERANCE)

def agree(cells, x, y):
    if 'NaN' in cells:
        return False
    try:
        cx, cy = _as_decimal(cells[0]), _as_decimal(cells[1])
        ex, ey = _as_decimal(x), _as_decimal(y)
    except InvalidOperation:
        return False
    if not (cx.is_finite() and cy.is_finite() and ex.is_finite() and ey.is_finite()):
        return False
    return _within_tolerance(cx, ex) and _within_tolerance(cy, ey)

def swap(compared, players):
    mismatches = [item for item in compared if not agree(item[3], item[4], item[5])]
    if not mismatches:
        return None
    earliest = min(mismatches, key=lambda item: item[0])
    start = earliest[2][1][0]
    block_number = earliest[2][0]
    candidates = set()
    for frame, player, line, cells, x, y, side in mismatches:
        order = line[1][2]
        for other, other_cells in zip(order, line[2]):
            if other != player and players.get(other) == players.get(player) and agree(other_cells, x, y):
                candidates.add(tuple(sorted((player, other))))
    for a, b in sorted(candidates):
        works = True
        for frame, player, line, cells, x, y, side in compared:
            target = ({a: b, b: a}.get(player, player) if frame >= start else player)
            order = line[1][2]
            if target not in order or not agree(line[2][order.index(target)], x, y):
                works = False
                break
        if works:
            return a, b, start, block_number, len(mismatches)
    return None
