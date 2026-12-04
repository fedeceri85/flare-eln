/*
 * Searchable user picker.
 *
 * Upgrades <select data-user-picker> (single or multiple) into a type-to-filter
 * combobox with removable chips. The original select stays in the form, hidden,
 * and remains the submitted value, so server-side handling is unchanged.
 */
(function () {
    "use strict";

    const MAX_RESULTS = 8;
    let pickerCount = 0;

    function normalise(text) {
        return String(text || "")
            .normalize("NFD")
            .replace(/[̀-ͯ]/g, "")
            .toLowerCase();
    }

    function matches(label, query) {
        const haystack = normalise(label);
        return normalise(query).split(/\s+/).filter(Boolean)
            .every(function (word) { return haystack.includes(word); });
    }

    function make(tag, className) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        return node;
    }

    function applyColours(node, option) {
        if (!option.dataset.bg) return;
        node.style.setProperty("--user-tag-bg", option.dataset.bg);
        node.style.setProperty("--user-tag-fg", option.dataset.fg);
        node.style.setProperty("--user-tag-border", option.dataset.border);
    }

    function enhance(select) {
        if (select.dataset.userPickerReady) return;
        select.dataset.userPickerReady = "true";

        const multiple = select.multiple;
        const listId = "user-picker-list-" + (++pickerCount);
        const blankOption = Array.from(select.options).find(function (o) { return o.value === ""; });

        const wrapper = make("div", "user-picker");
        const chips = make("ul", "user-picker-chips");
        const input = make("input", "user-picker-input");
        const list = make("ul", "user-picker-results");

        input.type = "text";
        input.autocomplete = "off";
        input.placeholder = select.dataset.placeholder || "Type a name";
        input.setAttribute("role", "combobox");
        input.setAttribute("aria-autocomplete", "list");
        input.setAttribute("aria-expanded", "false");
        input.setAttribute("aria-controls", listId);
        list.id = listId;
        list.setAttribute("role", "listbox");
        list.hidden = true;

        if (select.id) {
            input.id = select.id + "-search";
            const label = document.querySelector('label[for="' + select.id + '"]');
            if (label) label.htmlFor = input.id;
        }

        // Validation stays on the server: a hidden required control cannot be focused.
        select.required = false;
        select.hidden = true;
        select.style.display = "none";
        wrapper.appendChild(chips);
        wrapper.appendChild(input);
        wrapper.appendChild(list);
        select.parentNode.insertBefore(wrapper, select.nextSibling);

        let results = [];
        let active = -1;

        function people() {
            return Array.from(select.options).filter(function (o) { return o.value !== ""; });
        }

        function notify() {
            select.dispatchEvent(new Event("change", {bubbles: true}));
        }

        function choose(option) {
            if (select.disabled) return;
            if (multiple) {
                option.selected = true;
            } else {
                select.value = option.value;
            }
            input.value = "";
            renderChips();
            notify();
            if (multiple) {
                update();
            } else {
                close();
            }
        }

        function remove(option) {
            if (select.disabled) return;
            if (multiple) {
                option.selected = false;
            } else {
                select.value = "";
            }
            renderChips();
            notify();
            input.focus();
        }

        function renderChips() {
            chips.textContent = "";
            const chosen = people().filter(function (o) { return o.selected; });
            if (!chosen.length && !multiple) {
                const none = make("li", "user-picker-empty");
                none.textContent = blankOption ? blankOption.text : "Nobody selected";
                chips.appendChild(none);
            }
            chosen.forEach(function (option) {
                const chip = make("li", "user-tag user-tag--custom user-picker-chip");
                applyColours(chip, option);
                const name = make("span");
                name.textContent = option.text;
                chip.appendChild(name);
                if (multiple || blankOption) {
                    const button = make("button", "user-picker-remove");
                    button.type = "button";
                    button.textContent = "×";
                    button.setAttribute("aria-label", "Remove " + option.text);
                    button.addEventListener("click", function () { remove(option); });
                    chip.appendChild(button);
                }
                chips.appendChild(chip);
            });
            chips.hidden = multiple && !chosen.length;
        }

        function highlight() {
            Array.from(list.children).forEach(function (item, index) {
                const isActive = index === active;
                item.classList.toggle("is-active", isActive);
                if (item.getAttribute("role") === "option") {
                    item.setAttribute("aria-selected", isActive ? "true" : "false");
                }
            });
            if (active >= 0) {
                input.setAttribute("aria-activedescendant", listId + "-" + active);
            } else {
                input.removeAttribute("aria-activedescendant");
            }
        }

        function update() {
            const query = input.value.trim();
            results = people().filter(function (o) {
                return !o.selected && (!query || matches(o.text, query));
            });
            list.textContent = "";
            results.slice(0, MAX_RESULTS).forEach(function (option, index) {
                const item = make("li", "user-picker-option");
                item.id = listId + "-" + index;
                item.setAttribute("role", "option");
                const swatch = make("span", "user-picker-swatch");
                applyColours(swatch, option);
                const name = make("span");
                name.textContent = option.text;
                item.appendChild(swatch);
                item.appendChild(name);
                // mousedown keeps focus in the input, so blur does not close first.
                item.addEventListener("mousedown", function (event) {
                    event.preventDefault();
                    choose(option);
                });
                list.appendChild(item);
            });
            if (!results.length) {
                const none = make("li", "user-picker-note");
                none.textContent = query ? "No matching people" : "Everyone is already selected";
                list.appendChild(none);
            } else if (results.length > MAX_RESULTS) {
                const more = make("li", "user-picker-note");
                more.textContent = "Keep typing to narrow " + (results.length - MAX_RESULTS) + " more";
                list.appendChild(more);
            }
            results = results.slice(0, MAX_RESULTS);
            active = results.length ? 0 : -1;
            list.hidden = false;
            input.setAttribute("aria-expanded", "true");
            highlight();
        }

        function close() {
            list.hidden = true;
            active = -1;
            input.setAttribute("aria-expanded", "false");
            input.removeAttribute("aria-activedescendant");
        }

        input.addEventListener("input", update);
        input.addEventListener("focus", update);
        input.addEventListener("blur", close);
        input.addEventListener("keydown", function (event) {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                event.preventDefault();
                if (list.hidden) {
                    update();
                    return;
                }
                if (!results.length) return;
                const step = event.key === "ArrowDown" ? 1 : -1;
                active = (active + step + results.length) % results.length;
                highlight();
            } else if (event.key === "Enter") {
                if (!list.hidden && active >= 0) {
                    event.preventDefault();
                    choose(results[active]);
                }
            } else if (event.key === "Escape") {
                if (!list.hidden) {
                    event.preventDefault();
                    close();
                }
            } else if (event.key === "Backspace" && multiple && input.value === "") {
                const chosen = people().filter(function (o) { return o.selected; });
                if (chosen.length) remove(chosen[chosen.length - 1]);
            }
        });

        // Follow changes made by other scripts: value set in code, form reset,
        // or the select being enabled/disabled.
        select.addEventListener("change", renderChips);
        if (select.form) {
            select.form.addEventListener("reset", function () { setTimeout(renderChips, 0); });
        }
        function syncDisabled() {
            input.disabled = select.disabled;
            wrapper.classList.toggle("is-disabled", select.disabled);
        }
        if (typeof MutationObserver === "function") {
            new MutationObserver(syncDisabled).observe(select, {attributes: true, attributeFilter: ["disabled"]});
        }
        syncDisabled();

        renderChips();
    }

    function init(root) {
        (root || document).querySelectorAll("select[data-user-picker]").forEach(enhance);
    }

    window.FlareUserPicker = {init: init, matches: matches};

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () { init(); });
    } else {
        init();
    }
})();
