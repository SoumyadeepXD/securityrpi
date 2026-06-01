# SentryPi: Autonomous AISurveillance Security System

SentryPi is a production-grade, highly-optimized security monitor designed for Raspberry Pi systems connected to a standard webcam. Powered by OpenCV and state-of-the-art deep face recognition embeddings, SentryPi monitors surveillance feeds in real-time, matches faces against an enrolled user database, and instantly dispatches photo notifications via the Telegram Bot API when an unrecognized intruder is detected.

The system is configured and monitored via a gorgeous, high-fidelity dark-glassmorphism web control panel served directly from the Raspberry Pi.

---

## Key Features

- **Real-Time Embedded Recognition**: Utilizes deep learning face-encodings with optimized multi-threaded processing and frame-downscaling to guarantee high performance on Raspberry Pi hardware.
- **Instant Telegram Alerts**: Sends instantaneous alert messages and high-resolution intruder capture snapshots straight to your Telegram app (personal chat or group).
- **Premium Web Dashboard**: Single-page dark mode administration panel with real-time video feed streams, threat log timelines, drag-and-drop known face registration, and full configuration sliders.
- **Smart Simulation Mode**: Automatically falls back to a high-fidelity visual Mock Camera Mode if no hardware webcam is detected. Perfect for quick testing and development on Mac/PC systems without a camera attached.

---

## Hardware & Software Requirements

### Hardware
- **Processor**: Raspberry Pi 3, 4, 400, or 5 (RPi 4 or 5 recommended).
- **Camera**: Standard USB Webcam, Raspberry Pi Camera Module, or any V4L2-compatible capture device.
- **Network**: Wi-Fi or Ethernet connection to access the web panel from your local network.

### Software
- **Operating System**: Raspberry Pi OS (Debian-based Bookworm or Bullseye, 64-bit highly recommended).
- **Language**: Python 3.8 to 3.12+

---

## Step-by-Step Telegram Integration Guide

To receive instant intruder photo notifications, you must configure a Telegram Bot:

### 1. Create a Telegram Bot
1. Open the Telegram app on your phone or desktop and search for the verified `@BotFather` user.
2. Send the command `/newbot` to start the creation process.
3. Choose a friendly name for your bot (e.g., `MySurveillanceSentry`).
4. Choose a unique username for your bot ending in `bot` (e.g., `MyHomeSentry_bot`).
5. **BotFather** will reply with an **API Token**. Copy this key (it looks like `123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ`). This is your **Telegram Bot API Token**.

### 2. Obtain Your Telegram Chat ID
You can receive alerts in your personal chat or in a group channel.

#### Personal Chat ID:
1. Search for the user `@userinfobot` in Telegram.
2. Start a conversation with it by pressing `/start`.
3. It will instantly reply with your account details, including your **Id** (a 9 or 10-digit number like `748392018`). This is your **Telegram Chat ID**.

#### Group Chat ID (for multi-user alerts):
1. Create a new Telegram group and add your created bot as a member.
2. Search for `@RawDataBot` and add it to your group.
3. Upon joining, it will output a large block of JSON code. Locate the `"chat"` object inside the `"message"` key, and find the `"id"` field. It will start with a minus sign (e.g., `-100847291047`). This is your **Telegram Group Chat ID**.
4. Remove `@RawDataBot` from the group once you have copied this ID.

### 3. Bind and Validate
Start SentryPi, open the **Configure Sentry** modal in the web panel, input these values, and click **Test Connection (Send Snap)**. A test camera snapshot will immediately land in your Telegram app!

---

## Installation & Getting Started

Setting up SentryPi is fully automated:

### 1. Provision the System
Run the included `setup.sh` script to install compile packages (prerequisites for Dlib), set up the Python virtual environment, and install dependencies:
```bash
chmod +x setup.sh
./setup.sh
```
*Note: Compiling the `dlib` library (required by the `face_recognition` engine) can take between 10 to 20 minutes on a Raspberry Pi. Do not interrupt the process.*

### 2. Launch the Application
Activate the virtual environment and start the Flask web server:
```bash
source venv/bin/activate
python3 app.py
```

### 3. Access the Dashboard
Open your web browser and navigate to:
- If running locally: `http://localhost:5001`
- If running on your local network: `http://<raspberry-pi-ip>:5001` (e.g., `http://192.168.1.45:5001`)

---

## Surveillance Calibration Tips

Fine-tune your SentryPi security system via the **Configure Sentry** drawer:

- **Face Match Sensitivity (Tolerance)**:
  - **Lower values (0.45 - 0.52)**: High security. Extremely strict face matching. Almost zero chance of misidentifying an stranger as a known member, but might occasionally label a known user as an "Unknown Intruder" under poor lighting.
  - **Standard values (0.55 - 0.60)**: Recommended balance. High accuracy under normal indoor lighting conditions.
  - **Higher values (0.65 - 0.75)**: Very permissive. Avoid, as it may misclassify lookalikes or similar faces.
- **Telegram Cooldown**:
  - Sets the delay duration (in seconds) before sending another notification. A standard 60-second cooldown is recommended to avoid getting spammed with notifications while an unrecognized face remains in the webcam's field of view.
- **Multi-Camera Management**:
  - If you have multiple webcams attached, change the **Hardware Camera Index** (e.g., `0` for the primary USB camera, `1` or `2` for secondary capture devices). The server will automatically release the active camera and restart the capture thread with the new source.

---

## Running SentryPi Constantly in the Background

To ensure SentryPi launches automatically on boot and runs continuously, set it up as a `systemd` service:

1. Create a new service description file:
   ```bash
   sudo nano /etc/systemd/system/sentrypi.service
   ```
2. Paste the following configuration (replace `/Users/soumyadeepxd/Developer/securityrpi` with your actual workspace path if different):
   ```ini
   [Unit]
   Description=SentryPi AI Surveillance Security System
   After=network.target

   [Service]
   Type=simple
   User=pi
   WorkingDirectory=/Users/soumyadeepxd/Developer/securityrpi
   ExecStart=/Users/soumyadeepxd/Developer/securityrpi/venv/bin/python3 app.py
   Restart=on-failure
   RestartSec=5

   [Install]
   WantedBy=multi-user.target
   ```
3. Enable and start the service:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable sentrypi.service
   sudo systemctl start sentrypi.service
   ```
4. Check execution logs:
   ```bash
   sudo systemctl status sentrypi.service
   ```

---

## Project Structure

```text
securityrpi/
├── app.py                  # Core Flask server, multi-threaded camera and recognition loop
├── config.json             # Persistent settings configuration file
├── alerts.json             # Alert history log database index
├── requirements.txt        # Python library dependencies
├── setup.sh                # Automated Debian system package installer
├── README.md               # Detailed system operations manual (This file)
├── known_faces/            # Enrolled user profile photos database
├── alerts/                 # Captured intruder snapshot images
└── static/                 # Web assets directory
    ├── css/
    │   └── style.css       # Premium glassmorphism dark-theme style definitions
    └── js/
        └── main.js         # REST API binding, UI events, and real-time polling loops
```

---

## Troubleshooting

- **Camera Feed Is Offline**:
  - Verify that the camera is properly plugged into the Raspberry Pi's USB port.
  - Verify that the camera works by running `vcgencmd get_camera` or checking `/dev/video*` interfaces.
  - Change the **Hardware Camera Index** in the SentryPi panel to `1`, `2`, etc.
- **Telegram Notification Failures**:
  - Verify that the Raspberry Pi is connected to the internet.
  - Double-check that you copied the **entire** API token from `@BotFather` (including the colon).
  - Verify that you have initiated a chat or added the bot to your group. The bot **cannot** send alerts to chats where it has not been invited first.
  - Check the SentryPi status badge next to the failed alert in SentryPi timeline; it displays HTTP error codes directly.
