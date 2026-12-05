import re
from . import read
from .meta import block_for
from .rules import FRAME, position, show

def check(file, stream, blocks, wanted, report):
    kept = {}
    first = last = None
    count = 0
    expected = blocks[0][0]
    for line, text in read.lines(file, stream):
        parts = text.split(':')
        problem = None
        if len(parts) != 3:
            problem = '%d parts separated by ":"; expected 3 (frame, players, ball)' % len(parts)
        elif not re.fullmatch(FRAME, parts[0]):
            problem = 'frame %s is not a frame number of at least 1' % show(parts[0])
        else:
            cells = parts[1].split(';')
            for i, cell in enumerate(cells, 1):
                if not position(cell):
                    problem = 'player %d is %s; expected x,y with numbers or NaN' % (i, show(cell))
                    break
            if not problem and not position(parts[2]):
                problem = 'ball is %s; expected x,y with numbers or NaN' % show(parts[2])
        if problem:
            report.add(file, line, 'layout', 'error', problem)
            continue
        frame = int(parts[0])
        if frame != expected:
            if first is None:
                message = 'the first frame is %d; block 1 starts at frame %d' % (frame, blocks[0][0])
            else:
                message = 'frame %d follows frame %d; expected %d' % (frame, last, expected)
            report.add(file, line, 'frame-gap', 'error', message)
        expected = frame + 1
        if first is None:
            first = frame
        last = frame
        count += 1
        block = block_for(blocks, frame)
        if block is None:
            report.add(file, line, 'segment-gap', 'error', 'frame %d is in no block' % frame)
            continue
        k, b = block
        if len(cells) != len(b[2]):
            report.add(file, line, 'segment-width', 'error', 'the line has %d players; block %d (frames %d to %d) has %d' % (len(cells), k, b[0], b[1], len(b[2])))
            continue
        if frame in wanted and frame not in kept:
            kept[frame] = (k, b, [c.split(',') for c in cells])
    if first is None:
        report.add(file, '-', 'layout', 'error', 'the file has no tracking lines')
    else:
        if last != blocks[-1][1]:
            report.add(file, '-', 'frame-gap', 'error', 'the last frame is %d; the last block ends at frame %d' % (last, blocks[-1][1]))
        report.add(file, '-', 'tracking', 'info', '%d lines read; frames %d to %d' % (count, first, last))
    return kept, first, last
