import { DemoCycle, SCENARIOS, DESTINATIONS } from './simulation.js';
import { mountWebcam } from './webcam.js';
import { mountController } from './controller.js';

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const setText = (selector, value) => { $(selector).textContent = value; };
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const destinationClass = destination => destination === 'recyclables' ? 'recyclable' : destination;
const time = timestamp => new Date(timestamp).toLocaleTimeString('en-SG', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
const phases = [
  ['Item detected', 'A change was detected inside the inspection area.', 'ITEM DETECTED', 'Item on tray'],
  ['Waiting for stillness', 'Checking the scene before capturing a photo.', 'SETTLING', 'Waiting for a still scene'],
  ['Capturing the tray', 'Numbering the visible items in this demo frame.', 'CAPTURING', 'Photo captured'],
  ['Identifying the item', 'Playing a scripted response. No API request is sent.', 'IDENTIFYING', 'Demo identification in progress'],
  ['Selecting a destination', 'Applying the bin rules to the simulated identification.', 'DECIDING', 'Decision ready'],
  ['Sorting and verifying', 'Simulating movement and an empty-tray check.', 'VERIFYING', 'Simulated sort in progress'],
];
let toastTimer;
let currentView = 'camera';
let lastStageSignature = '';
let dialogConfirm = null;
let webcam = null;
let controller = null;
const captureEvents = [];
const capturesByFile = new WeakMap();
const activityDestinations = { ...DESTINATIONS, hold: 'Hold for review', none: 'No item', deposit: 'Deposit' };
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
function activityEvents() {
  return [...captureEvents, ...cycle.state.events.map(event => ({ ...event, source: 'Simulation', status: 'Simulated sort' }))]
    .sort((a, b) => b.timestamp.localeCompare(a.timestamp));
}
function logCapture(file, source) {
  const existing = capturesByFile.get(file);
  if (existing && captureEvents.includes(existing)) return existing;
  const event = { id: crypto.randomUUID(), timestamp: new Date().toISOString(), image: URL.createObjectURL(file),
    source, item: 'Not identified', destination: null, seconds: null, status: 'Captured', note: '', stale: false };
  capturesByFile.set(file, event); captureEvents.unshift(event);
  if (captureEvents.length > 100) URL.revokeObjectURL(captureEvents.pop().image);
  renderActivity(cycle.state.events);
  return event;
}
function updateCapture(event, changes) {
  if (!captureEvents.includes(event)) return;
  Object.assign(event, changes); renderActivity(cycle.state.events);
}
function invalidateLoggedCapture(file) {
  const event = capturesByFile.get(file);
  if (event) updateCapture(event, { stale: true, ...(event.status === 'Identifying' ? { status: 'Discarded', destination: null, note: 'Scene changed before the result was accepted.' } : {}) });
}
const cycle = new DemoCycle({ onChange: render });

function announce(message) { setText('#announcer', message); }
function toast(message) {
  clearTimeout(toastTimer);
  setText('#toast', message);
  $('#toast').hidden = false;
  toastTimer = setTimeout(() => { $('#toast').hidden = true; }, 3500);
}

function render(state) {
  const running = state.status === 'running';
  const held = state.status === 'held';
  const complete = state.status === 'complete';
  const blocked = state.hand || state.paused;
  const scene = SCENARIOS[state.scenario];
  const sorted = state.events.filter(event => event.destination !== 'held');
  const counts = { deposit: 0, recyclables: 0, general: 0 };
  sorted.forEach(event => counts[event.destination]++);
  setText('#stat-total', sorted.length);
  setText('#stat-diverted', counts.deposit + counts.recyclables);
  setText('#stat-deposit', '$' + (counts.deposit * 0.1).toFixed(2));
  setText('#stat-time', state.events[0] ? state.events[0].seconds.toFixed(1) : '—');
  ['#stat-total', '#stat-diverted', '#stat-deposit', '#stat-time'].forEach(id => $(id).setAttribute('aria-label', $(id).textContent));
  Object.entries(counts).forEach(([key, count]) => {
    $(`#count-${key}`).replaceChildren(document.createTextNode(String(count)), Object.assign(document.createElement('span'), { textContent: 'items' }));
    $(`#bar-${key}`).style.width = sorted.length ? `${count / sorted.length * 100}%` : '0%';
    $(`#bin-${key}`).classList.toggle('highlighted', (complete || running && state.step >= 4) && scene.destination === key && !blocked);
  });

  let buttonText = 'Start demo', buttonIcon = 'play';
  if (running) { buttonText = state.paused ? 'Resume demo' : 'Pause demo'; buttonIcon = state.paused ? 'play' : 'pause'; }
  if (held) { buttonText = 'Clear tray'; buttonIcon = 'reset'; }
  if (complete) buttonText = 'Run another demo';
  $('#start-demo').innerHTML = icon(buttonIcon) + `<span>${buttonText}</span>`;
  $('#drop-item').disabled = running || held;
  $('#scenario').disabled = running || held;
  $('#hand-switch').setAttribute('aria-checked', String(state.hand));
  setText('#hand-label', state.hand ? 'Hand detected · locked' : 'Hand sensor clear');
  setText('#hand-detail', state.hand ? 'Simulated interlock blocks cycle progression' : 'Simulated · hardware not connected');
  $('#stage-notice').hidden = !state.hand;
  const phase = phases[Math.max(0, state.step)];
  let title = 'Ready for a drop', detail = 'Choose an item below to try the sorting cycle.', frame = 'STANDBY', tray = 'Tray empty', intro = 'Waiting for an item';
  if (running) [title, detail, frame, tray] = phase;
  if (running) intro = `Step ${state.step + 1} · ${phase[0].toLowerCase()}`;
  if (complete) { title = `Sorted to ${DESTINATIONS[scene.destination]}`; detail = 'Demo cycle complete. The tray is ready for another item.'; frame = 'COMPLETE'; intro = 'Demo cycle complete'; }
  if (held) { title = scene.shape === 'mixed' ? 'Mixed load · review needed' : 'Uncertain item · review needed'; detail = 'Clear the virtual tray before starting another cycle.'; frame = 'HELD'; tray = 'Item held on tray'; intro = 'Held · operator review needed'; }
  if (state.paused && running) { title = 'Demo paused'; detail = 'Resume when you are ready to continue.'; frame = 'PAUSED'; intro = 'Paused · cycle preserved'; }
  if (state.hand) { title = 'Hand detected · movement locked'; detail = 'Clear the simulated hand sensor to continue.'; frame = 'LOCKED'; intro = 'Interlock active · waiting for clearance'; }
  setText('#system-state', title); setText('#system-detail', detail); setText('#frame-state', frame); setText('#tray-status', tray); setText('#pipeline-intro', intro);
  setText('#step-total', `${complete ? 6 : state.step < 0 ? 0 : Math.min(state.step, 5)} / 6`);
  $('#status-orb').className = 'status-orb' + (state.hand || held ? ' hold' : running ? ' busy' : '');
  $$('#pipeline li').forEach((step, i) => { step.classList.toggle('active', running && i === state.step); step.classList.toggle('done', complete || i < state.step); });
  setText('#identify-description', running && state.step === 3 ? 'Scripted response · no API call' : 'Vision API · not connected');
  const decided = complete || held || running && state.step >= 4;
  $('#decision-box').classList.toggle('decided', decided);
  if (decided) {
    const label = held || scene.destination === 'held' ? 'Hold for operator review' : `Destination: ${DESTINATIONS[scene.destination]}`;
    const note = scene.destination === 'held' ? 'Mixed and uncertain items stay on the tray.' : scene.destination === 'deposit' ? 'Demo assumes an eligible empty container.' : 'Scripted result · verify with real tray items later.';
    $('#decision-box').innerHTML = icon(scene.destination === 'held' ? 'hand' : 'check') + `<p><strong>${label}</strong><span>${note}</span></p>`;
  } else $('#decision-box').innerHTML = icon('shield') + '<p><strong>Check before every movement</strong><span>Pause if a hand appears or the tray changes.</span></p>';

  const stage = $('#camera-stage');
  stage.classList.toggle('has-item', running || held);
  stage.classList.toggle('boxed', (running && state.step >= 2 || held) && !complete);
  stage.classList.toggle('capturing', running && state.step === 2 && !blocked);
  stage.classList.toggle('sorting', running && state.step === 5 && !blocked);
  stage.setAttribute('aria-label', `Simulated overhead inspection tray. ${running || held ? scene.name + '. ' : ''}${title}.`);
  const signature = `${state.status}:${state.scenario}`;
  if (signature !== lastStageSignature) {
    lastStageSignature = signature;
    $('#tray-items').innerHTML = running || held ? itemMarkup(scene) : '';
  }
  renderActivity(state.events);
  if (currentView === 'demo') announce(title);
}

function itemMarkup(scene) {
  if (scene.shape === 'mixed') return '<div class="virtual-item can mixed-can"></div><div class="virtual-item tissue mixed-tissue"></div><div class="bounding-box mixed-box-1" data-label="01 · CAN"></div><div class="bounding-box mixed-box-2" data-label="02 · TISSUE"></div>';
  return `<div class="virtual-item ${scene.shape}"></div><div class="bounding-box" data-label="${scene.label}"></div>`;
}

function renderActivity(events) {
  const recent = $('#recent-activity');
  if (events.length) recent.innerHTML = events.slice(0, 2).map(event => `<div class="recent-row"><span class="row-icon ${destinationClass(event.destination)}">${icon(event.destination === 'held' ? 'hand' : event.destination === 'deposit' ? 'can' : event.destination === 'recyclables' ? 'paper' : 'bin')}</span><div><strong>${event.item}</strong><p>${DESTINATIONS[event.destination]} · simulated decision</p></div><span>${time(event.timestamp)}</span></div>`).join('');
  else recent.innerHTML = '<div class="empty-activity"><span class="empty-icon">' + icon('activity') + '</span><div><strong>No sorting events yet.</strong><p>Completed demo cycles will appear here.</p></div><span class="empty-dash">—</span></div>';
  const all = activityEvents();
  const filter = $('#activity-filter').value;
  const filtered = all.filter(event => filter === 'all' || event.destination === filter || filter === 'held' && event.destination === 'hold');
  setText('#nav-count', all.length);
  setText('#event-count', `${filtered.length} event${filtered.length === 1 ? '' : 's'}`);
  $('#table-empty').hidden = filtered.length > 0;
  $('#export-log').disabled = !all.length;
  $('#clear-captures').disabled = !captureEvents.length;
  $('#activity-table').innerHTML = filtered.map(event => `<tr>
    <td>${time(event.timestamp)}</td>
    <td>${event.image ? `<button class="capture-thumbnail" data-capture-id="${event.id}" aria-label="View captured photo"><img src="${event.image}" alt="Captured inspection area" loading="lazy"></button>` : '<span class="source-tag">Demo</span>'}</td>
    <td>${escapeHTML(event.item)}</td>
    <td>${event.destination ? `<span class="table-tag ${escapeHTML(destinationClass(event.destination === 'hold' ? 'held' : event.destination))}">${escapeHTML(event.source === 'Simulation' ? DESTINATIONS[event.destination] : activityDestinations[event.destination])}</span>` : '—'}</td>
    <td><span class="capture-status">${escapeHTML(event.status)}</span>${event.stale ? '<small class="capture-history-note">Historical capture</small>' : ''}</td>
    <td>${Number.isFinite(event.seconds) ? event.seconds.toFixed(1) + ' s' : '—'}</td>
    <td><span class="source-tag">${escapeHTML(event.source)}</span></td></tr>`).join('');
  $('#table-empty h3').textContent = all.length ? 'No matching events' : 'No events yet';
  $('#table-empty p').textContent = all.length ? 'Choose another destination to see its events.' : 'Capture a camera photo or upload an item to start your activity log.';
}

const viewDetails = {
  camera: ['Camera', 'Inspection camera', 'Test one item with your webcam, or upload a photo.'],
  demo: ['Demo lab', 'Sorting demo', 'Try the sorting cycle with simulated items.'],
  activity: ['Activity log', 'Capture activity', 'Review captured photos and identification results. Latest 100 captures, kept until this page is reloaded.'],
  workflow: ['Vision workflow', 'The vision workflow', 'How a captured image becomes a sorting decision.'],
  connections: ['Connections', 'Your connected system', 'Camera, vision model and controller, in one place.'],
};
function showView(view, scroll = true) {
  if (view === 'overview') view = 'camera';
  if (!viewDetails[view]) view = 'camera';
  currentView = view;
  $$('.view').forEach(element => { element.hidden = element.id !== view; });
  $$('[data-view]').forEach(link => { const active = link.dataset.view === view || view === 'workflow' && link.dataset.view === 'demo'; link.classList.toggle('active', active); if (active) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current'); });
  const [breadcrumb, title, description] = viewDetails[view];
  setText('#breadcrumb-current', breadcrumb); setText('#page-title', title); setText('#page-description', description);
  $('#demo-header-actions').hidden = view !== 'demo';
  document.body.dataset.view = view;
  if (scroll) window.scrollTo({ top: 0, behavior: 'instant' });
  closeExpandedTray();
  document.dispatchEvent(new Event('sortlah:viewchange'));
}

function closeExpandedTray() {
  $('.camera-card').classList.remove('expanded');
  $('.camera-card').removeAttribute('role');
  $('.camera-card').removeAttribute('aria-modal');
  $('.camera-card').removeAttribute('aria-label');
  $('#expand-tray').setAttribute('aria-label', 'Expand inspection tray');
  $('#expand-tray').setAttribute('aria-expanded', 'false');
}

function showDialog(title, body, confirm = null) {
  setText('#dialog-title', title);
  $('#dialog-body').innerHTML = body;
  dialogConfirm = confirm;
  $('#dialog-confirm').innerHTML = (confirm ? 'Reset session' : 'Got it') + icon(confirm ? 'reset' : 'check');
  $('#info-dialog').showModal();
}
function startOrPause() {
  if (currentView !== 'demo') { location.hash = 'demo'; }
  if (cycle.state.status === 'running') return cycle.togglePause();
  if (cycle.state.status === 'held') { cycle.clearTray(); toast('Virtual tray cleared. Choose another demo item.'); return; }
  cycle.start($('#scenario').value);
}
$('#start-demo').addEventListener('click', startOrPause);
$('#drop-item').addEventListener('click', () => cycle.start($('#scenario').value));
$('#hand-switch').addEventListener('click', () => cycle.setHand(!cycle.state.hand));
$('#activity-filter').addEventListener('change', () => renderActivity(cycle.state.events));
$('#provider').addEventListener('change', event => {
  try { localStorage.setItem('sortlah-provider', event.target.value); } catch { /* Browser storage is optional. */ }
  toast('Preference saved. Photo identification currently uses Tuas AI.');
});
$('#expand-tray').addEventListener('click', () => {
  if ($('.camera-card').classList.contains('expanded')) return closeExpandedTray();
  $('.camera-card').classList.add('expanded');
  $('.camera-card').setAttribute('role', 'dialog');
  $('.camera-card').setAttribute('aria-modal', 'true');
  $('.camera-card').setAttribute('aria-label', 'Expanded inspection tray');
  $('#expand-tray').setAttribute('aria-label', 'Close expanded inspection tray');
  $('#expand-tray').setAttribute('aria-expanded', 'true');
});
document.addEventListener('keydown', event => {
  if (!$('.camera-card').classList.contains('expanded')) return;
  if (event.key === 'Escape') { closeExpandedTray(); $('#expand-tray').focus(); }
  if (event.key !== 'Tab') return;
  const controls = [...$('.camera-card').querySelectorAll('button:not(:disabled), select:not(:disabled)')];
  const first = controls[0], last = controls.at(-1);
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
});
$('#close-dialog').addEventListener('click', () => $('#info-dialog').close());
$('#dialog-confirm').addEventListener('click', () => { $('#info-dialog').close(); if (dialogConfirm) { const action = dialogConfirm; dialogConfirm = null; action(); } });
$('#info-dialog').addEventListener('click', event => {
  if (event.target !== $('#info-dialog')) return;
  const rect = event.target.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) event.target.close();
});
$$('[data-action]').forEach(button => button.addEventListener('click', () => {
  const action = button.dataset.action;
  if (action === 'guide') location.hash = 'workflow';
  if (action === 'demo') location.hash = 'demo';
  if (action === 'help') showDialog('A tray that does the sorting.', '<p>SortLah is a retrofit waste-sorting concept for Singapore’s litter bins. A camera watches the tray, a vision model identifies items, and an ESP32 controls the turn-and-tilt mechanism.</p><p>Photo identification uses actual Tuas AI requests. Demo lab keeps its camera and movements simulated. Counts and potential deposits describe only the demo session. Physical sorting is available for current live captures after connecting USB.</p><p>Ordered rules suggest a bin per item. Uncertain results fall back to General; hands wait, valuables hold, and mixed peeling remains a hardware-pending plan.</p>');
  if (action === 'camera-info') showDialog('Test the webcam', '<p>Open Camera and click Start webcam. Point it at a clear surface, drag the inspection outline into place, then click Save empty view while the area is empty.</p><p>Place one item in the outline and move your hand away. After 1.4 seconds of stillness, a cropped capture appears. Click Identify capture, or turn on Auto identify with Tuas to send each new settled item automatically.</p><p>Detection is a local background comparison, not a hand sensor. Move your face out of the outlined area. Recalibrate after moving the camera. The camera does not need its final tray mount for this test.</p>');
  if (action === 'controller-info') showDialog('Connect the ESP32', '<p>Upload the updated sortlah_esp32 sketch, plug into UART USB and close Arduino Serial Monitor. Select the USB port here and click Connect USB. Wait for Ready · IR clear.</p><p>On Camera, save the empty tray view, place one item and wait for a settled capture. Identify it, then click Sort live result. For automatic operation, enable both Auto identify with Tuas and Auto sort live items.</p><p>Deposit maps to SORT D, Recyclables to SORT R, and General to SORT G. The app waits for DONE before the next cycle. Saved photos and mixed loads do not actuate. Stop / level tray cancels movement; the IR interlock still applies.</p>');
  if (action === 'reset') showDialog('Reset this demo session?', '<p>This clears demo counts and demo events and cancels an active demo cycle. Camera capture history is kept. Your preferred model provider is kept.</p>', () => { cycle.reset(); $('#scenario').value = 'can'; $('#activity-filter').value = 'all'; render(cycle.state); toast('Demo session reset. Ready for a new drop.'); });
}));
$('#clear-captures').addEventListener('click', () => {
  captureEvents.splice(0).forEach(event => URL.revokeObjectURL(event.image));
  renderActivity(cycle.state.events); toast('Capture history cleared.');
});
$('#activity-table').addEventListener('click', event => {
  const button = event.target.closest('[data-capture-id]');
  const record = button && captureEvents.find(item => item.id === button.dataset.captureId);
  if (!record) return;
  showDialog('Captured photo', '');
  const image = document.createElement('img'); image.src = record.image; image.alt = 'Saved inspection capture'; image.className = 'activity-photo-preview';
  const description = document.createElement('p');
  description.textContent = `${time(record.timestamp)} · ${record.source} · ${record.item} · ${record.status}. ${record.note}`;
  $('#dialog-body').append(image, description);
});
$('#export-log').addEventListener('click', () => {
  const events = activityEvents();
  if (!events.length) return;
  const csvCell = value => {
    const text = String(value ?? '');
    return '"' + (/^[=+@\-\t\r]/.test(text) ? "'" : '') + text.replaceAll('"', '""') + '"';
  };
  const rows = [['Time (UTC)', 'Item', 'Suggested destination', 'Status', 'Request / demo seconds', 'Source', 'Historical capture', 'Note'],
    ...events.map(event => [event.timestamp, event.item, event.destination ? activityDestinations[event.destination] : '', event.status, event.seconds, event.source, event.stale ? 'Yes' : '', event.note])];
  const blob = new Blob(['\uFEFF' + rows.map(row => row.map(csvCell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a'); link.href = url; link.download = 'sortlah-activity.csv'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast('Activity exported. Photos are available in this session, not in the CSV.');
});
window.addEventListener('hashchange', () => showView(location.hash.slice(1)));
try { const provider = localStorage.getItem('sortlah-provider'); if (['unselected', 'glm', 'deepseek', 'tuas'].includes(provider)) $('#provider').value = provider; } catch { /* Optional preference storage. */ }
showView(location.hash.slice(1), false);
render(cycle.state);

// Actual photo recognition stays separate from the scripted Demo lab state.
let photoBusy = false;
let photoObjectURL = null;
controller = mountController({ toast,
  onCycleStart: () => { webcam.beginHardwareCycle(); photoControls(true); },
  onCycleEnd: () => { webcam.endHardwareCycle(); photoControls(false); },
});
const itemNames = { beverage_can: 'Drink can', plastic_drink_bottle: 'Plastic drink bottle', glass_bottle: 'Glass bottle', glass_container: 'Glass jar / container', beverage_carton: 'Beverage carton', metal_container: 'Metal container', paper: 'Paper', cardboard: 'Cardboard', tissue: 'Tissue', wrapper: 'Wrapper', plastic_bag: 'Plastic bag', food_cup: 'Food cup', food_waste: 'Food waste', other_plastic: 'Rigid plastic object', phone: 'Phone', wallet: 'Wallet', battery: 'Battery', vape: 'Vape', other: 'Other object', none: 'No item' };
const demoItemNames = { single_use_plastic_drink_bottle: 'Single-use drink bottle', metal_drink_can: 'Metal drink can', reusable_plastic_bottle: 'Reusable plastic bottle', paper: 'Paper', cardboard: 'Cardboard', snack_wrapper_or_plastic_bag: 'Wrapper / plastic bag', tissue_or_napkin: 'Tissue / napkin', transit_card: 'Transit card', glass_container: 'Glass bottle / jar', metal_food_container: 'Food tin / metal container', rigid_plastic_container: 'Rigid plastic container', household_plastic_bottle: 'Household plastic bottle', beverage_carton: 'Drink carton', unknown: 'Unknown' };
const destinationNames = { deposit: 'Deposit', recyclables: 'Recyclables', general: 'General', hold: 'Hold for review', none: '—' };
function photoControls(busy) {
  photoBusy = busy;
  ['#upload-photo', '#change-photo', '#clear-photo', '#try-sample', '#photo-file'].forEach(id => { $(id).disabled = busy; });
  $('.live-camera-card').setAttribute('aria-busy', String(busy));
  webcam?.refreshControls();
}
function readPhoto(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('The photo could not be read.'));
    reader.readAsDataURL(file);
  });
}
async function identifyPhoto(file, { source = 'upload', isCurrent = () => true, context = null } = {}) {
  if (photoBusy || !file) return;
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 8 * 1024 * 1024 || file.size === 0) {
    toast('Choose a JPEG, PNG or WebP photo no larger than 8 MiB.'); return;
  }
  if (source === 'upload' && webcam?.active()) webcam.stop({ message: false });
  controller.clear();
  const activity = logCapture(file, source === 'webcam' ? 'Camera capture' : 'Uploaded photo');
  updateCapture(activity, { status: 'Identifying', destination: null, note: '' });
  photoControls(true);
  setText('#live-detected-item', '—'); setText('#live-detected-count', ''); setText('#live-destination', '—');
  setText('#live-system-label', 'Identifying…'); setText('#camera-frame-state', 'IDENTIFYING');
  setText('#camera-source-status', source === 'webcam' ? 'Live webcam · cropped capture' : 'Uploaded photo');
  $('#photo-result-note').hidden = false;
  $('#photo-result-note').classList.remove('is-error');
  setText('#photo-result-note', 'Sending this photo to Tuas AI. Physical sorting requires a current live capture and a connected controller.');
  if (source === 'upload') {
    if (photoObjectURL) URL.revokeObjectURL(photoObjectURL);
    photoObjectURL = URL.createObjectURL(file);
    $('#live-photo').src = photoObjectURL; $('#live-photo').hidden = false;
    $('.live-camera-stage').classList.add('has-photo');
    $('#change-photo').hidden = false; $('#clear-photo').hidden = false;
  }
  try {
    const image = await readPhoto(file);
    const live = source === 'webcam' && webcam.motionCurrent(file);
    const response = await fetch('/api/recognize', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-SortLah-Request': 'photo-upload' }, body: JSON.stringify({ image, capture_source: live ? 'live' : 'photo', ...(context ? { sorting_context: context } : {}) }), signal: AbortSignal.timeout(45000) });
    const result = await response.json();
    if (!isCurrent()) { updateCapture(activity, { status: 'Discarded', destination: null, note: 'The capture was no longer current when the response arrived.' }); return; }
    if (!response.ok) throw new Error(result.error || 'Photo identification failed.');
    if (!result.decision || !(result.decision.category in destinationNames) || !result.observation && result.ai_available !== false) throw new Error('The server returned an invalid result.');
    const observation = result.observation;
    console.info('[SortLah demo] DeepSeek label -> bin selected', {
      capture: file.name, image: result.image?.sha256?.slice(0, 12),
      labels: observation?.items?.map(item => item.item_type || item.kind),
      bin: result.decision.category, action: result.decision.action,
      evidence: observation?.items?.map(item => ({ deposit_mark: item.deposit_mark, barcode: item.barcode, condition: item.condition })),
    });
    const evidenceNotes = (observation?.items || []).map(item => [item.item_type, item.evidence, item.deposit_mark && `mark: ${item.deposit_mark}`, item.barcode && `barcode: ${item.barcode}`, item.condition].filter(Boolean).join('; ')).join(' | ');
    const routingNotes = (result.decision.item_routing || []).map(item => `${itemNames[item.kind] || item.kind}: ${item.reasons.join(' ')}`).join(' ');
    const primary = observation?.items?.[0];
    const recognisedName = primary?.item_type === 'unknown'
      ? primary.item_name?.trim() || observation?.description || 'Unknown object'
      : primary?.item_name?.trim();
    setText('#live-detected-item', observation?.item_count > 1 ? `${observation.item_count} items` : recognisedName || demoItemNames[observation?.items?.[0]?.item_type] || itemNames[observation?.primary_item] || observation?.primary_item?.replaceAll('_', ' ') || (result.ai_available === false ? 'Identification unavailable' : 'Unknown object'));
    const aiCount = observation?.item_count;
    const regionCount = context?.blob_count;
    const countText = Number.isInteger(aiCount)
      ? Number.isInteger(regionCount) && regionCount !== aiCount
        ? `AI: ${aiCount} item${aiCount === 1 ? '' : 's'} · Camera: ${regionCount} region${regionCount === 1 ? '' : 's'}`
        : `Detected ${aiCount} item${aiCount === 1 ? '' : 's'}`
      : result.ai_available === false && Number.isInteger(regionCount) ? `AI unavailable · Camera: ${regionCount} region${regionCount === 1 ? '' : 's'}` : 'Item count unavailable';
    setText('#live-detected-count', countText);
    updateCapture(activity, { item: $('#live-detected-item').textContent, destination: result.decision.category, status: result.ai_available === false ? result.decision.action === 'SORT' ? 'Fallback · General' : 'Fallback · sorting paused' : 'Identified', seconds: Number(result.elapsed_seconds), note: `${countText}. ${result.decision.reason || ''} ${routingNotes} ${evidenceNotes}`.trim() });
    setText('#live-destination', destinationNames[result.decision.category]);
    setText('#live-system-label', result.ai_available === false ? 'General fallback' : result.decision.category === 'hold' ? 'Review needed' : result.decision.category === 'none' ? 'No item found' : 'Review suggestion');
    const actions = { WAIT: 'Wait · clear hand or movement', HOLD: 'Take it back', ALARM: 'Alarm · operator needed', ALERT: 'Remove / review item', FAULT: 'Hardware fault', IGNORE: 'No item', PEEL_PLAN: 'Peel plan · hardware pending' };
    if (actions[result.decision.action]) setText('#live-system-label', observation?.item_count > 1 ? 'Multiple items · use one at a time' : actions[result.decision.action]);
    setText('#camera-frame-state', source === 'webcam' ? 'LIVE · CAPTURE RESULT' : 'PHOTO RESULT');
    setText('#live-vision-label', result.ai_available === false ? 'Tuas AI · unavailable / invalid answer' : 'Tuas AI · responding');
    setText('#model-connection-status', result.ai_available === false ? 'Fallback · no valid AI answer' : 'Verified this session');
    setText('#photo-result-note', `${observation?.description || 'No valid AI identification.'} ${result.decision.reason} ${routingNotes} ${evidenceNotes} ${result.decision.rule ? 'Rule: ' + result.decision.rule + '. ' : ''}${result.decision.alerts?.length ? 'Alerts: ' + result.decision.alerts.join(', ') + '. ' : ''}Photo request: ${Number(result.elapsed_seconds).toFixed(2)} s. Advisory only; no motors moved.`);
    announce(`${observation ? 'Photo identified.' : 'General fallback.'} ${destinationNames[result.decision.category]}. ${result.decision.action || ''}`);
    const movementBlock = source === 'webcam' ? webcam.motionReason(file) : 'Uploaded and sample photos are recognition tests only.';
    if (movementBlock || !result.actuation_token) setText('#hardware-note', movementBlock || `${result.decision.action}: ${result.decision.reason}`);
    await controller.accept(result, () => source === 'webcam' && isCurrent() && webcam.motionCurrent(file), (status, detail) => {
      updateCapture(activity, { status, note: detail });
      setText('#live-system-label', status);
      setText('#photo-result-note', `${result.decision.reason} ${detail}`);
    });
  } catch (error) {
    if (!isCurrent()) { updateCapture(activity, { status: 'Discarded', destination: null, note: 'The capture was no longer current when the response arrived.' }); return; }
    setText('#live-detected-item', '—'); setText('#live-detected-count', ''); setText('#live-destination', '—');
    updateCapture(activity, { status: 'Failed', destination: null, note: error.name === 'TimeoutError' ? 'Identification timed out.' : error.message });
    setText('#live-vision-label', 'Tuas AI · last request failed');
    setText('#model-connection-status', 'Last request failed');
    setText('#live-system-label', 'No accepted result'); setText('#camera-frame-state', 'REVIEW');
    $('#photo-result-note').classList.add('is-error');
    setText('#photo-result-note', error.name === 'TimeoutError' ? 'The request timed out. No decision was accepted. Please wait before trying another photo.' : error.message);
    announce('Photo identification failed. No decision was accepted.');
  } finally { photoControls(false); }
}
$('#upload-photo').addEventListener('click', () => $('#photo-file').click());
$('#change-photo').addEventListener('click', () => $('#photo-file').click());
$('#photo-file').addEventListener('change', event => { const file = event.target.files[0]; event.target.value = ''; identifyPhoto(file); });
$('#clear-photo').addEventListener('click', () => {
  if (photoBusy) return;
  if (photoObjectURL) URL.revokeObjectURL(photoObjectURL);
  photoObjectURL = null;
  $('#live-photo').removeAttribute('src'); $('#live-photo').hidden = true;
  $('.live-camera-stage').classList.remove('has-photo');
  $('#clear-photo').hidden = true; $('#change-photo').hidden = true; $('#photo-result-note').hidden = true;
  setText('#live-detected-item', '—'); setText('#live-detected-count', ''); setText('#live-destination', '—'); setText('#live-system-label', 'Awaiting photo');
  setText('#camera-source-status', 'Photo test'); setText('#camera-frame-state', 'NO PHOTO');
});

function clearRecognitionResult() {
  controller?.clear();
  setText('#live-detected-item', '—'); setText('#live-detected-count', ''); setText('#live-destination', '—');
  setText('#live-system-label', webcam?.active() ? 'Camera test' : 'Awaiting photo');
  $('#photo-result-note').hidden = true;
  $('#photo-result-note').classList.remove('is-error');
  if (webcam?.active()) setText('#camera-frame-state', 'LIVE · LOCAL DETECTION');
}
document.addEventListener('sortlah:phone-setup', () => {
  showDialog('Use an Android or iPhone camera', '<p>Connect the phone to your laptop as a webcam using Camo. Keep SortLah open in Chrome on the laptop.</p><ol><li>Install <a class="text-link" href="https://camo.com/camera" target="_blank" rel="noopener noreferrer">Camo Studio on the laptop and Camo Camera on the phone</a>. The official page has Android and iPhone downloads.</li><li>Open both apps and connect the phone in Camo Studio using its setup instructions. For testing, start with a USB data cable. Complete any device trust or permission prompts.</li><li>Select the phone’s rear camera in Camo Studio and confirm that its preview works. Keep Camo running.</li><li>Click Find phone camera below and allow Chrome camera access. If multiple phone cameras appear, choose the correct source in the Camera list.</li></ol><p>Then use Capture now → Identify capture. Empty-view calibration is optional until you want automatic detection. Connecting a phone does not enable automatic AI requests.</p><p>An iPhone already available through macOS Continuity Camera can also be selected directly. SortLah does not install phone drivers or connect to an arbitrary phone URL.</p>', () => document.dispatchEvent(new Event('sortlah:connect-phone')));
  $('#dialog-confirm').replaceChildren(document.createTextNode('Find phone camera'));
});
webcam = mountWebcam({ isBusy: () => photoBusy, identify: (file, isCurrent, context) => identifyPhoto(file, { source: 'webcam', isCurrent, context }),
  onCapture: (file, automatic) => logCapture(file, automatic ? 'Automatic capture' : 'Manual capture'),
  onInvalidate: invalidateLoggedCapture, clearResult: clearRecognitionResult, toast, announce });
$('#try-sample').addEventListener('click', async () => {
  showDialog('Choose a sample photo', '<p>Send one of these local test images to Tuas AI. These are recognition checks, not proof of sorting accuracy.</p><div class="sample-photo-list" id="sample-photo-list">Loading photos…</div>');
  try {
    const response = await fetch('/api/samples');
    if (!response.ok) throw new Error();
    const { samples } = await response.json();
    const list = $('#sample-photo-list'); list.replaceChildren();
    samples.forEach(sample => {
      if (!/^\d{2}$/.test(sample.id) || sample.url !== `/samples/vision/${sample.id}.jpg`) return;
      const button = document.createElement('button'); button.className = 'sample-photo-choice';
      const image = document.createElement('img'); image.src = sample.url; image.alt = ''; image.width = 100; image.height = 76;
      const label = document.createElement('span'); label.textContent = sample.title;
      button.append(image, label); list.append(button);
      button.addEventListener('click', async () => {
        $('#info-dialog').close();
        try { const photo = await fetch(sample.url); if (!photo.ok) throw new Error(); await identifyPhoto(new File([await photo.blob()], `${sample.id}.jpg`, { type: 'image/jpeg' })); }
        catch { toast('The sample photo could not be loaded.'); }
      });
    });
  } catch { if ($('#sample-photo-list')) setText('#sample-photo-list', 'Could not load samples. Restart the app using Start SortLah.command.'); }
});
