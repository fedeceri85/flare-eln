const {test} = require('node:test');
const assert = require('node:assert/strict');
const {matchingPeople, describe} = require('../../static/lab/user_or_text.js');

const people = [
    {username: 'fceriani', name: 'Federico Ceriani', initials: 'FC', active: true},
    {username: 'fclark', name: 'Fiona Clark', initials: 'FC', active: true},
    {username: 'ada', name: 'Ada Lovelace', initials: 'AL', active: true},
    {username: 'old', name: 'Alan Long', initials: 'AL', active: false},
];

test('login name, full name and initials link one person', () => {
    assert.deepEqual(matchingPeople('fceriani', people).map(p => p.username), ['fceriani']);
    assert.deepEqual(matchingPeople('  federico   CERIANI ', people).map(p => p.username), ['fceriani']);
    // Inactive accounts never make initials ambiguous.
    assert.deepEqual(matchingPeople('al', people).map(p => p.username), ['ada']);
    // An exact login name wins even for an inactive account.
    assert.deepEqual(matchingPeople('old', people).map(p => p.username), ['old']);
});

test('describes what will be saved', () => {
    assert.deepEqual(describe('AL', people), {
        state: 'linked',
        message: 'Linked to Ada Lovelace. To keep it as text, type it differently, e.g. “AL (external)”.',
    });
    assert.deepEqual(describe(' fc ', people), {
        state: 'ambiguous',
        message: 'Matches several people. Pick one from the list. To keep it as text, type it differently, e.g. “fc (external)”.',
    });
    // The suggested way out really is kept as text.
    assert.equal(describe('AL (external)', people).state, 'text');
    assert.deepEqual(describe('Visiting student', people), {state: 'text', message: 'Not a FLARE user. Will be saved as text.'});
    assert.deepEqual(describe('   ', people), {state: '', message: ''});
});
