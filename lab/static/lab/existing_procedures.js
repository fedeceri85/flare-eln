(() => {
    function initialize(section) {
        const form = section.querySelector('[data-existing-procedure-editor]');
        if (!form) return;
        section.querySelectorAll('[data-procedure-js-only]').forEach(element => { element.hidden = false; });
        if (window.FlareUserPicker) window.FlareUserPicker.init(section);
        const controls = form.querySelector('[data-procedure-controls]');
        const singleHint = form.querySelector('[data-procedure-single-hint]');
        const rows = [...form.querySelectorAll('[data-procedure-row-checkbox]')];
        const all = form.querySelector('[data-procedure-select-all]');
        const save = form.querySelector('[data-procedure-save]');
        const cancel = form.querySelector('[data-procedure-cancel]');
        const cancelRecordsButton = form.querySelector('[data-procedure-cancel-records]');
        const confirmations = [save].filter(Boolean);
        const snapshot = form.querySelector('[name="existing_procedures-snapshot"]');
        const status = form.querySelector('[data-procedure-status]');
        let revision = 0;
        let saving = false;
        let pending = false;
        function count() {
            const selected = rows.filter(row => row.checked).length;
            const counter = form.querySelector('[data-procedure-selection-count]');
            if (counter) counter.textContent = `${selected} ${selected === 1 ? 'record' : 'records'} selected`;
            // Bulk changes only make sense for two or more records; one record has its own Edit link.
            if (controls) controls.hidden = selected < 2;
            if (singleHint) singleHint.hidden = selected !== 1;
            if (cancelRecordsButton) cancelRecordsButton.disabled = selected === 0 || pending;
            if (all) {
                all.checked = rows.length > 0 && selected === rows.length;
                all.indeterminate = selected > 0 && selected < rows.length;
            }
        }
        function invalidate() {
            revision++;
            snapshot.value = '';
            confirmations.forEach(button => { button.disabled = true; button.hidden = true; });
            form.querySelector('[data-procedure-preview]').replaceChildren();
            count();
        }
        function cancelPreview() {
            invalidate();
            if (cancel) cancel.hidden = true;
            status.textContent = 'Preview cancelled. Adjust the fields or preview again.';
        }
        function toggleFields() {
            form.querySelectorAll('[data-procedure-update-field]').forEach(group => {
                group.querySelectorAll('.bulk-input input, .bulk-input select, .bulk-input textarea').forEach(field => {
                    field.disabled = !group.querySelector('input[type="checkbox"]').checked;
                });
            });
        }
        if (all) all.addEventListener('change', () => {
            rows.forEach(row => { row.checked = all.checked; });
            invalidate();
        });
        form.addEventListener('input', event => {
            if (event.target !== all) { toggleFields(); invalidate(); }
        });
        form.addEventListener('change', event => {
            if (event.target !== all) { toggleFields(); invalidate(); }
        });
        if (cancel) cancel.addEventListener('click', () => {
            if (pending || saving) return;
            cancelPreview();
        });
        form.addEventListener('submit', async event => {
            event.preventDefault();
            if (pending || saving || form.dataset.procedureBusy === 'true') return;
            const action = event.submitter?.value || 'preview';
            if (action === 'save' && !snapshot.value) return;
            if (action === 'cancel') {
                const selected = rows.filter(row => row.checked).length;
                const reason = form.querySelector('[name="existing_procedures-cancellation_reason"]')?.value.trim();
                if (!selected) { status.textContent = 'Select at least one procedure to cancel.'; return; }
                if (!reason) { status.textContent = 'Enter a cancellation reason.'; return; }
                if (!window.confirm(`Cancel ${selected} selected procedure records? Their history will be retained.`)) return;
            }
            const data = new FormData(form);
            data.set('existing_procedure_action', action);
            if (action === 'cancel') data.set('existing_procedures-confirm_cancel', '1');
            const submittedRevision = revision;
            pending = true;
            form.dataset.procedureBusy = 'true';
            saving = ['save', 'cancel'].includes(action);
            const disabledStates = [...form.elements].map(element => [element, element.disabled]);
            if (saving) disabledStates.forEach(([element]) => { element.disabled = true; });
            form.querySelectorAll('button[type="submit"]').forEach(button => { button.disabled = true; });
            status.textContent = action === 'cancel' ? 'Cancelling selected procedures…' : saving ? 'Saving procedure changes…' : 'Preparing preview…';
            try {
                const response = await fetch(window.location.href, {
                    method: 'POST', body: data, credentials: 'same-origin',
                    headers: {'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'}
                });
                const result = await response.json();
                if (submittedRevision !== revision) {
                    status.textContent = 'Your selection or changes changed. Preview again.';
                    return;
                }
                if (typeof result.html !== 'string') throw new Error('Invalid response');
                const template = document.createElement('template');
                template.innerHTML = result.html;
                const replacement = template.content.querySelector('[data-existing-procedure-section]');
                if (!replacement) throw new Error('Invalid response');
                section.replaceWith(replacement);
                initialize(replacement);
            } catch (error) {
                invalidate();
                status.textContent = 'Could not complete the request. Your animal edits are still here. Review the procedure list before trying again.';
            } finally {
                pending = false;
                delete form.dataset.procedureBusy;
                saving = false;
                disabledStates.forEach(([element, disabled]) => { element.disabled = disabled; });
                toggleFields();
                count();
                if (!snapshot.value) confirmations.forEach(button => { button.disabled = true; button.hidden = true; });
            }
        });
        toggleFields();
        count();
    }
    document.addEventListener('lab:procedure-editor-replaced', event => initialize(event.detail.section));
    document.querySelectorAll('[data-existing-procedure-section]').forEach(initialize);
})();
