import test from 'node:test';
import assert from 'node:assert/strict';
import { findPhoneCamera } from '../phone-camera.js';
const camera = (label, deviceId = label) => ({ kind: 'videoinput', label, deviceId });
test('selects Camo for Android/iPhone while preserving the laptop camera', () => {
  const devices = [camera('FaceTime HD Camera'), camera('Camo Camera')];
  assert.equal(findPhoneCamera(devices).deviceId, 'Camo Camera');
  assert.equal(devices.length, 2);
});
test('recognizes iPhone Continuity and existing Android webcam bridges', () => {
  for (const label of ['Caga’s iPhone', 'Continuity Camera', 'Android Camera', 'DroidCam Video', 'Iriun Webcam', 'EpocCam']) {
    assert.equal(findPhoneCamera([camera('Built-in webcam'), camera(label)]).label, label);
  }
});
test('does not guess when no named phone or multiple candidates are available', () => {
  for (const devices of [[],[camera('')],[camera('FaceTime HD Camera')], [camera('Camo 1'),camera('Camo 2')], [camera('iPhone 1'),camera('iPhone 2')]]) {
    assert.equal(findPhoneCamera(devices), null);
  }
});
test('ignores audio devices and hidden IDs and prefers a single Camo source', () => {
  assert.equal(findPhoneCamera([{ kind:'audioinput', label:'Camo', deviceId:'audio' },camera('Camo','')]), null);
  assert.equal(findPhoneCamera([camera('Camo'),camera('iPhone')]).label, 'Camo');
});
