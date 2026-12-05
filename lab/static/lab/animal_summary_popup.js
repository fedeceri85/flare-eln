/*
 * Opens animal summaries in a dialog over the current page instead of
 * navigating away. The summary is framed with ?embed=1, which hides the app
 * chrome and sends every other link to the top window. Modified clicks
 * (new tab, new window) keep their normal behaviour.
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

    function summaryLink(target, origin) {
        const link = target && target.closest && target.closest('a[href]');
        if (!link || link.hasAttribute('download') || link.dataset.summaryPopup === 'off') return null;
        if (link.target && !['_self', '_top', ''].includes(link.target)) return null;
        const url = new URL(link.getAttribute('href'), origin + '/');
        if (url.origin !== origin || !isSummaryPath(url.pathname)) return null;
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
        dialog.setAttribute('aria-label', 'Animal summary');
        dialog.innerHTML = [
            '<div class="summary-popup-bar">',
            '  <a class="button" data-summary-popup-full href="#" data-summary-popup="off">Open full page</a>',
            '  <button type="button" class="button" data-summary-popup-close aria-label="Close animal summary">Close</button>',
            '</div>',
            '<iframe class="summary-popup-frame" title="Animal summary" data-summary-popup-frame></iframe>',
        ].join('');
        doc.body.appendChild(dialog);
        const frame = dialog.querySelector('[data-summary-popup-frame]');
        const fullLink = dialog.querySelector('[data-summary-popup-full]');
        dialog.querySelector('[data-summary-popup-close]').addEventListener('click', () => dialog.close());
        // Clicking the dimmed backdrop (the dialog element itself) closes it.
        dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
        dialog.addEventListener('close', () => { frame.src = 'about:blank'; });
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
            if (body && !body.hasAttribute('data-embedded-page')) {
                doc.defaultView.location.assign(location.href);
                return;
            }
            // Follow tab switches and in-frame navigation so the full-page link stays accurate.
            fullLink.href = fullPageUrl(new URL(location.href));
        });
        return {dialog, frame, fullLink};
    }

    function initTopPage(doc, win) {
        let popup = null;
        doc.addEventListener('click', event => {
            if (!isPlainClick(event)) return;
            const url = summaryLink(event.target, win.location.origin);
            if (!url) return;
            event.preventDefault();
            open(url);
        });

        function open(url) {
            popup = popup || buildDialog(doc);
            const here = withoutParam(new URL(win.location.href), REOPEN_PARAM);
            popup.frame.src = embeddedUrl(url, here);
            popup.fullLink.href = fullPageUrl(url);
            if (!popup.dialog.open) popup.dialog.showModal();
        }

        const current = new URL(win.location.href);
        const reopen = current.searchParams.get(REOPEN_PARAM);
        if (reopen) {
            // Drop the marker so a reload or Back does not reopen the popup again.
            win.history.replaceState(win.history.state, '', withoutParam(current, REOPEN_PARAM));
            const url = new URL(reopen, win.location.origin + '/');
            if (url.origin === win.location.origin && isSummaryPath(url.pathname)) open(url);
        }
    }

    function initEmbeddedPage(doc, win) {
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
            if (event.key === 'Escape' && win.parent !== win && !doc.querySelector('dialog[open]')) {
                const parentDialog = win.frameElement && win.frameElement.closest('dialog');
                if (parentDialog) parentDialog.close();
            }
        });
    }

    const api = {isSummaryPath, summaryLink, embeddedUrl, fullPageUrl, reopeningReturnUrl};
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
