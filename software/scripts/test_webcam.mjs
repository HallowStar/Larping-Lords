// Browser integration checks. Synthetic video + stub recognition; no API billing or real camera.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdir, mkdtemp, readFile, writeFile, rm } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

await Promise.all(['shots', 'outputs'].map(folder => mkdir(folder, { recursive: true })));

const testBase = process.env.SORTLAH_TEST_URL || 'http://127.0.0.1:5173';
const chromePath = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const profile = await mkdtemp(path.join(os.tmpdir(), 'sortlah-webcam-test-'));
const chrome = spawn(chromePath, ['--headless=new', '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0',
  `--user-data-dir=${profile}`, '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--window-size=1440,1000', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
let ws, sequence = 0; const pending = new Map(), errors = [], checks = [];
try {
  let port;
  for (let i = 0; i < 100; i++) {
    try { port = Number((await readFile(path.join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]); break; } catch { await sleep(100); }
  }
  if (!port) throw new Error('Chrome did not start.');
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  ws = new WebSocket(targets.find(target => target.type === 'page').webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  ws.onmessage = event => {
    const message = JSON.parse(event.data);
    if (message.id) {
      const item = pending.get(message.id); pending.delete(message.id);
      if (message.error) item.reject(new Error(JSON.stringify(message.error))); else item.resolve(message.result);
    } else if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.text + ': ' + (message.params.exceptionDetails.exception?.description || ''));
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { const id = ++sequence; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params })); });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, userGesture: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    return result.result.value;
  };
  const waitFor = async (expression, timeout = 7000) => {
    const end = Date.now() + timeout;
    while (Date.now() < end) { if (await evaluate(expression)) return; await sleep(100); }
    throw new Error('Timed out: ' + expression + '\n' + await evaluate('document.querySelector("#detection-status")?.textContent'));
  };
  const click = selector => evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  const pass = message => { checks.push(message); console.log('PASS ' + message); };
  await send('Page.enable'); await send('Runtime.enable');
  await send('Page.navigate', { url: `${testBase}/?test=webcam#camera` });
  await waitFor('document.querySelector("#start-webcam") && document.querySelector("#page-description").textContent.includes("webcam")');
  await sleep(500);
  assert.equal(await evaluate('document.querySelector("#webcam-video").srcObject'), null);
  pass('camera remains off until requested');
  assert.equal(await evaluate('document.querySelector("#auto-identify").checked'), true);
  assert.equal(await evaluate('document.querySelector("#roi-size").value'), '85');
  assert.equal(await evaluate('document.querySelector("#minimum-item-area").value'), '1.2');
  assert.equal(await evaluate('document.querySelector("#auto-sort").checked'), true);
  pass('automatic identification and sorting are selected by default');
  // A first explicit connection and camera start retain the default selection.
  await evaluate(`(() => {
    window.beforeDefaultFetch=window.fetch;
    window.defaultController={connected:false,ready:false,session:null,hand:false,busy:false,commands:[],ports:[{device:'default-usb',description:'Default test ESP32'}]};
    window.fetch=async (url,options)=>{
      if(url==='/api/hardware/connect'){Object.assign(defaultController,{connected:true,ready:true,session:'default-session'});return new Response(JSON.stringify(defaultController));}
      if(url==='/api/hardware')return new Response(JSON.stringify(defaultController));
      return beforeDefaultFetch(url,options);
    };
    location.hash='connections';
  })()`);
  await click('#controller-refresh');
  await waitFor('document.querySelector("#controller-port").value === "default-usb"');
  await click('#controller-connect');
  await waitFor('document.querySelector("#controller-connection-status").textContent.includes("Ready")');
  assert.equal(await evaluate('document.querySelector("#auto-sort").checked'),true);
  await evaluate('location.hash="camera"');
  pass('first USB connection retains automatic sorting selected without moving anything');
  // Exercise manual fallback separately; automatic mode is tested below.
  await click('#auto-identify');
  await click('#start-webcam');
  await waitFor('document.querySelector("#webcam-video").videoWidth > 0 && !document.querySelector("#camera-session-controls").hidden');
  assert.ok(await evaluate('document.querySelector("#webcam-video").srcObject.getVideoTracks().length === 1'));
  await evaluate('window.originalTrack = document.querySelector("#webcam-video").srcObject.getVideoTracks()[0]');
  assert.equal(await evaluate('document.querySelector("#auto-sort").checked'),true);
  await click('#stop-webcam');
  assert.equal(await evaluate('document.querySelector("#auto-sort").checked'),false);
  await evaluate('window.fetch=beforeDefaultFetch');
  assert.equal(await evaluate('window.originalTrack.readyState'), 'ended');
  pass('native getUserMedia accepts a fake webcam and stop releases the media track');

  await evaluate(`(() => {
    window.cameraTest = { scene: 'empty', calls: [], delay: 100, fail: false, options: null };
    const canvas = document.createElement('canvas'); canvas.width = 640; canvas.height = 480;
    const context = canvas.getContext('2d');
    function draw() {
      context.fillStyle = '#737e77'; context.fillRect(0,0,640,480);
      if (cameraTest.scene === 'fragmented') {
        context.fillStyle = '#f5f2e9';
        for(let row=0;row<2;row++) for(let col=0;col<4;col++) context.fillRect(220+col*50,180+row*70,30,30);
      } else if (cameraTest.scene !== 'empty') {
        const x = cameraTest.scene === 'moving' ? 255 + Math.sin(performance.now()/100)*55 : 255;
        context.fillStyle = '#f5f2e9'; context.fillRect(x,190,90,95);
        context.strokeStyle = '#c7bba4'; context.lineWidth = 3; context.strokeRect(x+8,200,70,73);
      }
      requestAnimationFrame(draw);
    } draw();
    navigator.mediaDevices.getUserMedia = async options => { cameraTest.options = options; cameraTest.stream = canvas.captureStream(15); return cameraTest.stream; };
    cameraTest.getMedia = navigator.mediaDevices.getUserMedia;
    const nativeFetch = window.fetch.bind(window);
    window.fetch = async (url, options) => {
      if (url !== '/api/recognize') return nativeFetch(url, options);
      cameraTest.calls.push(JSON.parse(options.body));
      await new Promise(resolve => setTimeout(resolve, cameraTest.delay));
      return new Response(JSON.stringify(cameraTest.fail ? { error: 'Test API failure' } : {
        observation: { primary_item: 'tissue', description: 'Synthetic browser fixture.' },
        decision: { category: 'general', reason: 'Stub recognition response for browser flow.',
          item_routing:[{kind:'tissue',category:'general',reasons:['Tissue uses General under the project rules.']}] }, elapsed_seconds: .1,
      }), { status: cameraTest.fail ? 502 : 200, headers: { 'Content-Type': 'application/json' } });
    };
  })()`);
  await click('#start-webcam');
  await waitFor('document.querySelector("#webcam-video").videoWidth === 640 && !document.querySelector("#save-background").disabled');
  assert.equal(await evaluate('cameraTest.options.audio'), false);
  await evaluate(`document.querySelector('#detection-sensitivity').value='sensitive';document.querySelector('#detection-sensitivity').dispatchEvent(new Event('change'))`);
  assert.equal(await evaluate('document.querySelector("#minimum-item-area").value'), '0.8');
  await evaluate(`document.querySelector('#minimum-item-area').value='0.8';document.querySelector('#minimum-item-area').dispatchEvent(new Event('change'))`);
  assert.equal(await evaluate('document.querySelector("#minimum-item-area").value'), '0.8');
  await evaluate(`document.querySelector('#minimum-item-area').value='0.1';document.querySelector('#minimum-item-area').dispatchEvent(new Event('change'))`);
  assert.equal(await evaluate('document.querySelector("#minimum-item-area").value'), '0.8');
  await evaluate(`document.querySelector('#detection-sensitivity').value='normal';document.querySelector('#detection-sensitivity').dispatchEvent(new Event('change'))`);
  assert.equal(await evaluate('document.querySelector("#minimum-item-area").value'), '1.2');
  pass('minimum item area is tunable, follows sensitivity presets and rejects out-of-range values');

  await click('#save-background');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  pass('empty-view calibration completes on live synthetic video without microphone access');
  await evaluate('cameraTest.scene = "moving"');
  await sleep(2400);
  assert.equal(await evaluate('document.querySelector("#capture-review").hidden'), true);
  await evaluate('cameraTest.scene = "still"');
  await waitFor('!document.querySelector("#capture-review").hidden');
  assert.equal(await evaluate('document.querySelector("#live-system-label").textContent'), 'Capture ready');
  assert.equal(await evaluate('cameraTest.calls.length'), 0);
  assert.equal(await evaluate('document.querySelector("#webcam-capture").naturalWidth'), 544);
  assert.equal(await evaluate('document.querySelector("#webcam-capture").naturalHeight'), 408);
  assert.equal(await evaluate('document.querySelectorAll("#activity-table tr").length'), 1);
  assert.ok(await evaluate('document.querySelector("#activity-table").textContent.includes("Automatic capture") && document.querySelector("#activity-table").textContent.includes("Captured")'));
  await evaluate('window.firstCaptureURL = document.querySelector("#activity-table img").src');
  pass('automatic capture is logged with its photo before identification');
  pass('manual fallback keeps settled captures local until identification is requested');
  await click('#identify-capture');
  await waitFor('document.querySelector("#live-detected-item").textContent === "Tissue"');
  assert.ok(await evaluate('document.querySelector("#photo-result-note").textContent.includes("Tissue uses General under the project rules.")'));
  pass('recognition explains the material evidence behind the destination');
  assert.equal(await evaluate('cameraTest.calls.length'), 1);
  await sleep(3000);
  assert.equal(await evaluate('cameraTest.calls.length'), 1);
  assert.equal(await evaluate('document.querySelectorAll("#activity-table tr").length'), 1);
  assert.ok(await evaluate('document.querySelector("#activity-table").textContent.includes("Tissue") && document.querySelector("#activity-table").textContent.includes("Identified")'));
  pass('identification updates the original capture row without adding a duplicate');
  pass('manual capture recognition renders a result without repeating the same item');
  await click('#auto-identify');
  await evaluate('cameraTest.scene = "empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('cameraTest.scene = "still"');
  await waitFor('cameraTest.calls.length === 2');
  await waitFor('document.querySelector("#live-detected-item").textContent === "Tissue"');
  pass('clearing the area rearms detection; the next settled item makes one automatic request');
  await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true }).then(result => writeFile('shots/webcam-test-1440.png', Buffer.from(result.data, 'base64')));
  await evaluate('cameraTest.scene = "empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('cameraTest.delay = 2400; cameraTest.scene = "still"');
  await waitFor('cameraTest.calls.length === 3');
  await evaluate('cameraTest.scene = "empty"');
  await waitFor('document.querySelector("#capture-note").textContent.includes("changed after capture")');
  await waitFor('!document.querySelector("#start-webcam").disabled');
  assert.equal(await evaluate('document.querySelector("#live-destination").textContent'), '—');
  pass('scene changes during identification invalidate the capture and discard late results');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('cameraTest.delay = 100; cameraTest.fail = true; cameraTest.scene = "still"');
  await waitFor('cameraTest.calls.length === 4');
  await waitFor('document.querySelector("#photo-result-note").textContent === "Test API failure"');
  await sleep(2600);
  assert.equal(await evaluate('cameraTest.calls.length'), 4);
  assert.equal(await evaluate('document.querySelector("#live-destination").textContent'), '—');
  pass('API failure displays no accepted destination and does not retry automatically');
  await click('#pause-detection');
  assert.equal(await evaluate('document.querySelector("#pause-detection").textContent'), 'Resume detection');
  await click('#pause-detection');
  await evaluate('location.hash = "demo"'); await sleep(300);
  await evaluate('location.hash = "camera"');
  await waitFor('document.querySelector("#detection-status").textContent.includes("Welcome back")');
  assert.equal(await evaluate('document.querySelector("#capture-review").hidden'), true);
  pass('pause works and returning from another view requires fresh calibration');
  await click('#stop-webcam');
  assert.equal(await evaluate('cameraTest.stream.getTracks().every(track => track.readyState === "ended")'), true);
  await evaluate('navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("Denied", "NotAllowedError"); }');
  await click('#start-webcam');
  await waitFor('document.querySelector("#detection-status").textContent.includes("denied")');
  assert.equal(await evaluate('document.querySelector("#webcam-video").srcObject'), null);
  pass('denied camera permission leaves no active stream and gives actionable guidance');
  await evaluate(`navigator.mediaDevices.getUserMedia = () => new Promise(resolve => { window.completePermission = () => { const c = document.createElement('canvas'); c.width=640;c.height=480;cameraTest.lateStream=c.captureStream(15);resolve(cameraTest.lateStream); }; })`);
  await click('#start-webcam');
  await waitFor('!document.querySelector("#cancel-webcam").hidden');
  await click('#cancel-webcam');
  await evaluate('completePermission()'); await sleep(200);
  assert.equal(await evaluate('cameraTest.lateStream.getTracks().every(track => track.readyState === "ended")'), true);
  pass('cancelled permission requests release any stream granted later');
  await evaluate('navigator.mediaDevices.getUserMedia = cameraTest.getMedia; cameraTest.fail = false; cameraTest.delay = 100');
  await click('#start-webcam');
  await waitFor('!document.querySelector("#camera-session-controls").hidden');
  await evaluate(`document.querySelector('#roi-size').value = '35'; document.querySelector('#roi-size').dispatchEvent(new Event('input'))`);
  await click('#capture-now');
  await waitFor('!document.querySelector("#capture-review").hidden && document.querySelector("#webcam-capture").naturalWidth === 224');
  assert.equal(await evaluate('document.querySelector("#webcam-capture").naturalHeight'), 168);
  await evaluate('cameraTest.scene = cameraTest.scene === "empty" ? "still" : "empty"');
  await sleep(800);
  assert.equal(await evaluate('document.querySelector("#identify-capture").disabled'), false);
  assert.ok(await evaluate('document.querySelector("#capture-note").textContent.includes("Manual photo saved")'));
  await evaluate(`document.querySelector('#inspection-roi').dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }))`);
  assert.equal(await evaluate('document.querySelector("#capture-review").hidden'), true);
  assert.ok(await evaluate('document.querySelector("#detection-status").textContent.includes("save the empty view")'));
  assert.equal(await evaluate('document.querySelector("#camera-frame-state").textContent'), 'LIVE · LOCAL DETECTION');
  pass('manual capture works before calibration; resized/moved inspection areas crop correctly and require recalibration');
  await evaluate(`(async () => {
    const c = document.createElement('canvas'); c.width=200;c.height=150;c.getContext('2d').fillRect(0,0,200,150);
    const blob = await new Promise(resolve => c.toBlob(resolve, 'image/jpeg'));
    const transfer = new DataTransfer(); transfer.items.add(new File([blob], 'upload.jpg', {type:'image/jpeg'}));
    const input = document.querySelector('#photo-file'); input.files = transfer.files; input.dispatchEvent(new Event('change'));
  })()`);
  await waitFor('document.querySelector("#live-detected-item").textContent === "Tissue"');
  assert.equal(await evaluate('document.querySelector("#webcam-video").srcObject'), null);
  assert.equal(await evaluate('document.querySelector("#live-photo").hidden'), false);
  assert.equal(await evaluate('cameraTest.stream.getTracks().every(track => track.readyState === "ended")'), true);
  assert.equal(await evaluate('document.querySelector("#stat-total").getAttribute("aria-label")'), '0');
  await click('#clear-photo');
  assert.equal(await evaluate('document.querySelector("#live-photo").hidden'), true);
  pass('photo upload still works, releases an active webcam, and does not change demo counts');
  await evaluate(`navigator.mediaDevices.enumerateDevices = async () => [
    {kind:'videoinput',deviceId:'laptop',label:'Built-in camera'},
    {kind:'videoinput',deviceId:'camo',label:'Camo Camera'}
  ]`);
  await click('#use-phone-camera');
  await waitFor('document.querySelector("#info-dialog").open');
  assert.ok(await evaluate('document.querySelector("#dialog-body").textContent.includes("Android and iPhone")'));
  await click('#dialog-confirm');
  await waitFor('cameraTest.options.video.deviceId?.exact === "camo" && !document.querySelector("#camera-session-controls").hidden');
  assert.equal(await evaluate('cameraTest.options.audio'), false);
  await click('#capture-now');
  await waitFor('!document.querySelector("#capture-review").hidden');
  await click('#identify-capture');
  await waitFor('document.querySelector("#live-detected-item").textContent === "Tissue"');
  await click('#stop-webcam');
  assert.equal(await evaluate('cameraTest.stream.getTracks().every(track => track.readyState === "ended")'), true);
  pass('phone setup selects the exact Camo device, reuses capture/identification, and releases the stream');
  await evaluate(`navigator.mediaDevices.enumerateDevices = async () => [{kind:'videoinput',deviceId:'laptop',label:'Built-in camera'}]`);
  await click('#use-phone-camera'); await click('#dialog-confirm');
  await waitFor('document.querySelector("#detection-status").textContent.includes("No single phone camera")');
  assert.equal(await evaluate('document.querySelector("#webcam-video").srcObject'), null);
  pass('missing phone gives setup guidance without silently starting the laptop camera');
  await evaluate('cameraTest.scene = "empty"; cameraTest.fail = false; cameraTest.delay = 100');
  await click('#start-webcam');
  await waitFor('!document.querySelector("#camera-session-controls").hidden');
  await click('#save-background');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  const beforeRecapture = await evaluate('cameraTest.calls.length');
  await evaluate('cameraTest.scene = "still"');
  await waitFor(`cameraTest.calls.length === ${beforeRecapture + 1}`);
  await waitFor('document.querySelector("#live-detected-item").textContent === "Tissue"');
  await evaluate('cameraTest.scene = "moving"'); await sleep(600);
  await evaluate('cameraTest.scene = "still"');
  await waitFor(`cameraTest.calls.length === ${beforeRecapture + 2}`);
  await waitFor('document.querySelector("#live-detected-item").textContent === "Tissue"');
  await sleep(1800);
  assert.equal(await evaluate('cameraTest.calls.length'), beforeRecapture + 2);
  await click('#stop-webcam');
  pass('changed automatic scene is recaptured once after settling without continuously resending');
  // Exercise the real UI/controller orchestration using stubbed firmware replies.
  // The Python suite separately tests the real pySerial transport over a PTY.
  await evaluate(`(() => {
    const previous = window.fetch;
    window.hardwareTest = { connected:false, ready:false, session:null, busy:false, hand:false,
      commands:[], sorts:[], stops:0, action:'SORT', category:'general', delay:50, done:true };
    const reply = (value, status=200) => new Response(JSON.stringify(value), {status,headers:{'Content-Type':'application/json'}});
    window.fetch = async (url, options) => {
      const h = hardwareTest;
      if (url === '/api/hardware') return reply({...h, ports:[{device:'test-usb',description:'Test ESP32'}]});
      if (url === '/api/hardware/connect') { h.connected=true; h.ready=true; h.session='test-session'; return reply(h); }
      if (url === '/api/hardware/disconnect') { h.connected=false; h.ready=false; h.session=null; return reply(h); }
      if (url === '/api/hardware/stop') {
        h.stops++; h.busy=false; h.ready=true;
        h.commands.forEach(c=>{if(c.state==='moving'){c.state='cancelled';c.detail='Cancelled by STOP';}});
        return reply({command:{id:'stop',command:'STOP',state:'moving'}},202);
      }
      if (url === '/api/hardware/sort') {
        h.sorts.push(JSON.parse(options.body)); h.busy=true; h.ready=false;
        const command={id:'test-'+h.sorts.length,command:'SORT G',state:'moving'}; h.commands.push(command);
        if(h.done) setTimeout(()=>{command.state='done';command.detail='DONE SORT G';h.busy=false;h.ready=true;},400);
        return reply({command},202);
      }
      if (url === '/api/recognize') {
        const body=JSON.parse(options.body); h.lastCapture=body;
        await new Promise(r=>setTimeout(r,h.delay));
        return reply({ai_available:h.aiAvailable!==false,observation:h.aiAvailable===false?null:{primary_item:'tissue',item_count:1,description:'Hardware flow fixture'},
          decision:{category:h.category,action:h.action,rule:h.aiAvailable===false?'no_ai':'same_bin',n:1,reason:'Browser hardware test'},elapsed_seconds:.05,
          actuation_token:body.capture_source==='live' && h.action==='SORT' ? 'decision-'+Date.now() : null});
      }
      return previous(url,options);
    };
  })()`);
  await evaluate('location.hash="connections"');
  await click('#controller-refresh');
  await waitFor('document.querySelector("#controller-port").value === "test-usb"');
  await click('#controller-connect');
  await waitFor('document.querySelector("#controller-connection-status").textContent.includes("Ready")');
  assert.equal(await evaluate('document.querySelector("#auto-sort").checked'), false);
  pass('USB connection is explicit and automatic sorting starts off');
  await evaluate('location.hash="camera";cameraTest.scene="empty"');
  await click('#start-webcam');
  await waitFor('!document.querySelector("#save-background").disabled');
  await click('#save-background');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await click('#auto-sort');
  await evaluate('cameraTest.scene="still"');
  await waitFor('hardwareTest.sorts.length===1');
  await waitFor('document.querySelector("#activity-table").textContent.includes("Movement complete")');
  assert.equal(await evaluate('hardwareTest.lastCapture.capture_source'), 'live');
  assert.equal(await evaluate('hardwareTest.lastCapture.sorting_context.blob_count'), 1);
  await sleep(3000);
  assert.equal(await evaluate('hardwareTest.sorts.length'), 1);
  pass('settled live recognition sends one command, waits for DONE and cannot repeat an uncleared item');
  await evaluate('cameraTest.scene="empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('hardwareTest.action="WAIT";cameraTest.scene="still"');
  await waitFor('document.querySelector("#live-system-label").textContent.startsWith("Wait")');
  assert.equal(await evaluate('hardwareTest.sorts.length'), 1);
  pass('a WAIT decision never moves hardware even with automatic sorting enabled');
  await evaluate('cameraTest.scene="empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('hardwareTest.action="SORT";hardwareTest.delay=1300;cameraTest.scene="still"');
  await waitFor('document.querySelector("#live-system-label").textContent==="Identifying…"');
  await evaluate('cameraTest.scene="empty"');
  await waitFor('!document.querySelector("#start-webcam").disabled');
  assert.equal(await evaluate('hardwareTest.sorts.length'), 1);
  pass('a changed scene discards the AI result before a hardware command can be sent');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('hardwareTest.delay=50;hardwareTest.done=false;cameraTest.scene="still"');
  await waitFor('hardwareTest.sorts.length===2');
  await click('#controller-stop');
  await waitFor('document.querySelector("#activity-table").textContent.includes("Movement interrupted")');
  assert.equal(await evaluate('document.querySelector("#auto-sort").checked'), false);
  assert.ok(await evaluate('hardwareTest.stops>=1'));
  pass('Stop interrupts a pending sort and switches automatic sorting off');
  await click('#stop-webcam');
  // A saved manual photo remains a recognition test while USB is connected.
  await evaluate('cameraTest.scene="empty";hardwareTest.done=true');
  await click('#start-webcam');
  await waitFor('!document.querySelector("#capture-now").disabled');
  await click('#capture-now');
  await waitFor('!document.querySelector("#identify-capture").disabled');
  await click('#identify-capture');
  await waitFor('document.querySelector("#live-detected-item").textContent==="Tissue" && !document.querySelector("#start-webcam").disabled');
  assert.equal(await evaluate('hardwareTest.lastCapture.capture_source'), 'photo');
  assert.equal(await evaluate('document.querySelector("#sort-live-result").disabled'), true);
  assert.equal(await evaluate('hardwareTest.sorts.length'), 2);
  await click('#save-background');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('cameraTest.scene="still"');
  await waitFor('!document.querySelector("#sort-live-result").disabled');
  assert.equal(await evaluate('hardwareTest.sorts.length'), 2);
  await click('#sort-live-result');
  await waitFor('hardwareTest.sorts.length===3 && hardwareTest.commands.at(-1).state==="done" && !document.querySelector("#start-webcam").disabled');
  pass('reviewed live result moves only after clicking Sort live result when automatic sorting is off');
  await evaluate('cameraTest.scene="empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await click('#auto-sort');
  await evaluate('hardwareTest.ready=false;hardwareTest.hand=true;cameraTest.scene="still"');
  await waitFor('document.querySelector("#live-detected-item").textContent==="Tissue" && !document.querySelector("#start-webcam").disabled');
  assert.equal(await evaluate('hardwareTest.sorts.length'),3);
  await evaluate('hardwareTest.hand=false;hardwareTest.ready=true');
  await waitFor('hardwareTest.sorts.length===4 && hardwareTest.commands.at(-1).state==="done" && !document.querySelector("#start-webcam").disabled');
  pass('a fresh unchanged decision sorts automatically after the IR sensor becomes clear');

  await evaluate('cameraTest.scene="empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('hardwareTest.aiAvailable=false;cameraTest.scene="still"');
  await waitFor('hardwareTest.sorts.length===5 && hardwareTest.commands.at(-1).state==="done" && !document.querySelector("#start-webcam").disabled');
  assert.equal(await evaluate('document.querySelector("#live-detected-item").textContent'), 'Identification unavailable');
  assert.equal(await evaluate('document.querySelector("#live-destination").textContent'), 'General');
  assert.equal(await evaluate('hardwareTest.lastCapture.capture_source'), 'live');
  await sleep(3000);
  assert.equal(await evaluate('hardwareTest.sorts.length'),5);
  pass('unavailable identification displays General and sorts once for a fresh live single region');

  await evaluate('cameraTest.scene="empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('hardwareTest.aiAvailable=true;cameraTest.scene="fragmented"');
  await waitFor('hardwareTest.sorts.length===6 && hardwareTest.commands.at(-1).state==="done" && !document.querySelector("#start-webcam").disabled');
  assert.ok(await evaluate('hardwareTest.lastCapture.sorting_context.blob_count > 1'));
  assert.equal(await evaluate('document.querySelector("#live-detected-count").textContent.includes("Review count")'),false);
  pass('multiple pixel regions do not pause a single AI object');
  await evaluate('cameraTest.scene="empty"');
  await waitFor('document.querySelector("#detection-status").textContent.startsWith("Ready.")');
  await evaluate('hardwareTest.aiAvailable=false;cameraTest.scene="fragmented"');
  await waitFor('hardwareTest.sorts.length===7 && hardwareTest.commands.at(-1).state==="done" && !document.querySelector("#start-webcam").disabled');
  assert.ok(await evaluate('hardwareTest.lastCapture.sorting_context.blob_count > 1'));
  pass('unavailable identification still uses General when the live image has fragmented regions');

  await send('Page.captureScreenshot', { format:'png', captureBeyondViewport:true }).then(result => writeFile('shots/esp32-camera-test.png', Buffer.from(result.data,'base64')));
  await click('#stop-webcam');
  pass('manual saved photos cannot actuate a connected ESP32');
  const loggedCount = await evaluate('document.querySelectorAll("#activity-table tr").length');
  assert.ok(loggedCount > 1);
  assert.ok(await evaluate('document.querySelector("#activity-table").textContent.includes("Failed")'));
  assert.ok(await evaluate('document.querySelector("#activity-table").textContent.includes("Discarded")'));
  assert.equal(await evaluate('(async () => (await (await fetch(firstCaptureURL)).blob()).size > 0)()'), true);
  await evaluate('location.hash="activity"'); await sleep(300);
  await click('[data-capture-id]');
  assert.equal(await evaluate('document.querySelector("#info-dialog").open && document.querySelector(".activity-photo-preview").src.startsWith("blob:")'), true);
  await click('#close-dialog');
  await evaluate('document.querySelector("#activity-filter").value="deposit";document.querySelector("#activity-filter").dispatchEvent(new Event("change"))');
  assert.equal(await evaluate('document.querySelectorAll("#activity-table tr").length'), 0);
  await evaluate('document.querySelector("#activity-filter").value="all";document.querySelector("#activity-filter").dispatchEvent(new Event("change"))');
  assert.equal(await evaluate('document.querySelectorAll("#activity-table tr").length'), loggedCount);
  // Intercept only the download click so CSV content can be inspected without writing a download.
  await evaluate(`window.exportedCSV=''; HTMLAnchorElement.prototype.click=function(){if(this.download==='sortlah-activity.csv') window.csvRead=fetch(this.href).then(r=>r.text()).then(text=>window.exportedCSV=text);}`);
  await click('#export-log'); await evaluate('window.csvRead');
  assert.ok(await evaluate('exportedCSV.includes("Suggested destination") && exportedCSV.includes("Automatic capture") && exportedCSV.includes("Failed")'));
  assert.ok(await evaluate('exportedCSV.includes("Tissue uses General under the project rules.")'));
  pass('capture history survives camera cleanup, previews photos, filters destinations and exports outcomes');
  await click('#clear-captures');
  assert.equal(await evaluate('document.querySelectorAll("#activity-table tr").length'), 0);
  assert.equal(await evaluate('document.querySelector("#clear-captures").disabled'), true);
  assert.equal(await evaluate('fetch(firstCaptureURL).then(()=>false,()=>true)'), true);
  pass('clearing capture history removes rows and releases saved photos');
  assert.deepEqual(errors, []);
  await writeFile('outputs/webcam-browser-tests.json', JSON.stringify({ source: 'Synthetic video; mock recognition responses, zero paid API calls; not physical webcam validation.', checks, browserErrors: errors }, null, 2));
  console.log(`${checks.length} browser integration checks passed.`);
} finally {
  ws?.close(); chrome.kill('SIGTERM');
  await new Promise(resolve => chrome.exitCode === null ? chrome.once('exit', resolve) : resolve());
  await rm(profile, { recursive: true, force: true, maxRetries: 3 });
}
