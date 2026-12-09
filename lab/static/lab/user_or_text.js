/*
 * "User or text" recording fields: say, as you type, whether the entry will
 * be saved as a linked person or kept as text. Mirrors matching_users() in
 * lab/forms/recordings.py: an exact login name wins; otherwise active people
 * whose full name or initials match, ignoring case and extra spaces.
 */
(function () {
    function normalise(text) {
        return String(text || "").trim().split(/\s+/).join(" ").toLowerCase();
    }

    function matchingPeople(text, people) {
        const wanted = normalise(text);
        if (!wanted) return [];
        const byUsername = people.filter(person => normalise(person.username) === wanted);
        if (byUsername.length) return byUsername;
        return people.filter(person => person.active && (
            normalise(person.name) === wanted || normalise(person.initials) === wanted
        ));
    }

    function describe(text, people) {
        if (!normalise(text)) return {state: "", message: ""};
        const found = matchingPeople(text, people);
        // Say how to avoid the link, for initials that are not meant as a FLARE user.
        const keepAsText = " To keep it as text, type it differently, e.g. “" + text.trim() + " (external)”.";
        if (found.length === 1) return {state: "linked", message: "Linked to " + found[0].name + "." + keepAsText};
        if (found.length > 1) return {state: "ambiguous", message: "Matches several people. Pick one from the list." + keepAsText};
        return {state: "text", message: "Not a FLARE user. Will be saved as text."};
    }

    const api = {matchingPeople, describe};
    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
        return;
    }

    function people(input) {
        const list = document.getElementById(input.getAttribute("list"));
        return list ? Array.from(list.options).map(option => ({
            username: option.value,
            name: option.dataset.name || option.value,
            initials: option.dataset.initials || "",
            active: option.dataset.active === "1",
        })) : [];
    }

    function statusFor(input) {
        let node = input.nextElementSibling;
        while (node && !node.hasAttribute("data-user-or-text-status")) node = node.nextElementSibling;
        return node;
    }

    function update(input) {
        const status = statusFor(input);
        if (!status) return;
        const {state, message} = describe(input.value, people(input));
        status.textContent = message;
        status.dataset.state = state;
    }

    document.addEventListener("input", event => {
        if (event.target.matches && event.target.matches("[data-user-or-text]")) update(event.target);
    });
    function start() {
        document.querySelectorAll("[data-user-or-text]").forEach(update);
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
})();
