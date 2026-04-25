from dataclasses import dataclass

class GPParseError(Exception):
    pass

@dataclass
class TrackMeta:
    number: int
    name: str
    gm_channel_1: int | None
    gm_channel_2: int | None
    instrument_program: int | None
    string_tunings: list[int]
    notes: list["NoteEvent"]

@dataclass
class NoteEvent:
    tick_960: int
    duration_960: int
    midi_note: int
    velocity: int
    string: int
    fret: int
    palm_mute: bool
    harmonic_type: str | None
    bend_points: list["BendPoint"]
    slide_type: int
    vibrato: bool

@dataclass
class BendPoint:
    position_0_60: int
    value_raw: int

@dataclass
class GPMetadata:
    version: str
    title: str
    tempo_bpm: int
    time_signature_numerator: int
    time_signature_denominator: int
    measures: int
    track_count: int
    tempo_events: list["TempoEvent"]
    time_signature_events: list["TimeSignatureEvent"]
    tracks: list[TrackMeta]

@dataclass
class TempoEvent:
    tick_960: int
    bpm: int

@dataclass
class TimeSignatureEvent:
    tick_960: int
    numerator: int
    denominator: int
