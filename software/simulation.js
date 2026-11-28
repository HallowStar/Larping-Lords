/** Local demonstration only. This module performs no camera, network or hardware I/O. */
export const SCENARIOS = Object.freeze({
  can: { name: 'Empty drink can', shape: 'can', destination: 'deposit', label: '01 · DRINK CAN' },
  bottle: { name: 'Empty plastic drink bottle', shape: 'bottle', destination: 'deposit', label: '01 · DRINK BOTTLE' },
  paper: { name: 'Clean paper', shape: 'paper', destination: 'recyclables', label: '01 · CLEAN PAPER' },
  tissue: { name: 'Used tissue', shape: 'tissue', destination: 'general', label: '01 · USED TISSUE' },
  unknown: { name: 'Uncertain item', shape: 'unknown', destination: 'held', label: '01 · UNCERTAIN ITEM' },
  mixed: { name: 'Can + tissue', shape: 'mixed', destination: 'held', label: '02 ITEMS · MIXED LOAD' },
});
export const DESTINATIONS = { deposit: 'Deposit', recyclables: 'Recyclables', general: 'General', held: 'Held for review' };
const DELAYS = [500, 800, 650, 1200, 650, 650];

export class DemoCycle {
  constructor({ onChange = () => {}, now = () => performance.now(), schedule = setTimeout, cancel = clearTimeout } = {}) {
    this.onChange = onChange;
    this.now = now;
    this.schedule = schedule;
    this.cancel = cancel;
    this.timer = null;
    this.version = 0;
    this.state = { status: 'idle', step: -1, scenario: 'can', paused: false, hand: false, events: [], started: 0 };
  }
  notify() { this.onChange(this.state); }
  clearTimer() {
    this.version++;
    if (this.timer !== null) this.cancel(this.timer);
    this.timer = null;
  }
  start(scenario = 'can') {
    if (!SCENARIOS[scenario] || this.state.status === 'running') return false;
    this.clearTimer();
    Object.assign(this.state, { status: 'running', step: 0, scenario, paused: false, started: this.now() });
    this.notify();
    this.queue();
    return true;
  }
  queue() {
    if (this.state.status !== 'running' || this.state.paused || this.state.hand) return;
    const version = this.version;
    this.timer = this.schedule(() => {
      if (version !== this.version) return;
      this.timer = null;
      this.advance();
    }, DELAYS[this.state.step]);
  }
  advance() {
    if (this.state.status !== 'running' || this.state.paused || this.state.hand) return;
    if (this.state.step === 4 && SCENARIOS[this.state.scenario].destination === 'held') return this.finish(true);
    if (this.state.step === 5) return this.finish(false);
    this.state.step++;
    this.notify();
    this.queue();
  }
  togglePause() {
    if (this.state.status !== 'running') return;
    this.clearTimer();
    this.state.paused = !this.state.paused;
    this.notify();
    this.queue();
  }
  setHand(hand) {
    this.clearTimer();
    this.state.hand = Boolean(hand);
    this.notify();
    this.queue();
  }
  finish(held) {
    this.clearTimer();
    const scene = SCENARIOS[this.state.scenario];
    this.state.events.unshift({ id: this.state.events.length + 1, timestamp: new Date().toISOString(),
      item: scene.name, destination: scene.destination,
      seconds: Number(((this.now() - this.state.started) / 1000).toFixed(1)), source: 'Simulation' });
    Object.assign(this.state, { status: held ? 'held' : 'complete', paused: false });
    this.notify();
  }
  clearTray() {
    this.clearTimer();
    Object.assign(this.state, { status: 'idle', step: -1, paused: false });
    this.notify();
  }
  reset() {
    this.clearTimer();
    Object.assign(this.state, { status: 'idle', step: -1, scenario: 'can', paused: false, hand: false, events: [], started: 0 });
    this.notify();
  }
}
