#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gipi_models import GPMetadata, TrackMeta
from gp_parser_universal import parse_gp_universal as parse_gp_metadata

DEFAULT_PPQ = 480
DEFAULT_PITCH_BEND_RANGE = 2
SLIDE_SHIFT_TO_NOTE = 0x01
SLIDE_LEGATO_TO_NOTE = 0x02
SLIDE_OUT_DOWN = 0x04
SLIDE_OUT_UP = 0x08
SLIDE_IN_FROM_BELOW = 0x10
SLIDE_IN_FROM_ABOVE = 0x20


def _var_len(value: int) -> bytes:
    if value < 0:
        raise ValueError("delta-time cannot be negative")
    buf = [value & 0x7F]
    value >>= 7
    while value:
        buf.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(buf))


def _meta_event(meta_type: int, payload: bytes) -> bytes:
    return bytes([0xFF, meta_type]) + _var_len(len(payload)) + payload


def _midi_event(status: int, data: bytes) -> bytes:
    return bytes([status]) + data


def _cc_event(channel: int, controller: int, value: int) -> bytes:
    return _midi_event(0xB0 | channel, bytes([controller & 0x7F, value & 0x7F]))


def _pitch_bend_event(channel: int, value_14bit: int) -> bytes:
    normalized = max(0, min(16383, value_14bit))
    lsb = normalized & 0x7F
    msb = (normalized >> 7) & 0x7F
    return _midi_event(0xE0 | channel, bytes([lsb, msb]))


def _track_chunk(events: list[tuple[int, bytes]]) -> bytes:
    events_sorted = sorted(events, key=lambda item: item[0])
    out = bytearray()
    previous_tick = 0
    for abs_tick, payload in events_sorted:
        delta = abs_tick - previous_tick
        out.extend(_var_len(delta))
        out.extend(payload)
        previous_tick = abs_tick
    out.extend(_var_len(0))
    out.extend(_meta_event(0x2F, b""))  # End of Track
    return b"MTrk" + len(out).to_bytes(4, "big") + bytes(out)


def _header_chunk(track_count: int, ppq: int) -> bytes:
    body = b"\x00\x01" + track_count.to_bytes(2, "big") + ppq.to_bytes(2, "big")
    return b"MThd" + (6).to_bytes(4, "big") + body


def _song_origin_tick(song: GPMetadata) -> int:
    candidates: list[int] = []
    candidates.extend(event.tick_960 for event in song.tempo_events)
    candidates.extend(event.tick_960 for event in song.time_signature_events)
    for track in song.tracks:
        candidates.extend(note.tick_960 for note in track.notes)
    return min(candidates) if candidates else 0


def _build_meta_track(song: GPMetadata, ppq: int, origin_960: int) -> bytes:
    events: list[tuple[int, bytes]] = [(0, _meta_event(0x03, song.title.encode("utf-8", errors="replace")))]

    for tempo_event in sorted(song.tempo_events, key=lambda item: item.tick_960):
        mpqn = max(1, round(60_000_000 / max(1, tempo_event.bpm)))
        tick = _to_ppq_ticks(tempo_event.tick_960, ppq, origin_960)
        events.append((tick, _meta_event(0x51, mpqn.to_bytes(3, "big"))))

    previous_time_signature: tuple[int, int] | None = None
    for ts_event in sorted(song.time_signature_events, key=lambda item: item.tick_960):
        numerator = max(1, ts_event.numerator)
        denominator = ts_event.denominator
        if denominator <= 0 or (denominator & (denominator - 1)) != 0:
            denominator = 4
        signature = (numerator, denominator)
        if signature == previous_time_signature:
            continue
        previous_time_signature = signature
        denominator_pow = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4, 32: 5, 64: 6}.get(denominator, 2)
        tick = _to_ppq_ticks(ts_event.tick_960, ppq, origin_960)
        events.append((tick, _meta_event(0x58, bytes([numerator, denominator_pow, 24, 8]))))
    return _track_chunk(events)


def _assign_midi_channels(tracks: list[TrackMeta]) -> list[int]:
    playable_channels = [channel for channel in range(16) if channel != 9]
    next_index = 0
    assigned: list[int] = []
    for track in tracks:
        is_drum = track.gm_channel_1 == 9 or track.gm_channel_2 == 9
        if is_drum:
            assigned.append(9)
            continue
        channel = playable_channels[next_index % len(playable_channels)]
        assigned.append(channel)
        next_index += 1
    return assigned


def _to_ppq_ticks(tick_960: int, ppq: int, origin_960: int) -> int:
    return max(0, round((tick_960 - origin_960) * ppq / 960))


def _build_track_chunk(track: TrackMeta, channel: int, ppq: int, origin_960: int) -> bytes:
    bend_range = _calculate_track_bend_range(track)
    events: list[tuple[int, bytes]] = [
        (0, _meta_event(0x03, track.name.encode("utf-8", errors="replace"))),
    ]
    if channel != 9:
        events.extend(
            [
                (0, _cc_event(channel, 101, 0)),
                (0, _cc_event(channel, 100, 0)),
                (0, _cc_event(channel, 6, bend_range)),
                (0, _cc_event(channel, 38, 0)),
                (0, _cc_event(channel, 101, 127)),
                (0, _cc_event(channel, 100, 127)),
                (0, _pitch_bend_event(channel, 8192)),
            ]
        )
    if track.instrument_program is not None and channel != 9:
        program = max(0, min(127, track.instrument_program))
        events.append((0, _midi_event(0xC0 | channel, bytes([program]))))
    next_note_on_string = _build_next_note_on_string_map(track.notes)
    for note in track.notes:
        start_tick = _to_ppq_ticks(note.tick_960, ppq, origin_960)
        end_tick = _to_ppq_ticks(note.tick_960 + note.duration_960, ppq, origin_960)
        if end_tick <= start_tick:
            end_tick = start_tick + 1
        events.append((start_tick, _midi_event(0x90 | channel, bytes([note.midi_note, note.velocity]))))
        for layer_pitch, layer_velocity in _harmonic_layer_notes(note.midi_note, note.velocity, note.harmonic_type):
            events.append((start_tick, _midi_event(0x90 | channel, bytes([layer_pitch, layer_velocity]))))
            events.append((end_tick, _midi_event(0x80 | channel, bytes([layer_pitch, 0]))))
        if channel != 9:
            has_pitch_mod = False
            if note.bend_points:
                has_pitch_mod = True
                for bend_point in note.bend_points:
                    bend_tick = start_tick + round((end_tick - start_tick) * (bend_point.position_0_60 / 60.0))
                    bend_14 = _bend_raw_to_midi_value(bend_point.value_raw, bend_range)
                    events.append((bend_tick, _pitch_bend_event(channel, bend_14)))
            elif note.slide_type:
                slide_delta = _estimate_slide_delta_semitones(note, next_note_on_string.get(id(note)))
                if slide_delta:
                    has_pitch_mod = True
                    slide_start = start_tick
                    slide_end = max(start_tick + 1, end_tick - 1)
                    if note.slide_type & (SLIDE_SHIFT_TO_NOTE | SLIDE_LEGATO_TO_NOTE):
                        slide_start = start_tick + max(1, (end_tick - start_tick) // 4)
                    if note.slide_type & (SLIDE_IN_FROM_BELOW | SLIDE_IN_FROM_ABOVE):
                        incoming = -2.0 if (note.slide_type & SLIDE_IN_FROM_BELOW) else 2.0
                        events.append((start_tick, _pitch_bend_event(channel, _semitone_to_midi_value(incoming, bend_range))))
                    else:
                        events.append((slide_start, _pitch_bend_event(channel, 8192)))
                    events.append((slide_end, _pitch_bend_event(channel, _semitone_to_midi_value(slide_delta, bend_range))))
            if note.vibrato and (end_tick - start_tick) > 6:
                has_pitch_mod = True
                for tick, value in _build_vibrato_curve(start_tick, end_tick, bend_range):
                    events.append((tick, _pitch_bend_event(channel, value)))
            if has_pitch_mod:
                events.append((end_tick, _pitch_bend_event(channel, 8192)))
        events.append((end_tick, _midi_event(0x80 | channel, bytes([note.midi_note, 0]))))
    return _track_chunk(events)


def _bend_raw_to_midi_value(raw_value: int, bend_range_semitones: int) -> int:
    semitone = raw_value / 25.0
    return _semitone_to_midi_value(semitone, bend_range_semitones)


def _semitone_to_midi_value(semitone: float, bend_range_semitones: int) -> int:
    if bend_range_semitones <= 0:
        bend_range_semitones = DEFAULT_PITCH_BEND_RANGE
    normalized = semitone / float(bend_range_semitones)
    return int(round(8192 + (normalized * 8192)))


def _calculate_track_bend_range(track: TrackMeta) -> int:
    max_semitone = 0.0
    for note in track.notes:
        for point in note.bend_points:
            max_semitone = max(max_semitone, abs(point.value_raw / 25.0))
        if note.slide_type & (SLIDE_SHIFT_TO_NOTE | SLIDE_LEGATO_TO_NOTE):
            max_semitone = max(max_semitone, 12.0)
        if note.slide_type & (SLIDE_OUT_DOWN | SLIDE_OUT_UP | SLIDE_IN_FROM_BELOW | SLIDE_IN_FROM_ABOVE):
            max_semitone = max(max_semitone, 2.0)
    if max_semitone <= 0:
        return DEFAULT_PITCH_BEND_RANGE
    return max(DEFAULT_PITCH_BEND_RANGE, min(24, int(math.ceil(max_semitone))))


def _build_next_note_on_string_map(notes: list) -> dict[int, object]:
    by_string: dict[int, list] = {}
    for note in notes:
        by_string.setdefault(note.string, []).append(note)
    mapping: dict[int, object] = {}
    for string_notes in by_string.values():
        string_notes.sort(key=lambda note: note.tick_960)
        for idx, note in enumerate(string_notes[:-1]):
            mapping[id(note)] = string_notes[idx + 1]
    return mapping


def _estimate_slide_delta_semitones(note, next_note) -> int:
    slide_type = note.slide_type
    if (slide_type & (SLIDE_SHIFT_TO_NOTE | SLIDE_LEGATO_TO_NOTE)) and next_note is not None:
        if next_note.tick_960 <= (note.tick_960 + max(note.duration_960 * 2, 960)):
            delta = next_note.fret - note.fret
            return max(-12, min(12, delta))
    if slide_type & SLIDE_OUT_UP:
        return 2
    if slide_type & SLIDE_OUT_DOWN:
        return -2
    if slide_type & SLIDE_IN_FROM_BELOW:
        return 0
    if slide_type & SLIDE_IN_FROM_ABOVE:
        return 0
    return 0


def _build_vibrato_curve(start_tick: int, end_tick: int, bend_range: int) -> list[tuple[int, int]]:
    length = end_tick - start_tick
    if length <= 6:
        return []
    points = max(3, min(12, length // 20))
    amplitude_semitone = 0.25
    events: list[tuple[int, int]] = []
    for index in range(1, points):
        ratio = index / points
        tick = start_tick + round(length * ratio)
        semitone = math.sin(ratio * math.pi * 4.0) * amplitude_semitone
        events.append((tick, _semitone_to_midi_value(semitone, bend_range)))
    return events


def _harmonic_layer_notes(midi_note: int, velocity: int, harmonic_type: str | None) -> list[tuple[int, int]]:
    if not harmonic_type:
        return []
    layered: list[tuple[int, int]] = []
    if harmonic_type == "natural":
        base = midi_note - 12
        if base >= 0:
            layered.append((base, max(1, velocity - 24)))
        return layered
    if harmonic_type in {"artificial", "tapped", "pinch", "semi"}:
        high = midi_note + 12
        if high <= 127:
            layered.append((high, max(1, velocity - 20)))
        if harmonic_type == "semi":
            low = midi_note - 12
            if low >= 0:
                layered.append((low, max(1, velocity - 32)))
    return layered


def build_midi_type1_skeleton(song: GPMetadata, output_path: str | Path, ppq: int = DEFAULT_PPQ) -> Path:
    channels = _assign_midi_channels(song.tracks)
    origin_960 = _song_origin_tick(song)
    track_chunks = [_build_meta_track(song, ppq, origin_960)] + [
        _build_track_chunk(track, channel, ppq, origin_960)
        for track, channel in zip(song.tracks, channels, strict=True)
    ]
    midi_data = _header_chunk(track_count=len(track_chunks), ppq=ppq) + b"".join(track_chunks)
    output = Path(output_path)
    output.write_bytes(midi_data)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a MIDI Type 1 file from GP5 data (title, tempo, tracks, notes)."
    )
    parser.add_argument("input_file", help="Path to .gp5 file")
    parser.add_argument(
        "-o",
        "--output",
        help="Output .mid path (default: same name as input with .mid)",
    )
    parser.add_argument("--ppq", type=int, default=DEFAULT_PPQ, help="PPQ value, default 480")
    parser.add_argument(
        "--encoding",
        default="latin-1",
        help="String decoding for GP text fields (default: latin-1)",
    )
    args = parser.parse_args()

    input_path = Path(args.input_file)
    output_path = Path(args.output) if args.output else input_path.with_suffix(".mid")

    metadata = parse_gp_metadata(input_path, encoding=args.encoding)
    written = build_midi_type1_skeleton(metadata, output_path=output_path, ppq=max(24, args.ppq))

    print(f"Written MIDI skeleton: {written}")
    print(f"Title: {metadata.title}")
    print(f"Tempo: {metadata.tempo_bpm} BPM")
    if metadata.time_signature_events:
        ts0 = metadata.time_signature_events[0]
        print(f"Time Signature: {ts0.numerator}/{ts0.denominator}")
    else:
        print(f"Time Signature: {metadata.time_signature_numerator}/{metadata.time_signature_denominator}")
    print(f"Tempo Events: {len(metadata.tempo_events)}")
    print(f"Time Signature Events: {len(metadata.time_signature_events)}")
    print("Track channel/program mapping:")
    for track, channel in zip(metadata.tracks, _assign_midi_channels(metadata.tracks), strict=True):
        print(
            f"  - Track {track.number:02d} ch={channel:02d} "
            f"program={track.instrument_program} notes={len(track.notes)} name={track.name}"
        )


if __name__ == "__main__":
    main()
