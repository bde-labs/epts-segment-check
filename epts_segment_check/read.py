from decimal import Decimal, InvalidOperation
import json
import math
import re
import xml.etree.ElementTree as ET
from .rules import MAX_METADATA_BYTES, MAX_EVENTS_BYTES, MAX_INT_DIGITS, show

MAX_JSON_DEPTH = 64
_NESTING_TOKEN_RE = re.compile(r'"(?:[^"\\]|\\[\s\S])*(?:"|\\?$)|[\[\]{}]')


def _check_json_depth(file, text):
    depth = 0
    for match in _NESTING_TOKEN_RE.finditer(text):
        token = match.group(0)
        if token == '[' or token == '{':
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise InputError(file, 'the JSON nests too deeply')
        elif token == ']' or token == '}':
            if depth > 0:
                depth -= 1

class InputError(Exception):
    def __init__(self, file, message):
        self.file, self.message = file, message
        super().__init__(message)

def whole(file, stream, limit):
    try:
        data = stream.read(limit + 1)
    except OSError:
        raise InputError(file, 'cannot read the file')
    if len(data) > limit:
        raise InputError(file, 'the file is larger than %d MB' % (limit // (1024 * 1024)))
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        raise InputError(file, 'the file is not UTF-8')

def metadata(file, stream):
    text = whole(file, stream, MAX_METADATA_BYTES)
    if '<!' in text:
        raise InputError(file, 'the file contains <!; DOCTYPE, ENTITY, comment and CDATA sections are not read')
    try:
        parser = ET.XMLParser()
        parser.feed(text)
        return parser.close()
    except ET.ParseError as exc:
        raise InputError(file, 'the file is not well-formed XML (line %d)' % exc.position[0])

def events(file, stream):
    text = whole(file, stream, MAX_EVENTS_BYTES)
    _check_json_depth(file, text)
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise InputError(file, 'key %s appears twice in one object' % show(key))
            result[key] = value
        return result
    def constant(value):
        raise InputError(file, '%s is not a JSON number' % value)
    def floating(value):
        try:
            float_val = float(value)
        except OverflowError:
            raise InputError(file, 'number %s is too large' % show(value))
        if not math.isfinite(float_val):
            raise InputError(file, 'number %s is too large' % show(value))
        try:
            result = Decimal(value)
        except InvalidOperation:
            raise InputError(file, 'number %s is too large' % show(value))
        if not result.is_finite():
            raise InputError(file, 'number %s is too large' % show(value))
        return result
    def integer(value):
        if len(value.lstrip('-')) > MAX_INT_DIGITS:
            raise InputError(file, 'number %s has more than 18 digits' % show(value))
        return int(value)
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant, parse_float=floating, parse_int=integer)
    except json.JSONDecodeError as exc:
        raise InputError(file, 'the file is not valid JSON (line %d, column %d)' % (exc.lineno, exc.colno))
    except RecursionError:
        raise InputError(file, 'the JSON nests too deeply')

def lines(file, stream):
    try:
        for number, data in enumerate(stream, 1):
            if data.endswith(b'\n'):
                data = data[:-1]
            if data.endswith(b'\r'):
                data = data[:-1]
            try:
                yield number, data.decode('ascii')
            except UnicodeDecodeError:
                raise InputError(file, 'line %d is not ASCII' % number)
    except OSError:
        raise InputError(file, 'cannot read the file')
