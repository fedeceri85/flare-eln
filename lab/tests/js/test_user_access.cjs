const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const source = readFileSync(require('node:path').join(__dirname, '../../static/lab/user_access.js'), 'utf8');

function fixture(role, boxes) {
    const listeners = {};
    const select = {value: role, addEventListener(name, cb) { listeners[name] = cb; }};
    const inputs = boxes.map(([checked, disabled, stored]) => ({checked, disabled, dataset: {stored}}));
    const form = {
        querySelector: selector => (selector === 'select[name="role"]' ? select : null),
        querySelectorAll: selector => (selector === 'input[data-implied-permission]' ? inputs : []),
    };
    const document = {
        readyState: 'complete',
        querySelectorAll: selector => (selector === 'form.user-access-form' ? [form] : []),
        addEventListener() {},
    };
    runInNewContext(source, {document, window: {}});
    const change = value => { select.value = value; listeners.change(); };
    return {inputs, change};
}

test('manager roles lock every permission ticked', () => {
    const ui = fixture('researcher', [[false, false, 'false'], [true, false, 'true']]);
    assert.deepEqual(ui.inputs.map(i => [i.checked, i.disabled]), [[false, false], [true, false]]);
    ui.change('lab_manager');
    assert.deepEqual(ui.inputs.map(i => [i.checked, i.disabled]), [[true, true], [true, true]]);
});

test('moving to a lower role unlocks and restores the stored values', () => {
    const ui = fixture('administrator', [[true, true, 'false'], [true, true, 'true']]);
    ui.change('read_only');
    assert.deepEqual(ui.inputs.map(i => [i.checked, i.disabled]), [[false, false], [true, false]]);
});

test('choices made before locking come back after unlocking', () => {
    const ui = fixture('researcher', [[false, false, 'true']]);
    ui.change('administrator');
    ui.change('researcher');
    assert.deepEqual([ui.inputs[0].checked, ui.inputs[0].disabled], [false, false]);
});
