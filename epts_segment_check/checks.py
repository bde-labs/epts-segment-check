from . import read, meta, tracking, events
from .model import Report
from typing import BinaryIO, Iterable, Optional, Tuple

def check_files(metadata: Tuple[str, BinaryIO], tracking_file: Tuple[str, Iterable[bytes]],
                events_file: Optional[Tuple[str, BinaryIO]] = None) -> Report:
    root = read.metadata(*metadata)
    data = read.events(*events_file) if events_file is not None else None
    report = Report()
    result = meta.check(metadata[0], root, report)
    if result is None:
        return report
    periods, players, blocks = result
    wanted = events.frames(data) if events_file is not None else set()
    kept, first, last = tracking.check(tracking_file[0], tracking_file[1], blocks, wanted, report)
    if events_file is not None:
        events.check(events_file[0], data, periods, players, blocks, kept, first, last, report)
    return report
