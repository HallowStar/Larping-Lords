import test from 'node:test';
import assert from 'node:assert/strict';
import { ItemDetector, frameDifference, countForegroundBlobs } from '../detector.js';

function frame({ item = false, x = 20, shift = 0, noise = 0 } = {}) {
  const pixels = new Uint8ClampedArray(80 * 60 * 4);
  for (let row = 0; row < 60; row++) for (let col = 0; col < 80; col++) {
    const index = (row * 80 + col) * 4;
    const value = item && col >= x && col < x + 20 && row >= 20 && row < 40 ? 190 : 75;
    for (let c = 0; c < 3; c++) pixels[index + c] = value + shift + (index % 3 - 1) * noise;
    pixels[index + 3] = 255;
  }
  return pixels;
}
function fixture() {
  const detector = new ItemDetector({ sampleWidth: 80 }); let now = 0;
  const tick = pixels => detector.update(pixels, now += 200);
  function run(pixels, count) { return Array.from({ length: count }, () => tick(pixels)); }
  detector.calibrate(); run(frame(), 9); assert.equal(detector.status, 'ready');
  return { detector, tick, run, jump(ms) { now += ms; } };
}
test('region count distinguishes empty, one region and two separated regions', () => {
  const empty = frame(), one = frame({item:true,x:5}), two = new Uint8ClampedArray(one);
  const other = frame({item:true,x:50});
  for(let i=0;i<two.length;i+=4) if(other[i] === 190) for(let c=0;c<3;c++) two[i+c]=190;
  assert.equal(countForegroundBlobs(empty,empty,80),0);
  assert.equal(countForegroundBlobs(one,empty,80),1);
  assert.equal(countForegroundBlobs(two,empty,80),2);
});
test('uniform exposure adjustments and sensor noise do not create items', () => {
  const { run } = fixture();
  assert.ok(run(frame({ shift: 35, noise: 3 }), 20).every(result => !result.capture && result.status === 'ready'));
});
test('requires a stable item, then captures once until a sustained clear scene', () => {
  const { detector, tick, run } = fixture();
  assert.equal(tick(frame({ item: true })).status, 'moving');
  assert.equal(run(frame({ item: true }), 10).filter(result => result.capture).length, 1);
  assert.equal(run(frame({ item: true }), 30).filter(result => result.capture).length, 0);
  detector.finish(); run(frame(), 9); assert.equal(detector.status, 'ready');
  assert.equal(run(frame({ item: true }), 10).filter(result => result.capture).length, 1);
});
test('moving items reset the settling timer', () => {
  const { tick, run } = fixture();
  for (let i = 0; i < 30; i++) assert.equal(tick(frame({ item: true, x: i % 2 ? 20 : 35 })).capture, false);
  assert.equal(run(frame({ item: true }), 10).filter(result => result.capture).length, 1);
});
test('background cannot be learned while the scene is moving', () => {
  const detector = new ItemDetector({ sampleWidth: 80 }); detector.calibrate();
  for (let i = 0; i < 30; i++) detector.update(frame({ item: true, x: i % 2 ? 20 : 35 }), i * 200);
  assert.equal(detector.background, null);
});
test('a pending request holds the latch even when the area clears', () => {
  const { detector, run } = fixture(); run(frame({ item: true }), 10);
  run(frame(), 30); assert.equal(detector.latched, true);
  detector.finish(); run(frame(), 4); assert.equal(detector.latched, true);
  run(frame(), 5); assert.equal(detector.latched, false);
});
test('a paused detector and missing frames never count as settled time', () => {
  const { detector, run, tick, jump } = fixture();
  run(frame({ item: true }), 4); detector.pause(true);
  assert.equal(run(frame({ item: true }), 20).some(result => result.capture), false);
  detector.pause(false); run(frame({ item: true }), 4); jump(5000);
  assert.equal(tick(frame({ item: true })).capture, false);
  assert.equal(run(frame({ item: true }), 8).filter(result => result.capture).length, 1);
});
test('recalibration clears all prior occupancy and duplicate suppression', () => {
  const { detector, run } = fixture(); run(frame({ item: true }), 10);
  detector.calibrate(); assert.equal(detector.latched, false); assert.equal(detector.background, null);
  run(frame(), 9); assert.equal(detector.status, 'ready');
});
test('large nonuniform scene changes hold instead of capturing', () => {
  const { run } = fixture(); const changed = frame();
  for (let i = 0; i < changed.length; i += 4) for (let c = 0; c < 3; c++) changed[i + c] = (i / 4 * 41 + c * 27) % 256;
  const results = run(changed, 30);
  assert.ok(results.every(result => !result.capture && result.status === 'scene-changed'));
});
test('a materially changed capture can be identified locally before accepting an API reply', () => {
  assert.ok(frameDifference(frame(), frame({ item: true })).fraction > .012);
  assert.equal(frameDifference(frame({ item: true, shift: 20 }), frame({ item: true })).fraction, 0);
  assert.throws(() => frameDifference(new Uint8Array(4), new Uint8Array(8)));
});

function textured({ item = false, gain = 1, offset = 0 } = {}) {
  const pixels = new Uint8ClampedArray(80 * 60 * 4);
  for (let y=0;y<60;y++) for(let x=0;x<80;x++) {
    const p=y*80+x, v=item && x>=25 && x<45 && y>=20 && y<40 ? 12 : 40+(p*7)%120;
    for(let c=0;c<3;c++) pixels[p*4+c]=Math.round(v*gain+offset);
    pixels[p*4+3]=255;
  }
  return pixels;
}
test('contrast drift rearms a cleared textured tray without learning a remaining item', () => {
  const d=new ItemDetector({ sampleWidth: 80 }); let now=0;
  const run=(f,n)=>Array.from({length:n},()=>d.update(f,now+=200));
  d.calibrate();run(textured(),10);
  assert.equal(run(textured({item:true}),12).filter(r=>r.capture).length,1);
  d.finish();
  assert.ok(run(textured({item:true,gain:1.5,offset:8}),20).every(r=>!r.capture));
  assert.equal(d.latched,true);
  run(textured({gain:1.5,offset:8}),12);
  assert.equal(d.status,'ready');
  assert.equal(run(textured({item:true,gain:1.5,offset:8}),12).filter(r=>r.capture).length,1);
});
test('unexplained local changes request review and never become an empty reference', () => {
  const {detector,run}=fixture();run(frame({item:true}),12);detector.finish();
  const reference=new Uint8ClampedArray(detector.background);
  const results=run(frame({item:true}),70);
  assert.equal(detector.latched,true);
  assert.equal(results.at(-1).needsReference,true);
  assert.deepEqual(detector.background,reference);
  assert.ok(results.every(r=>!r.capture));
});

test('tunable small-item area captures stationary paper once per drop and rearms only after clear', () => {
  const { detector, run } = fixture();
  // Simulate an overly high threshold; tuning back to 1.2% captures the small item.
  detector.options.minOccupancy = .025;
  const small = frame();
  for (let row = 20; row < 28; row++) for (let col = 20; col < 30; col++) {
    for (let c = 0; c < 3; c++) small[(row * 80 + col) * 4 + c] = 190;
  }
  assert.equal(countForegroundBlobs(small, frame(), 80), 1);
  assert.equal(run(small, 15).some(x => x.capture), false);
  Object.assign(detector.options, { minOccupancy: .012, clearOccupancy: .0054 });
  assert.equal(run(small, 15).filter(x => x.capture).length, 1);
  detector.finish();
  assert.equal(run(small, 30).some(x => x.capture), false);
  assert.equal(detector.latched, true);
  run(frame(), 10);
  assert.equal(detector.latched, false);
  assert.equal(run(small, 15).filter(x => x.capture).length, 1);
});


test('rearming never absorbs a below-clearance item into the empty reference', () => {
  const { detector, run } = fixture();
  const reference = new Uint8ClampedArray(detector.background);
  run(frame({ item: true }), 10); detector.finish();
  // A tiny item may pass the clearance gate, but must not rewrite the reference.
  const tiny = frame();
  for (let p = 1000; p < 1020; p++) for (let c = 0; c < 3; c++) tiny[p * 4 + c] = 190;
  run(tiny, 20);
  assert.equal(detector.latched, false);
  assert.deepEqual(detector.background, reference);
  assert.ok(frameDifference(tiny, detector.background).fraction > 0);
});


test('scattered pixel noise cannot prevent rearming or trigger another empty capture', () => {
  const { detector, run } = fixture();
  const reference = new Uint8ClampedArray(detector.background);
  run(frame({item:true}), 12); detector.finish();
  const noisy = frame();
  // >1.2% isolated pixels exceed both old clearance and item thresholds.
  for (let row=2;row<58;row+=5) for(let col=2;col<78;col+=5)
    for(let c=0;c<3;c++) noisy[(row*80+col)*4+c] = 190;
  assert.ok(frameDifference(noisy, reference).fraction > .012);
  const updates = run(noisy, 30);
  assert.equal(detector.latched, false);
  assert.equal(detector.status, 'ready');
  assert.ok(updates.every(x=>!x.capture));
  assert.deepEqual(detector.background, reference);
  // A coherent small object still captures and prevents clearance.
  const small = frame();
  for(let row=20;row<28;row++) for(let col=20;col<30;col++)
    for(let c=0;c<3;c++) small[(row*80+col)*4+c] = 190;
  assert.equal(run(small, 12).filter(x=>x.capture).length, 1);
  detector.finish();run(small, 40);
  assert.equal(detector.latched, true);
});


test('changing isolated sensor noise does not keep the empty tray moving forever', () => {
  const { detector, run, tick } = fixture();
  run(frame({item:true}), 12); detector.finish();
  for(let t=0;t<40;t++) {
    const pixels=frame();
    for(let row=2;row<58;row+=5) for(let col=2;col<78;col+=5)
      for(let c=0;c<3;c++) pixels[(row*80+col+(t%2))*4+c]=190;
    const update=tick(pixels);
    assert.equal(update.capture,false);
  }
  assert.equal(detector.latched,false);
  assert.equal(detector.status,'ready');
});
