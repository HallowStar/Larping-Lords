// Optional physical controller. Demo lab and saved-photo tests never call sort.
export function mountController({ toast, onCycleStart, onCycleEnd }) {
  const $ = selector => document.querySelector(selector);
  let state = { connected: false, ready: false }, latest = null, moving = false, polling = false;
  let changing = false;
  const note = message => { $('#hardware-note').textContent = message; };
  async function request(path, data) {
    const response = await fetch('/api/hardware' + path, data === undefined
      ? { signal: AbortSignal.timeout(4000) }
      : { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-SortLah-Request': 'hardware-control' },
        body: JSON.stringify(data), signal: AbortSignal.timeout(4000) });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Controller request failed.');
    return result;
  }
  function render() {
    const label = state.fault ? 'Check controller' : !state.connected ? 'Not connected'
      : state.busy ? 'Moving / paused' : state.hand === true ? 'IR blocked'
        : state.ready ? 'Ready · IR clear' : 'Waiting for sensor state';
    $('#controller-connection-status').textContent = label;
    $('#live-controller-label').textContent = label;
    $('#controller-connect').disabled = state.connected || changing;
    $('#controller-disconnect').disabled = !state.connected || changing;
    $('#controller-port').disabled = state.connected || changing;
    $('#controller-stop').disabled = !state.connected;
    $('#auto-sort').disabled = !state.connected || Boolean(state.fault);
    if (state.fault) $('#auto-sort').checked = false;
    $('#sort-live-result').disabled = moving || !state.ready || !latest || Date.now() > latest.expires || !latest.isCurrent();
    if (state.fault) note(state.fault);
  }
  async function refresh({ ports = false } = {}) {
    if (polling) return;
    polling = true;
    try {
      const result = await request('');
      if (state.connected && !result.connected) $('#auto-sort').checked = false;
      if (state.session !== result.session) {
        latest = null;
        if (result.connected && !result.fault) note('USB connected. Waiting for fresh sensor state; automatic sorting uses only new settled captures.');
      }
      state = result;
      if (ports || !$('#controller-port').options.length) {
        const select = $('#controller-port'), previous = select.value;
        select.replaceChildren(...result.ports.map(port => new Option(`${port.description} · ${port.device}`, port.device)));
        if ([...select.options].some(o => o.value === previous)) select.value = previous;
      }
      render();
      // A fresh decision may have arrived while IR was blocked. Execute it
      // once ready, only if its ticket and live scene are still current.
      if ($('#auto-sort').checked && latest && state.ready && !moving) void submit();
    } catch {
      if (state.connected || moving) $('#auto-sort').checked = false;
      state = { connected: false, ready: false }; latest = null; render();
      note('Controller service unavailable. Restart the local Python server.');
    } finally { polling = false; }
  }
  async function submit() {
    if (moving || !latest || !state.ready || Date.now() > latest.expires || !latest.isCurrent()) return;
    const decision = latest; latest = null; moving = true;
    onCycleStart(); render();
    let sent = false;
    let shouldStop = true;
    try {
      note('Sending the live decision to ESP32…');
      const { command } = await request('/sort', { token: decision.token });
      sent = true;
      decision.onStatus('Sorting', command.command);
      note(`${command.command} sent. Waiting for ESP32 completion.`);
      const deadline = Date.now() + 24000;
      while (Date.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 250));
        const status = await request(''); state = status; render();
        const entry = status.commands.find(entry => entry.id === command.id);
        if (entry && entry.state !== 'moving') {
          if (entry.state !== 'done') { shouldStop = false; throw new Error(entry.detail); }
          decision.onStatus('Movement complete', entry.detail);
          note(`${entry.command} complete. Waiting for camera clearance; remove any stuck item.`);
          return;
        }
        if (status.fault || !status.connected) { shouldStop = false; throw new Error(status.fault || 'USB disconnected. Inspect the tray.'); }
      }
      throw new Error('Completion was not confirmed. Inspect the tray before reconnecting.');
    } catch (error) {
      $('#auto-sort').checked = false;
      // A lost HTTP reply may follow an accepted USB write. Never retry SORT.
      if (shouldStop) {
        try { await request('/stop', {}); } catch { /* Connection may already be lost. */ }
      }
      decision.onStatus(sent ? 'Movement interrupted' : 'Movement unconfirmed', error.message);
      note(error.message); toast(error.message);
    } finally { moving = false; onCycleEnd(); render(); }
  }
  $('#sort-live-result').addEventListener('click', () => void submit());
  $('#controller-refresh').addEventListener('click', () => void refresh({ ports: true }));
  $('#controller-connect').addEventListener('click', async () => {
    changing = true; render();
    try {
      state = await request('/connect', { port: $('#controller-port').value });
      note('USB open. Waiting for heartbeat and a clear IR sensor. Use the updated SortLah sketch.');
    } catch (error) { note(error.message); toast(error.message); }
    finally { changing = false; render(); }
  });
  $('#controller-disconnect').addEventListener('click', async () => {
    $('#auto-sort').checked = false; latest = null; changing = true; render();
    try { state = await request('/disconnect', {}); note('USB disconnected.'); }
    catch (error) { note(error.message); }
    finally { changing = false; render(); }
  });
  $('#controller-stop').addEventListener('click', async () => {
    $('#auto-sort').checked = false; latest = null; render();
    try { await request('/stop', {}); note('STOP sent. The ESP32 waits for the IR sensor to clear before leveling.'); }
    catch (error) { note(error.message); }
  });
  $('#auto-sort').addEventListener('change', () => {
    // Enabling never executes an old decision.
    latest = null; render();
    note($('#auto-sort').checked ? 'Automatic sorting enabled for the next settled single-item capture. Enable Auto identify too.'
      : 'Automatic sorting off. Identify a new settled capture, then click Sort live result.');
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && $('#webcam-video').srcObject) { $('#auto-sort').checked = false; latest = null; render(); }
  });
  document.addEventListener('sortlah:camera-stopped', () => {
    $('#auto-sort').checked = false; latest = null; render();
    if (moving) void request('/stop', {}).catch(() => {});
  });
  document.addEventListener('sortlah:viewchange', () => {
    if ($('#camera').hidden && $('#webcam-video').srcObject) { $('#auto-sort').checked = false; latest = null; render(); }
  });
  void refresh({ ports: true });
  setInterval(() => void refresh(), 800);
  return {
    moving: () => moving,
    clear: () => { latest = null; render(); },
    async accept(result, isCurrent, onStatus) {
      latest = result.actuation_token && isCurrent()
        ? { token: result.actuation_token, expires: Date.now() + 28000, isCurrent, onStatus } : null;
      render();
      if ($('#auto-sort').checked && latest) await submit();
    },
  };
}
