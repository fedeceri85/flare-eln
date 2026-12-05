const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const source = readFileSync(require('node:path').join(__dirname, '../../static/lab/user_picker.js'), 'utf8');

class FakeEvent {
    constructor(type, init = {}) { Object.assign(this, {type, bubbles: !!init.bubbles, defaultPrevented: false}); }
    preventDefault() { this.defaultPrevented = true; }
}

function element(tag) {
    const node = {
        tagName: tag.toUpperCase(), children: [], attrs: {}, listeners: {}, dataset: {}, hidden: false,
        className: '', id: '', type: '', value: '', placeholder: '', parentNode: null, styleProps: {},
        style: {display: '', setProperty(name, value) { node.styleProps[name] = value; }},
        classList: {toggle(name, on) {
            const names = new Set(node.className.split(' ').filter(Boolean));
            on ? names.add(name) : names.delete(name);
            node.className = [...names].join(' ');
        }, contains(name) { return node.className.split(' ').includes(name); }},
        get textContent() { return node._text ?? node.children.map(child => child.textContent).join(''); },
        set textContent(value) { node.children = []; node._text = value; },
        appendChild(child) { node._text = undefined; child.parentNode = node; node.children.push(child); return child; },
        insertBefore(child, ref) {
            child.parentNode = node;
            const index = ref ? node.children.indexOf(ref) : -1;
            index < 0 ? node.children.push(child) : node.children.splice(index, 0, child);
            return child;
        },
        get nextSibling() { const siblings = node.parentNode.children; return siblings[siblings.indexOf(node) + 1] || null; },
        setAttribute(name, value) { node.attrs[name] = String(value); },
        getAttribute(name) { return name in node.attrs ? node.attrs[name] : null; },
        removeAttribute(name) { delete node.attrs[name]; },
        addEventListener(name, callback) { (node.listeners[name] ||= []).push(callback); },
        dispatchEvent(event) { (node.listeners[event.type] || []).forEach(callback => callback(event)); return true; },
        emit(name, extra = {}) { const event = Object.assign(new FakeEvent(name), extra); node.dispatchEvent(event); return event; },
        focus() { node.focused = true; },
    };
    return node;
}

function option(value, text, selected = false) {
    return {value, text, selected, dataset: value ? {bg: '#dbeafe', fg: '#111827', border: '#a5b4c8'} : {}};
}

function fixture({multiple = true, blank = false, selected = []} = {}) {
    const form = element('form');
    const label = element('label');
    const select = element('select');
    select.id = 'id_people';
    select.multiple = multiple;
    select.required = true;
    select.dataset = {userPicker: multiple ? 'multiple' : 'single', placeholder: 'Type a name'};
    const people = [['1', 'Alice Ames (alice)'], ['2', 'Bob Brown (bob)'], ['3', 'José Núñez (jnunez)']];
    select.options = [...(blank ? [option('', 'No owner')] : []), ...people.map(([v, t]) => option(v, t, selected.includes(v)))];
    Object.defineProperty(select, 'value', {
        get() { return (select.options.find(o => o.selected) || {value: ''}).value; },
        set(value) { select.options.forEach(o => { o.selected = o.value === value; }); },
    });
    form.appendChild(select);
    select.form = form;
    const changes = [];
    select.addEventListener('change', () => changes.push(select.options.filter(o => o.selected).map(o => o.value)));
    const document = {
        readyState: 'interactive',
        createElement: element,
        querySelector: selector => (selector === 'label[for="id_people"]' ? label : null),
        querySelectorAll: selector => (selector === 'select[data-user-picker]' ? [select] : []),
        addEventListener() {},
    };
    const window = {};
    const observer = {callback: null, trigger() { this.callback && this.callback(); }};
    class FakeMutationObserver { constructor(callback) { observer.callback = callback; } observe() {} }
    runInNewContext(source, {document, window, Event: FakeEvent, MutationObserver: FakeMutationObserver, setTimeout});
    const wrapper = select.nextSibling;
    const [chips, input, list] = wrapper.children;
    const type = value => { input.value = value; input.emit('input'); };
    const key = name => input.emit('keydown', {key: name});
    const optionNames = () => list.children.filter(item => item.attrs.role === 'option').map(item => item.textContent);
    const chipNames = () => chips.children.filter(item => item.classList.contains('user-picker-chip')).map(item => item.children[0].textContent);
    return {window, select, label, wrapper, chips, input, list, changes, type, key, optionNames, chipNames, observer};
}

test('hides the select, moves the label to the search input and drops browser-side required', () => {
    const ui = fixture();
    assert.equal(ui.select.hidden, true);
    assert.equal(ui.select.style.display, 'none');
    assert.equal(ui.select.required, false);
    assert.equal(ui.input.id, 'id_people-search');
    assert.equal(ui.label.htmlFor, 'id_people-search');
    assert.equal(ui.input.attrs.role, 'combobox');
    assert.equal(ui.input.placeholder, 'Type a name');
});

test('typing filters by name or login, ignoring case and accents', () => {
    const ui = fixture();
    ui.type('bob');
    assert.deepEqual(ui.optionNames(), ['Bob Brown (bob)']);
    ui.type('jose nunez');
    assert.deepEqual(ui.optionNames(), ['José Núñez (jnunez)']);
    ui.type('zzz');
    assert.deepEqual(ui.optionNames(), []);
    assert.equal(ui.list.children[0].textContent, 'No matching people');
});

test('multiple: choosing adds a coloured chip, hides it from results, and syncs the select', () => {
    const ui = fixture();
    ui.type('ali');
    const event = ui.list.children[0].emit('mousedown');
    assert.equal(event.defaultPrevented, true);
    assert.deepEqual(ui.chipNames(), ['Alice Ames (alice)']);
    assert.equal(ui.chips.children[0].styleProps['--user-tag-bg'], '#dbeafe');
    assert.deepEqual(ui.changes.at(-1), ['1']);
    assert.equal(ui.input.value, '');
    assert.deepEqual(ui.optionNames(), ['Bob Brown (bob)', 'José Núñez (jnunez)']);
});

test('multiple: keyboard selection, remove button and Backspace removal', () => {
    const ui = fixture({selected: ['1']});
    ui.input.emit('focus');
    ui.key('ArrowDown');
    ui.key('Enter');
    assert.deepEqual(ui.changes.at(-1), ['1', '3']);
    const removeAlice = ui.chips.children[0].children[1];
    assert.equal(removeAlice.attrs['aria-label'], 'Remove Alice Ames (alice)');
    removeAlice.emit('click');
    assert.deepEqual(ui.changes.at(-1), ['3']);
    ui.key('Backspace');
    assert.deepEqual(ui.changes.at(-1), []);
    assert.equal(ui.chips.hidden, true);
});

test('Escape and blur close the results', () => {
    const ui = fixture();
    ui.input.emit('focus');
    assert.equal(ui.list.hidden, false);
    assert.equal(ui.input.attrs['aria-expanded'], 'true');
    assert.equal(ui.key('Escape').defaultPrevented, true);
    assert.equal(ui.list.hidden, true);
    ui.input.emit('focus');
    ui.input.emit('blur');
    assert.equal(ui.list.hidden, true);
});

test('single with a blank option: replaces the choice and can be cleared to the blank label', () => {
    const ui = fixture({multiple: false, blank: true, selected: ['1']});
    assert.deepEqual(ui.chipNames(), ['Alice Ames (alice)']);
    ui.type('bob');
    ui.key('Enter');
    assert.equal(ui.select.value, '2');
    assert.deepEqual(ui.chipNames(), ['Bob Brown (bob)']);
    assert.equal(ui.list.hidden, true);
    ui.chips.children[0].children[1].emit('click');
    assert.equal(ui.select.value, '');
    assert.equal(ui.chips.children[0].textContent, 'No owner');
});

test('single without a blank option cannot be cleared', () => {
    const ui = fixture({multiple: false, selected: ['2']});
    assert.equal(ui.chips.children[0].children.length, 1);
});

test('enhancing twice is a no-op', () => {
    const ui = fixture();
    ui.window.FlareUserPicker.init();
    assert.equal(ui.select.parentNode.children.length, 2);
});

test('follows value changes, form reset and disabling done by other scripts', async () => {
    const ui = fixture({multiple: false, blank: true, selected: ['1']});
    ui.select.value = '3';
    ui.select.emit('change');
    assert.deepEqual(ui.chipNames(), ['José Núñez (jnunez)']);
    ui.select.value = '';
    ui.select.form.emit('reset');
    await new Promise(resolve => setTimeout(resolve, 0));
    assert.equal(ui.chips.children[0].textContent, 'No owner');
    ui.select.disabled = true;
    ui.observer.trigger();
    assert.equal(ui.input.disabled, true);
    ui.type('bob');
    ui.key('Enter');
    assert.equal(ui.select.value, '', 'a disabled picker must not change the value');
});
