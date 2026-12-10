/*
 * Opens animal summaries, the Edit project, experiment and recording forms,
 * Add animals and the Lines & Crossings forms in a dialog over the current page instead of navigating away. The page is framed with ?embed=1,
 * which hides the app chrome; summaries send every other link to the top
 * window, while the edit form posts inside the frame and, once saved, hands
 * the destination back to the page underneath. Modified clicks (new tab, new
 * window) keep their normal behaviour.
 */
(function () {
    const RESERVED_MOUSE_PATHS = new Set([
        'report', 'archived', 'add-mouse', 'add-litter', 'edit-selected',
        'delete-selected', 'view-selected', 'review-parent-matches', 'lookup',
    ]);

    function isSummaryPath(pathname) {
        if (/\/view-selected\/$/.test(pathname)) return true;
        if (/^\/projects\/\d+\/experiments\/\d+\/recordings\/\d+\/animals\/$/.test(pathname)) return true;
        const match = /^\/mice\/([^/]+)\/(family\/)?$/.exec(pathname);
        return Boolean(match && !RESERVED_MOUSE_PATHS.has(match[1]));
    }

    // Edit forms that open in the popup, with the label the dialog announces.
    const FORM_POPUPS = [
        [/^\/projects\/\d+\/edit\/$/, 'Edit project'],
        [/^\/projects\/\d+\/experiments\/\d+\/edit\/$/, 'Edit experiment'],
        [/^\/projects\/\d+\/experiments\/\d+\/recordings\/\d+\/edit\/$/, 'Edit recording'],
        [/^\/(?:procedures\/(?:licence\/.+\/)?protocol\/\d+|mice)\/add-litter\/$/, 'Add animals'],
        [/^\/lines-crossings\/add-lines\/$/, 'Add lines'],
        [/^\/lines-crossings\/create-crossing\/$/, 'Create crossing'],
        [/^\/lines-crossings\/lines\/\d+\/edit\/$/, 'Edit line'],
        [/^\/lines-crossings\/crossings\/\d+\/edit\/$/, 'Edit crossing order'],
    ];
    // Forms wide enough to need the full popup width.
    const WIDE_FORMS = new Set(['Add animals']);

    function formPopupLabel(pathname) {
        const match = FORM_POPUPS.find(([pattern]) => pattern.test(pathname));
        return match ? match[1] : null;
    }

    function isRecordingEditPath(pathname) {
        return formPopupLabel(pathname) === 'Edit recording';
    }

    function summaryLink(target, origin, {includeEdits = false} = {}) {
        const link = target && target.closest && target.closest('a[href]');
        if (!link || link.hasAttribute('download') || link.dataset.summaryPopup === 'off') return null;
        if (link.target && !['_self', '_top', ''].includes(link.target)) return null;
        const url = new URL(link.getAttribute('href'), origin + '/');
        if (url.origin !== origin) return null;
        if (!isSummaryPath(url.pathname) && !(includeEdits && formPopupLabel(url.pathname))) return null;
        // Adding animals for a recording continues on full pages back to the recording.
        if (formPopupLabel(url.pathname) === 'Add animals' && url.searchParams.has('return_with_mouse')) return null;
        // The View selected button only becomes a summary link once rows are ticked.
        if (url.pathname.endsWith('/view-selected/') && !url.searchParams.has('selected_mouse')) return null;
        return url;
    }

    function embeddedUrl(url, returnUrl) {
        const framed = new URL(url.href);
        framed.searchParams.set('embed', '1');
        if (returnUrl && !framed.searchParams.has('return_url')) framed.searchParams.set('return_url', returnUrl);
        return framed.pathname + framed.search + framed.hash;
    }

    function fullPageUrl(url) {
        const full = new URL(url.href);
        full.searchParams.delete('embed');
        return full.pathname + full.search + full.hash;
    }

    // Query parameter that asks a page to open the popup on load, used when an
    // edit started from the popup saves or is cancelled.
    const REOPEN_PARAM = 'summary_popup';

    function withoutParam(url, name) {
        const copy = new URL(url.href);
        copy.searchParams.delete(name);
        return copy.pathname + copy.search + copy.hash;
    }

    // An edit opened from the popup should come back to the page underneath with
    // the popup reopened on the same summary, instead of to the full summary page.
    function reopeningReturnUrl(href, origin, parentUrl) {
        const url = new URL(href, origin + '/');
        const returnUrl = url.searchParams.get('return_url');
        if (!returnUrl) return null;
        const summary = new URL(returnUrl, origin + '/');
        if (summary.origin !== origin || !isSummaryPath(summary.pathname)) return null;
        const back = new URL(parentUrl, origin + '/');
        back.searchParams.set(REOPEN_PARAM, withoutParam(summary, 'embed'));
        url.searchParams.set('return_url', back.pathname + back.search + back.hash);
        return url.pathname + url.search + url.hash;
    }

    function isPlainClick(event) {
        return event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey && !event.defaultPrevented;
    }

    function buildDialog(doc) {
        const dialog = doc.createElement('dialog');
        dialog.className = 'summary-popup';
        dialog.innerHTML = [
            '<div class="summary-popup-bar">',
            '  <a class="button" data-summary-popup-full href="#" data-summary-popup="off">Open full page</a>',
            '  <button type="button" class="button" data-summary-popup-close>Close</button>',
            '</div>',
            '<iframe class="summary-popup-frame" data-summary-popup-frame></iframe>',
        ].join('');
        doc.body.appendChild(dialog);
        const frame = dialog.querySelector('[data-summary-popup-frame]');
        const fullLink = dialog.querySelector('[data-summary-popup-full]');
        const closeButton = dialog.querySelector('[data-summary-popup-close]');
        let dirty = false;
        const isEditing = () => dialog.classList.contains('summary-popup-form');
        // Closing an edit with unsaved changes asks first; summaries close straight away.
        function requestClose() {
            if (isEditing() && dirty && !doc.defaultView.confirm('Discard your unsaved changes?')) return;
            dialog.close();
        }
        dialog.requestPopupClose = requestClose;
        closeButton.addEventListener('click', requestClose);
        dialog.addEventListener('cancel', event => { event.preventDefault(); requestClose(); });
        // Clicking the dimmed backdrop closes a summary, but never an edit form.
        dialog.addEventListener('click', event => { if (event.target === dialog && !isEditing()) dialog.close(); });
        dialog.addEventListener('close', () => { frame.src = 'about:blank'; dirty = false; });
        function configure(url) {
            const formLabel = formPopupLabel(url.pathname);
            const label = formLabel || 'Animal summary';
            dialog.classList.toggle('summary-popup-form', Boolean(formLabel));
            dialog.classList.toggle('summary-popup-wide', WIDE_FORMS.has(formLabel));
            dialog.setAttribute('aria-label', label);
            frame.title = label;
            closeButton.setAttribute('aria-label', 'Close ' + label.toLowerCase());
            dirty = false;
        }
        // Tab switches only replace the frame's history entry, so read its location on use.
        fullLink.addEventListener('click', () => {
            try {
                const location = frame.contentWindow.location;
                if (location.href !== 'about:blank') fullLink.href = fullPageUrl(new URL(location.href));
            } catch (error) { /* keep the last known address */ }
        });
        frame.addEventListener('load', () => {
            let location;
            try { location = frame.contentWindow.location; } catch (error) { return; }
            if (location.href === 'about:blank') return;
            // A summary that redirected elsewhere (missing animals, refused access)
            // lands on a normal page: show that page in the window instead.
            const body = frame.contentDocument && frame.contentDocument.body;
            // A saved edit: show its destination, with the success message, in the window.
            if (body && body.hasAttribute('data-popup-done')) {
                doc.defaultView.location.assign(body.dataset.nextUrl || doc.defaultView.location.href);
                return;
            }
            if (body && !body.hasAttribute('data-embedded-page')) {
                doc.defaultView.location.assign(location.href);
                return;
            }
            // Follow tab switches and in-frame navigation so the full-page link stays accurate.
            fullLink.href = fullPageUrl(new URL(location.href));
            dirty = false;
            const markDirty = () => { dirty = true; };
            frame.contentDocument.addEventListener('input', markDirty);
            frame.contentDocument.addEventListener('change', markDirty);
        });
        return {dialog, frame, fullLink, configure};
    }

    function initTopPage(doc, win) {
        let popup = null;
        doc.addEventListener('click', event => {
            if (!isPlainClick(event)) return;
            const url = summaryLink(event.target, win.location.origin, {includeEdits: true});
            if (!url) return;
            event.preventDefault();
            open(url);
        });

        function open(url) {
            popup = popup || buildDialog(doc);
            popup.configure(url);
            const here = withoutParam(new URL(win.location.href), REOPEN_PARAM);
            popup.frame.src = embeddedUrl(url, here);
            popup.fullLink.href = fullPageUrl(url);
            if (!popup.dialog.open) popup.dialog.showModal();
        }

        // The server takes the marker out of the query (so no link or form on the
        // page copies it) and passes it on the body instead.
        const current = new URL(win.location.href);
        const reopen = doc.body.dataset.summaryPopupReopen || current.searchParams.get(REOPEN_PARAM);
        if (current.searchParams.has(REOPEN_PARAM)) {
            // Drop the marker so a reload or Back does not reopen the popup again.
            win.history.replaceState(win.history.state, '', withoutParam(current, REOPEN_PARAM));
        }
        if (reopen) {
            const url = new URL(reopen, win.location.origin + '/');
            if (url.origin === win.location.origin && isSummaryPath(url.pathname)) open(url);
        }
    }

    function initEmbeddedPage(doc, win) {
        const parentDialog = win.parent !== win && win.frameElement && win.frameElement.closest('dialog');
        const closePopup = () => parentDialog.requestPopupClose ? parentDialog.requestPopupClose() : parentDialog.close();
        // Cancel (marked data-popup-cancel, or any link back to the page underneath) just closes the popup.
        doc.addEventListener('click', event => {
            if (!parentDialog || !isPlainClick(event)) return;
            const link = event.target.closest && event.target.closest('a[href]');
            if (!link) return;
            const url = new URL(link.getAttribute('href'), win.location.href);
            const parent = new URL(win.parent.location.href);
            const backToParent = url.origin === parent.origin && url.pathname === parent.pathname && url.search === parent.search;
            if (link.hasAttribute('data-popup-cancel') || backToParent) {
                event.preventDefault();
                closePopup();
            }
        });
        // Animal links inside the popup (family members, individual rows) stay in the popup.
        doc.addEventListener('click', event => {
            if (!isPlainClick(event)) return;
            const url = summaryLink(event.target, win.location.origin);
            if (!url) return;
            event.preventDefault();
            win.location.assign(embeddedUrl(url, null));
        });
        // Links that leave the popup (Edit animals, Edit procedure) come back to the
        // page underneath with the popup reopened.
        doc.addEventListener('click', event => {
            const link = event.target.closest && event.target.closest('a[href]');
            if (!link || event.defaultPrevented || win.parent === win) return;
            let parentUrl;
            try { parentUrl = win.parent.location.pathname + win.parent.location.search; } catch (error) { return; }
            const rewritten = reopeningReturnUrl(link.getAttribute('href'), win.location.origin, parentUrl);
            if (rewritten) link.setAttribute('href', rewritten);
        });
        // The summary tabs rewrite the URL without embed=1; keep it so a reload stays embedded.
        const replaceState = win.history.replaceState.bind(win.history);
        win.history.replaceState = function (state, title, url) {
            if (url) {
                const next = new URL(url, win.location.href);
                next.searchParams.set('embed', '1');
                url = next.pathname + next.search + next.hash;
            }
            return replaceState(state, title, url);
        };
        doc.addEventListener('keydown', event => {
            if (event.key === 'Escape' && parentDialog && !doc.querySelector('dialog[open]')) closePopup();
        });
    }

    const api = {isSummaryPath, isRecordingEditPath, formPopupLabel, summaryLink, embeddedUrl, fullPageUrl, reopeningReturnUrl};
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = api;
        return;
    }
    window.AnimalSummaryPopup = api;
    // Deferred, so the body exists. Start now rather than on DOMContentLoaded so the
    // replaceState hook is in place before the summary tabs script activates a tab.
    function start() {
        if (document.body.hasAttribute('data-embedded-page')) initEmbeddedPage(document, window);
        else if (window.HTMLDialogElement) initTopPage(document, window);
    }
    if (document.body) start();
    else document.addEventListener('DOMContentLoaded', start);
})();
