"""Inspect ATT events in explicitly selected btsnoop capture layouts.

The Nov 9 prefixed file and Nov 10 R10 file have different framing.
This is not a universal BLE sniffer or L2CAP reassembler. Never treat a
truncated PDU or a continuation fragment as a complete ATT value.
"""

from __future__ import annotations

import argparse
import math
import struct
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

CAPTURES = Path(__file__).resolve().parent / "captures"
RECORD = struct.Struct(">IIIIQ")
VALUE_OPS = {0x12, 0x52, 0x1B, 0x1D}
OP_NAMES = {0x12: "write-request", 0x52: "write-command",
            0x1B: "notification", 0x1D: "indication"}


@dataclass(frozen=True, slots=True)
class AttEvent:
    timestamp_us: int
    connection: int
    opcode: int
    handle: int
    payload: bytes
    complete: bool


def btsnoop_packets(
    data: bytes, *, offset: int, prefixed: bool = False
) -> Iterator[tuple[int, bytes, bool]]:
    """Yield relative time, HCI bytes and recorder length consistency.

    Offsets are explicit: standard btsnoop normally starts at 16, the
    historical Nov 9 file at 12, and recovered R10 records at 44.
    Nov 9 original-length and timestamp fields are unreliable; use its
    relative timestamp prefix and leave actual PDU checks to decode_att.
    """
    if data[:8] != b"btsnoop\x00" or not 8 <= offset <= len(data):
        raise ValueError("Invalid btsnoop magic or record offset")
    initial: int | None = None
    while offset < len(data):
        if len(data) - offset < RECORD.size:
            raise ValueError(f"Truncated record header at offset {offset}")
        original, included, _, _, timestamp = RECORD.unpack_from(data, offset)
        start = offset + RECORD.size
        end = start + included
        if included == 0 or end > len(data):
            raise ValueError(f"Invalid record length at offset {offset}")
        packet = data[start:end]
        if prefixed:
            if len(packet) < 5:
                raise ValueError(f"Missing timestamp or HCI type at offset {offset}")
            timestamp = int.from_bytes(packet[:4], "big")
            packet = packet[4:]
        if initial is None:
            initial = timestamp
        relative = timestamp - initial
        if prefixed:
            relative &= 0xFFFFFFFF
        yield relative, packet, prefixed or original == included
        offset = end


def decode_att(
    timestamp: int, packet: bytes, recorder_complete: bool
) -> AttEvent | None:
    """Decode a captured, initial ACL fragment on the ATT fixed CID only."""
    if len(packet) < 9 or packet[0] != 2:
        return None
    flags, acl_length = struct.unpack_from("<HH", packet, 1)
    if (flags >> 12) & 3 == 1:
        return None  # continuation, not a new L2CAP header
    l2cap_length, cid = struct.unpack_from("<HH", packet, 5)
    if cid != 4 or l2cap_length < 3 or len(packet) < 12:
        return None
    att = packet[9: min(9 + l2cap_length, 5 + acl_length)]
    if len(att) < 3 or att[0] not in VALUE_OPS:
        return None
    complete = (
        recorder_complete and len(packet) == 5 + acl_length
        and acl_length == l2cap_length + 4 and len(att) == l2cap_length
    )
    return AttEvent(
        timestamp, flags & 0xFFF, att[0], int.from_bytes(att[1:3], "little"),
        att[3:], complete,
    )


def connection_boundary(packet: bytes, connection: int) -> bool:
    """Recognise successful HCI connect/disconnect events for this handle."""
    if len(packet) < 6 or packet[0] != 4 or len(packet) != 3 + packet[2]:
        return False
    if packet[1] == 0x05 and len(packet) >= 7 and packet[3] == 0:
        return int.from_bytes(packet[4:6], "little") == connection
    if (packet[1] == 0x3E and len(packet) >= 7
            and packet[3] in (0x01, 0x0A) and packet[4] == 0):
        return int.from_bytes(packet[5:7], "little") == connection
    return False


def events(
    data: bytes, *, offset: int, prefixed: bool, connection: int,
    start_us: int = 0, end_us: int | None = None,
) -> list[AttEvent]:
    if start_us < 0 or (end_us is not None and end_us < start_us):
        raise ValueError("Invalid capture time interval")
    result: list[AttEvent] = []
    boundary = False
    for timestamp, packet, complete in btsnoop_packets(
        data, offset=offset, prefixed=prefixed
    ):
        if timestamp < start_us or (end_us is not None and timestamp > end_us):
            continue
        if complete and result and connection_boundary(packet, connection):
            boundary = True
        event = decode_att(timestamp, packet, complete)
        if event is not None and event.connection == connection:
            if boundary:
                raise ValueError(
                    "Connection handle reused; narrow the capture interval"
                )
            result.append(event)
    return result


def write_fixture(path: Path, selected: list[AttEvent], data_handle: int,
                  command_handle: int) -> None:
    """Write complete DATA and COMMAND writes only; never overwrite evidence."""
    path = path.resolve()
    if not path.is_relative_to(CAPTURES.resolve()):
        raise ValueError("Export must be under ignored research/captures/")
    writes = [e for e in selected if e.complete and e.handle == command_handle
              and e.opcode in (0x12, 0x52)]
    notifications = [e for e in selected if e.complete and e.handle == data_handle
                     and e.opcode == 0x1B and e.payload]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        out.write(
            "# DATA-only extraction; partial PDUs excluded. Review before promotion.\n"
        )
        for event in writes:
            out.write(f"# COMMAND WRITE: [{event.timestamp_us / 1e6:+.6f}] "
                      f"{event.payload.hex(' ')}\n")
        out.write("--- NOTIFICATIONS ---\n")
        for event in notifications:
            out.write(f"[{event.timestamp_us / 1e6:+.6f}] {len(event.payload)} "
                      f"{event.payload.hex(' ')}\n")


def summarize(selected: list[AttEvent], data_handle: int, command_handle: int) -> None:
    counts = Counter((e.handle, e.opcode, e.complete) for e in selected)
    for (handle, opcode, complete), count in sorted(counts.items()):
        print(f"handle=0x{handle:04x} {OP_NAMES[opcode]} "
              f"length-consistent={complete} count={count}")
    data = [e for e in selected if e.handle == data_handle and e.opcode == 0x1B]
    print(
        f"DATA notifications={len(data)} "
        f"retained bytes={sum(len(e.payload) for e in data)}"
    )
    print(f"DATA length-consistent={sum(e.complete for e in data)}")
    writes = [e for e in selected if e.handle == command_handle and e.complete
              and e.opcode in (0x12, 0x52)]
    params = [e.payload[1:] for e in writes if len(e.payload) == 5
              and e.payload[0] == 6]
    hints = [int.from_bytes(e.payload[1:], "little") for e in selected
             if e.handle == command_handle and e.opcode == 0x1D
             and e.complete and len(e.payload) == 5 and e.payload[0] == 5]
    print(f"06 parameters={len(params)} distinct={len(set(params))}")
    if hints and data:
        byte_matches = count_matches = 0
        for event in selected:
            if (event.handle != command_handle or event.opcode != 0x1D
                    or not event.complete or len(event.payload) != 5
                    or event.payload[0] != 5):
                continue
            hint = int.from_bytes(event.payload[1:], "little")
            remaining = [d for d in data if d.timestamp_us > event.timestamp_us]
            byte_matches += hint == sum(len(d.payload) for d in remaining)
            count_matches += hint == len(remaining)
        print(f"05 matches retained bytes={byte_matches}/{len(hints)} "
              f"notification count={count_matches}/{len(hints)}")
    if hints:
        print(f"05 hints={len(hints)} min={min(hints)} max={max(hints)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--format", required=True, choices=["standard", "nov9", "r10"])
    parser.add_argument("--offset", type=int, help="Override record start offset")
    parser.add_argument("--connection", required=True, type=lambda v: int(v, 0))
    parser.add_argument("--data-handle", type=lambda v: int(v, 0), default=0x28)
    parser.add_argument("--command-handle", type=lambda v: int(v, 0), default=0x25)
    parser.add_argument("--start-seconds", type=float)
    parser.add_argument("--end-seconds", type=float)
    parser.add_argument("--timeline", action="store_true")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    start, end = args.start_seconds, args.end_seconds
    if (start is None) != (end is None):
        parser.error("Supply both --start-seconds and --end-seconds")
    if (args.export or args.format == "nov9") and start is None:
        parser.error("Select an explicit connection lifetime for this operation")
    if start is not None and end is not None and (
        not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start
    ):
        parser.error("Invalid capture time interval")
    offset = args.offset if args.offset is not None else {
        "standard": 16, "nov9": 12, "r10": 44,
    }[args.format]
    selected = events(args.capture.read_bytes(), offset=offset,
                      prefixed=args.format == "nov9", connection=args.connection,
                      start_us=int(start * 1e6) if start is not None else 0,
                      end_us=int(end * 1e6) if end is not None else None)
    summarize(selected, args.data_handle, args.command_handle)
    if args.timeline:
        for event in selected:
            payload = (event.payload.hex(" ") if event.handle in
                       (args.data_handle, args.command_handle) else "[redacted]")
            print(f"{event.timestamp_us / 1e6:+.6f} {OP_NAMES[event.opcode]} "
                  f"0x{event.handle:04x} complete={event.complete} {payload}")
    if args.export:
        write_fixture(args.export, selected, args.data_handle, args.command_handle)


if __name__ == "__main__":
    main()
