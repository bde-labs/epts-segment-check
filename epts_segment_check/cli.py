import json
import sys
from typing import Any, BinaryIO, Callable, Dict, List, Optional, TextIO
from .checks import check_files
from .model import Report
from .read import InputError

USAGE = 'usage: python3 -B -m epts_segment_check [--json] --metadata META.xml --tracking TRACKING.txt [--events EVENTS.json]'
FOOTER = "not checked: whether the files are right about the match; which file is wrong when they disagree; how well anyone played; the ball; event types and times. Metrica Sports' files and FIFA's EPTS documentation win."

def open_file(path: str) -> BinaryIO:
    try:
        return open(path, 'rb')
    except OSError:
        raise InputError(path, 'cannot read the file')

def render(report: Report) -> str:
    lines = ['%s %s %s %s: %s' % (f.file, f.line, f.check_id, f.severity, f.message) for f in report.findings]
    lines.extend('%s - %s %s: %d more not shown' % (file, check, severity, count) for (file, check, severity), count in report.not_shown.items())
    lines.append('result errors=%d warnings=%d infos=%d' % (report.counts['error'], report.counts['warning'], report.counts['info']))
    lines.append(FOOTER)
    return '\n'.join(lines) + '\n'

def to_json(files: Dict[str, Optional[str]], report: Report) -> Dict[str, Any]:
    return {'files': files,
            'findings': [{'file': f.file, 'line': f.line, 'check': f.check_id, 'severity': f.severity, 'message': f.message} for f in report.findings],
            'not_shown': [{'file': file, 'check': check, 'severity': severity, 'count': count} for (file, check, severity), count in report.not_shown.items()],
            'errors': report.counts['error'], 'warnings': report.counts['warning'], 'infos': report.counts['info'], 'not_checked': FOOTER}

def main(argv: List[str], stdout: TextIO, stderr: TextIO,
         opener: Callable[[str], BinaryIO] = open_file) -> int:
    files = {'metadata': None, 'tracking': None, 'events': None}
    json_output = False
    problem = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--json':
            if json_output:
                problem = '--json given twice'
                break
            json_output = True
        elif arg in ('--metadata', '--tracking', '--events'):
            key = arg[2:]
            if files[key] is not None:
                problem = arg + ' given twice'
                break
            if i + 1 == len(argv):
                problem = arg + ' needs a file name'
                break
            i += 1
            files[key] = argv[i]
        else:
            problem = 'unexpected argument ' + arg
            break
        i += 1
    if problem is None:
        if files['metadata'] is None:
            problem = '--metadata is required'
        elif files['tracking'] is None:
            problem = '--tracking is required'
    if problem is not None:
        stderr.write('error: %s\n%s\n' % (problem, USAGE))
        return 2
    opened = []
    try:
        for key in ('metadata', 'tracking', 'events'):
            if files[key] is not None:
                opened.append((files[key], opener(files[key])))
        report = check_files(opened[0], opened[1], opened[2] if len(opened) == 3 else None)
    except InputError as exc:
        stderr.write('%s: input error: %s\n' % (exc.file, exc.message))
        return 2
    finally:
        for path, stream in opened:
            stream.close()
    stdout.write(json.dumps(to_json(files, report), indent=2) + '\n' if json_output else render(report))
    return 1 if report.has_error else 0


def main_cli() -> int:
    return main(sys.argv[1:], sys.stdout, sys.stderr)
