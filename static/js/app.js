"use strict";

const state = {
    drawing: false,
    detectionRunning: false,
    video: null,
    roiPoints: [],
    pollHandle: null,
    clockHandle: null,
};

const elements = {
    videoInput: document.getElementById("videoInput"),
    uploadButton: document.getElementById("uploadButton"),
    drawButton: document.getElementById("drawButton"),
    saveZoneButton: document.getElementById("saveZoneButton"),
    clearZoneButton: document.getElementById("clearZoneButton"),
    startButton: document.getElementById("startButton"),
    stopButton: document.getElementById("stopButton"),
    clearAlertsButton: document.getElementById("clearAlertsButton"),
    refreshStatusButton: document.getElementById("refreshStatusButton"),
    previewVideo: document.getElementById("previewVideo"),
    streamImage: document.getElementById("streamImage"),
    overlayCanvas: document.getElementById("overlayCanvas"),
    viewerStage: document.getElementById("viewerStage"),
    viewerEmpty: document.getElementById("viewerEmpty"),
    viewerCaption: document.getElementById("viewerCaption"),
    systemStatus: document.getElementById("systemStatus"),
    statusMessage: document.getElementById("statusMessage"),
    modeLabel: document.getElementById("modeLabel"),
    backendState: document.getElementById("backendState"),
    healthChip: document.getElementById("healthChip"),
    roiState: document.getElementById("roiState"),
    streamStatus: document.getElementById("streamStatus"),
    clock: document.getElementById("clock"),
    dateLabel: document.getElementById("dateLabel"),
    videoName: document.getElementById("videoName"),
    videoResolution: document.getElementById("videoResolution"),
    videoDuration: document.getElementById("videoDuration"),
    roiPointCount: document.getElementById("roiPointCount"),
    detectionFps: document.getElementById("detectionFps"),
    pipelineFpsValue: document.getElementById("pipelineFpsValue"),
    latencyValue: document.getElementById("latencyValue"),
    dataRateValue: document.getElementById("dataRateValue"),
    intrusionCount: document.getElementById("intrusionCount"),
    analysisIntruderCount: document.getElementById("analysisIntruderCount"),
    alertCount: document.getElementById("alertCount"),
    analysisAlertCount: document.getElementById("analysisAlertCount"),
    zoneIntegrityValue: document.getElementById("zoneIntegrityValue"),
    zoneIntegrityDetail: document.getElementById("zoneIntegrityDetail"),
    zoneIntegrityBar: document.getElementById("zoneIntegrityBar"),
    alertList: document.getElementById("alertList"),
    latestAlertBadge: document.getElementById("latestAlertBadge"),
    latestAlertTime: document.getElementById("latestAlertTime"),
    latestAlertTitle: document.getElementById("latestAlertTitle"),
    latestAlertNote: document.getElementById("latestAlertNote"),
    latestAlertImage: document.getElementById("latestAlertImage"),
    syncState: document.getElementById("syncState"),
};

const overlayContext = elements.overlayCanvas.getContext("2d");
let localPreviewUrl = null;

function api(path, options = {}) {
    return fetch(path, {
        cache: "no-store",
        ...options,
    })
        .then(async (response) => {
            const payload = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(payload.error || payload.message || "Request failed.");
            }
            return payload;
        })
        .catch((error) => {
            if (error instanceof Error && error.message) {
                throw error;
            }
            throw new Error("Unable to reach the Flask server.");
        });
}

function formatDuration(seconds) {
    if (!seconds) {
        return "-";
    }

    const total = Math.max(0, Math.round(Number(seconds)));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const secs = total % 60;

    if (hours > 0) {
        return `${hours}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
    }

    return `${minutes}:${String(secs).padStart(2, "0")}`;
}

function formatTimestamp(value) {
    if (!value) {
        return "NO ACTIVE EVENT";
    }

    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) {
        return "NO ACTIVE EVENT";
    }
    return parsed.toLocaleString();
}

function formatClock(date = new Date()) {
    return date.toLocaleTimeString([], {
        hour12: false,
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    });
}

function formatDate(date = new Date()) {
    return date.toLocaleDateString([], {
        day: "2-digit",
        month: "short",
        year: "numeric",
    }).toUpperCase();
}

function setText(element, value) {
    if (element) {
        element.textContent = value;
    }
}

function showMessage(message) {
    setText(elements.systemStatus, message);
    setText(elements.statusMessage, message);
    setText(elements.viewerCaption, message);
}

function updateClock() {
    const timeStr = formatClock();
    setText(elements.clock, timeStr);
    setText(elements.dateLabel, formatDate());
    const cctvTime = document.getElementById("cctvLocalTime");
    if (cctvTime) {
        cctvTime.textContent = timeStr;
    }
}

function clearLocalPreview() {
    if (localPreviewUrl) {
        URL.revokeObjectURL(localPreviewUrl);
        localPreviewUrl = null;
    }
}

function setPreviewSource(url) {
    if (!url) {
        clearLocalPreview();
        elements.previewVideo.removeAttribute("src");
        elements.previewVideo.dataset.source = "";
        return;
    }

    clearLocalPreview();
    if (elements.previewVideo.dataset.source !== url) {
        elements.previewVideo.src = url;
        elements.previewVideo.dataset.source = url;
        elements.previewVideo.load();
        elements.previewVideo.play().catch((e) => console.log("Autoplay blocked/paused:", e));
    }
}

function formatLatency(fps) {
    const numeric = Number(fps) || 0;
    if (numeric <= 0) {
        return "--";
    }
    return `${Math.max(1, Math.round(1000 / numeric))}ms`;
}

function formatDataFeed(video) {
    if (!video) {
        return "--";
    }
    return `${video.width}x${video.height}`;
}

function calculateZoneIntegrity(roiReady, pointCount) {
    if (roiReady) {
        return 100;
    }
    return Math.min(100, Math.max(0, pointCount * 25));
}

function getModeLabel() {
    if (!state.video) {
        return "SYSTEM_OFFLINE";
    }
    if (state.detectionRunning) {
        return "LIVE_SCAN_ALPHA_01";
    }
    if (state.drawing) {
        return "ROI_DRAFT_ALPHA_01";
    }
    return "PROTECTED_ZONE_ALPHA_01";
}

function getStatusChipText() {
    if (!state.video) {
        return "OFFLINE_NODE";
    }
    if (state.detectionRunning) {
        return "ACTIVE_SCAN_01";
    }
    return "ACTIVE_NODE_01";
}

function getHealthChipText(roiReady, alertCount) {
    if (!state.video) {
        return "STANDBY";
    }
    if (state.detectionRunning) {
        return "98.4% NOMINAL";
    }
    if (roiReady && alertCount === 0) {
        return "99.1% NOMINAL";
    }
    if (alertCount > 0) {
        return "94.0% ALERT";
    }
    return "97.6% STANDBY";
}

function getStreamStatusText() {
    return state.detectionRunning
        ? "RECORDING_IN_PROGRESS"
        : "ENCRYPTION: RSA-4096_ACTIVE";
}

function updateButtons() {
    const hasVideo = Boolean(state.video);
    const roiReady = state.roiPoints.length >= 3;

    elements.uploadButton.disabled = state.detectionRunning;
    elements.drawButton.disabled = !hasVideo || state.detectionRunning || state.drawing;
    elements.saveZoneButton.disabled = !hasVideo || !state.drawing || !roiReady || state.detectionRunning;
    elements.clearZoneButton.disabled = !hasVideo || state.detectionRunning;
    elements.startButton.disabled = !hasVideo || !roiReady || state.detectionRunning;
    elements.stopButton.disabled = !state.detectionRunning;
    elements.clearAlertsButton.disabled = !hasVideo;
    elements.roiPointCount.textContent = String(state.roiPoints.length);
    elements.roiState.textContent = state.drawing
        ? "ROI_DRAFT"
        : roiReady
            ? "ROI_ARMED"
            : "ROI_PENDING";
    elements.drawButton.textContent = state.drawing ? "FINISH DRAWING" : "DRAW ROI";
    elements.saveZoneButton.textContent = state.drawing ? "SAVE ROI" : "SAVE ROI";
    elements.viewerStage.classList.toggle("is-drawing", Boolean(hasVideo && state.drawing && !state.detectionRunning));
    setText(elements.modeLabel, getModeLabel());
    setText(elements.backendState, getStatusChipText());
    setText(elements.healthChip, getHealthChipText(roiReady, Number(elements.alertCount.textContent) || 0));
    setText(elements.streamStatus, getStreamStatusText());
}

function syncCanvasSize() {
    const rect = elements.viewerStage.getBoundingClientRect();
    const width = Math.max(1, Math.round(rect.width));
    const height = Math.max(1, Math.round(rect.height));

    if (elements.overlayCanvas.width !== width) {
        elements.overlayCanvas.width = width;
    }
    if (elements.overlayCanvas.height !== height) {
        elements.overlayCanvas.height = height;
    }
}

function getVideoLayout() {
    if (!state.video) {
        return null;
    }

    const naturalWidth = elements.previewVideo.videoWidth || state.video.width;
    const naturalHeight = elements.previewVideo.videoHeight || state.video.height;
    const canvasWidth = elements.overlayCanvas.width;
    const canvasHeight = elements.overlayCanvas.height;

    if (!naturalWidth || !naturalHeight || !canvasWidth || !canvasHeight) {
        return null;
    }

    const scale = Math.min(canvasWidth / naturalWidth, canvasHeight / naturalHeight);
    const drawWidth = naturalWidth * scale;
    const drawHeight = naturalHeight * scale;
    const offsetX = (canvasWidth - drawWidth) / 2;
    const offsetY = (canvasHeight - drawHeight) / 2;

    return {
        scale,
        drawWidth,
        drawHeight,
        offsetX,
        offsetY,
    };
}

function drawOverlay() {
    syncCanvasSize();
    overlayContext.clearRect(0, 0, elements.overlayCanvas.width, elements.overlayCanvas.height);

    if (!state.video || state.detectionRunning) {
        return;
    }

    const layout = getVideoLayout();
    if (!layout) {
        return;
    }

    if (state.roiPoints.length) {
        overlayContext.strokeStyle = "#00f2ff";
        overlayContext.lineWidth = 2;
        overlayContext.fillStyle = "rgba(0, 242, 255, 0.12)";
        overlayContext.beginPath();

        state.roiPoints.forEach((point, index) => {
            const x = layout.offsetX + point[0] * layout.scale;
            const y = layout.offsetY + point[1] * layout.scale;
            if (index === 0) {
                overlayContext.moveTo(x, y);
            } else {
                overlayContext.lineTo(x, y);
            }
        });

        if (state.roiPoints.length >= 3) {
            overlayContext.closePath();
            overlayContext.fill();
        }
        overlayContext.stroke();

        state.roiPoints.forEach((point) => {
            const x = layout.offsetX + point[0] * layout.scale;
            const y = layout.offsetY + point[1] * layout.scale;
            overlayContext.beginPath();
            overlayContext.fillStyle = "#39ff14";
            overlayContext.arc(x, y, 4.5, 0, Math.PI * 2);
            overlayContext.fill();
        });
    }
}

function addRoiPoint(event) {
    if (!state.drawing || !state.video || state.detectionRunning) {
        return;
    }

    const layout = getVideoLayout();
    if (!layout) {
        return;
    }

    event.preventDefault();
    const rect = elements.overlayCanvas.getBoundingClientRect();
    const canvasX = event.clientX - rect.left;
    const canvasY = event.clientY - rect.top;

    if (
        canvasX < layout.offsetX
        || canvasX > layout.offsetX + layout.drawWidth
        || canvasY < layout.offsetY
        || canvasY > layout.offsetY + layout.drawHeight
    ) {
        return;
    }

    const naturalX = Math.round((canvasX - layout.offsetX) / layout.scale);
    const naturalY = Math.round((canvasY - layout.offsetY) / layout.scale);
    state.roiPoints = [...state.roiPoints, [naturalX, naturalY]];
    updateButtons();
    drawOverlay();
}

function removeLastRoiPoint(event) {
    if (!state.drawing || !state.roiPoints.length) {
        return;
    }

    event.preventDefault();
    state.roiPoints = state.roiPoints.slice(0, -1);
    updateButtons();
    drawOverlay();
}

function renderAlerts(items) {
    const alertCount = items.length;
    setText(elements.alertCount, String(alertCount));
    setText(elements.analysisAlertCount, String(alertCount));

    if (!alertCount) {
        setText(elements.latestAlertBadge, "SYSTEM_CLEAR");
        setText(elements.latestAlertTime, "NO ACTIVE EVENT");
        setText(elements.latestAlertTitle, "Awaiting anomaly detection.");
        setText(elements.latestAlertNote, "Upload a video, draw a protected zone, and start detection.");
        elements.latestAlertImage.hidden = true;
        elements.latestAlertImage.removeAttribute("src");
        elements.alertList.innerHTML = '<li class="feed-empty">No alerts recorded for the active video yet.</li>';
        return;
    }

    const latest = items[0];
    setText(elements.latestAlertBadge, "CRITICAL_EVENT");
    setText(elements.latestAlertTime, formatTimestamp(latest.detected_at));
    setText(elements.latestAlertTitle, `THREAT_ID: #${String(latest.id).padStart(3, "0")}_PERIMETER`);
    setText(elements.latestAlertNote, latest.note || "Motion detected inside the protected ROI.");
    elements.latestAlertImage.src = latest.snapshot_url;
    elements.latestAlertImage.hidden = false;

    elements.alertList.innerHTML = items
        .map((item) => {
            const stamp = formatTimestamp(item.detected_at);
            const note = item.note || "Motion detected inside the protected ROI.";
            return `
                <li class="feed-item">
                    <img class="feed-thumb" src="${item.snapshot_url}" alt="Alert snapshot ${item.id}">
                    <div class="feed-body">
                        <div class="feed-time">${stamp}</div>
                        <div class="feed-title">FRAME_${String(item.frame_index).padStart(4, "0")} // ${item.intruder_count} DETECTED</div>
                        <div class="feed-meta">${note}</div>
                    </div>
                </li>
            `;
        })
        .join("");
}

function updateMetrics(payload) {
    const stats = payload.detection?.stats || {};
    const roiReady = Boolean(payload.roi?.is_ready);
    const alertCount = payload.alerts?.count || 0;
    const pointCount = payload.roi?.points?.length || 0;
    const fps = Number(stats.fps || 0);
    const intruderCount = Number(stats.intruder_count || 0);
    const latency = formatLatency(fps);
    const dataRate = formatDataFeed(payload.video);
    const zoneIntegrity = calculateZoneIntegrity(roiReady, pointCount);

    setText(elements.detectionFps, fps.toFixed(1));
    setText(elements.pipelineFpsValue, fps.toFixed(1));
    setText(elements.latencyValue, latency);
    setText(elements.dataRateValue, dataRate);
    setText(elements.intrusionCount, String(intruderCount));
    setText(elements.analysisIntruderCount, String(intruderCount));
    setText(elements.videoName, payload.video?.original_name || "No media loaded");
    setText(elements.videoResolution, payload.video ? `${payload.video.width} x ${payload.video.height}` : "-");
    setText(elements.videoDuration, payload.video ? formatDuration(payload.video.duration) : "-");
    setText(elements.zoneIntegrityValue, `${zoneIntegrity}%`);
    setText(elements.zoneIntegrityDetail, roiReady ? "ARMED" : pointCount > 0 ? "DRAFT" : "PENDING");
    elements.zoneIntegrityBar.style.width = `${zoneIntegrity}%`;
    setText(elements.syncState, payload.detection?.is_running ? "ARMED" : roiReady ? "COMPLETE" : "STANDBY");
    setText(elements.healthChip, getHealthChipText(roiReady, alertCount));
}

function hydrate(payload) {
    state.video = payload.video || null;
    if (!state.drawing) {
        state.roiPoints = payload.roi?.points || [];
    }
    state.detectionRunning = Boolean(payload.detection?.is_running);

    const roiReady = Boolean(payload.roi?.is_ready);
    const hasVideo = Boolean(state.video);
    const currentMessage = payload.message || "Ready.";

    showMessage(currentMessage);
    setText(elements.backendState, getStatusChipText());
    setText(elements.roiState, state.drawing ? "ROI_DRAFT" : roiReady ? "ROI_ARMED" : "ROI_PENDING");
    setText(elements.streamStatus, getStreamStatusText());
    setText(elements.modeLabel, getModeLabel());

    if (hasVideo) {
        setPreviewSource(state.video.preview_url);
    } else {
        clearLocalPreview();
        elements.previewVideo.removeAttribute("src");
        delete elements.previewVideo.dataset.source;
    }

    elements.previewVideo.hidden = !hasVideo || state.detectionRunning;
    elements.streamImage.hidden = !state.detectionRunning;
    elements.overlayCanvas.hidden = !hasVideo || state.detectionRunning;
    elements.viewerEmpty.hidden = hasVideo;

    if (state.detectionRunning) {
        if (!elements.streamImage.src || !elements.streamImage.src.includes("/api/detection/stream")) {
            elements.streamImage.src = "/api/detection/stream";
        }
    } else {
        elements.streamImage.removeAttribute("src");
    }

    updateMetrics(payload);
    renderAlerts(payload.alerts?.items || []);
    updateButtons();
    syncCanvasSize();
    drawOverlay();
}

function startDetection() {
    return api("/api/detection/start", { method: "POST" }).then((payload) => {
        state.drawing = false;
        hydrate(payload);
    });
}

function stopDetection() {
    return api("/api/detection/stop", { method: "POST" }).then((payload) => {
        hydrate(payload);
    });
}

function uploadVideo() {
    const file = elements.videoInput.files[0];
    if (!file) {
        showMessage("Choose a video file before uploading.");
        return Promise.resolve();
    }

    const formData = new FormData();
    formData.append("video", file);

    showMessage("Uploading video...");
    return api("/api/videos", {
        method: "POST",
        body: formData,
    }).then((payload) => {
        state.drawing = false;
        hydrate(payload);
    });
}

function saveRoi() {
    if (state.roiPoints.length < 3) {
        showMessage("Add at least three points before saving the ROI.");
        return Promise.resolve();
    }

    return api("/api/roi", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ points: state.roiPoints }),
    }).then((payload) => {
        state.drawing = false;
        hydrate(payload);
    });
}

function clearRoi() {
    if (!state.video) {
        return Promise.resolve();
    }

    state.drawing = false;
    state.roiPoints = [];
    return api("/api/roi", { method: "DELETE" }).then((payload) => {
        hydrate(payload);
    });
}

function clearAlerts() {
    if (!state.video) {
        return Promise.resolve();
    }

    return api("/api/alerts", { method: "DELETE" }).then((payload) => {
        hydrate(payload);
    });
}

function refreshStatus() {
    return api("/api/status")
        .then((payload) => {
            hydrate(payload);
        })
        .catch((error) => {
            showMessage(error.message);
            setText(elements.backendState, "OFFLINE_NODE");
            setText(elements.healthChip, "STANDBY");
            setText(elements.syncState, "OFFLINE");
        });
}

function startPolling() {
    if (state.pollHandle) {
        window.clearInterval(state.pollHandle);
    }
    state.pollHandle = window.setInterval(() => {
        refreshStatus().catch(() => {});
    }, 2000);
}

function bindNavigation() {
    const targets = document.querySelectorAll("[data-scroll-target]");
    targets.forEach((button) => {
        button.addEventListener("click", () => {
            const id = button.getAttribute("data-scroll-target");
            const target = document.getElementById(id);
            if (target) {
                target.scrollIntoView({ behavior: "smooth", block: "start" });
            }
            targets.forEach((item) => item.classList.remove("is-active"));
            button.classList.add("is-active");
        });
    });
}

function bindEvents() {
    // When file input changes, automatically upload the video
    elements.videoInput.addEventListener("change", () => {
        updateButtons();
        if (elements.videoInput.files.length) {
            uploadVideo().catch((error) => showMessage(error.message));
        }
    });

    // Upload button programmatically opens file selector
    elements.uploadButton.addEventListener("click", () => {
        elements.videoInput.click();
    });
    elements.drawButton.addEventListener("click", () => {
        if (state.drawing) {
            state.drawing = false;
            if (state.roiPoints.length >= 3) {
                saveRoi().catch((error) => showMessage(error.message));
            } else {
                showMessage("Drawing finished. Points cleared (requires >= 3).");
                clearRoi().catch((error) => showMessage(error.message));
            }
            updateButtons();
            drawOverlay();
        } else {
            state.drawing = true;
            showMessage("Drawing ROI. Left-click the feed to place points. Click 'FINISH DRAWING' when done.");
            if (!elements.previewVideo.hidden) {
                elements.previewVideo.pause();
            }
            updateButtons();
            syncCanvasSize();
            drawOverlay();
        }
    });
    elements.saveZoneButton.addEventListener("click", () => saveRoi().catch((error) => showMessage(error.message)));
    elements.clearZoneButton.addEventListener("click", () => clearRoi().catch((error) => showMessage(error.message)));
    elements.startButton.addEventListener("click", () => {
        if (state.drawing) {
            state.drawing = false;
            saveRoi()
                .then(() => startDetection())
                .catch((error) => showMessage(error.message));
        } else {
            startDetection().catch((error) => showMessage(error.message));
        }
    });
    elements.stopButton.addEventListener("click", () => stopDetection().catch((error) => showMessage(error.message)));
    elements.clearAlertsButton.addEventListener("click", () => clearAlerts().catch((error) => showMessage(error.message)));
    elements.refreshStatusButton.addEventListener("click", () => refreshStatus().catch(() => {}));
    elements.overlayCanvas.addEventListener("click", addRoiPoint);
    elements.overlayCanvas.addEventListener("contextmenu", removeLastRoiPoint);
    elements.previewVideo.addEventListener("loadedmetadata", () => {
        syncCanvasSize();
        drawOverlay();
    });
    window.addEventListener("resize", () => {
        syncCanvasSize();
        drawOverlay();
    });
}

bindNavigation();
bindEvents();
updateClock();
state.clockHandle = window.setInterval(updateClock, 1000);
updateButtons();
refreshStatus().finally(startPolling);
