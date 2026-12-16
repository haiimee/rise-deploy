/* Live, accessible inline validation for the registration and user forms.
 *
 * Server-side validation remains the source of truth. This script only gives
 * people immediate feedback while they type instead of waiting for a round
 * trip. It never blocks a field the user has not touched yet, so a fresh form
 * stays quiet until the first keystroke.
 */
(function () {
    "use strict";

    var EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    // Same character set as Django's UnicodeUsernameValidator.
    var USERNAME_RE = /^[\w.@+-]+$/;
    var EYE = '<svg class="icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
    var EYE_OFF = '<svg class="icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

    // A short list of the most common passwords. Django's server-side
    // CommonPasswordValidator uses a much larger list; this is only a hint.
    var COMMON_PASSWORDS = [
        "123456", "12345678", "123456789", "1234567890", "111111", "000000",
        "123123", "abc123", "password", "password1", "password123", "passw0rd",
        "qwerty", "qwerty123", "qwertyuiop", "letmein", "welcome", "welcome1",
        "admin", "admin123", "iloveyou", "monkey", "dragon", "football",
        "baseball", "sunshine", "princess", "superman", "trustno1", "master",
        "shadow", "michael", "jennifer", "jordan", "harley", "ranger",
        "hunter", "buster", "soccer", "batman", "computer", "whatever",
        "freedom", "hello", "charlie", "donald", "flower", "starwars"
    ];

    function hasCommonPassword(value) {
        return COMMON_PASSWORDS.indexOf(value.toLowerCase()) !== -1;
    }

    function ruleNumber(rules, name) {
        for (var i = 0; i < rules.length; i++) {
            var parts = rules[i].split(":");
            if (parts[0] === name) {
                return parseInt(parts[1], 10) || 0;
            }
        }
        return 0;
    }

    function feedbackFor(control) {
        var id = control.getAttribute("data-feedback");
        return id ? document.getElementById(id) : null;
    }

    function setState(control, state, message) {
        var field = control.closest("[data-live-field]");
        if (!field) {
            return;
        }
        field.classList.toggle("is-invalid", state === "invalid");
        field.classList.toggle("is-valid", state === "valid");
        control.setAttribute("aria-invalid", state === "invalid" ? "true" : "false");

        var feedback = feedbackFor(control);
        if (feedback) {
            feedback.textContent = state === "invalid" ? message : "";
        }
    }

    function userTokens(form) {
        var tokens = [];
        ["first_name", "middle_name", "last_name", "email"].forEach(function (name) {
            var input = form.querySelector('[name="' + name + '"]');
            if (!input) {
                return;
            }
            var value = (input.value || "").toLowerCase().trim();
            if (!value) {
                return;
            }
            tokens.push(value);
            if (name === "email" && value.indexOf("@") !== -1) {
                tokens.push(value.split("@")[0]);
            }
        });
        return tokens;
    }

    function passwordMentionsUserInfo(password, form) {
        var lower = password.toLowerCase();
        return userTokens(form).some(function (token) {
            return token.length >= 3 && lower.indexOf(token) !== -1;
        });
    }

    function passwordProblem(password, form) {
        if (password.length < 8) {
            return "Use at least 8 characters.";
        }
        if (/^\d+$/.test(password)) {
            return "Avoid passwords made only of numbers.";
        }
        if (hasCommonPassword(password)) {
            return "This password is too common. Choose something less predictable.";
        }
        if (passwordMentionsUserInfo(password, form)) {
            return "Avoid using your name or email address in your password.";
        }
        return "";
    }

    function updateChecklist(password, form, listId) {
        var list = document.getElementById(listId || "password-rules");
        if (!list) {
            return;
        }
        var checks = {
            length: password.length >= 8,
            numeric: password.length > 0 && !/^\d+$/.test(password),
            common: password.length > 0 && !hasCommonPassword(password),
            similar: password.length > 0 && !passwordMentionsUserInfo(password, form)
        };
        Array.prototype.forEach.call(list.querySelectorAll("[data-rule]"), function (item) {
            var ok = checks[item.getAttribute("data-rule")] === true;
            item.classList.toggle("is-ok", ok);
            item.classList.toggle("is-bad", !ok && password.length > 0);
        });
    }

    function validate(control, force) {
        var rules = (control.getAttribute("data-rules") || "").trim().split(/\s+/);
        if (!rules[0]) {
            return true;
        }
        var interacted = control.getAttribute("data-touched") === "1";
        var value = control.value;
        if (!force && !interacted && value === "") {
            return true;
        }

        var message = "";
        if (value === "") {
            if (rules.indexOf("required") !== -1) {
                message = control.getAttribute("data-required-message") || "This field is required.";
            }
        } else if (rules.indexOf("email") !== -1 && !EMAIL_RE.test(value)) {
            message = "Enter a valid email address, like name@example.com.";
        } else if (rules.indexOf("username") !== -1 && !USERNAME_RE.test(value)) {
            message = "Use only letters, numbers, and @/./+/-/_ characters.";
        } else {
            var min = ruleNumber(rules, "min");
            if (min && value.length < min) {
                message = "Use at least " + min + " characters.";
            } else if (rules.indexOf("password") !== -1) {
                message = passwordProblem(value, control.form);
            } else if (rules.indexOf("confirm") !== -1) {
                var match = document.getElementById(control.getAttribute("data-match") || "");
                if (match && match.value !== value) {
                    message = "Passwords do not match.";
                }
            }
        }

        if (message) {
            setState(control, "invalid", message);
            return false;
        }
        setState(control, value !== "" ? "valid" : "", "");
        return true;
    }

    function formPassword(form) {
        return form.querySelector('input[data-checklist]');
    }

    function syncPasswords(form, source) {
        var password = formPassword(form);
        if (!password) {
            return;
        }
        updateChecklist(password.value, form, password.getAttribute("data-checklist"));

        if (source && source !== password && password.getAttribute("data-touched") !== "1") {
            return;
        }
        if (password.getAttribute("data-touched") === "1") {
            validate(password, false);
        }
        var confirm = form.querySelector('input[data-rules~="confirm"]');
        if (confirm && confirm.getAttribute("data-touched") === "1") {
            validate(confirm, false);
        }
    }

    function initToggles(form) {
        Array.prototype.forEach.call(form.querySelectorAll(".password-toggle"), function (button) {
            button.addEventListener("click", function () {
                var inputs = (button.getAttribute("data-target") || "").split(",").map(function (id) {
                    return document.getElementById(id.trim());
                }).filter(Boolean);
                if (!inputs.length) {
                    return;
                }
                var show = inputs[0].type === "password";
                inputs.forEach(function (input) {
                    input.type = show ? "text" : "password";
                });
                button.innerHTML = show ? EYE_OFF : EYE;
                var label = show
                    ? button.getAttribute("data-label-hide") || "Hide password"
                    : button.getAttribute("data-label-show") || "Show password";
                button.setAttribute("aria-label", label);
                button.setAttribute("aria-pressed", show ? "true" : "false");
            });
        });
    }

    function initForm(form) {
        form.setAttribute("novalidate", "novalidate");
        var controls = form.querySelectorAll("[data-rules]");

        Array.prototype.forEach.call(controls, function (control) {
            var isChoice = control.tagName === "SELECT" || control.type === "checkbox" || control.type === "radio";
            control.addEventListener(isChoice ? "change" : "input", function () {
                control.setAttribute("data-touched", "1");
                validate(control, false);
                if (control.type === "password") {
                    syncPasswords(form, control);
                } else if (formPassword(form)) {
                    updateChecklist(formPassword(form).value, form, formPassword(form).getAttribute("data-checklist"));
                }
            });
            control.addEventListener("blur", function () {
                if (control.value === "") {
                    return;
                }
                control.setAttribute("data-touched", "1");
                validate(control, false);
            });
        });

        form.addEventListener("submit", function (event) {
            var firstInvalid = null;
            Array.prototype.forEach.call(controls, function (control) {
                control.setAttribute("data-touched", "1");
                if (!validate(control, true) && !firstInvalid) {
                    firstInvalid = control;
                }
            });

            if (firstInvalid) {
                event.preventDefault();
                firstInvalid.focus({ preventScroll: true });
                if (firstInvalid.scrollIntoView) {
                    firstInvalid.scrollIntoView({ block: "center", behavior: "smooth" });
                }
                return;
            }

            var label = form.getAttribute("data-loading-label");
            if (label && window.riseShowLoading) {
                window.riseShowLoading(label);
            }
            form.setAttribute("aria-busy", "true");
            Array.prototype.forEach.call(form.querySelectorAll('button[type="submit"], input[type="submit"]'), function (button) {
                button.classList.add("is-loading");
                button.disabled = true;
            });
        });
    }

    function init() {
        Array.prototype.forEach.call(document.querySelectorAll("form[data-live-form]"), function (form) {
            initToggles(form);
            initForm(form);
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
