/*
 * User access form: Lab Managers and Administrators always have every optional
 * permission, so their boxes are shown ticked and locked. When the role changes
 * to one without them, the boxes unlock and return to the account's stored value.
 */
(function () {
    "use strict";

    const ROLES_WITH_ALL_PERMISSIONS = ["lab_manager", "administrator"];

    function sync(form) {
        const role = form.querySelector('select[name="role"]');
        if (!role) return;
        const locked = ROLES_WITH_ALL_PERMISSIONS.indexOf(role.value) !== -1;
        form.querySelectorAll("input[data-implied-permission]").forEach(function (box) {
            if (locked) {
                if (!box.disabled) box.dataset.stored = box.checked ? "true" : "false";
                box.checked = true;
                box.disabled = true;
            } else if (box.disabled) {
                box.disabled = false;
                box.checked = box.dataset.stored === "true";
            }
        });
    }

    function init(root) {
        (root || document).querySelectorAll("form.user-access-form").forEach(function (form) {
            const role = form.querySelector('select[name="role"]');
            if (!role) return;
            role.addEventListener("change", function () { sync(form); });
            sync(form);
        });
    }

    window.FlareUserAccess = {init: init, sync: sync};

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () { init(); });
    } else {
        init();
    }
})();
