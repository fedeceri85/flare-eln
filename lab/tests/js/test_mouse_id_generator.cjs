const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { runInNewContext } = require('node:vm');

const source = readFileSync(join(__dirname, '../../static/lab/mouse_id_generator.js'), 'utf8');

class Element {
  constructor(properties = {}) {
    Object.assign(this, { dataset: {}, attrs: {}, listeners: {}, children: {} }, properties);
  }
  addEventListener(name, handler) { (this.listeners[name] ||= []).push(handler); }
  emit(name, event = {}) { (this.listeners[name] || []).forEach(fn => fn(event)); }
  click() { this.emit('click'); }
  setAttribute(key, value) { this.attrs[key] = value; }
  getAttribute(key) { return this.attrs[key] ?? null; }
  querySelector(selector) { return this.children[selector] || null; }
  querySelectorAll(selector) { return this.children[selector] || []; }
}

function row(currentId, saved = '', flagValue = 'False', inputValue = currentId) {
  const input = new Element({ value: inputValue, readOnly: false });
  const flag = new Element({ value: flagValue });
  const button = new Element({ dataset: { generateId: saved }, textContent: 'Regenerate temporary ID' });
  const error = new Element({ textContent: '' });
  const element = new Element({ dataset: { currentId }, children: {
    '[data-generate-id]': button, '[data-generate-id-flag]': flag,
    'input[type="text"]': input, '[data-generate-id-error]': error,
  } });
  return { element, input, flag, button, error };
}

async function load(rows, previews) {
  const form = new Element({ attrs: { action: '/edit/' } });
  const outside = new Element();
  const root = new Element({ children: { '[data-mouse-id-row]': rows.map(item => item.element) } });
  root.closest = () => form;
  root.contains = node => rows.some(item => item.input === node);
  const requests = [];
  const fetch = async (url, options) => {
    requests.push({ url, data: options.body.entries });
    return { ok: true, json: async () => ({ previews: typeof previews === 'function' ? previews() : previews }) };
  };
  class FormData { constructor() { this.entries = {}; } set(key, value) { this.entries[key] = value; } }
  const window = { fetch, location: { href: '/fallback/' } };
  runInNewContext(source, {
    window, FormData, document: { addEventListener() {} },
    setTimeout: fn => { fn(); return 1; }, clearTimeout() {},
  });
  window.MouseIdGenerator.init(root, { fetch, delay: 0 });
  await new Promise(resolve => setImmediate(resolve));
  return { form, outside, requests };
}
const settle = () => new Promise(resolve => setImmediate(resolve));

test('clicking fetches a live preview, locks the input, and undo restores the typed value', async () => {
  const item = row('OFFICIAL-1', '', 'False', 'typed by hand');
  const { requests } = await load([item], { 'OFFICIAL-1': { id: '260304_Self_BP7_N9', error: '' } });
  assert.equal(requests.length, 0);
  item.button.click();
  await settle();
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, '/edit/');
  assert.equal(requests[0].data.preview_generated_ids, '1');
  assert.equal(item.input.value, '260304_Self_BP7_N9');
  assert.equal(item.input.readOnly, true);
  assert.equal(item.flag.value, '1');
  assert.equal(item.button.textContent, 'Undo');
  item.button.click();
  assert.equal(item.input.value, 'typed by hand');
  assert.equal(item.input.readOnly, false);
  assert.equal(item.flag.value, '');
});

test('missing details show the reason and keep the previous ID', async () => {
  const item = row('OFFICIAL-1');
  await load([item], { 'OFFICIAL-1': { id: '', error: 'Needs local identifier.' } });
  item.button.click();
  await settle();
  assert.equal(item.input.value, 'OFFICIAL-1');
  assert.equal(item.error.textContent, 'Temporary ID unavailable. Needs local identifier.');
});

test('changing a detail outside the IDs tab refreshes active previews only', async () => {
  let local = 'L1';
  const item = row('OFFICIAL-1', 'GEN_L1');
  const { form, outside, requests } = await load([item], () => ({ 'OFFICIAL-1': { id: 'GEN_' + local, error: '' } }));
  form.emit('change', { target: outside });
  await settle();
  assert.equal(requests.length, 0);
  item.button.click();
  await settle();
  local = 'N9';
  form.emit('change', { target: outside });
  await settle();
  assert.equal(item.input.value, 'GEN_N9');
  form.emit('change', { target: item.input });
  await settle();
  assert.equal(requests.length, 2);
});

test('a re-rendered flagged row stays on and undo returns the current ID', async () => {
  const item = row('OFFICIAL-1', 'GEN', 'True', 'GEN');
  await load([item], { 'OFFICIAL-1': { id: 'GEN', error: '' } });
  assert.equal(item.flag.value, '1');
  assert.equal(item.input.readOnly, true);
  item.button.click();
  assert.equal(item.input.value, 'OFFICIAL-1');
});
