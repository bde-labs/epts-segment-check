from .rules import TOLERANCE

def agree(cells, x, y):
    return 'NaN' not in cells and abs(float(cells[0]) - x) <= TOLERANCE and abs(float(cells[1]) - y) <= TOLERANCE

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
