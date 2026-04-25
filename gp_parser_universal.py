#!/usr/bin/env python3
from __future__ import annotations
from pathlib import Path
import guitarpro

def parse_gp_universal(file_path: str | Path):
    """
    Use pyguitarpro to parse any GP version and map it to the 
    legacy GPMetadata/TrackMeta structures used by the skeleton builder.
    """
    gp_song = guitarpro.parse(str(file_path))
    
    # Legacy structures to maintain compatibility with gipi_midi_skeleton.py
    from gipi_models import GPMetadata, TrackMeta, NoteEvent, TempoEvent, TimeSignatureEvent
    
    # 1. Global Metadata
    first_ts = gp_song.measureHeaders[0].timeSignature if gp_song.measureHeaders else None
    metadata = GPMetadata(
        version=getattr(gp_song, 'version', 'Universal'),
        title=gp_song.title,
        tempo_bpm=gp_song.tempo,
        time_signature_numerator=first_ts.numerator if first_ts else 4,
        time_signature_denominator=first_ts.denominator.value if first_ts else 4,
        measures=len(gp_song.measureHeaders),
        track_count=len(gp_song.tracks),
        tracks=[],
        tempo_events=[],
        time_signature_events=[]
    )
    
    # 2. & 3. Events from Measure Headers
    metadata.tempo_events.append(TempoEvent(tick_960=0, bpm=gp_song.tempo))
    
    last_ts = (None, None)
    for mh in gp_song.measureHeaders:
        # Time Signature
        curr_ts = (mh.timeSignature.numerator, mh.timeSignature.denominator.value)
        if curr_ts != last_ts:
            metadata.time_signature_events.append(TimeSignatureEvent(
                tick_960=mh.start,
                numerator=curr_ts[0],
                denominator=curr_ts[1]
            ))
            last_ts = curr_ts
    
    # Check for tempo changes in beats (MixTableChange)
    for track in gp_song.tracks:
        for measure in track.measures:
            for voice in measure.voices:
                for beat in voice.beats:
                    if beat.effect.mixTableChange and beat.effect.mixTableChange.tempo:
                        metadata.tempo_events.append(TempoEvent(
                            tick_960=beat.start,
                            bpm=beat.effect.mixTableChange.tempo.value
                        ))
    
    # Sort and unique tempo events
    metadata.tempo_events.sort(key=lambda x: x.tick_960)
    unique_tempo = []
    last_bpm = -1
    for te in metadata.tempo_events:
        if te.bpm != last_bpm:
            unique_tempo.append(te)
            last_bpm = te.bpm
    metadata.tempo_events = unique_tempo

    # 4. Tracks & Notes
    for track in gp_song.tracks:
        t_meta = TrackMeta(
            number=track.number,
            name=track.name,
            instrument_program=track.instrument_program if hasattr(track, 'instrument_program') else 0,
            gm_channel_1=0,
            gm_channel_2=0,
            string_tunings=[], # Not strictly needed for MIDI skeleton
            notes=[]
        )
        
        for measure in track.measures:
            for voice in measure.voices:
                for beat in voice.beats:
                    for note in beat.notes:
                        ev = NoteEvent(
                            tick_960=beat.start, 
                            duration_960=beat.duration.time,
                            midi_note=note.realValue,
                            velocity=note.velocity,
                            string=note.string,
                            fret=note.value,
                            palm_mute=getattr(note.effect, 'isPalmMuted', False),
                            harmonic_type=None, # Simplified for now
                            bend_points=[],
                            slide_type=0,
                            vibrato=getattr(note.effect, 'vibrato', False)
                        )
                        t_meta.notes.append(ev)
                
        metadata.tracks.append(t_meta)
        
    return metadata
