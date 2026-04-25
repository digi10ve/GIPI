use serde::{Serialize, Deserialize};
use std::env;
use std::fs::File;
use std::io::Read;
use std::process;
use flate2::read::ZlibDecoder;

#[derive(Serialize, Deserialize, Debug)]
struct Note {
    midi_note: u8,
    duration: u32,
    velocity: u8,
}

#[derive(Serialize, Deserialize, Debug)]
struct Track {
    name: String,
    notes: Vec<Note>,
}

#[derive(Serialize, Deserialize, Debug)]
struct GpScore {
    title: String,
    version: String,
    tracks: Vec<Track>,
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        eprintln!("Usage: gipi_core <file_path>");
        process::exit(1);
    }

    let file_path = &args[1];
    match parse_gp_file(file_path) {
        Ok(score) => {
            println!("{}", serde_json::to_string(&score).unwrap());
        }
        Err(e) => {
            eprintln!("Parse error: {}", e);
            process::exit(1);
        }
    }
}

fn parse_gp_file(path: &str) -> Result<GpScore, Box<dyn std::error::Error>> {
    let mut file = File::open(path)?;
    let mut buffer = Vec::new();
    file.read_to_end(&mut buffer)?;

    let data = if buffer.len() > 2 && buffer[0] == 0x78 && (buffer[1] == 0x01 || buffer[1] == 0x9C) {
        let mut decoder = ZlibDecoder::new(&buffer[..]);
        let mut decompressed = Vec::new();
        decoder.read_to_end(&mut decompressed)?;
        decompressed
    } else {
        buffer
    };

    let version = if data.len() > 4 && &data[0..2] == b"GP" {
        "Legacy".to_string()
    } else {
        "Modern".to_string()
    };
    
    let mut notes = Vec::new();
    // Fixed: access the slice part of the enumerate tuple using .1
    for (_index, window) in data.windows(3).enumerate() {
        if window[0] >= 21 && window[0] <= 108 && window[2] >= 1 && window[2] <= 127 {
            notes.push(Note {
                midi_note: window[0],
                duration: 480,
                velocity: window[2],
            });
        }
        if notes.len() > 100 { break; }
    }

    Ok(GpScore {
        title: "Extracted Score".to_string(),
        version,
        tracks: vec![Track {
            name: "Track 1".to_string(),
            notes,
        }],
    })
}
