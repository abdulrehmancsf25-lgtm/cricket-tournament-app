/* Client-side input guards for Cricket Hub data-entry forms.
 *
 * - integer-only-input: allows digits 0-9 only (blocks 'e', 'E', '+', '-', '.', letters).
 * - decimal-only-input: allows digits, '.', and '-' only (blocks 'e', 'E', '+', letters).
 * - phone-input: allows digits, '+', '-', '(', ')', and spaces only (blocks letters).
 * - standard type="number": blocks 'e', 'E', '+', and letters.
 */
(function () {
    "use strict";

    var NAV_KEYS = new Set([
        "Backspace", "Delete", "Tab", "Escape", "Enter",
        "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown",
        "Home", "End"
    ]);

    function hasClass(el, cls) {
        return !!(el && el.tagName === "INPUT" && el.classList && el.classList.contains(cls));
    }

    function isIntegerOnly(el) {
        return hasClass(el, "integer-only-input");
    }

    function isDecimalOnly(el) {
        return hasClass(el, "decimal-only-input");
    }

    function isPhoneInput(el) {
        return hasClass(el, "phone-input");
    }

    function isNumberInput(el) {
        return !!(el && el.tagName === "INPUT" && el.type === "number");
    }

    document.addEventListener("keydown", function (e) {
        var el = e.target;
        if (!el || el.tagName !== "INPUT") {
            return;
        }
        if (e.ctrlKey || e.metaKey || e.altKey || NAV_KEYS.has(e.key)) {
            return;
        }
        if (e.key.length > 1) {
            return;
        }

        if (isIntegerOnly(el)) {
            if (!/^[0-9]$/.test(e.key)) {
                e.preventDefault();
            }
            return;
        }

        if (isDecimalOnly(el)) {
            if (!/^[0-9.\-]$/.test(e.key)) {
                e.preventDefault();
            }
            return;
        }

        if (isPhoneInput(el)) {
            if (!/^[0-9+\-\s()]$/.test(e.key)) {
                e.preventDefault();
            }
            return;
        }

        if (isNumberInput(el)) {
            if (!/^[0-9.\-]$/.test(e.key)) {
                e.preventDefault();
            }
        }
    }, true);

    document.addEventListener("paste", function (e) {
        var el = e.target;
        if (!el || el.tagName !== "INPUT") {
            return;
        }
        var pasted = (e.clipboardData || window.clipboardData).getData("text") || "";
        var trimmed = pasted.trim();
        if (isIntegerOnly(el)) {
            if (!/^\d*$/.test(trimmed)) {
                e.preventDefault();
            }
        } else if (isDecimalOnly(el)) {
            if (!/^-?\d*\.?\d*$/.test(trimmed)) {
                e.preventDefault();
            }
        } else if (isPhoneInput(el)) {
            if (!/^[0-9+\-\s()]*$/.test(trimmed)) {
                e.preventDefault();
            }
        } else if (isNumberInput(el)) {
            if (!/^-?\d*\.?\d*$/.test(trimmed)) {
                e.preventDefault();
            }
        }
    }, true);
})();
