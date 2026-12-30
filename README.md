# AI-Based Fall Detection and Emergency Alert System

## SafeStep AI

An AI-based fall detection and emergency alert system designed to identify potential human falls from video input and provide emergency notifications.

## Project Overview

SafeStep AI uses computer vision and pose estimation techniques to analyze human body posture and detect potential fall events. The system provides a web-based interface for video uploading, monitoring, and displaying detection results.

## Key Features

- Video upload and processing
- Human pose estimation using MediaPipe
- Fall detection using body posture and torso angle analysis
- Fall event logging and evaluation
- Web-based dashboard using Flask
- Optional emergency SMS notifications using Twilio

## Technologies Used

- Python
- OpenCV
- MediaPipe
- NumPy
- Flask
- Twilio
- HTML, CSS and JavaScript

## Project Workflow

1. Upload a video through the web interface.
2. OpenCV processes the video frames.
3. MediaPipe detects human body landmarks.
4. The system analyzes body posture and torso angle.
5. Potential fall events are detected based on the implemented threshold and duration conditions.
6. Detection results are displayed and logged.
7. Twilio can be used for emergency SMS notifications when configured.

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/tawcharanan/AI-Fall-Detection.git
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate the environment

Windows:

```bash
.venv\\Scripts\\activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure environment variables

Create a `.env` file locally and add your Twilio credentials if SMS notifications are required.

Never upload your `.env` file or secret credentials to GitHub.

### 6. Run the application

```bash
python app.py
```

Open the local Flask URL displayed in the terminal.

## Future Improvements

- Improve fall detection accuracy across different environments.
- Reduce false-positive detections.
- Enhance real-time monitoring.
- Improve emergency notification reliability.

## Author

Tawcharanan Kaur

## Project Type

Academic Project | AI & Machine Learning | Computer Vision
