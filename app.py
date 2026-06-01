import os
import sys
import json
import time
import datetime
import threading
import uuid
import shutil
from flask import Flask, render_template, Response, request, jsonify, send_from_directory
import cv2
import numpy as np
import requests

# Handle missing face_recognition gracefully so the server can run anywhere
try:
    import face_recognition
    FACE_REC_AVAILABLE = True
except ImportError:
    print("======================================================================")
    print("WARNING: 'face_recognition' library (dlib) is not installed.")
    print("The server will start, but will run in SIMULATION face recognition mode.")
    print("Please install requirements using setup.sh or pip install face-recognition.")
    print("======================================================================")
    FACE_REC_AVAILABLE = False

app = Flask(__name__)

# Base directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KNOWN_FACES_DIR = os.path.join(BASE_DIR, 'known_faces')
ALERTS_DIR = os.path.join(BASE_DIR, 'alerts')
STATIC_DIR = os.path.join(BASE_DIR, 'static')
CONFIG_PATH = os.path.join(BASE_DIR, 'config.json')
ALERTS_LOG_PATH = os.path.join(BASE_DIR, 'alerts.json')

# Create necessary folders
os.makedirs(KNOWN_FACES_DIR, exist_ok=True)
os.makedirs(ALERTS_DIR, exist_ok=True)
os.makedirs(os.path.join(STATIC_DIR, 'css'), exist_ok=True)
os.makedirs(os.path.join(STATIC_DIR, 'js'), exist_ok=True)

# --------------------------------------------------------------------
# Configuration & State Management
# --------------------------------------------------------------------

DEFAULT_CONFIG = {
    "telegram_token": "",
    "telegram_chat_id": "",
    "cooldown_seconds": 60,
    "face_tolerance": 0.55,
    "camera_index": 0,
    "system_active": True
}

def load_config():
    if not os.path.exists(CONFIG_PATH):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()
    try:
        with open(CONFIG_PATH, 'r') as f:
            config = json.load(f)
            # Ensure all keys exist
            for k, v in DEFAULT_CONFIG.items():
                if k not in config:
                    config[k] = v
            return config
    except Exception as e:
        print(f"Error loading config: {e}")
        return DEFAULT_CONFIG.copy()

def save_config(config):
    try:
        with open(CONFIG_PATH, 'w') as f:
            json.dump(config, f, indent=4)
        return True
    except Exception as e:
        print(f"Error saving config: {e}")
        return False

def load_alerts():
    if not os.path.exists(ALERTS_LOG_PATH):
        return []
    try:
        with open(ALERTS_LOG_PATH, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading alerts log: {e}")
        return []

def save_alerts(alerts):
    try:
        with open(ALERTS_LOG_PATH, 'w') as f:
            json.dump(alerts, f, indent=4)
        return True
    except Exception as e:
        print(f"Error saving alerts log: {e}")
        return False

# Initialize global states
config = load_config()
alerts_db = load_alerts()

# Thread locks
config_lock = threading.Lock()
alerts_lock = threading.Lock()
faces_lock = threading.Lock()

# Face Recognition Model Database
known_face_encodings = []
known_face_names = []

def reload_known_faces():
    global known_face_encodings, known_face_names
    if not FACE_REC_AVAILABLE:
        # Mock faces for simulation
        with faces_lock:
            known_face_names = [os.path.splitext(f)[0] for f in os.listdir(KNOWN_FACES_DIR) 
                                if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
            known_face_encodings = [np.zeros((128,)) for _ in known_face_names]
        print(f"Loaded {len(known_face_names)} profiles in SIMULATION face recognition mode.")
        return

    temp_encodings = []
    temp_names = []

    print("Loading known faces...")
    for filename in os.listdir(KNOWN_FACES_DIR):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
            path = os.path.join(KNOWN_FACES_DIR, filename)
            name = os.path.splitext(filename)[0]
            try:
                image = face_recognition.load_image_file(path)
                encodings = face_recognition.face_encodings(image)
                if len(encodings) > 0:
                    temp_encodings.append(encodings[0])
                    temp_names.append(name)
                    print(f"Registered face profile: {name}")
                else:
                    print(f"Warning: No faces found in {filename}. Profile skipped.")
            except Exception as e:
                print(f"Error encoding {filename}: {e}")

    with faces_lock:
        known_face_encodings = temp_encodings
        known_face_names = temp_names
    print(f"Face database sync completed. Total loaded profiles: {len(known_face_names)}")

# Load faces on startup
reload_known_faces()

# --------------------------------------------------------------------
# Telegram Alert Engine
# --------------------------------------------------------------------

last_alert_time = 0

def send_telegram_alert_thread(alert_id, image_path, timestamp_str):
    """Dispatches Telegram notifications in a separate background thread to maintain fluid frame processing."""
    with config_lock:
        token = config.get("telegram_token", "")
        chat_id = config.get("telegram_chat_id", "")
    
    if not token or not chat_id:
        print("Telegram alert skipped: Bot token or Chat ID is missing in settings.")
        update_alert_status(alert_id, "Skipped (Not Configured)")
        return

    caption = (
        f"🚨 *SECURITY INTRUDER ALERT* 🚨\n\n"
        f"⚠️ *Status:* Unknown face detected!\n"
        f"📅 *Date/Time:* {timestamp_str}\n"
        f"🔍 *Tolerance Threshold:* {config.get('face_tolerance', 0.55)}\n\n"
        f"Please check the live system dashboard immediately."
    )

    try:
        # Check files
        if not os.path.exists(image_path):
            print(f"Error sending Telegram notification: Snapshot file not found at {image_path}")
            update_alert_status(alert_id, "Error (Missing Image)")
            return

        url = f"https://api.telegram.org/bot{token}/sendPhoto"
        with open(image_path, 'rb') as photo_file:
            files = {'photo': photo_file}
            data = {
                'chat_id': chat_id,
                'caption': caption,
                'parse_mode': 'Markdown'
            }
            response = requests.post(url, data=data, files=files, timeout=15)
            
        if response.status_code == 200:
            print(f"Telegram notification sent successfully for Alert ID: {alert_id}")
            update_alert_status(alert_id, "Sent")
        else:
            print(f"Telegram API failed with code {response.status_code}: {response.text}")
            update_alert_status(alert_id, f"Failed (HTTP {response.status_code})")
    except Exception as e:
        print(f"Exception raised while dispatching Telegram alert: {e}")
        update_alert_status(alert_id, f"Failed (Exception: {str(e)[:50]})")

def update_alert_status(alert_id, new_status):
    with alerts_lock:
        global alerts_db
        for alert in alerts_db:
            if alert["id"] == alert_id:
                alert["status"] = new_status
                break
        save_alerts(alerts_db)

def trigger_intruder_alert(frame):
    """Processes a security alert, captures raw frame, logs log, and boots Telegram background thread."""
    global last_alert_time
    now = time.time()
    
    with config_lock:
        cooldown = config.get("cooldown_seconds", 60)
        
    if now - last_alert_time < cooldown:
        return  # Cooldown is active
        
    last_alert_time = now
    alert_id = str(uuid.uuid4())
    timestamp = datetime.datetime.now()
    timestamp_str = timestamp.strftime("%Y-%m-%d %H:%M:%S")
    filename = f"intruder_{timestamp.strftime('%Y%m%d_%H%M%S')}.jpg"
    image_path = os.path.join(ALERTS_DIR, filename)

    # Save the full resolution frame
    try:
        cv2.imwrite(image_path, frame)
    except Exception as e:
        print(f"Failed to write snapshot to disk: {e}")
        return

    # Log alert locally
    new_alert = {
        "id": alert_id,
        "timestamp": timestamp_str,
        "filename": filename,
        "status": "Sending...",
        "details": "Unknown face detected by camera monitor."
    }
    
    with alerts_lock:
        global alerts_db
        alerts_db.insert(0, new_alert)
        save_alerts(alerts_db)

    # Spawn thread to send notification without blocking camera capture loop
    t = threading.Thread(target=send_telegram_alert_thread, args=(alert_id, image_path, timestamp_str))
    t.daemon = True
    t.start()

# --------------------------------------------------------------------
# Camera Processing Loop & Stream Thread
# --------------------------------------------------------------------

class VideoStreamer:
    def __init__(self):
        self.cap = None
        self.running = False
        self.thread = None
        self.current_frame = None
        self.processed_frame = None
        self.is_mock_mode = False
        self.camera_error = ""
        
        # Mock mode parameters for animation
        self.mock_box_x = 100
        self.mock_box_y = 150
        self.mock_box_dx = 3
        self.mock_box_dy = 2
        self.mock_sweep_y = 0
        self.mock_sweep_dir = 1
        self.mock_intruder_timer = 0
        self.force_intruder_sim = False

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._capture_loop)
        self.thread.daemon = True
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=1.0)
        if self.cap and self.cap.isOpened():
            self.cap.release()

    def restart(self):
        self.stop()
        self.start()

    def _initialize_camera(self):
        with config_lock:
            cam_idx = config.get("camera_index", 0)
        
        print(f"Attempting to initialize hardware camera index {cam_idx}...")
        self.cap = cv2.VideoCapture(cam_idx)
        
        # Set resolutions
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        
        if not self.cap.isOpened():
            print(f"ERROR: Could not open camera at index {cam_idx}. Falling back to MOCK CAMERA MODE.")
            self.is_mock_mode = True
            self.camera_error = f"Device at index {cam_idx} unavailable."
        else:
            # Test-read single frame
            ret, frame = self.cap.read()
            if not ret or frame is None:
                print("ERROR: Hardware camera opened but returned null frames. Entering Mock Mode.")
                self.is_mock_mode = True
                self.camera_error = "Hardware camera returned empty frames."
                self.cap.release()
            else:
                self.is_mock_mode = False
                self.camera_error = ""
                print(f"Successfully connected to hardware camera index {cam_idx}.")

    def _generate_mock_frame(self):
        """Generates a high-fidelity visual feed simulating security camera overlays."""
        # Deep blue-slate cyber grid background
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:, :] = (30, 24, 20)  # RGB (20, 24, 30) - dark slate
        
        # Draw background grids
        grid_spacing = 40
        for x in range(0, 640, grid_spacing):
            cv2.line(frame, (x, 0), (x, 480), (45, 38, 32), 1)
        for y in range(0, 480, grid_spacing):
            cv2.line(frame, (0, y), (640, y), (45, 38, 32), 1)
            
        # Draw radar sweep scanning line
        self.mock_sweep_y += 3 * self.mock_sweep_dir
        if self.mock_sweep_y >= 480 or self.mock_sweep_y <= 0:
            self.mock_sweep_dir *= -1
        
        # Transparent scanner sweep overlay
        overlay = frame.copy()
        cv2.line(overlay, (0, self.mock_sweep_y), (640, self.mock_sweep_y), (180, 100, 30), 2)  # Glowing cyan/blue line
        cv2.addWeighted(overlay, 0.4, frame, 0.6, 0, frame)

        # Move the simulated "face" wireframe bounding box
        self.mock_box_x += self.mock_box_dx
        self.mock_box_y += self.mock_box_dy
        
        # Bounce boundaries
        if self.mock_box_x < 50 or self.mock_box_x > 450:
            self.mock_box_dx *= -1
        if self.mock_box_y < 80 or self.mock_box_y > 300:
            self.mock_box_dy *= -1
            
        # Face box coordinates
        x, y, w, h = self.mock_box_x, self.mock_box_y, 140, 140
        
        # Decides whether to simulate an Intruder (unknown face) or a Known user
        # We simulate an intruder every 30 seconds or if forced by API
        current_time = time.time()
        is_intruder = False
        
        if self.force_intruder_sim:
            is_intruder = True
            # Stay active for 5 seconds
            if self.mock_intruder_timer == 0:
                self.mock_intruder_timer = current_time
            elif current_time - self.mock_intruder_timer > 5:
                self.force_intruder_sim = False
                self.mock_intruder_timer = 0
        else:
            # Periodic auto intruder simulation (every 40 seconds, active for 4 seconds)
            cycle_time = int(current_time) % 40
            if 15 <= cycle_time <= 19:
                is_intruder = True
        
        with config_lock:
            system_active = config.get("system_active", True)
            
        # UI box colors and text labels based on match
        if not system_active:
            box_color = (120, 120, 120)  # Grey for paused state
            tag = "MONITOR PAUSED"
        elif is_intruder:
            box_color = (0, 0, 240)  # Bright Red for unknown/intruder
            tag = "UNKNOWN INTRUDER"
        else:
            box_color = (0, 220, 0)  # Neon Green for recognized faces
            with faces_lock:
                tag = f"KNOWN: {known_face_names[0]}" if len(known_face_names) > 0 else "KNOWN: John Doe"
                
        # Draw target corners (cyberpunk styled corners instead of just a box)
        length = 20
        thick = 2
        # Top Left
        cv2.line(frame, (x, y), (x + length, y), box_color, thick)
        cv2.line(frame, (x, y), (x, y + length), box_color, thick)
        # Top Right
        cv2.line(frame, (x + w, y), (x + w - length, y), box_color, thick)
        cv2.line(frame, (x + w, y), (x + w, y + length), box_color, thick)
        # Bottom Left
        cv2.line(frame, (x, y + h), (x + length, y + h), box_color, thick)
        cv2.line(frame, (x, y + h), (x, y + h - length), box_color, thick)
        # Bottom Right
        cv2.line(frame, (x + w, y + h), (x + w - length, y + h), box_color, thick)
        cv2.line(frame, (x + w, y + h), (x + w, y + h - length), box_color, thick)
        
        # Transparent bounding box fill
        box_overlay = frame.copy()
        cv2.rectangle(box_overlay, (x, y), (x+w, y+h), box_color, -1)
        cv2.addWeighted(box_overlay, 0.15, frame, 0.85, 0, frame)
        
        # Draw target crosshair in the center of the box
        cx, cy = x + w//2, y + h//2
        cv2.drawMarker(frame, (cx, cy), box_color, cv2.MARKER_CROSS, 12, 1)

        # Print face status tag
        cv2.putText(frame, tag, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, box_color, 1)
        
        # Display simulated face features inside box (a simple avatar head sketch to look amazing)
        cv2.ellipse(frame, (cx, cy - 10), (30, 40), 0, 0, 360, box_color, 1) # Head
        cv2.ellipse(frame, (cx, cy + 45), (45, 20), 0, 180, 360, box_color, 1) # Shoulders
        cv2.circle(frame, (cx - 10, cy - 15), 4, box_color, -1) # Left eye
        cv2.circle(frame, (cx + 10, cy - 15), 4, box_color, -1) # Right eye
        cv2.line(frame, (cx, cy - 5), (cx, cy + 8), box_color, 1) # Nose
        # Mouth: smile for known, straight/frown for unknown
        if is_intruder:
            cv2.ellipse(frame, (cx, cy + 20), (12, 6), 0, 180, 360, box_color, 1) # Frown
        else:
            cv2.ellipse(frame, (cx, cy + 15), (12, 8), 0, 0, 180, box_color, 1) # Smile

        # HUD System Information Panels
        cv2.rectangle(frame, (10, 10), (280, 80), (40, 32, 24), -1)
        cv2.rectangle(frame, (10, 10), (280, 80), (100, 80, 60), 1)
        cv2.putText(frame, "SYSTEM INTEGRITY MONITOR", (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (240, 240, 240), 1)
        cv2.putText(frame, f"MODE: MOCK DEV MODE", (20, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (100, 180, 255), 1)
        
        rec_status = "READY" if FACE_REC_AVAILABLE else "SIMULATED"
        cv2.putText(frame, f"RECOG. ENGINE: {rec_status}", (20, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 240, 0) if FACE_REC_AVAILABLE else (0, 160, 255), 1)
        
        # System status indicator pulse (glowing neon circle)
        pulse_color = (0, 255, 0) if system_active else (120, 120, 120)
        if system_active and is_intruder:
            pulse_color = (0, 0, 255) # Red pulse during alert
            if int(time.time() * 3) % 2 == 0:
                cv2.rectangle(frame, (0, 0), (640, 480), (0, 0, 180), 3) # Full border alarm flash!
                cv2.putText(frame, "🚨 INTRUDER ALERT DETECTED 🚨", (180, 440), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        
        # Draw indicator dot
        cv2.circle(frame, (615, 25), 8, pulse_color, -1)
        if system_active and int(time.time() * 2) % 2 == 0:
            cv2.circle(frame, (615, 25), 14, pulse_color, 1) # outer pulse ring
            
        sys_lbl = "ACTIVE" if system_active else "PAUSED"
        cv2.putText(frame, sys_lbl, (550, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.4, pulse_color, 1)

        # Bottom telemetry HUD
        cv2.putText(frame, f"TIME: {datetime.datetime.now().strftime('%H:%M:%S.%f')[:-4]}", (15, 465), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (180, 180, 180), 1)
        cv2.putText(frame, f"TARGET MATCH: {('98.4%' if not is_intruder else '0.00%') if system_active else 'N/A'}", (450, 465), cv2.FONT_HERSHEY_SIMPLEX, 0.4, box_color, 1)

        # Trigger intruder alarm logic in Mock Mode
        if system_active and is_intruder:
            # We call alert trigger function. It manages its own internal cooldowns!
            trigger_intruder_alert(frame)

        return frame

    def _capture_loop(self):
        """Captures hardware webcam feed or ticks simulated engine frame-by-frame."""
        self._initialize_camera()
        
        fps = 15
        delay = 1.0 / fps
        
        while self.running:
            start_time = time.time()
            
            if self.is_mock_mode:
                # Generate synthetic frame
                frame = self._generate_mock_frame()
                self.current_frame = frame
                self.processed_frame = frame
            else:
                # Read from hardware webcam
                ret, frame = self.cap.read()
                if not ret or frame is None:
                    print("Webcam read error. Attempting to re-initialize camera...")
                    self.cap.release()
                    time.sleep(2.0)
                    self._initialize_camera()
                    continue
                
                # Mirror horizontal if needed (for natural view)
                frame = cv2.flip(frame, 1)
                self.current_frame = frame.copy()
                
                # Run Real Face Recognition on hardware frame!
                processed = self._process_face_recognition(frame)
                self.processed_frame = processed
            
            # Control execution frequency to throttle CPU overhead
            elapsed = time.time() - start_time
            sleep_dur = max(0.001, delay - elapsed)
            time.sleep(sleep_dur)
            
        if self.cap and self.cap.isOpened():
            self.cap.release()

    def _process_face_recognition(self, frame):
        """Analyzes frame, draws overlays, matches with reference databases, and flags intruders."""
        # Make a copy for UI drawing
        draw_frame = frame.copy()
        
        with config_lock:
            system_active = config.get("system_active", True)
            tolerance = config.get("face_tolerance", 0.55)
            
        if not system_active:
            # HUD overlay indicating monitoring is paused
            cv2.rectangle(draw_frame, (0, 0), (640, 30), (50, 50, 50), -1)
            cv2.putText(draw_frame, "SYSTEM SUSPENDED - FACE ANALYSIS INACTIVE", (130, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 2)
            return draw_frame

        if not FACE_REC_AVAILABLE:
            # face_recognition library not available, skip matching but draw telemetry
            cv2.rectangle(draw_frame, (10, 10), (320, 45), (0, 80, 160), -1)
            cv2.putText(draw_frame, "ENGINE SIMULATED (dlib missing)", (20, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
            return draw_frame

        # Downscale frame to speed up face recognition computation (very critical on Raspberry Pi!)
        # Scale factor 1/4 (0.25) provides dramatic speedups
        scale = 0.25
        small_frame = cv2.resize(frame, (0, 0), fx=scale, fy=scale)
        rgb_small_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
        
        # Detect all face locations and encodings in this frame
        face_locations = face_recognition.face_locations(rgb_small_frame)
        face_encodings = face_recognition.face_encodings(rgb_small_frame, face_locations)
        
        has_unknown = False
        
        # Load local copies under read locks
        with faces_lock:
            local_encodings = list(known_face_encodings)
            local_names = list(known_face_names)

        for (top, right, bottom, left), face_encoding in zip(face_locations, face_encodings):
            # Scale coordinates back up to raw frame size
            top = int(top / scale)
            right = int(right / scale)
            bottom = int(bottom / scale)
            left = int(left / scale)
            
            name = "Unknown"
            distance = 1.0
            
            if len(local_encodings) > 0:
                # Find best face match
                face_distances = face_recognition.face_distance(local_encodings, face_encoding)
                best_match_idx = np.argmin(face_distances)
                distance = face_distances[best_match_idx]
                
                if distance <= tolerance:
                    name = local_names[best_match_idx]
            
            # Design visual overlays
            if name == "Unknown":
                has_unknown = True
                box_color = (0, 0, 220)  # Red for intruder
                label = "🚨 UNKNOWN INTRUDER"
            else:
                box_color = (0, 200, 0)  # Green for recognized profile
                label = f"{name} ({100 - int(distance*100)}%)"

            # Draw glowing bounding boxes
            thickness = 2
            cv2.rectangle(draw_frame, (left, top), (right, bottom), box_color, thickness)
            
            # Cyber corners
            len_c = min(20, int((right - left) * 0.2))
            cv2.line(draw_frame, (left, top), (left + len_c, top), box_color, thickness + 2)
            cv2.line(draw_frame, (left, top), (left, top + len_c), box_color, thickness + 2)
            cv2.line(draw_frame, (right, top), (right - len_c, top), box_color, thickness + 2)
            cv2.line(draw_frame, (right, top), (right, top + len_c), box_color, thickness + 2)
            cv2.line(draw_frame, (left, bottom), (left + len_c, bottom), box_color, thickness + 2)
            cv2.line(draw_frame, (left, bottom), (left, bottom - len_c), box_color, thickness + 2)
            cv2.line(draw_frame, (right, bottom), (right - len_c, bottom), box_color, thickness + 2)
            cv2.line(draw_frame, (right, bottom), (right, bottom - len_c), box_color, thickness + 2)

            # Draw tag labels
            cv2.rectangle(draw_frame, (left, top - 25), (right, top), box_color, cv2.FILLED)
            cv2.putText(draw_frame, label, (left + 6, top - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

        # If security active and there's an unknown face, call trigger
        if has_unknown:
            trigger_intruder_alert(frame)
            
        # Draw status corner widget on hardware feed
        cv2.rectangle(draw_frame, (10, 10), (220, 45), (20, 20, 20), -1)
        cv2.rectangle(draw_frame, (10, 10), (220, 45), (100, 100, 100), 1)
        
        status_color = (0, 255, 0)
        status_lbl = "MONITORING ACTIVE"
        if has_unknown:
            status_color = (0, 0, 255)
            status_lbl = "🚨 INTRUDER THREAT"
            # Flash alert box
            if int(time.time() * 3) % 2 == 0:
                cv2.rectangle(draw_frame, (0, 0), (640, 480), (0, 0, 200), 4)
                
        cv2.circle(draw_frame, (25, 27), 6, status_color, -1)
        cv2.putText(draw_frame, status_lbl, (40, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
            
        return draw_frame

# Start Global Camera Service
video_service = VideoStreamer()
video_service.start()

# --------------------------------------------------------------------
# REST API Endpoints
# --------------------------------------------------------------------

# Serve Web Dashboard
@app.route('/')
def index_route():
    return render_template('index.html')

# Send video MJPEG stream frames
def generate_mjpeg_stream():
    while True:
        frame = video_service.processed_frame
        if frame is None:
            # Fallback black blank frame
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "INITIALIZING CAMERA...", (180, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            
        ret, jpeg = cv2.imencode('.jpg', frame)
        if not ret:
            continue
            
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
        time.sleep(0.06)  # limit stream to approx 15 fps to preserve network bandwidth

@app.route('/video_feed')
def video_feed_route():
    return Response(generate_mjpeg_stream(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

# Settings management APIs
@app.route('/api/settings', methods=['GET', 'POST'])
def settings_api():
    global config
    if request.method == 'GET':
        with config_lock:
            # Don't expose complete token in GET for security (obfuscate it)
            config_copy = config.copy()
            token = config_copy.get("telegram_token", "")
            if token and len(token) > 8:
                config_copy["telegram_token"] = token[:4] + "..." + token[-4:]
            config_copy["is_mock_camera"] = video_service.is_mock_mode
            config_copy["camera_error"] = video_service.camera_error
            return jsonify(config_copy)
            
    elif request.method == 'POST':
        data = request.json
        if not data:
            return jsonify({"success": False, "error": "Invalid request payload"}), 400
            
        with config_lock:
            # Keep existing token if user submitted obfuscated placeholder
            new_token = data.get("telegram_token", "").strip()
            if new_token.endswith("...") or new_token == "":
                # Don't overwrite if they sent obfuscated dummy text, keep original
                pass
            else:
                config["telegram_token"] = new_token
                
            config["telegram_chat_id"] = data.get("telegram_chat_id", "").strip()
            config["cooldown_seconds"] = int(data.get("cooldown_seconds", 60))
            config["face_tolerance"] = float(data.get("face_tolerance", 0.55))
            
            old_cam_idx = config.get("camera_index", 0)
            new_cam_idx = int(data.get("camera_index", 0))
            config["camera_index"] = new_cam_idx
            
            config["system_active"] = bool(data.get("system_active", True))
            
            save_config(config)
            
            # Restart camera feed if camera index is changed
            if old_cam_idx != new_cam_idx:
                print(f"Camera index changed from {old_cam_idx} to {new_cam_idx}. Restarting service...")
                threading.Thread(target=video_service.restart).start()
                
        return jsonify({"success": True, "message": "Settings updated successfully."})

# Face database directory operations
@app.route('/api/faces', methods=['GET', 'POST'])
def faces_api():
    if request.method == 'GET':
        faces = []
        with faces_lock:
            for name in known_face_names:
                # Find matching extension in directory to build correct thumbnail path
                match_file = ""
                for filename in os.listdir(KNOWN_FACES_DIR):
                    if os.path.splitext(filename)[0] == name:
                        match_file = filename
                        break
                faces.append({
                    "name": name,
                    "thumbnail_url": f"/api/faces/image/{match_file}" if match_file else "/static/img/default-face.jpg"
                })
        return jsonify(faces)
        
    elif request.method == 'POST':
        # Uploading new known face
        if 'image' not in request.files or 'name' not in request.form:
            return jsonify({"success": False, "error": "Missing image file or name parameter."}), 400
            
        file = request.files['image']
        name = request.form['name'].strip().replace(" ", "_")
        
        if not file or not name:
            return jsonify({"success": False, "error": "Image file and profile name must be valid."}), 400
            
        # Validate extensions
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ['.jpg', '.jpeg', '.png']:
            return jsonify({"success": False, "error": "Invalid format. Standard formats: JPG, JPEG, PNG."}), 400
            
        filename = f"{name}{ext}"
        destination = os.path.join(KNOWN_FACES_DIR, filename)
        
        # Save uploaded file
        try:
            file.save(destination)
            
            # Re-read face to verify a valid face encoding can be successfully extracted
            if FACE_REC_AVAILABLE:
                try:
                    test_image = face_recognition.load_image_file(destination)
                    test_encodings = face_recognition.face_encodings(test_image)
                    if len(test_encodings) == 0:
                        # No face detected in uploaded profile! Delete and error
                        os.remove(destination)
                        return jsonify({"success": False, "error": "No face found in uploaded photo. Please upload a clear headshot image."}), 422
                except Exception as ex:
                    os.remove(destination)
                    return jsonify({"success": False, "error": f"Failed to parse uploaded photo: {ex}"}), 400
            
            # Refresh memory index
            reload_known_faces()
            return jsonify({"success": True, "message": f"Successfully enrolled face profile: {name}!"})
        except Exception as e:
            return jsonify({"success": False, "error": f"Failed to save profile: {e}"}), 500

# Delete known face profile
@app.route('/api/faces/<name>', methods=['DELETE'])
def delete_face_api(name):
    # Find matching files with any extension
    deleted = False
    for filename in os.listdir(KNOWN_FACES_DIR):
        if os.path.splitext(filename)[0] == name:
            try:
                os.remove(os.path.join(KNOWN_FACES_DIR, filename))
                deleted = True
            except Exception as e:
                return jsonify({"success": False, "error": f"Failed to delete file: {e}"}), 500
                
    if deleted:
        reload_known_faces()
        return jsonify({"success": True, "message": f"Deleted profile: {name} from system database."})
    return jsonify({"success": False, "error": f"Profile '{name}' not found."}), 404

# Serve faces images as thumbnail resources
@app.route('/api/faces/image/<filename>')
def serve_face_image(filename):
    return send_from_directory(KNOWN_FACES_DIR, filename)

# Alerts database endpoints
@app.route('/api/alerts', methods=['GET', 'DELETE'])
def alerts_api():
    global alerts_db
    if request.method == 'GET':
        with alerts_lock:
            # Attach fully resolved URLs for UI thumbnails
            formatted = []
            for alert in alerts_db:
                item = alert.copy()
                item["image_url"] = f"/api/alerts/image/{alert['filename']}"
                formatted.append(item)
            return jsonify(formatted)
            
    elif request.method == 'DELETE':
        # Clear all alerts database logs and images
        with alerts_lock:
            try:
                # Remove file index
                alerts_db = []
                save_alerts(alerts_db)
                # Clear raw directory
                for filename in os.listdir(ALERTS_DIR):
                    if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                        os.remove(os.path.join(ALERTS_DIR, filename))
                return jsonify({"success": True, "message": "Alert history log and images cleared successfully."})
            except Exception as e:
                return jsonify({"success": False, "error": f"Cleanup failed: {e}"}), 500

# Delete single alert item
@app.route('/api/alerts/<alert_id>', methods=['DELETE'])
def delete_single_alert_api(alert_id):
    global alerts_db
    with alerts_lock:
        target = None
        for alert in alerts_db:
            if alert["id"] == alert_id:
                target = alert
                break
                
        if not target:
            return jsonify({"success": False, "error": "Alert event ID not found."}), 404
            
        try:
            # Delete corresponding image
            img_path = os.path.join(ALERTS_DIR, target["filename"])
            if os.path.exists(img_path):
                os.remove(img_path)
            # Remove from JSON
            alerts_db.remove(target)
            save_alerts(alerts_db)
            return jsonify({"success": True, "message": f"Removed alert event record."})
        except Exception as e:
            return jsonify({"success": False, "error": f"Operation failed: {e}"}), 500

# Serve alert logs snapshot resources
@app.route('/api/alerts/image/<filename>')
def serve_alert_image(filename):
    return send_from_directory(ALERTS_DIR, filename)

# Test Telegram Integration
@app.route('/api/test_telegram', methods=['POST'])
def test_telegram_api():
    """Triggers an instantaneous manual alert notification containing current system camera view."""
    # Obtain current configuration
    with config_lock:
        token = config.get("telegram_token", "")
        chat_id = config.get("telegram_chat_id", "")
        
    if not token or not chat_id:
        return jsonify({"success": False, "error": "Credentials missing! Please fill Telegram credentials first."}), 400
        
    # Take camera snap
    frame = video_service.current_frame
    if frame is None:
        # Generate dummy placeholder image if no camera active
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:, :] = (30, 24, 20)
        cv2.putText(frame, "TELEGRAM TEST ALERT", (180, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.putText(frame, f"System time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", (120, 250), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1)

    filename = "telegram_test_connection.jpg"
    test_path = os.path.join(ALERTS_DIR, filename)
    cv2.imwrite(test_path, frame)
    
    # Save a temporary logs entry for tracking in the UI
    alert_id = str(uuid.uuid4())
    timestamp_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    new_alert = {
        "id": alert_id,
        "timestamp": timestamp_str,
        "filename": filename,
        "status": "Sending Test...",
        "details": "User requested manual Telegram credential validation."
    }
    
    with alerts_lock:
        global alerts_db
        alerts_db.insert(0, new_alert)
        save_alerts(alerts_db)

    # Spawn sending thread
    t = threading.Thread(
        target=send_telegram_alert_thread, 
        args=(alert_id, test_path, f"{timestamp_str} (Manual Test Notification)")
    )
    t.daemon = True
    t.start()
    
    return jsonify({"success": True, "message": "Connection test booted. Alert is dispatching in background."})

# Simulate intruder trigger (useful for dashboard tests)
@app.route('/api/simulate_intruder', methods=['POST'])
def simulate_intruder_api():
    if video_service.is_mock_mode:
        video_service.force_intruder_sim = True
        return jsonify({"success": True, "message": "Intruder simulation event triggered! Watch camera stream."})
    else:
        # Hardware mode: manually call trigger using current live frame
        frame = video_service.current_frame
        if frame is not None:
            trigger_intruder_alert(frame)
            return jsonify({"success": True, "message": "Manual threat alert triggered using live camera frame!"})
        else:
            return jsonify({"success": False, "error": "Hardware camera is active but frame is null. Try again."}), 500

if __name__ == '__main__':
    # Flask web server bound to all interfaces on port 5001 (excellent for LAN access on Pi)
    app.run(host='0.0.0.0', port=5001, debug=False, threaded=True)
