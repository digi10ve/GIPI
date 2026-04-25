#!/bin/bash
# GIPI Smart Runner
# This script ensures the environment is ready and runs the converter.

export DYLD_LIBRARY_PATH=/opt/homebrew/lib
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
VENV_PY="$SCRIPT_DIR/venv/bin/python"
SCRIPT_PATH="$SCRIPT_DIR/gp2midi.py"

# 1. Check if venv exists, if not, create it
if [ ! -f "$VENV_PY" ]; then
    echo "Virtual environment not found. Initializing..."
    python3 -m venv "$PROJECT_ROOT/venv"
    $VENV_PY -m pip install --upgrade pip
    $VENV_PY -m pip install -r "$PROJECT_ROOT/requirements.txt"
    echo "Environment setup complete."
fi

# 2. Handle arguments
if [ "$#" -eq 0 ]; then
    echo "Usage: ./run.sh <file1.gp5> <file2.gp> ..."
    exit 1
fi

# 3. Execute the converter
$VENV_PY $SCRIPT_PATH "$@"
