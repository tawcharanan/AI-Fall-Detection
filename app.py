
import os
import time
import threading
import json
from datetime import datetime

import cv2
import mediapipe as mp
import numpy as np

from flask import Flask, render_template, request, jsonify, Response
from werkzeug.utils import secure_filename
from pathlib import Path
from dotenv import load_dotenv

try:
    from twilio.rest import Client
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False


load_dotenv()

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads_videos")
RESULTS_FILE = os.path.join(BASE_DIR, "evaluation_results.json")

os.makedirs(UPLOAD_DIR, exist_ok=True)

app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024

ALLOWED_EXTENSIONS = {"mp4", "avi", "mov", "mkv", "webm"}

mp_pose = mp.solutions.pose
mp_draw = mp.solutions.drawing_utils

lock = threading.RLock()

TWILIO_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM = os.getenv("TWILIO_FROM_NUMBER", "")
TWILIO_TO = os.getenv("TWILIO_TO_NUMBER", "")


state = {
    "video_path": None,
    "filename": "",
    "status": "Ready",

    "frames_total": 0,
    "frames_processed": 0,

    "fps": 0,
    "resolution": "—",
    "duration": 0,

    "fall_detected": False,
    "fall_count": 0,

    "sms_status": "Not triggered",
    "sms_sent": False,

    "events": [],

    "stream_token": 0,
    "analysis_started": False
}


def add_event(message):

    event = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "message": message
    }

    with lock:
        state["events"].insert(0, event)
        state["events"] = state["events"][:50]

def load_results():
    if not os.path.exists(RESULTS_FILE):
        return []

    with open(RESULTS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_results(results):
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=4)


def calculate_metrics(results):
    tp = tn = fp = fn = 0

    for result in results:
        actual = result["actual"]
        predicted = result["predicted"]

        if actual == "Fall" and predicted == "Fall":
            tp += 1
        elif actual == "No Fall" and predicted == "No Fall":
            tn += 1
        elif actual == "No Fall" and predicted == "Fall":
            fp += 1
        elif actual == "Fall" and predicted == "No Fall":
            fn += 1

    total = tp + tn + fp + fn

    accuracy = (tp + tn) / total * 100 if total else None
    precision = tp / (tp + fp) * 100 if tp + fp else None
    recall = tp / (tp + fn) * 100 if tp + fn else None

    f1 = (
        2 * tp / (2 * tp + fp + fn) * 100
        if 2 * tp + fp + fn else None
    )

    return {
        "total": total,
        "TP": tp,
        "TN": tn,
        "FP": fp,
        "FN": fn,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1_score": f1
    }

def allowed_file(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


def send_sms_alert():

    if not TWILIO_AVAILABLE:

        with lock:
            state["sms_status"] = "Twilio package missing"

        add_event("SMS failed: Twilio package missing")
        return

    if not all([TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM, TWILIO_TO]):

        with lock:
            state["sms_status"] = "Credentials not configured"

        add_event("SMS not sent: Configure Twilio credentials")
        return

    try:

        client = Client(TWILIO_SID, TWILIO_TOKEN)

        message = client.messages.create(
            body=(
                "SAFESTEP AI ALERT\n"
                "A possible fall event was detected in the "
                "monitored video.\n"
                "Please verify the person's condition.\n"
                "Academic prototype notification."
            ),
            from_=TWILIO_FROM,
            to=TWILIO_TO
        )

        with lock:
            state["sms_status"] = "SMS accepted by provider"
            state["sms_sent"] = True

        add_event("SMS accepted by provider: " + message.sid)

    except Exception as exc:
     print("SMS ERROR:", repr(exc))
     print("ERROR CODE:", getattr(exc, "code", None))

     with lock:
        state["sms_status"] = "SMS sending failed"

     add_event("SMS error: " + type(exc).__name__)


def trigger_fall_alert():

    with lock:
        if state["fall_detected"]:
            return

        state["fall_detected"] = True
        state["fall_count"] += 1
        state["sms_status"] = "Sending SMS..."
        state["sms_sent"] = False

    add_event("EMERGENCY WARNING: Possible fall detected")

    threading.Thread(
        target=send_sms_alert,
        daemon=True
    ).start()


def analyse_pose(landmarks, width, height, previous_hip_y):

    ids = mp_pose.PoseLandmark

    important = [
        ids.LEFT_SHOULDER,
        ids.RIGHT_SHOULDER,
        ids.LEFT_HIP,
        ids.RIGHT_HIP,
        ids.LEFT_KNEE,
        ids.RIGHT_KNEE,
        ids.LEFT_ANKLE,
        ids.RIGHT_ANKLE
    ]

    points = []

    for landmark_id in important:

        point = landmarks[landmark_id.value]

        if point.visibility < 0.45:
            continue

        points.append((
            int(point.x * width),
            int(point.y * height)
        ))

    if len(points) < 4:
        return None

    left_shoulder = landmarks[ids.LEFT_SHOULDER.value]
    right_shoulder = landmarks[ids.RIGHT_SHOULDER.value]

    left_hip = landmarks[ids.LEFT_HIP.value]
    right_hip = landmarks[ids.RIGHT_HIP.value]

    if min(
        left_shoulder.visibility,
        right_shoulder.visibility,
        left_hip.visibility,
        right_hip.visibility
    ) < 0.45:
        return None

    sx = (left_shoulder.x + right_shoulder.x) / 2 * width
    sy = (left_shoulder.y + right_shoulder.y) / 2 * height

    hx = (left_hip.x + right_hip.x) / 2 * width
    hy = (left_hip.y + right_hip.y) / 2 * height

    dx = sx - hx
    dy = sy - hy

    angle = abs(np.degrees(np.arctan2(dx, -dy)))

    angle = min(angle, 180 - angle)

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]

    body_width = max(xs) - min(xs)
    body_height = max(ys) - min(ys)

    aspect_ratio = body_width / max(body_height, 1)

    hip_y = (left_hip.y + right_hip.y) / 2

    vertical_movement = 0

    if previous_hip_y is not None:

        vertical_movement = hip_y - previous_hip_y

    return {
        "angle": float(angle),
        "aspect_ratio": float(aspect_ratio),
        "hip_y": float(hip_y),
        "vertical_movement": float(vertical_movement)
    }


class FallDetector:

    def __init__(self, fps):

        self.fps = max(1, fps)

        self.fall_frames = 0

        self.previous_hip_y = None

        self.confirmation_frames = max(
            3,
            int(self.fps * 0.5)
        )

        self.recent_posture = []

    def detect(self, landmarks, width, height):

        features = analyse_pose(
            landmarks,
            width,
            height,
            self.previous_hip_y
        )

        if features is None:
            return None

        self.previous_hip_y = features["hip_y"]

        angle = features["angle"]
        ratio = features["aspect_ratio"]
        movement = features["vertical_movement"]

        # Horizontal body posture.
        horizontal_posture = (
            angle >= 60 and ratio >= 0.75
        )

        # Strong posture change combined with downward movement.
        sudden_fall_pattern = (
            angle >= 65
            and movement >= 0.035
        )

        # A horizontal posture sustained across frames.
        self.recent_posture.append(horizontal_posture)

        if len(self.recent_posture) > self.confirmation_frames:
            self.recent_posture.pop(0)

        sustained_horizontal = (
            len(self.recent_posture) >= self.confirmation_frames
            and sum(self.recent_posture) >= self.confirmation_frames * 0.75
        )

        possible_fall = (
            sudden_fall_pattern
            or sustained_horizontal
        )

        if possible_fall:
            self.fall_frames += 1
        else:
            self.fall_frames = max(0, self.fall_frames - 1)

        confirmed = (
            self.fall_frames >= self.confirmation_frames
        )

        return {
            "angle": angle,
            "ratio": ratio,
            "movement": movement,
            "possible_fall": possible_fall,
            "confirmed": confirmed
        }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():

    if "video" not in request.files:
        return jsonify({"error": "Video missing"}), 400

    file = request.files["video"]

    if not file.filename:
        return jsonify({"error": "Choose a video"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Unsupported video format"}), 400

    filename = secure_filename(file.filename)

    unique_name = str(int(time.time() * 1000)) + "_" + filename

    path = os.path.join(UPLOAD_DIR, unique_name)

    file.save(path)

    cap = cv2.VideoCapture(path)

    if not cap.isOpened():

        cap.release()
        os.remove(path)

        return jsonify({"error": "Cannot read video"}), 400

    fps = cap.get(cv2.CAP_PROP_FPS) or 0

    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    cap.release()

    with lock:

        state.update({
            "video_path": path,
            "filename": filename,

            "status": "Ready to analyse",

            "frames_total": frames,
            "frames_processed": 0,

            "fps": round(fps, 2),
            "resolution": f"{width} x {height}",

            "duration": round(frames / fps, 2) if fps > 0 else 0,

            "fall_detected": False,
            "fall_count": 0,

            "sms_status": "Not triggered",
            "sms_sent": False,

            "events": [],
            "stream_token": state["stream_token"] + 1,
            "analysis_started": False
        })

    add_event("Video uploaded: " + filename)

    return jsonify({
        "message": "Video uploaded successfully",
        "metadata": {
            "frames": frames,
            "fps": round(fps, 2),
            "resolution": f"{width} x {height}",
            "duration": round(frames / fps, 2) if fps > 0 else 0
        }
    })


def frame_stream(path, token):

    cap = cv2.VideoCapture(path)

    if not cap.isOpened():

        with lock:
            state["status"] = "Could not open video"

        return

    fps = cap.get(cv2.CAP_PROP_FPS)

    if not fps or fps < 1:
        fps = 25

    detector = FallDetector(fps)

    processed = 0

    alert_triggered = False

    with lock:
        state["status"] = "Analysing"
        state["analysis_started"] = True

    add_event("Video analysis started")

    try:

        with mp_pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        ) as pose:

            while True:

                with lock:
                    if token != state["stream_token"]:
                        break

                ok, frame = cap.read()

                if not ok:
                    break

                processed += 1

                h, w = frame.shape[:2]

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                result = pose.process(rgb)

                detection = None

                if result.pose_landmarks:

                    mp_draw.draw_landmarks(
                        frame,
                        result.pose_landmarks,
                        mp_pose.POSE_CONNECTIONS
                    )

                    detection = detector.detect(
                        result.pose_landmarks.landmark,
                        w,
                        h
                    )

                if detection is not None:

                    angle = detection["angle"]

                    if detection["confirmed"] and not alert_triggered:

                        alert_triggered = True
                        trigger_fall_alert()

                else:
                    angle = None

                with lock:
                    state["frames_processed"] = processed

                    if alert_triggered:
                        state["status"] = "Possible fall detected"
                    else:
                        state["status"] = "Analysing"

                if alert_triggered:

                    color = (0, 0, 255)
                    label = "FALL DETECTED - VERIFY PERSON"

                else:

                    color = (0, 170, 40)
                    label = "MONITORING"

                cv2.rectangle(
                    frame,
                    (8, 8),
                    (w - 8, 75),
                    color,
                    -1
                )

                cv2.putText(
                    frame,
                    label,
                    (18, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2
                )

                angle_text = (
                    f"Torso angle: {angle:.1f} degrees"
                    if angle is not None
                    else "Pose not detected"
                )

                cv2.putText(
                    frame,
                    angle_text,
                    (18, 60),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1
                )

                if w > 960:
                    frame = cv2.resize(
                        frame,
                        (960, int(h * 960 / w))
                    )

                encoded, buffer = cv2.imencode(".jpg", frame)

                if encoded:

                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n\r\n"
                        + buffer.tobytes()
                        + b"\r\n"
                    )

                time.sleep(1 / fps)

    except Exception as exc:

        add_event("Processing error: " + type(exc).__name__)

        with lock:
            state["status"] = "Processing error"

    finally:

        cap.release()

        with lock:

            if token == state["stream_token"]:

                if state["status"] != "Processing error":
                    state["status"] = "Analysis complete"

                state["analysis_started"] = False

        add_event("Video analysis finished")


@app.route("/stream")
def stream():

    with lock:

        path = state["video_path"]
        token = state["stream_token"]

        if state["analysis_started"]:
            return "Analysis already running", 409

        state["analysis_started"] = True

    if not path or not os.path.isfile(path):

        with lock:
            state["analysis_started"] = False

        return "Upload video first", 400

    return Response(
        frame_stream(path, token),
        mimetype="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache, no-store"}
    )


@app.route("/status")
def status():

    with lock:

        return jsonify({
            "filename": state["filename"],
            "status": state["status"],

            "frames_total": state["frames_total"],
            "frames_processed": state["frames_processed"],

            "fps": state["fps"],
            "resolution": state["resolution"],
            "duration": state["duration"],

            "fall_detected": state["fall_detected"],
            "fall_count": state["fall_count"],

            "sms_status": state["sms_status"],
            "sms_sent": state["sms_sent"],

            "events": list(state["events"])
        })

@app.route("/reset", methods=["POST"])
def reset():

    with lock:

        state["stream_token"] += 1

        state.update({
            "video_path": None,
            "filename": "",
            "status": "Ready",

            "frames_total": 0,
            "frames_processed": 0,

            "fps": 0,
            "resolution": "—",
            "duration": 0,

            "fall_detected": False,
            "fall_count": 0,

            "sms_status": "Not triggered",
            "sms_sent": False,

            "events": [],
            "analysis_started": False
        })

    return jsonify({"message": "Project reset successfully"})

@app.route("/save_test", methods=["POST"])
def save_test():
    data = request.get_json(silent=True) or {}
    actual = data.get("actual")

    if actual not in ["Fall", "No Fall"]:
        return jsonify({"error": "Select actual activity"}), 400

    with lock:
        if state["analysis_started"]:
            return jsonify({"error": "Analysis still running"}), 400

        if state["status"] != "Analysis complete":
            return jsonify({"error": "Complete video analysis first"}), 400

        filename = state["filename"]
        predicted = "Fall" if state["fall_detected"] else "No Fall"

        results = load_results()

        # One saved evaluation per uploaded video
        upload_id = state["video_path"]

        if any(r.get("upload_id") == upload_id for r in results):
            return jsonify({"error": "This video test is already saved"}), 409

        results.append({
            "upload_id": upload_id,
            "filename": filename,
            "actual": actual,
            "predicted": predicted,
            "time": datetime.now().isoformat(timespec="seconds")
        })

        save_results(results)

    return jsonify({
        "message": "Test result saved",
        "metrics": calculate_metrics(results)
    })


@app.route("/evaluation_data")
def evaluation_data():
    with lock:
        results = load_results()

    return jsonify({
        "results": results,
        "metrics": calculate_metrics(results)
    })


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        threaded=True
    ) 
