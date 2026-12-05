// "Regenerate temporary ID" in the Animal IDs tab.
// The server builds each ID from the form's current, unsaved values, using the
// same code as the save. The hidden flag tells the save to rebuild it again.
(function () {
    function setupRow(row, refresh) {
        const button = row.querySelector('[data-generate-id]');
        const flag = row.querySelector('[data-generate-id-flag]');
        const input = row.querySelector('input[type="text"]');
        const error = row.querySelector('[data-generate-id-error]');
        if (!button || !flag || !input) return null;
        const currentId = row.dataset.currentId;
        const isOn = () => flag.value === '1';
        let previous = currentId || input.value;

        function show(preview) {
            if (!isOn()) return;
            input.value = preview.id || previous;
            if (error) error.textContent = preview.error ? 'Temporary ID unavailable. ' + preview.error : '';
        }

        function apply(on) {
            if (on && !isOn()) previous = input.value;
            flag.value = on ? '1' : '';
            input.readOnly = on;
            button.textContent = on ? 'Undo' : 'Regenerate temporary ID';
            button.setAttribute('aria-pressed', on ? 'true' : 'false');
            if (on) {
                if (button.dataset.generateId) input.value = button.dataset.generateId;
                refresh();
            } else {
                input.value = previous;
                if (error) error.textContent = '';
            }
        }

        // Keep the choice after a server re-render with errors.
        if (['1', 'true', 'on'].includes(String(flag.value).toLowerCase())) {
            flag.value = '1';  // already on: keep the current ID for Undo
            apply(true);
        } else {
            previous = input.value;
            flag.value = '';
        }
        button.addEventListener('click', () => apply(!isOn()));
        return { currentId, apply, isOn, show };
    }

    function init(root, { fetch = window.fetch.bind(window), delay = 250 } = {}) {
        if (!root) return [];
        const form = root.closest('form');
        let rows = [];
        let timer = null;
        let latest = 0;

        async function requestPreviews() {
            if (!form || !rows.some(row => row.isOn())) return;
            const request = ++latest;
            const data = new FormData(form);
            data.set('preview_generated_ids', '1');
            try {
                const response = await fetch(form.getAttribute('action') || window.location.href, {
                    method: 'POST', body: data, headers: { 'X-Requested-With': 'XMLHttpRequest' },
                });
                if (!response.ok || request !== latest) return;
                const { previews = {} } = await response.json();
                if (request !== latest) return;  // a newer request superseded this one
                rows.forEach(row => previews[row.currentId] && row.show(previews[row.currentId]));
            } catch (_) {
                // Keep the shown preview; the save rebuilds the ID anyway.
            }
        }

        function refresh() {
            clearTimeout(timer);
            timer = setTimeout(requestPreviews, delay);
        }

        rows = [...root.querySelectorAll('[data-mouse-id-row]')].map(row => setupRow(row, refresh)).filter(Boolean);
        // Changes to details elsewhere (e.g. a new local ID) update the preview.
        form?.addEventListener('change', event => {
            if (!root.contains(event.target)) refresh();
        });
        return rows;
    }

    window.MouseIdGenerator = { init };
    document.addEventListener('DOMContentLoaded', () => init(document.querySelector('[data-mouse-ids-editor]')));
})();
