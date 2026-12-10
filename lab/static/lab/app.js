// Delegate range selection so refreshed tables receive the same behaviour.
document.addEventListener("DOMContentLoaded", function () {
    const anchors = new WeakMap();
    const rowSelector = "[data-row-checkbox], [data-procedure-row-checkbox]";
    document.addEventListener("click", function (event) {
        const checkbox = event.target.closest(rowSelector);
        if (!checkbox) {
            const control = event.target.closest("[data-select-all], [data-procedure-select-all]");
            if (control) {
                const card = control.closest(".table-card");
                if (card) anchors.delete(card);
                else control.closest("form")?.querySelectorAll(".table-card").forEach(table => anchors.delete(table));
            }
            return;
        }
        if (checkbox.disabled) return;
        const table = checkbox.closest(".table-card");
        if (!table) return;
        const rows = Array.from(table.querySelectorAll(rowSelector));
        const anchorIndex = rows.indexOf(anchors.get(table));
        const index = rows.indexOf(checkbox);
        if (event.shiftKey && anchorIndex !== -1) {
            const changed = [];
            rows.slice(Math.min(anchorIndex, index), Math.max(anchorIndex, index) + 1).forEach(row => {
                if (!row.disabled && !row.closest("[hidden]") && row.checked !== checkbox.checked) {
                    row.checked = checkbox.checked;
                    changed.push(row);
                }
            });
            // Notify counters, action links and procedure preview invalidation
            // after the entire range has reached its final state.
            changed.forEach(row => row.dispatchEvent(new Event("change", {bubbles: true})));
        }
        anchors.set(table, checkbox);
    });
});

document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".table-card").forEach(function (tableCard) {
        const selectAll = tableCard.querySelector("[data-select-all]");
        const checkboxes = Array.from(
            tableCard.querySelectorAll("[data-row-checkbox]")
        );
        const form = tableCard.closest("form");
        const animalAction = form && document.querySelector('[data-animal-action="' + form.id + '"]');
        const createUrl = animalAction && animalAction.getAttribute("href");

        if (checkboxes.length === 0) {
            return;
        }

        function checkedCount() {
            return checkboxes.filter(function (checkbox) {
                return checkbox.checked;
            }).length;
        }

        function updateSelectAllState() {
            const count = checkedCount();
            const allSelected = count === checkboxes.length;

            if (selectAll) {
                selectAll.checked = allSelected;
                selectAll.indeterminate =
                    count > 0 && count < checkboxes.length;
            }

            const selectionCount = tableCard.querySelector("[data-selection-count]");
            if (selectionCount) {
                selectionCount.textContent = count ? count + " selected" : "No rows selected";
            }
            if (animalAction) {
                let destination = createUrl;
                if (count) {
                    // Selection links only open a page. Never put CSRF tokens in URLs.
                    const editUrl = new URL(form.action, window.location.href);
                    checkboxes.filter(checkbox => checkbox.checked).forEach(function (checkbox) {
                        editUrl.searchParams.append("selected_mouse", checkbox.value);
                    });
                    const returnUrl = form.querySelector('[name="return_url"]');
                    if (returnUrl) editUrl.searchParams.set("return_url", returnUrl.value);
                    destination = editUrl.href;
                }
                animalAction.setAttribute("href", destination);
                if (animalAction.getAttribute("data-animal-view-only") != null) {
                    // For people who can't add animals: only shown once rows are ticked.
                    animalAction.hidden = !count;
                } else {
                    animalAction.textContent = count
                        ? animalAction.getAttribute("data-animal-selected-label") || "Edit selected"
                        : "Add animals";
                }
            }
        }

        function setAllRows(checked) {
            checkboxes.forEach(function (checkbox) {
                checkbox.checked = checked;
            });

            updateSelectAllState();
        }

        if (selectAll) {
            selectAll.addEventListener("change", function () {
                setAllRows(selectAll.checked);
            });
        }

        checkboxes.forEach(function (checkbox) {
            checkbox.addEventListener("change", updateSelectAllState);
        });

        window.addEventListener("pageshow", updateSelectAllState);
        updateSelectAllState();
    });
});

document.addEventListener("DOMContentLoaded", function () {
    const header = document.querySelector("[data-app-header]");
    const actions = document.querySelector("[data-page-actions]");
    const tabs = document.querySelector(".animal-tabs-navigation") || document.querySelector("[data-mouse-tab-list]");
    function measureChrome() {
        if (header) document.documentElement.style.setProperty("--header-height", header.offsetHeight + "px");
        document.documentElement.style.setProperty("--action-height", (actions ? actions.offsetHeight : 0) + "px");
        document.documentElement.style.setProperty("--tabs-height", (tabs ? tabs.offsetHeight : 0) + "px");
    }
    measureChrome();
    if (window.ResizeObserver) {
        const observer = new ResizeObserver(measureChrome);
        if (header) observer.observe(header);
        if (actions) observer.observe(actions);
        if (tabs) observer.observe(tabs);
    } else {
        window.addEventListener("resize", measureChrome);
    }
    const nav = document.querySelector(".primary-nav");
    const active = nav && nav.querySelector("[aria-current]");
    if (active) {
        const rightEdge = active.getBoundingClientRect().right;
        const navEdge = nav.getBoundingClientRect().right;
        if (rightEdge > navEdge) nav.scrollLeft += rightEdge - navEdge;
    }
    document.querySelectorAll(".table-scroll").forEach(function (region) {
        region.tabIndex = 0;
        region.setAttribute("role", "region");
        region.setAttribute("aria-label", "Scrollable data table");
    });
    const summary = document.querySelector("[data-error-summary]");
    document.querySelectorAll("[data-error-summary] a[href^='#']").forEach(function (link) {
        const field = document.getElementById(link.getAttribute("href").slice(1));
        if (field) field.setAttribute("aria-invalid", "true");
    });
    document.querySelectorAll(".form-field, .bulk-input").forEach(function (group) {
        const errors = group.querySelector(".error-list");
        const field = group.querySelector("input, select, textarea");
        if (errors && field && field.id) {
            errors.id = field.id + "-errors";
            const describedBy = field.getAttribute("aria-describedby") || "";
            field.setAttribute("aria-describedby", (describedBy + " " + errors.id).trim());
            field.setAttribute("aria-invalid", "true");
        }
    });
    if (summary) summary.focus();
    document.querySelectorAll("[data-error-summary] a[href^='#']").forEach(function (link) {
        link.addEventListener("click", function (event) {
            const field = document.getElementById(link.getAttribute("href").slice(1));
            if (field) {
                event.preventDefault();
                field.focus();
                field.scrollIntoView({ block: "center" });
            }
        });
    });
});

// Toggle per-animal sub-rows (recordings table) so each animal's Crossing and
// Genotype values expand in line with its ID under the matching column headers.
document.addEventListener("click", function (event) {
    const toggle = event.target.closest(".animal-expand-toggle");
    if (!toggle) return;
    event.preventDefault();
    const key = toggle.getAttribute("data-animal-toggle");
    if (!key) return;
    const table = toggle.closest("table");
    if (!table) return;
    const rows = Array.from(table.querySelectorAll('[data-animal-rows="' + key + '"]'));
    if (!rows.length) return;
    const willExpand = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(willExpand));
    rows.forEach(function (row) { row.hidden = !willExpand; });
});

// Horizontally scrolling tab rows (Procedures protocols): fade the clipped
// edges and keep the selected tab in view.
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-tab-scroll]").forEach(function (region) {
        function update() {
            const overflow = region.scrollWidth - region.clientWidth > 1;
            region.classList.toggle("is-overflowing", overflow);
            region.classList.toggle("is-scrolled", overflow && region.scrollLeft > 1);
            region.classList.toggle("is-at-end", !overflow || region.scrollLeft >= region.scrollWidth - region.clientWidth - 1);
        }
        const active = region.querySelector("[aria-current]");
        if (active) {
            const left = active.offsetLeft - region.clientWidth / 2 + active.offsetWidth / 2;
            region.scrollLeft = Math.max(0, left);
        }
        region.addEventListener("scroll", update, { passive: true });
        if (window.ResizeObserver) new ResizeObserver(update).observe(region);
        else window.addEventListener("resize", update);
        update();
    });
});
