#!/usr/bin/env python3
from __future__ import annotations
from pathlib import Path
import guitarpro
import zipfile
import xml.etree.ElementTree as ET

def parse_gp_universal(file_path: str | Path):
    file_path = Path(file_path)
    if file_path.suffix.lower() in ['.gp3', '.gp4', '.gp5']:
        return _parse_with_pyguitarpro(file_path)
    else:
        try:
            return _parse_gp_modern_xml(file_path)
        except Exception:
            return _parse_with_pyguitarpro(file_path)

def _parse_gp_modern_xml(file_path: Path):
    from gipi_models import GPMetadata, TrackMeta, NoteEvent, TempoEvent, TimeSignatureEvent
    
    with zipfile.ZipFile(file_path, 'r') as zip_ref:
        gpif_path = next((n for n in zip_ref.namelist() if n.lower().endswith('score.gpif')), None)
        with zip_ref.open(gpif_path) as xml_file:
            root = ET.parse(xml_file).getroot()

    # 1. Build Global Entity Maps
    r_map = {r.get("id"): r for r in root.findall(".//Rhythm") if r.get("id")}
    bar_map = {b.get("id"): b for b in root.findall(".//Bar") if b.get("id")}
    v_map = {v.get("id"): v for v in root.findall(".//Voice") if v.get("id")}
    bt_map = {bt.get("id"): bt for bt in root.findall(".//Beat") if bt.get("id")}
    n_map = {n.get("id"): n for n in root.findall(".//Note") if n.get("id")}

    # 2. Rhythm Ticks Calculation (960 PPQ)
    PPQ = 960
    RHY_TICKS = {
        "Whole": 3840, "Half": 1920, "Quarter": 960, "Eighth": 480, 
        "16th": 240, "Sixteenth": 240,
        "32nd": 120, "ThirtySecond": 120,
        "64th": 60, "SixtyFourth": 60,
        "128th": 30, "OneHundredTwentyEighth": 30
    }
    r_ticks = {}
    for rid, r in r_map.items():
        v_node = r.find("NoteValue")
        val = v_node.text if v_node is not None else "Quarter"
        t = RHY_TICKS.get(val, 960)
        
        dots = r.find("AugmentationDot")
        if dots is not None:
            d = int(dots.get("count", 0))
            if d > 0: t = int(t * (2 - (0.5 ** d)))
        else:
            dots = r.find("Dots")
            if dots is not None and dots.get("number"):
                d = int(dots.get("number"))
                t = int(t * (2 - (0.5 ** d)))
                
        tup = r.find("PrimaryTuplet")
        if tup is not None:
            num = int(tup.get("num", 1))
            den = int(tup.get("den", 1))
            if num > 0: t = (t * den) // num
        r_ticks[rid] = t

    # 3. Dynamic Velocity Map
    DYNAMIC_VELOCITY = {
        "PPP": 30, "PP": 45, "P": 60, "MP": 75, "MF": 90, "F": 105, "FF": 120, "FFF": 127
    }

    # 4. Metadata Setup
    meta = GPMetadata("GP7/8", "Untitled", 120, 4, 4, 0, 0, [], [], [])
    title_node = root.find(".//Score/Title")
    if title_node is not None: meta.title = title_node.text
    
    # Tempo Automations
    for aut in root.findall(".//Automation"):
        if aut.find("Type") is not None and aut.find("Type").text == "Tempo":
            try:
                bpm_val = int(float(aut.find("Value").text.split()[0]))
                # We'll need Bar/Position to find exact tick, but for now use start of bar
                # Actually, GP7 uses 0-indexed bars
                bar_idx = int(aut.find("Bar").text) if aut.find("Bar") is not None else 0
                # Approximate tick for now (will improve later if needed)
                meta.tempo_events.append(TempoEvent(0, bpm_val)) # Simplified: only global for now
            except: pass
    if not meta.tempo_events: meta.tempo_events.append(TempoEvent(0, 120))

    # 5. Tracks Setup
    track_els = root.findall("./Tracks/Track")
    if not track_els: track_els = root.findall(".//Tracks/Track")
    for i, t_el in enumerate(track_els):
        name_node = t_el.find("Name")
        t_name = name_node.text if name_node is not None else f"Track {i+1}"
        meta.tracks.append(TrackMeta(i+1, t_name, 0, 0, 0, [], []))
    meta.track_count = len(meta.tracks)

    # 6. MasterBar Sequence Parsing
    master_tick = 0
    mbs = root.findall(".//MasterBar")
    
    # Track-wise active note map for tie handling: (track_idx, pitch) -> last_note_event
    active_notes = {}

    for mb_idx, mb in enumerate(mbs):
        # Time Signature
        num, den = 4, 4
        time_node = mb.find("Time")
        if time_node is not None and time_node.text:
            try: 
                num, den = map(int, time_node.text.split('/'))
                meta.time_signature_events.append(TimeSignatureEvent(master_tick, num, den))
            except: pass
        bar_dur = (num * 4 * PPQ) // den
        
        bars_ids_node = mb.find("Bars")
        if bars_ids_node is not None and bars_ids_node.text:
            b_ids = bars_ids_node.text.split()
            for t_idx, bid in enumerate(b_ids):
                if t_idx >= meta.track_count or bid == "-1": continue
                bar = bar_map.get(bid)
                if not bar: continue
                
                v_ids_node = bar.find("Voices")
                if v_ids_node is not None and v_ids_node.text:
                    for vid in v_ids_node.text.split():
                        if vid == "-1": continue
                        voice = v_map.get(vid)
                        if not voice: continue
                        
                        v_tick = master_tick
                        bt_ids_node = voice.find("Beats")
                        if bt_ids_node is not None and bt_ids_node.text:
                            for btid in bt_ids_node.text.split():
                                beat = bt_map.get(btid)
                                if not beat: continue
                                
                                # Rhythm & Dynamic
                                r_node = beat.find("Rhythm")
                                rid = r_node.get("ref") if r_node is not None else None
                                dur = r_ticks.get(rid, 960)
                                
                                dyn_node = beat.find("Dynamic")
                                vel = DYNAMIC_VELOCITY.get(dyn_node.text, 80) if dyn_node is not None else 80
                                
                                # Notes
                                n_ids_node = beat.find("Notes")
                                if n_ids_node is not None and n_ids_node.text:
                                    for nid in n_ids_node.text.split():
                                        n_el = n_map.get(nid)
                                        if not n_el: continue
                                        
                                        pitch_str = None
                                        props = n_el.find("Properties")
                                        if props is not None:
                                            for p in props.findall("Property"):
                                                if p.get("name") in ["Midi", "MidiPitch", "RealValue", "Value"]:
                                                    for vtag in ["Number", "Int", "Float"]:
                                                        vn = p.find(vtag)
                                                        if vn is not None and vn.text:
                                                            pitch_str = vn.text; break
                                                if pitch_str: break
                                        if not pitch_str:
                                            for tag in ["RealValue", "Value", "Pitch"]:
                                                tn = n_el.find(tag)
                                                if tn is not None and tn.text: pitch_str = tn.text; break
                                        
                                        if pitch_str:
                                            pitch = int(float(pitch_str))
                                            # Handle Tied Notes
                                            tie_node = n_el.find("Tie")
                                            is_destination = tie_node is not None and tie_node.get("destination") == "true"
                                            
                                            key = (t_idx, pitch)
                                            if is_destination and key in active_notes:
                                                # Extend the previous note's duration
                                                active_notes[key].duration_960 += dur
                                            else:
                                                # New note event
                                                note_ev = NoteEvent(v_tick, dur, pitch, vel, 0, 0, False, None, [], 0, False)
                                                meta.tracks[t_idx].notes.append(note_ev)
                                                active_notes[key] = note_ev
                                v_tick += dur
        master_tick += bar_dur

    return meta

def _parse_with_pyguitarpro(file_path: Path):
    gp_song = guitarpro.parse(str(file_path))
    from gipi_models import GPMetadata, TrackMeta, NoteEvent, TempoEvent
    metadata = GPMetadata(getattr(gp_song, 'version', 'Universal'), gp_song.title, gp_song.tempo, 4, 4, len(gp_song.measureHeaders), len(gp_song.tracks), [TempoEvent(0, gp_song.tempo)], [], [])
    for track in gp_song.tracks:
        t_meta = TrackMeta(track.number, track.name, 0, 0, getattr(track, 'instrument_program', 0), [], [])
        for measure in track.measures:
            for voice in measure.voices:
                for beat in voice.beats:
                    for note in beat.notes:
                        t_meta.notes.append(NoteEvent(beat.start, beat.duration.time, note.realValue, note.velocity, note.string, note.value, getattr(note.effect, 'isPalmMuted', False), None, [], 0, getattr(note.effect, 'vibrato', False)))
        metadata.tracks.append(t_meta)
    return metadata
