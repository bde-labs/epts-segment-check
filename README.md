# epts-segment-check

Check that one saved football match's metadata, tracking, and events files agree.

[![Checks](https://github.com/bde-labs/epts-segment-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/epts-segment-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own match files
uvx --from git+https://github.com/bde-labs/epts-segment-check epts-segment-check --metadata META.xml --tracking TRACKING.txt

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/epts-segment-check
epts-segment-check --metadata META.xml --tracking TRACKING.txt --events EVENTS.json

# Or clone the repository and run the module
git clone https://github.com/bde-labs/epts-segment-check.git && cd epts-segment-check
python3 -B -m epts_segment_check --metadata META.xml --tracking TRACKING.txt
```

This repository ships no match file. The tests build tiny made-up matches in memory. A run with no files exits 2:

```
error: --metadata is required
usage: python3 -B -m epts_segment_check [--json] --metadata META.xml --tracking TRACKING.txt [--events EVENTS.json]
```

An offline checker for one saved football match in the Metrica Sports sample
format for FIFA EPTS data: a metadata XML file, a tracking text file and, if
you have it, a JSON events file. It tests whether the three files agree with
each other.

Engineering demo. It checks that the files agree with each other, not whether
they are right about the match, and it says nothing about how well anyone
played. When the files disagree it does not say which one is wrong and it
never changes a file. Metrica Sports' files and FIFA's EPTS documentation
win. The file format is Metrica Sports' public sample data format; this
project is not made by or linked to Metrica Sports or FIFA.

## Run

    python3 -B -m epts_segment_check [--json] --metadata META.xml --tracking TRACKING.txt [--events EVENTS.json]

The tool only reads the files you give it. It reads the tracking file one
line at a time and keeps only the frames that events name. It never opens a
network connection and never writes a file.

Output: one line per finding, `<file> <place> <check-id> <severity>: <message>`.
`<place>` is the line number (from 1) in the tracking file, the event's place
in the `data` list (from 1) in the events file, and `-` for a finding about a
whole file. Then a `result` line and a `not checked:` line. At most 10
findings of one check are shown for each file; the rest are counted in a
`more not shown` line and in the result line. `--json` prints the same as one
JSON object.

Exit codes: 0 no error finding, 1 at least one error, 2 a usage error or a
file that cannot be read (it cannot be opened, is too large, is not UTF-8 or
ASCII, is not well-formed XML or JSON, the XML holds a DOCTYPE, entity,
comment or CDATA section, or the JSON has a repeated key, `NaN`, a number
that is too large, or nests too deeply).

## How the format works

The metadata lists the players and, in `DataFormatSpecification` blocks, the
order in which each tracking line gives the players' x and y. Each block
covers a range of frames, and a new block starts when the players on the
pitch change. A tracking line is `frame:x,y;x,y;...:ballx,bally`, read with
the block that holds its frame. Reading every line with the first block's
order puts one player's movement on another without any error, so the tool
counts how many event positions that would get wrong.

## Checks

Metadata:

- `layout`: the elements the tool reads (frame rate, half start and end
  frames, players, player channels, blocks). Anything else is an error, never
  a guess, and nothing more is checked.
- `unknown-player`: a channel names a player who is not in `Players`.
- `segment-gap`: the blocks must join with no gap or overlap, from the first
  half's start frame to the last half's end frame.
- `frame-rate`, `periods`, `players`, `order-changes`: information lines.

Tracking file:

- `layout`: each line, every position a number or `NaN`.
- `frame-gap`: frames rise by exactly 1 from the first block's start frame to
  the last block's end frame.
- `segment-gap`: a frame that is in no block.
- `segment-width`: a line with a different number of players than its block.
- `tracking`: an information line.

Events file:

- `layout`: the shape of each event.
- `frame-range`, `period`, `order`: each start and end frame has a usable
  tracking line and lies in the event's half, and start frames never go down.
- `player-unknown`, `player-absent`: the `from` and `to` players are in the
  metadata, in the block of the frame, and have a tracked position there.
- `start-mismatch`, `end-mismatch`: the `from` player is at the event's start
  position on the start frame, and the `to` player is at the end position on
  the end frame, within 0.0005 in x and in y. The ball is never used.
- `identity-swap`: when exchanging two players of one team, from the start of
  the block of the first mismatch, makes every compared position agree, one
  line names the two players. Nothing is corrected.
- `events`, `naive-order`: information lines with the number of positions
  compared and how many start positions the first block's order gets wrong.

## Test

    bash check

The tests build tiny made-up matches in memory (seven players, two blocks of
five frames with one substitution, eight events) with invented numbers. No
Metrica file is included.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/epts-segment-check/issues) or start a [discussion](https://github.com/bde-labs/epts-segment-check/discussions). Run `bash check` from the repository root to verify all tests offline.
