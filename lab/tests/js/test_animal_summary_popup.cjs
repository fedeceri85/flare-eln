const {test} = require('node:test');
const assert = require('node:assert/strict');
const {isSummaryPath, summaryLink, embeddedUrl, fullPageUrl} = require('../../static/lab/animal_summary_popup.js');

const origin = 'http://lab.test';
function link(href, extra = {}) {
    const attrs = {href, ...extra.attrs};
    const node = {
        target: extra.target || '', dataset: extra.dataset || {},
        getAttribute: name => attrs[name], hasAttribute: name => name in attrs,
    };
    return {closest: () => node};
}

test('recognises single and selected animal summary paths', () => {
    assert.ok(isSummaryPath('/mice/M-1/'));
    assert.ok(isSummaryPath('/mice/M-1/family/'));
    assert.ok(isSummaryPath('/mice/view-selected/'));
    assert.ok(isSummaryPath('/procedures/licence/PP1/protocol/3/view-selected/'));
    assert.ok(isSummaryPath('/projects/1/experiments/2/recordings/3/animals/'));
    assert.equal(isSummaryPath('/projects/1/experiments/2/recordings/3/edit/'), false);
    for (const path of ['/mice/', '/mice/add-mouse/', '/mice/report/', '/mice/M-1/edit/', '/mice/archived/', '/mice/lookup/']) {
        assert.equal(isSummaryPath(path), false, path);
    }
});

test('only same-site plain summary links open the popup', () => {
    assert.equal(summaryLink(link('/mice/M-1/'), origin).pathname, '/mice/M-1/');
    assert.equal(summaryLink(link('http://other.test/mice/M-1/'), origin), null);
    assert.equal(summaryLink(link('/mice/M-1/', {target: '_blank'}), origin), null);
    assert.equal(summaryLink(link('/mice/M-1/', {dataset: {summaryPopup: 'off'}}), origin), null);
    assert.equal(summaryLink(link('/mice/M-1/edit/'), origin), null);
});

test('view selected opens the popup only once animals are ticked', () => {
    assert.equal(summaryLink(link('/procedures/licence/PP1/protocol/3/view-selected/'), origin), null);
    assert.ok(summaryLink(link('/procedures/licence/PP1/protocol/3/view-selected/?selected_mouse=A&selected_mouse=B'), origin));
});

test('framed URL adds embed and the page to return to; full URL drops embed', () => {
    const url = new URL('/mice/M-1/', origin);
    const framed = new URL(embeddedUrl(url, '/mice/?page=2'), origin);
    assert.equal(framed.searchParams.get('embed'), '1');
    assert.equal(framed.searchParams.get('return_url'), '/mice/?page=2');
    const existing = new URL('/mice/view-selected/?selected_mouse=A&return_url=%2Fprocedures%2F', origin);
    assert.equal(new URL(embeddedUrl(existing, '/elsewhere/'), origin).searchParams.get('return_url'), '/procedures/');
    assert.equal(fullPageUrl(new URL('/mice/M-1/?embed=1&mouse_editor_tab=family', origin)), '/mice/M-1/?mouse_editor_tab=family');
});

test('links leaving the popup return to the page underneath with the popup reopened', () => {
    const {reopeningReturnUrl} = require('../../static/lab/animal_summary_popup.js');
    const edit = '/procedures/licence/PP1/protocol/3/edit-selected/?selected_mouse=A&return_url=' +
        encodeURIComponent('/mice/A/?return_url=%2Fmice%2F&mouse_editor_tab=history');
    const rewritten = new URL(reopeningReturnUrl(edit, origin, '/mice/?page=2'), origin);
    assert.equal(rewritten.searchParams.get('selected_mouse'), 'A');
    const back = new URL(rewritten.searchParams.get('return_url'), origin);
    assert.equal(back.pathname, '/mice/');
    assert.equal(back.searchParams.get('page'), '2');
    assert.equal(back.searchParams.get('summary_popup'), '/mice/A/?return_url=%2Fmice%2F&mouse_editor_tab=history');
    // Links whose return_url is not a summary (or that have none) are left alone.
    assert.equal(reopeningReturnUrl('/mice/report/?selected_mouse=A', origin, '/mice/'), null);
    assert.equal(reopeningReturnUrl('/x/?return_url=%2Fmice%2F', origin, '/mice/'), null);
});

test('the recording Edit link opens in the popup only from the page underneath', () => {
    const {isRecordingEditPath, summaryLink: popupLink} = require('../../static/lab/animal_summary_popup.js');
    assert.ok(isRecordingEditPath('/projects/1/experiments/2/recordings/3/edit/'));
    assert.equal(isRecordingEditPath('/settings/recording-types/3/edit/'), false);
    const edit = '/projects/1/experiments/2/recordings/3/edit/?return_url=%2Fprojects%2F1%2Fexperiments%2F2%2Frecordings%2F';
    assert.equal(popupLink(link(edit), origin), null);
    assert.equal(popupLink(link(edit), origin, {includeEdits: true}).pathname, '/projects/1/experiments/2/recordings/3/edit/');
});

test('project and experiment Edit links open as form popups', () => {
    const {formPopupLabel, summaryLink: popupLink} = require('../../static/lab/animal_summary_popup.js');
    assert.equal(formPopupLabel('/projects/4/edit/'), 'Edit project');
    assert.equal(formPopupLabel('/projects/4/experiments/7/edit/'), 'Edit experiment');
    assert.equal(formPopupLabel('/projects/4/members/'), null);
    assert.equal(formPopupLabel('/projects/add/'), null);
    assert.ok(popupLink(link('/projects/4/edit/?return_url=%2Fprojects%2F'), origin, {includeEdits: true}));
});

test('Add animals opens as a form popup, except when adding to a recording', () => {
    const {formPopupLabel, summaryLink: popupLink} = require('../../static/lab/animal_summary_popup.js');
    assert.equal(formPopupLabel('/procedures/licence/PP1/protocol/3/add-litter/'), 'Add animals');
    assert.equal(formPopupLabel('/procedures/licence/PP/1/protocol/3/add-litter/'), 'Add animals');
    assert.equal(formPopupLabel('/procedures/protocol/3/add-litter/'), 'Add animals');
    assert.equal(formPopupLabel('/mice/add-litter/'), 'Add animals');
    assert.equal(formPopupLabel('/mice/add-mouse/'), null);
    assert.ok(popupLink(link('/mice/add-litter/?return_url=%2Fmice%2F'), origin, {includeEdits: true}));
    assert.equal(popupLink(link('/mice/add-litter/?return_url=%2Fmice%2F'), origin), null);
    assert.equal(popupLink(link('/mice/add-litter/?return_url=%2Fx%2F&return_with_mouse=1'), origin, {includeEdits: true}), null);
});

test('Lines & Crossings forms open as form popups', () => {
    const {formPopupLabel, summaryLink: popupLink} = require('../../static/lab/animal_summary_popup.js');
    assert.equal(formPopupLabel('/lines-crossings/add-lines/'), 'Add lines');
    assert.equal(formPopupLabel('/lines-crossings/create-crossing/'), 'Create crossing');
    assert.equal(formPopupLabel('/lines-crossings/lines/4/edit/'), 'Edit line');
    assert.equal(formPopupLabel('/lines-crossings/crossings/4/edit/'), 'Edit crossing order');
    assert.equal(formPopupLabel('/lines-crossings/'), null);
    assert.ok(popupLink(link('/lines-crossings/lines/4/edit/?return_url=%2Flines-crossings%2F'), origin, {includeEdits: true}));
});
