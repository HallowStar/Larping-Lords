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
  const detector = new ItemDetector(); let now = 0;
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
  const detector = new ItemDetector(); detector.calibrate();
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
