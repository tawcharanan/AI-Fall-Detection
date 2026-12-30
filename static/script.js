
const uploadForm = document.getElementById("uploadForm");
const videoFile = document.getElementById("videoFile");

const uploadBtn = document.getElementById("uploadBtn");
const analyseBtn = document.getElementById("analyseBtn");
const resetBtn = document.getElementById("resetBtn");

const videoStage = document.getElementById("videoStage");
const message = document.getElementById("message");

let uploaded = false;
let analysisStarted = false;
let previousFall = false;
let lastEventKey = "";


// File selection

videoFile.addEventListener("change", () => {

    const file = videoFile.files[0];

    if (file) {
        document.getElementById("fileLabel").textContent =
            file.name;

        message.textContent = "Video selected successfully.";
    }

});


// Upload video

uploadForm.addEventListener("submit", async (e) => {

    e.preventDefault();

    const file = videoFile.files[0];

    if (!file) {
        message.textContent = "Please select a video.";
        return;
    }

    const formData = new FormData();

    formData.append("video", file);

    uploadBtn.disabled = true;
    uploadBtn.textContent = "Uploading...";

    message.textContent = "Uploading video...";

    try {

        const response = await fetch("/upload", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Upload failed");
        }

        uploaded = true;
        analysisStarted = false;
        previousFall = false;

        analyseBtn.disabled = false;
        analyseBtn.textContent = "Start Analysis";

        message.textContent = data.message;

        document.getElementById("duration").textContent =
            data.metadata.duration;

        document.getElementById("fps").textContent =
            data.metadata.fps;

        document.getElementById("processed").textContent = "0";

        document.getElementById("totalFrames").textContent =
            "Of " + data.metadata.frames + " frames";

        document.getElementById("frameCounter").textContent =
            "Frames: 0 / " + data.metadata.frames;

        document.getElementById("resolutionLabel").textContent =
            "Resolution: " + data.metadata.resolution;

        document.getElementById("fallCount").textContent = "0";

        document.getElementById("alertBanner").classList.add("hidden");

        document.getElementById("smsStatus").textContent =
            "Not triggered";

        document.getElementById("smsIndicator").className =
            "sms-indicator";

        document.getElementById("systemStatus").textContent =
            "Ready to analyse";

        document.getElementById("statusNote").textContent =
            data.filename || "Video uploaded";

        document.getElementById("resultBox").className =
            "result-box safe";

        document.getElementById("resultSymbol").textContent = "✓";

        document.getElementById("resultTitle").textContent =
            "System Ready";

        document.getElementById("resultText").textContent =
            "Start analysis to monitor the video.";

        videoStage.innerHTML = `
            <div class="placeholder">
                <div class="play">▶</div>
                <b>Video uploaded successfully</b>
                <p>Click Start Analysis.</p>
            </div>
        `;

        lastEventKey = "";

        await updateStatus();

    } catch (error) {

        message.textContent = error.message;

    } finally {

        uploadBtn.disabled = false;
        uploadBtn.textContent = "Upload Video";

    }

});


// Start analysis

analyseBtn.addEventListener("click", async () => {

    if (!uploaded || analysisStarted) return;

    analysisStarted = true;

    analyseBtn.disabled = true;
    analyseBtn.textContent = "Analysis Running...";

    message.textContent = "Analysis started.";

    if ("Notification" in window &&
        Notification.permission === "default") {

        try {
            await Notification.requestPermission();
        } catch (error) {
            console.log("Notification permission unavailable.");
        }

    }

    videoStage.innerHTML = `
        <img
            id="processedVideo"
            src="/stream"
            alt="Processed fall detection video"
        >
    `;

    const processedVideo =
        document.getElementById("processedVideo");

    processedVideo.onerror = () => {

        message.textContent =
            "Video stream stopped or could not be loaded.";

    };

    updateStatus();

});


// Warning sound

function playWarningSound() {

    try {

        const AudioContext =
            window.AudioContext || window.webkitAudioContext;

        if (!AudioContext) return;

        const audio = new AudioContext();

        const oscillator = audio.createOscillator();
        const gain = audio.createGain();

        oscillator.connect(gain);
        gain.connect(audio.destination);

        oscillator.frequency.value = 880;
        gain.gain.value = 0.2;

        oscillator.start();

        oscillator.stop(audio.currentTime + 0.5);

    } catch (error) {

        console.log("Audio unavailable.");

    }

}


// Show emergency alert

function showFallAlert() {

    const banner =
        document.getElementById("alertBanner");

    banner.classList.remove("hidden");

    document.getElementById("alertTime").textContent =
        "Alert received at " + new Date().toLocaleTimeString();

    playWarningSound();

    if ("Notification" in window &&
        Notification.permission === "granted") {

        new Notification("SafeStep AI - Fall Warning", {
            body: "Possible fall detected. Please verify the person.",
            tag: "safestep-fall"
        });

    }

}


// Update dashboard

async function updateStatus() {

    try {

        const response = await fetch("/status", {
            cache: "no-store"
        });

        if (!response.ok) return;

        const data = await response.json();

        document.getElementById("systemStatus").textContent =
            data.status;

        document.getElementById("statusNote").textContent =
            data.filename || "No video selected";

        document.getElementById("processed").textContent =
            data.frames_processed;

        document.getElementById("totalFrames").textContent =
            "Of " + data.frames_total + " frames";

        document.getElementById("frameCounter").textContent =
            "Frames: " + data.frames_processed +
            " / " + data.frames_total;

        document.getElementById("fallCount").textContent =
            data.fall_count;

        document.getElementById("fallStatus");

        document.getElementById("smsStatus").textContent =
            data.sms_status;

        const indicator =
            document.getElementById("smsIndicator");

        indicator.className = "sms-indicator";

        if (data.sms_sent) {
            indicator.classList.add("success");
        } else if (
            data.sms_status === "SMS sending failed" ||
            data.sms_status === "Credentials not configured" ||
            data.sms_status === "Twilio package missing"
        ) {
            indicator.classList.add("error");
        }

        // Fall alert

        if (data.fall_detected) {

            if (!previousFall) {
                showFallAlert();
            }

            document.getElementById("resultBox").className =
                "result-box danger";

            document.getElementById("resultSymbol").textContent = "⚠";

            document.getElementById("resultTitle").textContent =
                "FALL DETECTED!";

            document.getElementById("resultText").textContent =
                "Possible fall confirmed by the prototype. Verify the person.";

        } else {

            document.getElementById("resultBox").className =
                "result-box safe";

            document.getElementById("resultSymbol").textContent = "✓";

            document.getElementById("resultTitle").textContent =
                data.status === "Analysis complete"
                    ? "Analysis Complete"
                    : "Monitoring";

            document.getElementById("resultText").textContent =
                "No possible fall flagged.";

        }

        previousFall = data.fall_detected;

        // Render event history

        const eventsContainer =
            document.getElementById("events");

        const eventKey = JSON.stringify(data.events);

        if (eventKey !== lastEventKey) {

            lastEventKey = eventKey;

            eventsContainer.replaceChildren();

            if (!data.events.length) {

                const empty = document.createElement("p");

                empty.className = "empty";
                empty.textContent = "No events yet.";

                eventsContainer.appendChild(empty);

            } else {

                data.events.forEach(event => {

                    const item = document.createElement("div");
                    item.className = "event-item";

                    const time = document.createElement("span");
                    time.textContent = event.time;

                    const text = document.createElement("b");
                    text.textContent = event.message;

                    item.appendChild(time);
                    item.appendChild(text);

                    eventsContainer.appendChild(item);

                });

            }

        }

        // Analysis completed

        if (
            data.status === "Analysis complete" ||
            data.status === "Processing error" ||
            data.status === "Could not open video"
        ) {

            analysisStarted = false;

            analyseBtn.disabled = false;
            analyseBtn.textContent = "Start Analysis";

        }

    } catch (error) {

        console.log("Status error:", error);

    }

}


// Reset project

resetBtn.addEventListener("click", async () => {

    try {

        const response = await fetch("/reset", {
            method: "POST"
        });

        if (!response.ok) {
            throw new Error("Reset failed");
        }

        location.reload();

    } catch (error) {

        message.textContent = error.message;

    }

});


// Dashboard refresh

setInterval(updateStatus, 1000);

updateStatus();


function formatMetric(value) {
    return value === null || value === undefined
        ? "N/A"
        : Number(value).toFixed(2) + "%";
}

async function loadEvaluation() {
    try {
        const response = await fetch("/evaluation_data");
        const data = await response.json();
        const m = data.metrics;

        document.getElementById("testTotal").textContent = m.total;
        document.getElementById("testAccuracy").textContent =
            formatMetric(m.accuracy);
        document.getElementById("testPrecision").textContent =
            formatMetric(m.precision);
        document.getElementById("testRecall").textContent =
            formatMetric(m.recall);
        document.getElementById("testF1").textContent =
            formatMetric(m.f1_score);

        document.getElementById("testTP").textContent = m.TP;
        document.getElementById("testTN").textContent = m.TN;
        document.getElementById("testFP").textContent = m.FP;
        document.getElementById("testFN").textContent = m.FN;

        const tbody = document.getElementById("testingHistory");
        tbody.replaceChildren();

        for (const r of data.results) {
            const outcome =
                r.actual === "Fall"
                    ? (r.predicted === "Fall" ? "TP" : "FN")
                    : (r.predicted === "Fall" ? "FP" : "TN");

            const tr = document.createElement("tr");

            for (const value of [
                r.filename, r.actual, r.predicted, outcome
            ]) {
                const td = document.createElement("td");
                td.textContent = value;
                tr.appendChild(td);
            }

            tbody.appendChild(tr);
        }
    } catch (error) {
        document.getElementById("evaluationMessage").textContent =
            "Could not load evaluation data.";
    }
}

async function saveEvaluation() {
    const actual = document.getElementById("actualLabel").value;
    const message = document.getElementById("evaluationMessage");

    try {
        const response = await fetch("/save_test", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ actual: actual })
        });

        const data = await response.json();

        message.textContent = data.message || data.error;

        if (response.ok) {
            await loadEvaluation();
        }
    } catch (error) {
        message.textContent = "Could not save test result.";
    }
}

document.addEventListener("DOMContentLoaded", loadEvaluation);

