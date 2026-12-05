import re
from .rules import ID, FRAME, RATE, MAX_RATE, show

class Layout(Exception):
    pass

def fail(message):
    raise Layout(message)

def one(parent, tag):
    items = [child for child in parent if child.tag == tag]
    if len(items) != 1:
        fail('%s must hold exactly one %s element; found %d' % (parent.tag, tag, len(items)))
    return items[0]

def only(parent, tag):
    for child in parent:
        if child.tag != tag:
            fail('%s may hold only %s elements; found %s' % (parent.tag, tag, show(child.tag)))

def attr(element, name, pattern, label, expected):
    value = element.get(name)
    if value is None or not re.fullmatch(pattern, value):
        fail('%s attribute %s is %s; expected %s' % (label, name, 'missing' if value is None else show(value), expected))
    return value

def parse(root):
    if root.tag != 'main':
        fail('the root element is %s; expected "main"' % show(root.tag))
    metadata = one(root, 'Metadata')
    formats = one(root, 'DataFormatSpecifications')
    config = one(metadata, 'GlobalConfig')
    rate_text = one(config, 'FrameRate').text or ''
    if not re.fullmatch(RATE, rate_text) or int(rate_text) > MAX_RATE:
        fail('FrameRate is %s; expected a whole number from 1 to 1000' % show(rate_text))
    params = one(config, 'ProviderGlobalParameters')
    only(params, 'ProviderParameter')
    prefixes = ['first_half', 'second_half', 'first_extra_half', 'second_extra_half']
    names = [p + suffix for p in prefixes for suffix in ('_start', '_end')]
    values = {}
    for param in params:
        name = one(param, 'Name').text or ''
        value = one(param, 'Value').text or ''
        if name in names:
            if name in values:
                fail('provider parameter %s appears twice' % name)
            values[name] = value
    periods = []
    for i, prefix in enumerate(prefixes):
        start_name, end_name = prefix + '_start', prefix + '_end'
        start, end = values.get(start_name, ''), values.get(end_name, '')
        if i >= 2 and not start and not end:
            continue
        for name, value in ((start_name, start), (end_name, end)):
            if not re.fullmatch(FRAME, value):
                fail('provider parameter %s is %s; expected a frame number of at least 1' % (name, show(value)))
        s, e = int(start), int(end)
        if s > e:
            fail('%s %d is after %s %d' % (start_name, s, end_name, e))
        if periods and s != periods[-1][2] + 1:
            fail("%s %d is not the previous half's end + 1 (%d)" % (start_name, s, periods[-1][2] + 1))
        if i == 3 and len(periods) == 2:
            fail('second_extra_half_start is given without first_extra_half_start')
        periods.append((i + 1, s, e))
    players_node = one(metadata, 'Players')
    only(players_node, 'Player')
    players = {}
    for node in players_node:
        player = attr(node, 'id', ID, 'Player', 'an id')
        team = attr(node, 'teamId', ID, 'Player ' + player, 'an id')
        if player in players:
            fail('player id %s appears twice' % player)
        players[player] = team
    if not players:
        fail('Players holds no Player')
    channels_node = one(metadata, 'PlayerChannels')
    only(channels_node, 'PlayerChannel')
    channels = {}
    for node in channels_node:
        channel = attr(node, 'id', ID, 'PlayerChannel', 'an id')
        player = attr(node, 'playerId', ID, 'PlayerChannel ' + channel, 'an id')
        axis = node.get('channelId')
        if axis not in ('x', 'y'):
            fail('PlayerChannel %s attribute channelId must be "x" or "y"' % channel)
        if channel in channels:
            fail('channel id %s appears twice' % channel)
        channels[channel] = (player, axis)
    only(formats, 'DataFormatSpecification')
    if not len(formats):
        fail('DataFormatSpecifications holds no DataFormatSpecification')
    blocks = []
    for k, node in enumerate(formats, 1):
        label = 'block %d' % k
        s = int(attr(node, 'startFrame', FRAME, label, 'a frame number of at least 1'))
        e = int(attr(node, 'endFrame', FRAME, label, 'a frame number of at least 1'))
        if node.get('separator') != ':':
            fail('%s attribute separator must be ":"' % label)
        if s > e:
            fail('%s starts at frame %d, after its end frame %d' % (label, s, e))
        children = list(node)
        if (len(children) != 3 or children[0].tag != 'StringRegister' or children[0].get('name') != 'frameCount' or len(children[0]) or children[1].tag != 'SplitRegister' or children[1].get('separator') != ';' or children[2].tag != 'SplitRegister' or children[2].get('separator') != ','):
            fail('%s must hold StringRegister name="frameCount", SplitRegister separator=";" (players) and SplitRegister separator="," (ball), in that order' % label)
        if not len(children[1]):
            fail('%s lists no players' % label)
        order = []
        for p, entry in enumerate(children[1], 1):
            refs = list(entry)
            if entry.tag != 'SplitRegister' or entry.get('separator') != ',' or len(refs) != 2 or any(ref.tag != 'PlayerChannelRef' for ref in refs):
                fail('%s player %d must be SplitRegister separator="," holding two PlayerChannelRef elements' % (label, p))
            ids = [ref.get('playerChannelId', '') for ref in refs]
            for channel in ids:
                if channel not in channels:
                    fail('%s player %d: channel %s is not in PlayerChannels' % (label, p, show(channel)))
            a, b = (channels[x] for x in ids)
            if a[0] != b[0] or a[1] != 'x' or b[1] != 'y':
                fail('%s player %d: channels %s and %s are not the x and y of one player' % (label, p, ids[0], ids[1]))
            if a[0] in order:
                fail('%s lists player %s twice' % (label, a[0]))
            order.append(a[0])
        ball = list(children[2])
        if len(ball) != 2 or any(x.tag != 'BallChannelRef' or x.get('channelId') != axis for x, axis in zip(ball, 'xy')):
            fail('%s ball must be BallChannelRef channelId="x" then channelId="y"' % label)
        blocks.append((s, e, order))
    return int(rate_text), periods, players, channels, blocks

def check(file, root, report):
    try:
        rate, periods, players, channels, blocks = parse(root)
    except Layout as exc:
        report.add(file, '-', 'layout', 'error', str(exc))
        return None
    def add(check, severity, message):
        report.add(file, '-', check, severity, message)
    for channel, (player, axis) in channels.items():
        if player not in players:
            add('unknown-player', 'error', 'channel %s names player %s, who is not in Players' % (channel, player))
    if blocks[0][0] != periods[0][1]:
        add('segment-gap', 'error', 'block 1 starts at frame %d; the first half starts at frame %d' % (blocks[0][0], periods[0][1]))
    for i in range(1, len(blocks)):
        if blocks[i][0] != blocks[i-1][1] + 1:
            add('segment-gap', 'error', 'block %d starts at frame %d; block %d ends at frame %d' % (i+1, blocks[i][0], i, blocks[i-1][1]))
    if blocks[-1][1] != periods[-1][2]:
        add('segment-gap', 'error', 'the last block ends at frame %d; the last half ends at frame %d' % (blocks[-1][1], periods[-1][2]))
    add('frame-rate', 'info', '%d frames per second, read from FrameRate' % rate)
    add('periods', 'info', '; '.join('period %d frames %d to %d' % p for p in periods))
    add('players', 'info', '%d blocks; players per block: %s' % (len(blocks), ', '.join(str(len(b[2])) for b in blocks)))
    changed = [str(b[0]) for b in blocks[1:] if b[2] != blocks[0][2]]
    message = '%d of %d blocks have a player order that differs from block 1' % (len(changed), len(blocks))
    if changed:
        message += '; their first frames: ' + ', '.join(changed)
    add('order-changes', 'info', message)
    return periods, players, blocks

def block_for(blocks, frame):
    return next(((i, b) for i, b in enumerate(blocks, 1) if b[0] <= frame <= b[1]), None)
