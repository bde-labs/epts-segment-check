"""Tests for epts_segment_check. Every match is built in memory from invented numbers."""
import io
import json
import unittest
from typing import Any, Dict, List, Optional, Tuple

from epts_segment_check.cli import FOOTER, USAGE, main
from epts_segment_check.model import MAX_SHOWN
from epts_segment_check.read import InputError

PLAYERS = [("A1", "TA"), ("A2", "TA"), ("A3", "TA"), ("A4", "TA"),
           ("B1", "TB"), ("B2", "TB"), ("B3", "TB")]
BLOCKS = [(1, 5, ["A1", "A2", "A3", "B1", "B2", "B3"]),
          (6, 10, ["A4", "A2", "A1", "B1", "B2", "B3"])]
HALVES = [("first_half_start", "1"), ("first_half_end", "5"), ("second_half_start", "6"),
          ("second_half_end", "10"), ("first_extra_half_start", ""),
          ("first_extra_half_end", ""), ("second_extra_half_start", ""),
          ("second_extra_half_end", "")]

INFO_META = """\
meta.xml - frame-rate info: 25 frames per second, read from FrameRate
meta.xml - periods info: period 1 frames 1 to 5; period 2 frames 6 to 10
meta.xml - players info: 2 blocks; players per block: 6, 6
meta.xml - order-changes info: 1 of 2 blocks have a player order that differs from block 1;\
 their first frames: 6
track.txt - tracking info: 10 lines read; frames 1 to 10
"""
CLEAN = INFO_META + """\
events.json - events info: 8 events; 7 start positions and 5 end positions compared with tracking
events.json - naive-order info: reading every line with block 1's player order would put 3 of 7\
 start positions on the wrong player
result errors=0 warnings=0 infos=7
"""


def spot(player: str, frame: int) -> Tuple[str, str]:
    """The invented tracked position of a player on a frame."""
    k = [name for name, _ in PLAYERS].index(player) + 1
    return "%.5f" % (0.1 * k + 0.01 * frame), "%.5f" % (0.05 * k + 0.3)


def metadata() -> str:
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<main>", "  <Metadata>",
           "    <GlobalConfig>", "      <FrameRate>25</FrameRate>",
           "      <ProviderGlobalParameters>"]
    for name, value in HALVES:
        out.append("        <ProviderParameter><Name>%s</Name><Value>%s</Value>"
                   "</ProviderParameter>" % (name, value))
    out += ["      </ProviderGlobalParameters>", "    </GlobalConfig>", "    <Players>"]
    for player, team in PLAYERS:
        out.append('      <Player id="%s" teamId="%s"><Name>Player %s</Name></Player>'
                   % (player, team, player))
    out += ["    </Players>", "    <PlayerChannels>"]
    for player, _ in PLAYERS:
        for axis in "xy":
            out.append('      <PlayerChannel channelId="%s" id="%s_%s" playerId="%s"/>'
                       % (axis, player, axis, player))
    out += ["    </PlayerChannels>", "  </Metadata>", "  <DataFormatSpecifications>"]
    for start, end, order in BLOCKS:
        out += ['    <DataFormatSpecification endFrame="%d" separator=":" startFrame="%d">'
                % (end, start),
                '      <StringRegister name="frameCount"/>',
                '      <SplitRegister separator=";">']
        for player in order:
            out.append('        <SplitRegister separator=","><PlayerChannelRef'
                       ' playerChannelId="%s_x"/><PlayerChannelRef playerChannelId="%s_y"/>'
                       '</SplitRegister>' % (player, player))
        out += ["      </SplitRegister>",
                '      <SplitRegister separator=","><BallChannelRef channelId="x"/>'
                '<BallChannelRef channelId="y"/></SplitRegister>',
                "    </DataFormatSpecification>"]
    out += ["  </DataFormatSpecifications>", "</main>"]
    return "\n".join(out) + "\n"


def tracking() -> List[str]:
    """Frames 1 to 10, each line read with its own block's player order."""
    lines = []
    for start, end, order in BLOCKS:
        for frame in range(start, end + 1):
            players = ";".join(",".join(spot(player, frame)) for player in order)
            lines.append("%d:%s:0.50000,0.50000" % (frame, players))
    return lines


def person(player: Optional[str]) -> Optional[Dict[str, str]]:
    return None if player is None else {"name": "Player " + player, "id": player}


def event(start: int, end: int, who: str, to: Optional[str], kind: str = "PASS",
          start_xy: bool = True, end_xy: Optional[Tuple[float, float]] = None) -> Dict[str, Any]:
    sx: List[Optional[float]] = [None, None]
    if start_xy:
        sx = [float(value) for value in spot(who, start)]
    ex: List[Optional[float]] = [None, None]
    if to is not None:
        ex = [float(value) for value in spot(to, end)]
    elif end_xy is not None:
        ex = list(end_xy)
    team = dict(PLAYERS)[who]
    return {"index": 0, "team": {"name": "Team " + team, "id": team},
            "type": {"name": kind, "id": 1}, "subtypes": None,
            "start": {"frame": start, "time": start / 25, "x": sx[0], "y": sx[1]},
            "end": {"frame": end, "time": end / 25, "x": ex[0], "y": ex[1]},
            "period": 1 if start <= 5 else 2, "from": person(who), "to": person(to)}


def events() -> List[Any]:
    """Eight events; event n is data[n - 1]."""
    out = [event(1, 2, "A1", "A2"), event(2, 3, "A2", None, "CARRY", end_xy=(0.5, 0.5)),
           event(3, 3, "B1", None, "RECOVERY"), event(4, 5, "B1", "B2"),
           event(6, 7, "A1", "A4"), event(7, 8, "A4", "A2"),
           event(8, 8, "B3", None, "CHALLENGE", start_xy=False), event(9, 10, "A1", "A2")]
    for n, item in enumerate(out, 1):
        item["index"] = n
    return out


class Match:
    def __init__(self) -> None:
        self.meta = metadata()
        self.track = tracking()
        self.events = events()
        self.raw: Dict[str, bytes] = {}

    def exchange(self, a: str, b: str, from_frame: int) -> None:
        """Exchange two ids in the events whose start frame is from_frame or later."""
        other = {a: b, b: a}
        for item in self.events:
            if item["start"]["frame"] >= from_frame:
                for side in ("from", "to"):
                    if item[side] is not None:
                        item[side]["id"] = other.get(item[side]["id"], item[side]["id"])

    def run(self, with_events: bool = True, json_out: bool = False, ending: str = "\n",
            argv: Optional[List[str]] = None) -> Tuple[int, str, str]:
        data = {"meta.xml": self.meta.encode("utf-8"),
                "track.txt": (ending.join(self.track) + ending).encode("ascii")
                if self.track else b"",
                "events.json": json.dumps({"data": self.events, "metadata": {}}).encode("utf-8")}
        data.update(self.raw)
        if argv is None:
            argv = ["--json"] if json_out else []
            argv += ["--metadata", "meta.xml", "--tracking", "track.txt"]
            if with_events:
                argv += ["--events", "events.json"]
        out, err = io.StringIO(), io.StringIO()
        code = main(argv, out, err, opener=lambda path: io.BytesIO(data[path]))
        return code, out.getvalue(), err.getvalue()


def problems(out: str) -> List[str]:
    """Finding lines that are not info, without the result line and the footer."""
    return [line for line in out.splitlines()[:-2] if " info: " not in line]


def with_meta(old: str, new: str) -> Match:
    match = Match()
    assert match.meta.count(old) >= 1, old
    match.meta = match.meta.replace(old, new, 1)
    return match


class MetadataTests(unittest.TestCase):
    def test_clean_files_only_info(self) -> None:
        code, out, err = Match().run()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, CLEAN + FOOTER + "\n")
        self.assertEqual(FOOTER, "not checked: whether the files are right about the match;"
                         " which file is wrong when they disagree; how well anyone played;"
                         " the ball; event types and times. Metrica Sports' files and FIFA's"
                         " EPTS documentation win.")

    def test_without_events(self) -> None:
        code, out, err = Match().run(with_events=False)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, INFO_META + "result errors=0 warnings=0 infos=5\n" + FOOTER + "\n")

    def test_metadata_layout_stops(self) -> None:
        cases = [
            ("<main>\n", "<root>\n", 'the root element is "root"; expected "main"'),
            ("  </Metadata>", "  </Metadata>\n  <Metadata/>",
             "main must hold exactly one Metadata element; found 2"),
            ("<FrameRate>25</FrameRate>", "<FrameRate>25.0</FrameRate>",
             'FrameRate is "25.0"; expected a whole number from 1 to 1000'),
            ("<FrameRate>25</FrameRate>", "<FrameRate>1001</FrameRate>",
             'FrameRate is "1001"; expected a whole number from 1 to 1000'),
            ("<Players>", "<Players>\n      <Person/>",
             'Players may hold only Player elements; found "Person"'),
            ('<Player id="A3"', '<Player id="A 3"', 'Player attribute id is "A 3"; expected an id'),
            ('<Player id="A3"', '<Player id="A2"', "player id A2 appears twice"),
            ('channelId="x" id="A3_x"', 'channelId="z" id="A3_x"',
             'PlayerChannel A3_x attribute channelId must be "x" or "y"'),
            ('id="A3_y"', 'id="A3_x"', "channel id A3_x appears twice"),
            ('<Player id="A3" teamId="TA">', '<Player id="A3">',
             "Player A3 attribute teamId is missing; expected an id"),
            ("<PlayerChannels>", "<PlayerChannels>\n      <Channel/>",
             'PlayerChannels may hold only PlayerChannel elements; found "Channel"'),
            ("<Name>second_extra_half_start</Name><Value></Value>",
             "<Name>second_extra_half_start</Name><Value>11</Value>",
             'provider parameter second_extra_half_end is ""; expected a frame number of at'
             ' least 1'),
        ]
        for old, new, message in cases:
            with self.subTest(message=message):
                match = with_meta(old, new)
                if old == "<main>\n":
                    match.meta = match.meta.replace("</main>", "</root>")
                code, out, err = match.run()
                self.assertEqual((code, err), (1, ""))
                self.assertEqual(out, "meta.xml - layout error: " + message + "\n"
                                 "result errors=1 warnings=0 infos=0\n" + FOOTER + "\n")

    def test_halves_layout(self) -> None:
        cases = [
            ("<Name>second_half_end</Name>", "<Name>second_half_finish</Name>",
             'provider parameter second_half_end is ""; expected a frame number of at least 1'),
            ("<Value>6</Value>", "<Value>7</Value>",
             "second_half_start 7 is not the previous half's end + 1 (6)"),
            ("<Value>10</Value>", "<Value>5</Value>",
             "second_half_start 6 is after second_half_end 5"),
            ("<Name>first_extra_half_start</Name><Value></Value>",
             "<Name>first_extra_half_start</Name><Value>11</Value>",
             'provider parameter first_extra_half_end is ""; expected a frame number of at least 1'),
            ("<Name>first_extra_half_start</Name>", "<Name>first_half_start</Name>",
             "provider parameter first_half_start appears twice"),
        ]
        for old, new, message in cases:
            with self.subTest(message=message):
                code, out, _ = with_meta(old, new).run()
                self.assertEqual(code, 1)
                self.assertEqual(problems(out), ["meta.xml - layout error: " + message])

    def test_block_layout(self) -> None:
        pair = '<PlayerChannelRef playerChannelId="A1_x"/><PlayerChannelRef playerChannelId="A1_y"/>'
        cases = [
            ('startFrame="6"', 'startFrame="six"',
             'block 2 attribute startFrame is "six"; expected a frame number of at least 1'),
            ('separator=":" startFrame="6"', 'separator=";" startFrame="6"',
             'block 2 attribute separator must be ":"'),
            ('endFrame="10"', 'endFrame="5"', "block 2 starts at frame 6, after its end frame 5"),
            ('<StringRegister name="frameCount"/>', '<StringRegister name="frame"/>',
             'block 1 must hold StringRegister name="frameCount", SplitRegister separator=";"'
             ' (players) and SplitRegister separator="," (ball), in that order'),
            ('<PlayerChannelRef playerChannelId="A1_y"/>', "",
             'block 1 player 1 must be SplitRegister separator="," holding two'
             ' PlayerChannelRef elements'),
            ('playerChannelId="A1_y"', 'playerChannelId="A9_y"',
             'block 1 player 1: channel "A9_y" is not in PlayerChannels'),
            (pair, pair.replace("A1_x", "T").replace("A1_y", "A1_x").replace("T", "A1_y"),
             "block 1 player 1: channels A1_y and A1_x are not the x and y of one player"),
            ('playerChannelId="A1_y"', 'playerChannelId="A2_y"',
             "block 1 player 1: channels A1_x and A2_y are not the x and y of one player"),
            ('playerChannelId="A2_x"/><PlayerChannelRef playerChannelId="A2_y"',
             'playerChannelId="A1_x"/><PlayerChannelRef playerChannelId="A1_y"',
             "block 1 lists player A1 twice"),
            ('<BallChannelRef channelId="x"/><BallChannelRef channelId="y"/>',
             '<BallChannelRef channelId="y"/><BallChannelRef channelId="x"/>',
             'block 1 ball must be BallChannelRef channelId="x" then channelId="y"'),
        ]
        for old, new, message in cases:
            with self.subTest(message=message):
                code, out, _ = with_meta(old, new).run()
                self.assertEqual(code, 1)
                self.assertEqual(problems(out), ["meta.xml - layout error: " + message])
        match = Match()
        first = match.meta.index('<SplitRegister separator=";">') + len('<SplitRegister separator=";">')
        match.meta = match.meta[:first] + match.meta[match.meta.index("      </SplitRegister>"):]
        self.assertEqual(problems(match.run()[1]), ["meta.xml - layout error: block 1 lists no players"])
        match = Match()
        start = match.meta.index("    <DataFormatSpecification ")
        match.meta = match.meta[:start] + "  </DataFormatSpecifications>\n</main>\n"
        code, out, _ = match.run()
        self.assertEqual(problems(out), ["meta.xml - layout error: DataFormatSpecifications"
                                         " holds no DataFormatSpecification"])

    def test_unknown_player(self) -> None:
        match = Match()
        match.meta = match.meta.replace('playerId="B3"/>', 'playerId="B9"/>')
        code, out, _ = match.run(with_events=False)
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "meta.xml - unknown-player error: channel B3_x names player B9, who is not in Players",
            "meta.xml - unknown-player error: channel B3_y names player B9, who is not in Players",
        ])

    def test_segment_gap(self) -> None:
        code, out, _ = with_meta('endFrame="5"', 'endFrame="4"').run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "meta.xml - segment-gap error: block 2 starts at frame 6; block 1 ends at frame 4",
            "track.txt 5 segment-gap error: frame 5 is in no block",
            "events.json 4 frame-range error: end frame 5 has no usable tracking line"
            " (frames 1 to 10)",
        ])
        code, out, _ = with_meta('startFrame="6"', 'startFrame="5"').run(with_events=False)
        self.assertEqual(problems(out), [
            "meta.xml - segment-gap error: block 2 starts at frame 5; block 1 ends at frame 5",
        ])
        match = with_meta('<Name>second_half_end</Name><Value>10</Value>',
                          '<Name>second_half_end</Name><Value>11</Value>')
        code, out, _ = match.run(with_events=False)
        self.assertEqual(problems(out), [
            "meta.xml - segment-gap error: the last block ends at frame 10; the last half"
            " ends at frame 11",
        ])
        match = with_meta('<Name>first_half_start</Name><Value>1</Value>',
                          '<Name>first_half_start</Name><Value>2</Value>')
        code, out, _ = match.run(with_events=False)
        self.assertEqual(problems(out), [
            "meta.xml - segment-gap error: block 1 starts at frame 1; the first half starts"
            " at frame 2",
        ])


class TrackingTests(unittest.TestCase):
    def test_segment_width(self) -> None:
        match = Match()
        frame, players, ball = match.track[2].split(":")
        match.track[2] = "%s:%s;0.10000,0.20000:%s" % (frame, players, ball)
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "track.txt 3 segment-width error: the line has 7 players; block 1 (frames 1 to 5)"
            " has 6",
            "events.json 2 frame-range error: end frame 3 has no usable tracking line"
            " (frames 1 to 10)",
            "events.json 3 frame-range error: start frame 3 has no usable tracking line"
            " (frames 1 to 10)",
            "events.json 3 frame-range error: end frame 3 has no usable tracking line"
            " (frames 1 to 10)",
        ])
        match = Match()
        match.track[7] = match.track[7].rsplit(";", 1)[0] + ":0.50000,0.50000"
        code, out, _ = match.run(with_events=False)
        self.assertEqual(problems(out), [
            "track.txt 8 segment-width error: the line has 5 players; block 2 (frames 6 to 10)"
            " has 6",
        ])

    def test_frame_gap(self) -> None:
        cases = [
            (lambda track: track.pop(3), ["track.txt 4 frame-gap error: frame 5 follows frame 3;"
                                          " expected 4"]),
            (lambda track: track.pop(0), ["track.txt 1 frame-gap error: the first frame is 2;"
                                          " block 1 starts at frame 1"]),
            (lambda track: track.pop(), ["track.txt - frame-gap error: the last frame is 9;"
                                         " the last block ends at frame 10"]),
            (lambda track: track.insert(2, track[1]), ["track.txt 3 frame-gap error: frame 2"
                                                       " follows frame 2; expected 3"]),
            (lambda track: track.append("11" + track[-1][2:]), [
                "track.txt 11 segment-gap error: frame 11 is in no block",
                "track.txt - frame-gap error: the last frame is 11; the last block ends at"
                " frame 10"]),
        ]
        for change, expected in cases:
            with self.subTest(expected=expected[0]):
                match = Match()
                change(match.track)
                code, out, _ = match.run(with_events=False)
                self.assertEqual(code, 1)
                self.assertEqual(problems(out), expected)

    def test_repeated_frame_keeps_first_line(self) -> None:
        match = Match()
        match.track.insert(2, match.track[1].replace("0.22000,0.40000", "0.23000,0.40000"))
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "track.txt 3 frame-gap error: frame 2 follows frame 2; expected 3",
        ])
        self.assertIn("11 lines read; frames 1 to 10", out)

    def test_tracking_layout(self) -> None:
        cases = [
            (lambda line: "2:0.1,0.2", '2 parts separated by ":"; expected 3 (frame, players, ball)'),
            (lambda line: "0" + line[1:], 'frame "0" is not a frame number of at least 1'),
            (lambda line: "+2" + line[1:], 'frame "+2" is not a frame number of at least 1'),
            (lambda line: line.replace("0.22000,0.40000", "0.22000;0.40000"),
             'player 2 is "0.22000"; expected x,y with numbers or NaN'),
            (lambda line: line.replace("0.22000,0.40000", "nan,0.40000"),
             'player 2 is "nan,0.40000"; expected x,y with numbers or NaN'),
            (lambda line: line.replace(":0.50000,0.50000", ":0.50000"),
             'ball is "0.50000"; expected x,y with numbers or NaN'),
        ]
        for change, message in cases:
            with self.subTest(message=message):
                match = Match()
                match.track[1] = change(match.track[1])
                code, out, _ = match.run(with_events=False)
                self.assertEqual(code, 1)
                self.assertEqual(problems(out), [
                    "track.txt 2 layout error: " + message,
                    "track.txt 3 frame-gap error: frame 3 follows frame 1; expected 2",
                ])
        match = Match()
        match.track = []
        code, out, _ = match.run(with_events=False)
        self.assertEqual(problems(out), ["track.txt - layout error: the file has no tracking lines"])

    def test_crlf_lines(self) -> None:
        code, out, err = Match().run(ending="\r\n")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, CLEAN + FOOTER + "\n")


class EventTests(unittest.TestCase):
    def test_events_layout(self) -> None:
        def drop_key(item: Dict[str, Any]) -> None:
            del item["subtypes"]

        def set_start(key: str, value: Any) -> Any:
            return lambda item: item["start"].__setitem__(key, value)

        cases = [
            (lambda item: item.__setitem__("index", "1"), "index is not a whole number"),
            (drop_key, "the keys must be exactly end, from, index, period, start, subtypes,"
                       " team, to, type"),
            (lambda item: item.__setitem__("team", {"name": "Team TA"}),
             "team must be an object with a text name and a text id"),
            (lambda item: item["type"].__setitem__("id", True),
             "type must be an object with a text name and a whole-number id"),
            (lambda item: item.__setitem__("subtypes", "HEAD"),
             "subtypes must be null, an object or a list"),
            (lambda item: item.__setitem__("start", [1, 2]),
             "start must be an object with frame, time, x and y"),
            (set_start("frame", 1.0), "start frame is not a whole number of at least 0"),
            (set_start("time", -0.04), "start time is not a number of at least 0"),
            (set_start("x", None), "start x and y must be two numbers or both null"),
            (lambda item: item["end"].__setitem__("y", "0.4"),
             "end x and y must be two numbers or both null"),
            (lambda item: item.__setitem__("period", 0), "period is not a whole number from 1 to 9"),
            (lambda item: item.__setitem__("to", {"id": "A2"}),
             "to must be null or an object with a text name and a text id"),
        ]
        for change, message in cases:
            with self.subTest(message=message):
                match = Match()
                change(match.events[0])
                code, out, _ = match.run()
                self.assertEqual(code, 1)
                self.assertEqual(problems(out), ["events.json 1 layout error: " + message])
        match = Match()
        match.events[0] = 7
        self.assertEqual(problems(match.run()[1]),
                         ["events.json 1 layout error: the event is not a JSON object"])
        match = Match()
        match.raw["events.json"] = b"[]"
        code, out, _ = match.run()
        self.assertEqual(out, INFO_META + "events.json - layout error: the top level must be a"
                         " JSON object with a data list\nresult errors=1 warnings=0 infos=5\n"
                         + FOOTER + "\n")

    def test_frame_range(self) -> None:
        match = Match()
        match.events[7]["end"]["frame"] = 11
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 8 frame-range error: end frame 11 has no usable tracking line"
            " (frames 1 to 10)",
            "events.json 8 period error: period 2, but end frame 11 is in no half",
        ])

    def test_period(self) -> None:
        match = Match()
        match.events[2]["period"] = 2
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 3 period error: period 2, but start frame 3 is in period 1",
            "events.json 3 period error: period 2, but end frame 3 is in period 1",
        ])

    def test_order(self) -> None:
        match = Match()
        x, y = spot("B1", 1)
        match.events[2]["start"].update({"frame": 1, "x": float(x), "y": float(y)})
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 3 order error: start frame 1 is lower than start frame 2 of event 2",
        ])

    def test_player_unknown(self) -> None:
        match = Match()
        match.events[1]["from"]["id"] = "Z9"
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            'events.json 2 player-unknown error: from "Z9" is not in Players',
        ])
        self.assertIn("6 start positions and 5 end positions compared", out)
        match = Match()
        match.events[0]["to"]["id"] = "Z8"
        self.assertEqual(problems(match.run()[1]), [
            'events.json 1 player-unknown error: to "Z8" is not in Players',
        ])

    def test_player_absent(self) -> None:
        match = Match()
        x, y = spot("A3", 6)
        match.events[4]["from"]["id"] = "A3"
        match.events[4]["start"].update({"x": float(x), "y": float(y)})
        frame, players, ball = match.track[1].split(":")
        cells = players.split(";")
        cells[1] = "NaN,NaN"
        match.track[1] = ":".join([frame, ";".join(cells), ball])
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 1 player-absent error: to A2 has no tracked position on end frame 2",
            "events.json 2 player-absent error: from A2 has no tracked position on start frame 2",
            "events.json 5 player-absent error: from A3 is not in block 2 on start frame 6",
        ])
        self.assertIn("8 events; 5 start positions and 4 end positions compared", out)

    def test_start_mismatch(self) -> None:
        match = Match()
        match.events[3]["start"]["x"] = 0.55
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 4 start-mismatch error: from B1 is at (0.54000, 0.55000) on start"
            " frame 4; the event says (0.55, 0.55)",
        ])
        self.assertIn("would put 4 of 7 start positions", out)
        match = Match()
        match.events[3]["start"]["x"] = 0.5404
        self.assertEqual(match.run()[0], 0)

    def test_end_mismatch(self) -> None:
        match = Match()
        match.events[3]["end"]["y"] = 0.59
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 4 end-mismatch error: to B2 is at (0.65000, 0.60000) on end frame 5;"
            " the event says (0.65, 0.59)",
        ])

    def test_identity_swap(self) -> None:
        match = Match()
        match.exchange("A1", "A2", 6)
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 5 start-mismatch error: from A2 is at (0.26000, 0.40000) on start"
            " frame 6; the event says (0.16, 0.35)",
            "events.json 6 end-mismatch error: to A1 is at (0.18000, 0.35000) on end frame 8;"
            " the event says (0.28, 0.4)",
            "events.json 8 start-mismatch error: from A2 is at (0.29000, 0.40000) on start"
            " frame 9; the event says (0.19, 0.35)",
            "events.json 8 end-mismatch error: to A1 is at (0.20000, 0.35000) on end frame 10;"
            " the event says (0.3, 0.4)",
            "events.json - identity-swap error: exchanging A1 and A2 from frame 6 (the start of"
            " block 2) makes all 4 mismatching positions agree; the files do not say which one"
            " is wrong",
        ])
        match.exchange("A1", "A2", 6)
        self.assertEqual(match.run()[0], 0)

    def test_no_swap_across_teams(self) -> None:
        match = Match()
        match.exchange("A1", "B1", 6)
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out), [
            "events.json 5 start-mismatch error: from B1 is at (0.56000, 0.55000) on start"
            " frame 6; the event says (0.16, 0.35)",
            "events.json 8 start-mismatch error: from B1 is at (0.59000, 0.55000) on start"
            " frame 9; the event says (0.19, 0.35)",
        ])

    def test_no_swap_when_one_event_stays_wrong(self) -> None:
        match = Match()
        match.exchange("A1", "A2", 6)
        match.events[3]["start"]["x"] = 0.55
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertNotIn("identity-swap", out)
        self.assertEqual(len(problems(out)), 5)


class CliTests(unittest.TestCase):
    def test_usage_errors(self) -> None:
        cases = [
            ([], "--metadata is required"),
            (["--json", "--json"], "--json given twice"),
            (["--metadata"], "--metadata needs a file name"),
            (["--metadata", "a", "--metadata", "b"], "--metadata given twice"),
            (["--tracking", "t"], "--metadata is required"),
            (["--metadata", "m"], "--tracking is required"),
            (["--metadata", "--tracking"], "--tracking is required"),
            (["-x"], "unexpected argument -x"),
            (["--metadata", "m", "--tracking", "t", "--events"], "--events needs a file name"),
            (["--events", "e", "--events", "f"], "--events given twice"),
        ]
        for argv, message in cases:
            with self.subTest(argv=argv):
                self.assertEqual(Match().run(argv=argv), (2, "", "error: %s\n%s\n" % (message, USAGE)))
        self.assertEqual(USAGE, "usage: python3 -B -m epts_segment_check [--json] --metadata"
                         " META.xml --tracking TRACKING.txt [--events EVENTS.json]")

    def test_input_errors(self) -> None:
        cases = [
            ("meta.xml", b"<main>\xff</main>", "the file is not UTF-8"),
            ("meta.xml", b'<?xml version="1.0"?><!DOCTYPE main [<!ENTITY a "b">]><main/>',
             "the file contains <!; DOCTYPE, ENTITY, comment and CDATA sections are not read"),
            ("meta.xml", b"<main><!-- note --></main>",
             "the file contains <!; DOCTYPE, ENTITY, comment and CDATA sections are not read"),
            ("meta.xml", b"<main>\n<Metadata>\n</main>\n", "the file is not well-formed XML (line 3)"),
            ("meta.xml", b"", "the file is not well-formed XML (line 1)"),
            ("events.json", b'{"data": ["\xff"]}', "the file is not UTF-8"),
            ("events.json", b'{"data": [}\n', "the file is not valid JSON (line 1, column 11)"),
            ("events.json", b'{"data": [], "data": []}', 'key "data" appears twice in one object'),
            ("events.json", b'{"data": [NaN]}', "NaN is not a JSON number"),
            ("events.json", b'{"data": [1e999]}', 'number "1e999" is too large'),
            ("events.json", b'{"data": [1234567890123456789]}',
             'number "1234567890123456789" has more than 18 digits'),
            ("events.json", b'{"data": [' + b"1" * 5000 + b"]}",
             'number "' + "1" * 40 + '" has more than 18 digits'),
            ("events.json", b"[" * 100000, "the JSON nests too deeply"),
            ("events.json", b"[" * 65 + b"]" * 65, "the JSON nests too deeply"),
            ("events.json", b'{"a":' * 65 + b"1" + b"}" * 65, "the JSON nests too deeply"),
            ("events.json", b'{"a": "\\\\"' + b"[" * 65, "the JSON nests too deeply"),
            ("events.json", b'"' + b"[" * 200, "the file is not valid JSON (line 1, column 1)"),
            ("track.txt", b"1:0.1,0.2:0.5,0.5\n2:\xc3\xa9\n", "line 2 is not ASCII"),
        ]
        for name, data, message in cases:
            with self.subTest(message=message, name=name):
                match = Match()
                match.raw[name] = data
                self.assertEqual(match.run(), (2, "", "%s: input error: %s\n" % (name, message)))

        def refuse(path: str) -> io.BytesIO:
            if path == "track.txt":
                raise InputError(path, "cannot read the file")
            return io.BytesIO(b"")

        out, err = io.StringIO(), io.StringIO()
        code = main(["--metadata", "m", "--tracking", "track.txt"], out, err, opener=refuse)
        self.assertEqual((code, out.getvalue(), err.getvalue()),
                         (2, "", "track.txt: input error: cannot read the file\n"))

    def test_not_shown_cap(self) -> None:
        match = Match()
        match.events.extend([7] * (MAX_SHOWN + 2))
        code, out, _ = match.run()
        self.assertEqual(code, 1)
        self.assertEqual(problems(out)[-2:], [
            "events.json 18 layout error: the event is not a JSON object",
            "events.json - layout error: 2 more not shown",
        ])
        self.assertEqual(len(problems(out)), MAX_SHOWN + 1)
        self.assertIn("events info: 20 events;", out)
        self.assertIn("result errors=12 warnings=0 infos=7", out)

    def test_json_output(self) -> None:
        match = Match()
        match.events[4]["start"]["x"] = 0.55
        code, out, err = match.run(json_out=True)
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("}\n"))
        report = json.loads(out)
        self.assertEqual(list(report), ["files", "findings", "not_shown", "errors", "warnings",
                                        "infos", "not_checked"])
        self.assertEqual(report["files"], {"metadata": "meta.xml", "tracking": "track.txt",
                                           "events": "events.json"})
        self.assertEqual(report["findings"][5], {
            "file": "events.json", "line": "5", "check": "start-mismatch", "severity": "error",
            "message": "from A1 is at (0.16000, 0.35000) on start frame 6; the event says"
                       " (0.55, 0.35)"})
        self.assertEqual(len(report["findings"]), 8)
        self.assertEqual((report["not_shown"], report["errors"], report["warnings"],
                          report["infos"], report["not_checked"]), ([], 1, 0, 7, FOOTER))
        code, out, _ = Match().run(with_events=False, json_out=True)
        self.assertEqual(json.loads(out)["files"]["events"], None)
        self.assertEqual(code, 0)

    def test_exact_tolerance_boundary_uses_decimal_comparison(self) -> None:
        match = Match()
        match.events[0]["start"]["x"] = 0.1105
        code, out, err = match.run()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(problems(out), [])

        match_neg = Match()
        match_neg.events[0]["start"]["x"] = 0.1095
        code, out, err = match_neg.run()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(problems(out), [])

        match_over = Match()
        match_over.events[0]["start"]["x"] = 0.110501
        code, out, err = match_over.run()
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(len(problems(out)), 1)
        self.assertIn("start-mismatch error:", problems(out)[0])

    def test_high_precision_event_coordinate_past_tolerance(self) -> None:
        match = Match()
        match.raw["events.json"] = json.dumps({"data": match.events, "metadata": {}}).replace(
            '"x": 0.11', '"x": 0.11050000000000000001', 1
        ).encode("utf-8")
        code, out, err = match.run()
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(len(problems(out)), 1)
        self.assertIn("start-mismatch error:", problems(out)[0])
        self.assertIn("0.11050000000000000001", problems(out)[0])

        match_deep = Match()
        match_deep.raw["events.json"] = json.dumps({"data": match_deep.events, "metadata": {}}).replace(
            '"x": 0.11', '"x": 0.11050000000000000000000000000001', 1
        ).encode("utf-8")
        code2, out2, err2 = match_deep.run()
        self.assertEqual((code2, err2), (1, ""))
        self.assertEqual(len(problems(out2)), 1)
        self.assertIn("start-mismatch error:", problems(out2)[0])


if __name__ == "__main__":
    unittest.main()
