#!/bin/bash
set -e

echo "Setting up GIPI virtual environment..."
python3 -m venv venv
source venv/bin/activate

echo "Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "Installation complete!"
echo "You can now run the converter using: ./venv/bin/python gp2midi.py <file.gp5>"
