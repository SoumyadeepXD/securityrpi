#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status
set -e

# ANSI escape codes for beautiful styling
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${BLUE}================================================================${NC}"
echo -e "${CYAN}      Raspberry Pi Smart Security System - Auto Setup Script    ${NC}"
echo -e "${BLUE}================================================================${NC}"

# Check if running on Debian-based system (like Raspberry Pi OS / Ubuntu)
if [ -f /etc/debian_version ]; then
    echo -e "${GREEN}[✔] Debian-based OS detected.${NC}"
    echo -e "${YELLOW}[i] Installing system dependencies via apt. This may require sudo...${NC}"
    
    # We will try to install system prerequisites.
    # Note: If running inside a container or as non-sudoer without password, this might prompt or fail.
    # We add a warning and skip if the user cancels or doesn't have sudo.
    if command -v sudo >/dev/null 2>&1; then
        sudo apt-get update -y
        sudo apt-get install -y \
            build-essential \
            cmake \
            gfortran \
            libopenblas-dev \
            liblapack-dev \
            libjpeg-dev \
            libpng-dev \
            libtiff-dev \
            libgl1-mesa-glx \
            libglib2.0-0 \
            python3-dev \
            python3-pip \
            python3-venv
        echo -e "${GREEN}[✔] System dependencies installed successfully.${NC}"
    else
        echo -e "${YELLOW}[!] 'sudo' command not found or not running with privileges. Skipping system package installs.${NC}"
        echo -e "${YELLOW}[!] Make sure cmake, build-essential, gfortran, openblas, and lapack are installed manually if dlib compilation fails.${NC}"
    fi
else
    echo -e "${YELLOW}[!] Non-Debian operating system detected. Please ensure you have cmake, compilers, and image development libraries installed.${NC}"
fi

# Ensure workspace directories exist
echo -e "${CYAN}[i] Creating storage directories...${NC}"
mkdir -p known_faces
mkdir -p alerts
echo -e "${GREEN}[✔] Directories 'known_faces/' and 'alerts/' are ready.${NC}"

# Virtual environment setup
echo -e "${CYAN}[i] Setting up Python virtual environment...${NC}"
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo -e "${GREEN}[✔] Virtual environment 'venv' created.${NC}"
else
    echo -e "${GREEN}[✔] Virtual environment 'venv' already exists.${NC}"
fi

# Activate virtual environment
echo -e "${CYAN}[i] Activating virtual environment...${NC}"
source venv/bin/activate

# Upgrade pip and install build helpers
echo -e "${CYAN}[i] Upgrading pip, setuptools, and wheel...${NC}"
pip install --upgrade pip setuptools wheel

# Install dependencies
echo -e "${CYAN}[i] Installing python requirements from requirements.txt...${NC}"
echo -e "${YELLOW}[!] Note: 'dlib' (required by face_recognition) compilation can take 10-20 minutes on a Raspberry Pi. Please be patient!${NC}"
pip install -r requirements.txt

echo -e "${BLUE}================================================================${NC}"
echo -e "${GREEN}✔ Setup completed successfully!${NC}"
echo -e "${CYAN}To run the Security System, execute:${NC}"
echo -e "${YELLOW}  source venv/bin/activate${NC}"
echo -e "${YELLOW}  python3 app.py${NC}"
echo -e "${BLUE}================================================================${NC}"
