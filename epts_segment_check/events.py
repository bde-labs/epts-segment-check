from decimal import Decimal
from .rules import show
from .pairing import agree, swap

def integer(value):
    return type(value) is int

def number(value):
    return type(value) in (int, float, Decimal)

def _format_coord(value):
    if isinstance(value, Decimal):
        float_repr = repr(float(value))
        if Decimal(float_repr) == value:
            return float_repr
        return str(value)
    return repr(float(value))

def person(value):
    return isinstance(value, dict) and set(value) == {'id', 'name'} and isinstance(value['id'], str) and isinstance(value['name'], str)

def layout(event):
    if not isinstance(event, dict):
        return 'the event is not a JSON object'
    if set(event) != {'end', 'from', 'index', 'period', 'start', 'subtypes', 'team', 'to', 'type'}:
        return 'the keys must be exactly end, from, index, period, start, subtypes, team, to, type'
    if not integer(event['index']):
        return 'index is not a whole number'
    if not person(event['team']):
        return 'team must be an object with a text name and a text id'
    kind = event['type']
    if not isinstance(kind, dict) or set(kind) != {'id', 'name'} or not integer(kind['id']) or not isinstance(kind['name'], str):
        return 'type must be an object with a text name and a whole-number id'
    if event['subtypes'] is not None and not isinstance(event['subtypes'], (dict, list)):
        return 'subtypes must be null, an object or a list'
    for side in ('start', 'end'):
        point = event[side]
        if not isinstance(point, dict) or set(point) != {'frame', 'time', 'x', 'y'}:
            return '%s must be an object with frame, time, x and y' % side
        if not integer(point['frame']) or point['frame'] < 0:
            return '%s frame is not a whole number of at least 0' % side
        if not number(point['time']) or point['time'] < 0:
            return '%s time is not a number of at least 0' % side
        if not ((point['x'] is None and point['y'] is None) or (number(point['x']) and number(point['y']))):
            return '%s x and y must be two numbers or both null' % side
    if not integer(event['period']) or not 1 <= event['period'] <= 9:
        return 'period is not a whole number from 1 to 9'
    for role in ('from', 'to'):
        if event[role] is not None and not person(event[role]):
            return '%s must be null or an object with a text name and a text id' % role
    return None

def frames(data):
    wanted = set()
    if isinstance(data, dict) and isinstance(data.get('data'), list):
        for event in data['data']:
            if layout(event) is None:
                wanted.update((event['start']['frame'], event['end']['frame']))
    return wanted

def check(file, data, periods, players, blocks, kept, first, last, report):
    if not isinstance(data, dict) or not isinstance(data.get('data'), list):
        report.add(file, '-', 'layout', 'error', 'the top level must be a JSON object with a data list')
        return
    compared = []
    counts = {'start': 0, 'end': 0}
    naive = 0
    previous = None
    for n, event in enumerate(data['data'], 1):
        problem = layout(event)
        if problem:
            report.add(file, n, 'layout', 'error', problem)
            continue
        for side in ('start', 'end'):
            frame = event[side]['frame']
            if frame not in kept:
                span = 'no tracking lines' if first is None else 'frames %d to %d' % (first, last)
                report.add(file, n, 'frame-range', 'error', '%s frame %d has no usable tracking line (%s)' % (side, frame, span))
        for side in ('start', 'end'):
            frame = event[side]['frame']
            period = next((p for p, s, e in periods if s <= frame <= e), None)
            if period != event['period']:
                suffix = 'is in no half' if period is None else 'is in period %d' % period
                report.add(file, n, 'period', 'error', 'period %d, but %s frame %d %s' % (event['period'], side, frame, suffix))
        frame = event['start']['frame']
        if previous and frame < previous[0]:
            report.add(file, n, 'order', 'error', 'start frame %d is lower than start frame %d of event %d' % (frame, previous[0], previous[1]))
        previous = (frame, n)
        for role in ('from', 'to'):
            if event[role] is not None and event[role]['id'] not in players:
                report.add(file, n, 'player-unknown', 'error', '%s %s is not in Players' % (role, show(event[role]['id'])))
        for role, side in (('from', 'start'), ('to', 'end')):
            person_data, point = event[role], event[side]
            frame = point['frame']
            if person_data is None or person_data['id'] not in players or frame not in kept:
                continue
            player = person_data['id']
            line = kept[frame]
            k, block, cells = line
            if player not in block[2]:
                report.add(file, n, 'player-absent', 'error', '%s %s is not in block %d on %s frame %d' % (role, player, k, side, frame))
                continue
            cell = cells[block[2].index(player)]
            if 'NaN' in cell:
                report.add(file, n, 'player-absent', 'error', '%s %s has no tracked position on %s frame %d' % (role, player, side, frame))
                continue
            if point['x'] is None:
                continue
            x, y = point['x'], point['y']
            counts[side] += 1
            compared.append((frame, player, line, cell, x, y, side))
            if not agree(cell, x, y):
                report.add(file, n, side + '-mismatch', 'error', '%s %s is at (%s, %s) on %s frame %d; the event says (%s, %s)' % (role, player, cell[0], cell[1], side, frame, _format_coord(x), _format_coord(y)))
            if side == 'start':
                order = blocks[0][2]
                if player not in order or order.index(player) >= len(cells) or not agree(cells[order.index(player)], x, y):
                    naive += 1
    result = swap(compared, players)
    if result:
        report.add(file, '-', 'identity-swap', 'error', 'exchanging %s and %s from frame %d (the start of block %d) makes all %d mismatching positions agree; the files do not say which one is wrong' % result)
    report.add(file, '-', 'events', 'info', '%d events; %d start positions and %d end positions compared with tracking' % (len(data['data']), counts['start'], counts['end']))
    report.add(file, '-', 'naive-order', 'info', "reading every line with block 1's player order would put %d of %d start positions on the wrong player" % (naive, counts['start']))
