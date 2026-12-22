import assert from 'node:assert/strict';
import test from 'node:test';
import { api, forceStopAutomation } from '../src/api.ts';

test('global stop waits for both Arena startup and its worker to exit', async (t) => {
  const statuses = [{ starting: true }, { running: true }, { running: false }];
  globalThis.window = { setTimeout: (callback) => callback() };
  t.after(() => { delete globalThis.window; });
  t.mock.method(api, 'cancelAll', async () => ({ ok: true }));
  t.mock.method(api, 'getStatus', async () => ({ running: false, arena: statuses.shift() }));
  const result = await forceStopAutomation({ includeCancel: true });
  assert.equal(result.ok, true);
  assert.equal(statuses.length, 0);
});

test('global stop cannot report success when Arena still runs and escalation is unavailable', async (t) => {
  globalThis.window = { setTimeout: (callback) => callback() };
  t.after(() => { delete globalThis.window; });
  let now = 0;
  t.mock.method(Date, 'now', () => (now += 1000));
  t.mock.method(api, 'cancelAll', async () => ({ ok: true }));
  t.mock.method(api, 'getStatus', async () => ({ arena: { running: true } }));
  assert.equal((await forceStopAutomation({ includeCancel: true })).ok, false);
});

test('arena overlay stop button calls stopArena directly before escalating', async (t) => {
  const statuses = [{ running: true }, { running: false }];
  let stopArenaCalled = 0;
  globalThis.window = { setTimeout: (callback) => callback() };
  t.after(() => { delete globalThis.window; });
  t.mock.method(api, 'stopArena', async () => {
    stopArenaCalled += 1;
    return { ok: true, message: '正在停止竞技场任务…' };
  });
  t.mock.method(api, 'getStatus', async () => ({ running: false, arena: statuses.shift() }));
  const result = await forceStopAutomation({ arena: true });
  assert.equal(result.ok, true);
  assert.equal(stopArenaCalled, 1);
});
