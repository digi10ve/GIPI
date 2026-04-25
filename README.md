# GIPI - Guitar Pro to MIDI Converter

A lightweight CLI tool to convert Guitar Pro files (.gp3, .gp4, .gp5) to MIDI skeletons.

## Installation

### Prerequisites
- Python 3.10 or newer.

### Quick Start
1. Clone the repository:
   ```bash
   git clone https://github.com/your-username/GIPI.git
   cd GIPI
   ```
2. Run the installation script:
   ```bash
   chmod +x install.sh
   ./install.sh
   ```

## Usage
Run the converter via CLI:
```bash
./venv/bin/python gp2midi.py your_file.gp5
```

## macOS Special Note (Python 3.14)
If you are using Python 3.14 on macOS via Homebrew and encounter a `pyexpat` / `libexpat` symbol error, run the tool with:
```bash
DYLD_LIBRARY_PATH=/opt/homebrew/lib ./venv/bin/python gp2midi.py your_file.gp5
```
