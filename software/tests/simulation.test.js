import test from 'node:test';
import assert from 'node:assert/strict';
import { DemoCycle } from '../simulation.js';

function fixture() {
  let now = 0, id = 0;
  const tasks = new Map();
  const cycle = new DemoCycle({ now: () => now,
    schedule: (callback, delay) => { const key = ++id; tasks.set(key, { callback, delay }); return key; },
    cancel: key => tasks.delete(key) });
  function tick() { const entry = tasks.entries().next().value; if (!entry) return false; const [key, task] = entry; tasks.delete(key); now += task.delay; task.callback(); return true; }
  return { cycle, tasks, tick, finish() { for (let i = 0; i < 20 && tick(); i++); } };
}

test('single items sort to the correct destinations, once per cycle', () => {
  const { cycle, finish } = fixture();
  for (const [item, destination] of [['can', 'deposit'], ['bottle', 'deposit'], ['paper', 'recyclables'], ['tissue', 'general']]) {
    cycle.start(item); finish();
    assert.equal(cycle.state.status, 'complete');
    assert.equal(cycle.state.events[0].destination, destination);
    assert.equal(cycle.state.events[0].source, 'Simulation');
  }
  assert.equal(cycle.state.events.length, 4);
  cycle.advance();
  assert.equal(cycle.state.events.length, 4);
});

test('hand interlock prevents progress and resumes only on clearance', () => {
  const { cycle, tasks, tick, finish } = fixture();
  cycle.start('can'); tick();
  cycle.setHand(true);
  assert.equal(tasks.size, 0);
  const heldStep = cycle.state.step;
  cycle.advance();
  assert.equal(cycle.state.step, heldStep);
  assert.equal(cycle.state.events.length, 0);
  cycle.setHand(false); finish();
  assert.equal(cycle.state.status, 'complete');
});

test('mixed and uncertain loads never reach the simulated movement stage', () => {
  const { cycle, finish } = fixture();
  for (const scenario of ['mixed', 'unknown']) {
    cycle.start(scenario); finish();
    assert.equal(cycle.state.status, 'held');
    assert.equal(cycle.state.step, 4);
    assert.equal(cycle.state.events[0].destination, 'held');
    cycle.clearTray();
    assert.equal(cycle.state.status, 'idle');
  }
});

test('pause and hand clearance are independent', () => {
  const { cycle, tasks, finish } = fixture();
  cycle.start('paper'); cycle.togglePause();
  cycle.setHand(true); cycle.setHand(false);
  assert.equal(tasks.size, 0);
  assert.equal(cycle.state.paused, true);
  cycle.togglePause(); finish();
  assert.equal(cycle.state.status, 'complete');
});

test('reset cancels pending work and prevents late completion', () => {
  const { cycle, tasks, finish } = fixture();
  cycle.start('can');
  const oldCallback = tasks.values().next().value.callback;
  cycle.reset(); oldCallback(); finish();
  assert.equal(cycle.state.status, 'idle');
  assert.equal(cycle.state.events.length, 0);
  assert.equal(tasks.size, 0);
});

test('a second start cannot replace an active scene', () => {
  const { cycle, finish } = fixture();
  assert.equal(cycle.start('can'), true);
  assert.equal(cycle.start('paper'), false);
  assert.equal(cycle.state.scenario, 'can');
  finish();
  assert.equal(cycle.state.events[0].item, 'Empty drink can');
});
