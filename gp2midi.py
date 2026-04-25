#!/usr/bin/env python3
import sys
import os
from pathlib import Path

# Add current directory to path to find our modules
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

try:
    from gp_parser_universal import parse_gp_universal
    from gipi_midi_skeleton import build_midi_type1_skeleton
except ImportError as e:
    print(f"Error: Missing dependencies or modules. {e}")
    sys.exit(1)

def convert_file(file_path):
    try:
        input_path = Path(file_path)
        if not input_path.exists():
            print(f"File not found: {file_path}")
            return False
            
        output_path = input_path.with_suffix(".mid")
        
        print(f"Converting: {input_path.name} -> {output_path.name}")
        metadata = parse_gp_universal(input_path)
        
        print(f"Format: {metadata.version}")
        print(f"Tracks: {len(metadata.tracks)}")
        for i, t in enumerate(metadata.tracks):
            print(f"  - [{i+1}] {t.name}: {len(t.notes)} notes")
            
        build_midi_type1_skeleton(metadata, output_path)
        print(f"Successfully converted: {input_path.name}")
        return True
    except Exception as e:
        print(f"Failed to convert {file_path}: {e}")
        return False

def main():
    if len(sys.argv) < 2:
        print("Usage: gp2midi.py <file1.gp5> <file2.gp5> ...")
        sys.exit(1)
        
    files = sys.argv[1:]
    success_count = 0
    
    for f in files:
        if convert_file(f):
            success_count += 1
            
    print(f"\nDone! Successfully converted {success_count}/{len(files)} files.")

if __name__ == "__main__":
    main()
