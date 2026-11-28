// Local change detection only. This does not classify objects or detect hands.
export const DETECTION_DEFAULTS = Object.freeze({
  pixelThreshold: 24, minOccupancy: 0.025, clearOccupancy: 0.012,
  maxOccupancy: 0.75, maxMotion: 0.012, settleMs: 1400,
  clearMs: 1000, calibrationMs: 1200, cooldownMs: 2500, maxGapMs: 800,
});

export function frameDifference(frame, reference, threshold = 24, includeMask = false) {
  if (!frame?.length || frame.length !== reference?.length || frame.length % 4) throw new Error('Matching RGBA frames are required.');
  // Median colour offsets ignore uniform exposure/white-balance adjustments.
  const offsets = [[], [], []];
  for (let i = 0; i < frame.length; i += 64) for (let c = 0; c < 3; c++) offsets[c].push(frame[i + c] - reference[i + c]);
  const shift = offsets.map(values => values.sort((a, b) => a - b)[Math.floor(values.length / 2)]);
  let changed = 0;
  const mask = includeMask ? new Uint8Array(frame.length / 4) : null;
  for (let i = 0; i < frame.length; i += 4) {
    if (Math.max(Math.abs(frame[i] - reference[i] - shift[0]),
      Math.abs(frame[i + 1] - reference[i + 1] - shift[1]), Math.abs(frame[i + 2] - reference[i + 2] - shift[2])) > threshold) { changed++; if (mask) mask[i / 4] = 1; }
  }
  return { fraction: changed / (frame.length / 4), exposureShift: Math.max(...shift.map(Math.abs)), ...(mask ? { mask } : {}) };
}

export function countForegroundBlobs(frame, reference, width = 160, threshold = 24) {
  const { mask } = frameDifference(frame, reference, threshold, true);
  const minimum = Math.max(40, Math.round(mask.length * .003));
  const queue = new Int32Array(mask.length); let count = 0;
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue;
    let head = 0, tail = 1; queue[0] = i; mask[i] = 0;
    while (head < tail) {
      const p = queue[head++];
      const neighbors = [p - width, p + width];
      if (p % width) neighbors.push(p - 1);
      if (p % width < width - 1) neighbors.push(p + 1);
      for (const q of neighbors) if (q >= 0 && q < mask.length && mask[q]) { mask[q] = 0; queue[tail++] = q; }
    }
    if (tail >= minimum) count++;
  }
  return Math.min(20, count);
}

export class ItemDetector {
  constructor(options = {}) { this.options = { ...DETECTION_DEFAULTS, ...options }; this.reset(); }
  reset() {
    this.background = null; this.previous = null; this.status = 'uncalibrated';
    this.stillSince = null; this.clearSince = null; this.calibrationSince = null;
    this.calibrationFrames = []; this.latched = false; this.busy = false;
    this.lastCaptureAt = -Infinity; this.lastAt = null; this.paused = false;
  }
  calibrate() { this.reset(); this.status = 'calibrating'; }
  pause(value) { this.paused = value; this.stillSince = null; this.clearSince = null; this.previous = null; this.lastAt = null; }
  finish() { this.busy = false; this.clearSince = null; }
  lock(now) { this.latched = true; this.busy = true; this.lastCaptureAt = now; this.stillSince = null; }
  update(frame, now) {
    const o = this.options;
    if (this.paused) return { status: 'paused', capture: false };
    // A suspended tab or stalled feed must not count its missing time as stillness.
    if (this.lastAt !== null && (now - this.lastAt > o.maxGapMs || now < this.lastAt)) {
      this.stillSince = null; this.clearSince = null; this.calibrationSince = null; this.calibrationFrames = [];
    }
    this.lastAt = now;
    const motion = this.previous ? frameDifference(frame, this.previous, o.pixelThreshold).fraction : 1;
    this.previous = new Uint8ClampedArray(frame);
    if (this.status === 'calibrating') {
      if (motion > o.maxMotion) { this.calibrationSince = now; this.calibrationFrames = []; }
      this.calibrationSince ??= now;
      this.calibrationFrames.push(new Uint8ClampedArray(frame));
      this.calibrationFrames = this.calibrationFrames.slice(-12);
      if (now - this.calibrationSince >= o.calibrationMs && this.calibrationFrames.length >= 4) {
        this.background = Uint8ClampedArray.from(frame, (_, i) => Math.round(this.calibrationFrames.reduce((sum, value) => sum + value[i], 0) / this.calibrationFrames.length));
        this.calibrationFrames = []; this.status = 'ready';
      }
      return { status: this.status, motion, occupancy: 0, capture: false };
    }
    if (!this.background) return { status: 'uncalibrated', capture: false };
    const { fraction: occupancy } = frameDifference(frame, this.background, o.pixelThreshold);
    let capture = false;
    if (this.latched) {
      this.stillSince = null;
      if (!this.busy && occupancy < o.clearOccupancy && motion <= o.maxMotion) this.clearSince ??= now;
      else this.clearSince = null;
      if (this.clearSince !== null && now - this.clearSince >= o.clearMs && now - this.lastCaptureAt >= o.cooldownMs) {
        this.latched = false; this.clearSince = null; this.status = 'ready';
        this.background = new Uint8ClampedArray(frame);
      } else this.status = this.busy ? 'identifying' : 'wait-clear';
    } else if (occupancy > o.maxOccupancy) {
      this.status = 'scene-changed'; this.stillSince = null;
    } else if (occupancy < o.minOccupancy) {
      this.status = 'ready'; this.stillSince = null;
    } else if (motion > o.maxMotion) {
      this.status = 'moving'; this.stillSince = null;
    } else {
      this.stillSince ??= now; this.status = 'settling';
      if (now - this.stillSince >= o.settleMs) {
        this.lock(now); this.status = 'captured'; capture = true;
      }
    }
    return { status: this.status, motion, occupancy, capture,
      progress: this.stillSince === null ? 0 : Math.min(1, (now - this.stillSince) / o.settleMs) };
  }
}
