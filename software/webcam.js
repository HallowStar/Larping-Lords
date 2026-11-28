import { ItemDetector, frameDifference, countForegroundBlobs } from './detector.js';
import { findPhoneCamera } from './phone-camera.js';

const $ = selector => document.querySelector(selector);
const messages = {
  uncalibrated: 'Clear the outlined area, then save the empty view.',
  calibrating: 'Saving the empty view… keep the camera and area still.',
  ready: 'Ready. Place one item inside the outlined area.',
  moving: 'Movement detected. Put the item down and move your hand away.',
  settling: 'Item detected. Waiting for it to stay still…',
  captured: 'Capture ready.', identifying: 'Capture ready · identifying with Tuas…',
  'wait-clear': 'Remove the item to get ready for the next one.',
  'review-clear': 'Clearance needs review. Remove any remaining item. If the area is empty, save a new empty view. Capture now is available for manual review.',
  'scene-changed': 'Large scene change. Check the camera or save a new empty view.',
  paused: 'Detection paused. The camera preview stays on.',
};

export function mountWebcam({ isBusy, identify, clearResult, toast, announce, onCapture = () => {}, onInvalidate = () => {} }) {
  const video = $('#webcam-video'), stage = $('.live-camera-stage'), surface = $('#webcam-surface');
  const sample = document.createElement('canvas'); sample.width = 160; sample.height = 120;
  const context = sample.getContext('2d', { willReadFrequently: true });
  const detector = new ItemDetector();
  let stream = null, opening = false, generation = 0, timer = null;
  let roi = { x: .075, y: .075, width: .85, height: .85 }, drag = null;
  let lastVideoTime = -1, lastLiveAt = 0, captureFile = null, captureURL = null;
  let captureFrame = null, captureValid = false, invalidSince = null, identifying = false;
  let captureIsAutomatic = false;
  let captureContext = null;
  let recapturePending = false, recapturesUsed = 0;
  let suspended = false, lastStatus = '', captureSequence = 0;
  let scanning = false;
  let hardwareCycle = false;
  const active = () => Boolean(stream);
  const status = text => { $('#detection-status').textContent = text; };

  function refreshControls() {
    const busy = isBusy();
    $('#start-webcam').disabled = opening || scanning || busy;
    $('#use-phone-camera').disabled = opening || scanning || busy;
    $('#refresh-cameras').disabled = opening || scanning || busy;
    $('#start-webcam').hidden = active();
    $('#cancel-webcam').hidden = !(opening || scanning);
    $('#camera-session-controls').hidden = !active();
    $('#camera-settings').hidden = !active();
    $('#stop-webcam').disabled = !active() && !opening;
    $('#camera-device').disabled = opening || busy;
    $('#save-background').disabled = !active() || busy || identifying;
    $('#pause-detection').disabled = !active() || !detector.background || busy;
    $('#capture-now').disabled = !active() || busy || video.readyState < 2 || suspended;
    $('#identify-capture').disabled = busy || !captureValid;
    $('#auto-identify').disabled = busy;
    $('#roi-size').disabled = busy;
    $('#detection-sensitivity').disabled = busy;
    $('#minimum-item-area').disabled = busy;
    $('#pause-detection').textContent = detector.paused ? 'Resume detection' : 'Pause detection';
    $('#pause-detection').setAttribute('aria-pressed', String(detector.paused));
    // Switching sources is explicit: uploads release the camera first.
    ['#upload-photo', '#change-photo', '#try-sample'].forEach(id => { $(id).disabled = busy || opening || scanning; });
  }
  function fitSurface() {
    if (!active() || !video.videoWidth) return;
    const width = Math.max(1, stage.clientWidth - 40), height = Math.max(1, stage.clientHeight - 70);
    const ratio = video.videoWidth / video.videoHeight;
    surface.style.width = `${Math.min(width, height * ratio)}px`;
    surface.style.height = `${Math.min(height, width / ratio)}px`;
  }
  const resizeObserver = new ResizeObserver(fitSurface); resizeObserver.observe(stage);
  function drawROI() {
    const box = $('#inspection-roi');
    Object.assign(box.style, { left: `${roi.x * 100}%`, top: `${roi.y * 100}%`, width: `${roi.width * 100}%`, height: `${roi.height * 100}%` });
    box.setAttribute('aria-label', `Inspection area. Drag or use arrow keys to move. Size ${Math.round(roi.width * 100)} percent.`);
  }
  function invalidateCapture(message = '') {
    if (!captureValid) return;
    captureValid = false;
    if (captureFile) onInvalidate(captureFile);
    clearResult();
    if (message) $('#capture-note').textContent = message;
    refreshControls();
  }
  function discardCapture() {
    if (captureFile && captureValid) onInvalidate(captureFile);
    captureSequence++;
    captureValid = false; captureFrame = null; captureFile = null;
    if (captureURL) URL.revokeObjectURL(captureURL);
    captureURL = null;
    $('#webcam-capture').removeAttribute('src'); $('#capture-review').hidden = true;
  }
  function resetCalibration() {
    recapturePending = false; recapturesUsed = 0;
    detector.reset(); discardCapture(); clearResult(); lastStatus = '';
    status(messages.uncalibrated); $('#pause-detection').textContent = 'Pause detection'; refreshControls();
  }
  function moveROI(x, y) {
    roi.x = Math.max(0, Math.min(1 - roi.width, x));
    roi.y = Math.max(0, Math.min(1 - roi.height, y));
    drawROI(); resetCalibration();
  }
  const roiBox = $('#inspection-roi');
  roiBox.addEventListener('pointerdown', event => {
    if (isBusy()) return;
    event.preventDefault(); roiBox.setPointerCapture(event.pointerId);
    drag = { x: event.clientX, y: event.clientY, originX: roi.x, originY: roi.y }; roiBox.focus();
  });
  roiBox.addEventListener('pointermove', event => {
    if (!drag) return;
    moveROI(drag.originX + (event.clientX - drag.x) / surface.clientWidth, drag.originY + (event.clientY - drag.y) / surface.clientHeight);
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) roiBox.addEventListener(name, () => { drag = null; });
  roiBox.addEventListener('keydown', event => {
    if (isBusy()) return;
    const offsets = { ArrowLeft: [-.02, 0], ArrowRight: [.02, 0], ArrowUp: [0, -.02], ArrowDown: [0, .02] };
    if (!offsets[event.key]) return;
    event.preventDefault(); moveROI(roi.x + offsets[event.key][0], roi.y + offsets[event.key][1]);
  });
  $('#roi-size').addEventListener('input', event => {
    const size = Number(event.target.value) / 100;
    roi.x = Math.max(0, Math.min(1 - size, roi.x + (roi.width - size) / 2));
    roi.y = Math.max(0, Math.min(1 - size, roi.y + (roi.height - size) / 2));
    roi.width = roi.height = size; $('#roi-size-value').textContent = `${Math.round(size * 100)}%`;
    drawROI(); resetCalibration();
  });
  $('#detection-sensitivity').addEventListener('change', event => {
    const presets = { normal: [.012, 24], sensitive: [.008, 18], steady: [.025, 32] };
    const [min, threshold] = presets[event.target.value];
    Object.assign(detector.options, { minOccupancy: min, clearOccupancy: min * .45, pixelThreshold: threshold });
    $('#minimum-item-area').value = String(min * 100);
    resetCalibration();
  });
  $('#minimum-item-area').addEventListener('change', event => {
    const percent = Number(event.target.value);
    if (!Number.isFinite(percent) || percent < .5 || percent > 10) {
      event.target.value = String(detector.options.minOccupancy * 100); return;
    }
    Object.assign(detector.options, { minOccupancy: percent / 100, clearOccupancy: percent / 100 * .45 });
    resetCalibration();
  });

  function readFrame() {
    context.drawImage(video, roi.x * video.videoWidth, roi.y * video.videoHeight,
      roi.width * video.videoWidth, roi.height * video.videoHeight, 0, 0, sample.width, sample.height);
    return context.getImageData(0, 0, sample.width, sample.height).data;
  }
  async function identifyCapture() {
    if (!captureFile || !captureValid || isBusy() || identifying || suspended) return;
    const token = generation, file = captureFile;
    identifying = true; detector.busy = true; refreshControls();
    try {
      await identify(file, () => token === generation && captureValid && !suspended, captureContext);
    } finally {
      if (token === generation) { identifying = false; detector.finish(); refreshControls(); }
    }
  }
  function motionReason(file) {
    if (file !== captureFile || !captureValid) return 'The capture is no longer current. Wait for a new settled capture.';
    if (!captureIsAutomatic) return 'Manual saved-photo review only. Live sorting needs a calibrated settled capture.';
    if (!active() || suspended || document.hidden || $('#camera').hidden || detector.paused || drag || hardwareCycle)
      return 'Live sorting is paused. Return to the active camera and use a fresh settled capture.';
    if (!detector.background) return 'Save the empty tray view before live sorting.';
    if (captureContext?.blob_count !== 1)
      return `Camera detected ${captureContext?.blob_count ?? 'unknown'} separate regions. Sorting needs one isolated item; clear the tray and check the inspection area.`;
    if (video.readyState < 2 || performance.now() - lastLiveAt > 800 || !captureFrame)
      return 'Camera feed is not fresh. Reconnect the camera before sorting.';
    if (frameDifference(readFrame(), captureFrame, detector.options.pixelThreshold).fraction > detector.options.maxMotion)
      return 'The scene changed after capture. Wait for a new settled capture.';
    return '';
  }
  function motionCurrent(file) { return !motionReason(file); }
  function beginHardwareCycle() {
    hardwareCycle = true;
    // Consume the capture. Tray movement must never trigger a recapture.
    captureValid = false; recapturePending = false; detector.busy = true;
    refreshControls();
  }
  function endHardwareCycle() {
    hardwareCycle = false;
    // Keep the ORIGINAL empty reference. Require a clear tray before rearming.
    detector.latched = true; detector.busy = false; detector.clearSince = null;
    recapturePending = false; recapturesUsed = 1;
    status('Movement ended. Waiting for the tray to stay empty; remove any stuck item.');
    refreshControls();
  }
  async function capture({ automatic = false } = {}) {
    if (!active() || isBusy() || identifying || suspended || video.readyState < 2) return;
    const token = generation;
    const sequence = ++captureSequence;
    detector.lock(performance.now());
    invalidateCapture();
    const canvas = document.createElement('canvas');
    const width = roi.width * video.videoWidth, height = roi.height * video.videoHeight;
    const scale = Math.min(1, 1280 / Math.max(width, height));
    canvas.width = Math.max(1, Math.round(width * scale)); canvas.height = Math.max(1, Math.round(height * scale));
    canvas.getContext('2d').drawImage(video, roi.x * video.videoWidth, roi.y * video.videoHeight, width, height, 0, 0, canvas.width, canvas.height);
    const snapshot = new Uint8ClampedArray(readFrame());
    const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .9));
    if (token !== generation || sequence !== captureSequence || !active() || suspended) return;
    if (!blob) { detector.finish(); toast('Could not capture the camera image. Try again.'); return; }
    discardCapture(); clearResult();
    captureFrame = snapshot; captureValid = true; invalidSince = null; captureIsAutomatic = automatic;
    captureContext = automatic && detector.background
      ? { blob_count: countForegroundBlobs(snapshot, detector.background, sample.width, detector.options.pixelThreshold) } : null;
    captureFile = new File([blob], 'camera-capture.jpg', { type: 'image/jpeg' });
    console.info('[SortLah demo] capture triggered', { automatic, capture: captureSequence,
      minimumArea: detector.options.minOccupancy, ...captureContext });
    onCapture(captureFile, automatic);
    $('#live-system-label').textContent = 'Capture ready';
    captureURL = URL.createObjectURL(captureFile); $('#webcam-capture').src = captureURL;
    $('#capture-review').hidden = false;
    $('#capture-note').textContent = automatic ? 'Settled item captured. Review it or identify it with Tuas.' : 'Manual photo saved. You can move the item now; Identify capture checks this saved photo.';
    announce('Camera capture ready.');
    detector.finish();
    if (automatic && $('#auto-identify').checked) await identifyCapture();
    refreshControls();
  }
  function tick() {
    if (!active()) return;
    timer = setTimeout(tick, 200);
    const now = performance.now();
    if (hardwareCycle) return;
    if (suspended || drag || document.hidden || $('#camera').hidden) return;
    if (video.readyState < 2 || video.currentTime === lastVideoTime) {
      if (now - lastLiveAt > 3000) {
        invalidateCapture('Camera feed stalled. No decision accepted.'); detector.reset();
        status('Camera feed stalled. Reconnect the camera, then save an empty view.'); refreshControls();
      }
      return;
    }
    lastVideoTime = video.currentTime; lastLiveAt = now;
    try {
      const frame = readFrame();
      if (captureIsAutomatic && captureValid && captureFrame) {
        const changed = frameDifference(frame, captureFrame, detector.options.pixelThreshold).fraction;
        if (changed > detector.options.maxMotion) invalidSince ??= now; else invalidSince = null;
        if (invalidSince !== null && now - invalidSince >= 200) {
          invalidateCapture('The area changed after capture. The previous suggestion is no longer current. A settled scene can be captured again once; otherwise clear the area or capture manually.');
          recapturePending = recapturesUsed < 1;
        }
      }
      if (recapturePending && !isBusy() && !identifying) {
        recapturePending = false; recapturesUsed++; detector.latched = false; detector.stillSince = null;
      }
      const update = detector.update(frame, now);
      if (update.status === 'ready' && update.occupancy < detector.options.clearOccupancy) recapturesUsed = 0;
      $('#change-meter').value = update.occupancy || 0; $('#motion-meter').value = update.motion || 0;
      $('#change-value').textContent = `${Math.round((update.occupancy || 0) * 100)}%`;
      $('#motion-value').textContent = `${Math.round((update.motion || 0) * 100)}%`;
      const displayStatus = update.needsReference ? 'review-clear' : update.status;
      roiBox.dataset.state = displayStatus;
      if (displayStatus !== lastStatus) {
        lastStatus = displayStatus; status(messages[displayStatus]);
        if (!isBusy() && !captureValid) {
          const labels = { ready: 'Waiting for an item', calibrating: 'Saving empty view', moving: 'Item moving', settling: 'Waiting for stillness',
            'wait-clear': 'Clear the area', 'scene-changed': 'Check the camera', paused: 'Detection paused', uncalibrated: 'Save an empty view' };
          $('#live-system-label').textContent = update.needsReference ? 'Review empty view' : labels[update.status] || 'Camera test';
        }
        refreshControls();
      }
      if (update.capture) void capture({ automatic: true });
    } catch {
      stop(); status('Could not read the camera. Start it again and save an empty view.');
    }
  }
  async function listCameras() {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const devices = await navigator.mediaDevices.enumerateDevices();
    const selected = stream?.getVideoTracks()[0]?.getSettings().deviceId || $('#camera-device').value;
    const select = $('#camera-device'); select.replaceChildren();
    devices.filter(device => device.kind === 'videoinput').forEach((device, i) => {
      const option = document.createElement('option'); option.value = device.deviceId;
      option.textContent = device.label || `Camera ${i + 1}`; select.append(option);
    });
    if (selected && [...select.options].some(option => option.value === selected)) select.value = selected;
    if (!select.options.length) select.append(new Option('Default camera', ''));
    return devices;
  }
  async function connectPhone() {
    if (opening || scanning || isBusy()) return;
    if (!navigator.mediaDevices?.getUserMedia) { status('Open SortLah in Chrome on this laptop to select a connected phone camera.'); return; }
    scanning = true; refreshControls();
    const token = generation; let permissionStream = null;
    try {
      // Device labels can be hidden until permission is granted. This temporary
      // stream is never analysed or sent to Tuas and is always released.
      let devices = await listCameras();
      if (!devices?.some(device => device.kind === 'videoinput' && device.label)) {
        status('Allow camera access so SortLah can list your connected cameras.');
        permissionStream = await navigator.mediaDevices.getUserMedia({ audio: false, video: true });
        if (token !== generation) return;
        devices = await listCameras();
      }
      if (token !== generation) return;
      const phone = findPhoneCamera(devices || []);
      permissionStream?.getTracks().forEach(track => track.stop()); permissionStream = null;
      if (!phone) {
        status('No single phone camera found. Open Camo Studio, connect your phone, then refresh cameras. If several appear, choose the correct one from Camera.');
        return;
      }
      $('#camera-device').value = phone.deviceId;
      await start(phone.deviceId);
    } catch (error) {
      if (token === generation) status(error.name === 'NotAllowedError'
        ? 'Camera permission was denied. Allow it in Chrome, then try finding the phone again.'
        : 'Could not find the phone camera. Check Camo Studio and Chrome camera permission, then refresh cameras.');
    } finally {
      permissionStream?.getTracks().forEach(track => track.stop()); if (token === generation) scanning = false; refreshControls();
    }
  }
  function stop({ message = true } = {}) {
    if (active() || opening || scanning) document.dispatchEvent(new Event('sortlah:camera-stopped'));
    generation++; opening = false; scanning = false; recapturePending = false; recapturesUsed = 0; clearTimeout(timer); timer = null;
    const old = stream; stream = null; old?.getTracks().forEach(track => track.stop());
    video.srcObject = null; video.hidden = true; surface.hidden = true;
    stage.classList.remove('has-webcam'); discardCapture(); detector.reset(); clearResult();
    identifying = false; suspended = false; $('#camera-source-status').textContent = 'Photo test';
    $('#webcam-connection-status').textContent = 'Not connected';
    $('#camera-frame-state').textContent = 'NO PHOTO';
    if (message) status('Camera stopped. You can start it again or upload a photo.');
    refreshControls();
  }
  async function start(deviceId = '') {
    if (opening || isBusy()) return;
    if (!navigator.mediaDevices?.getUserMedia) { status('Open this app on localhost in Chrome to use a camera.'); return; }
    stop({ message: false }); opening = true; const token = generation; refreshControls();
    status('Allow camera access in the browser. Microphone access is not requested.');
    let acquired = null;
    try {
      acquired = await navigator.mediaDevices.getUserMedia({ audio: false, video: {
        ...(deviceId ? { deviceId: { exact: deviceId } } : {}), width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 15, max: 30 },
      } });
      if (token !== generation) { acquired.getTracks().forEach(track => track.stop()); return; }
      stream = acquired; video.srcObject = stream; video.hidden = false;
      await video.play();
      if (token !== generation) return;
      stage.classList.remove('has-photo'); $('#live-photo').hidden = true;
      $('#clear-photo').hidden = true; $('#change-photo').hidden = true;
      surface.hidden = false; stage.classList.add('has-webcam'); fitSurface(); drawROI();
      const label = stream.getVideoTracks()[0]?.label || '';
      $('#camera-source-status').textContent = /camo|iphone|android|continuity|droidcam|iriun|epoccam/i.test(label) ? 'Live phone camera' : 'Live webcam'; $('#camera-frame-state').textContent = 'LIVE · LOCAL DETECTION';
      $('#webcam-connection-status').textContent = 'Live in this browser';
      $('#live-system-label').textContent = 'Save an empty view';
      status(messages.uncalibrated); lastVideoTime = -1; lastLiveAt = performance.now(); lastStatus = '';
      stream.getVideoTracks()[0].addEventListener('ended', () => {
        if (token !== generation) return;
        stop(); status('Camera disconnected. Connect it again and save a new empty view.');
      });
      void listCameras().catch(() => {}); tick();
    } catch (error) {
      acquired?.getTracks().forEach(track => track.stop());
      if (token !== generation) return;
      stop({ message: false });
      const errors = { NotAllowedError: 'Camera access was denied. Allow it in Chrome’s site settings, then start again.',
        NotFoundError: 'No webcam found. Connect one or use photo upload.',
        NotReadableError: 'The camera is busy or unavailable. Close other camera apps and try again.',
        OverconstrainedError: 'That camera is no longer available. Choose another camera.' };
      status(errors[error.name] || 'Could not start the camera. Check browser and macOS camera permissions.');
    } finally { if (token === generation) { opening = false; refreshControls(); } }
  }
  $('#start-webcam').addEventListener('click', () => start($('#camera-device').value));
  $('#use-phone-camera').addEventListener('click', () => document.dispatchEvent(new Event('sortlah:phone-setup')));
  document.addEventListener('sortlah:connect-phone', () => void connectPhone());
  $('#refresh-cameras').addEventListener('click', async () => {
    try { await listCameras(); toast('Camera list refreshed. Select your phone or open Use phone camera.'); }
    catch { toast('Could not refresh cameras. Check Chrome camera permission.'); }
  });
  $('#stop-webcam').addEventListener('click', () => stop());
  $('#cancel-webcam').addEventListener('click', () => stop());
  $('#camera-device').addEventListener('change', event => { if (active()) void start(event.target.value); });
  $('#save-background').addEventListener('click', () => {
    if (isBusy() || !active()) return;
    discardCapture(); clearResult(); detector.calibrate(); lastStatus = ''; status(messages.calibrating);
    $('#live-system-label').textContent = 'Calibrating empty view'; refreshControls();
  });
  $('#pause-detection').addEventListener('click', () => {
    detector.pause(!detector.paused); lastStatus = ''; refreshControls();
  });
  $('#capture-now').addEventListener('click', () => void capture());
  $('#identify-capture').addEventListener('click', () => void identifyCapture());
  $('#auto-identify').addEventListener('change', event => {
    $('#auto-identify-note').textContent = event.target.checked
      ? 'On: each new settled item sends one cropped photo to Tuas.' : 'Off: captures stay local until you click Identify capture.';
  });
  // A hidden page never sends automatic photos; returning requires explicit calibration.
  function visibility() {
    if (!active()) return;
    if (document.hidden || $('#camera').hidden) {
      suspended = true; detector.pause(true); invalidateCapture('Camera testing paused while this page was hidden.');
    } else if (suspended) {
      suspended = false; resetCalibration(); status('Welcome back. Clear the area and save a new empty view.');
    }
    refreshControls();
  }
  document.addEventListener('visibilitychange', visibility);
  document.addEventListener('sortlah:viewchange', visibility);
  window.addEventListener('pagehide', () => stop({ message: false }));
  navigator.mediaDevices?.addEventListener('devicechange', () => void listCameras().catch(() => {}));
  drawROI(); refreshControls();
  return { stop, refreshControls, active, motionCurrent, motionReason, beginHardwareCycle, endHardwareCycle };
}
