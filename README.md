# GIPI - Universal Guitar Pro to MIDI Converter

A high-performance MIDI generator that converts Guitar Pro files (.gp3, .gp4, .gp5, .gp) into MIDI format with support for modern GP7/8 formats.

## 🚀 Key Features
- **Universal Format Support**: Handles legacy binary formats (.gp3/4/5) and modern XML-based formats (.gp).
- **Musical Accuracy**: Correct handling of tied notes, tuplets, augmentation dots, and dynamic time signatures.
- **Dynamic Expression**: Maps Guitar Pro dynamics (MF, F, PPP, etc.) to MIDI velocity.
- **Hybrid Architecture**: Uses a robust Rust-based core for legacy files and a high-speed XML parser for modern files.

## 🛠 Installation

### Prerequisites
- Python 3.10 or newer.
- macOS users with Homebrew: ensure `libexpat` is available.

### Quick Start
1. Clone the repository:
   ```bash
   git clone https://github.com/digi10ve/GIPI.git
   cd GIPI
   ```
2. Setup the environment:
   ```bash
   chmod +x install.sh
   ./install.sh
   ```

## 💻 Usage

### Command Line Interface (CLI)
Run the converter directly via the wrapper script:
```bash
./run.sh path/to/your_song.gp
```
Or use multiple files:
```bash
./run.sh song1.gp5 song2.gp song3.gp4
```

## 📂 Project Structure
- `gp2midi.py` : Main entry point for CLI.
- `gp_parser_universal.py` : The universal parser bridge (Binary & XML).
- `gipi_models.py` : Data structures for musical metadata.
- `gipi_midi_skeleton.py` : MIDI generation logic.
- `run.sh` : Optimized execution wrapper with library path fixes.
- `gipi_core/` : Rust source code for legacy binary parsing.

