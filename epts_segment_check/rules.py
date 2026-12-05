import json
import re

ID = r'[A-Za-z0-9_.:-]{1,64}'
FRAME = r'[1-9][0-9]{0,8}'
RATE = r'[1-9][0-9]{0,3}'
NUMBER = r'-?[0-9]{1,6}(?:\.[0-9]{1,9})?'
NAN = 'NaN'
MAX_RATE = 1000
MAX_METADATA_BYTES = 16 * 1024 * 1024
MAX_EVENTS_BYTES = 64 * 1024 * 1024
MAX_INT_DIGITS = 18
TOLERANCE = 0.0005

def show(text):
    return json.dumps(text[:40])

def position(text):
    cells = text.split(',')
    return len(cells) == 2 and all(c == NAN or re.fullmatch(NUMBER, c) for c in cells)
