(() => {
    "use strict";
    const ROOT_CLASS = "experience-webform-steps";
    let initializedFor = null;

    const visible = (el) => el && el.getClientRects().length > 0;
    const webFormRoot = () => document.querySelector(".web-form-container, .web-form-wrapper, main .web-form");
    const sections = (root) => [...root.querySelectorAll(".form-section, .section-break, [data-fieldtype='Section Break']")]
        .filter((section) => visible(section) && section.querySelector(".form-control, input, select, textarea"));

    function validateSection(section) {
        const invalid = [...section.querySelectorAll("input,select,textarea")].find((field) => {
            if (!visible(field) || field.disabled) return false;
            if (field.required && !field.value) return true;
            return typeof field.checkValidity === "function" && !field.checkValidity();
        });
        if (!invalid) return true;
        invalid.reportValidity?.();
        invalid.focus();
        return false;
    }

    function init() {
        const root = webFormRoot();
        if (!root || root.querySelector(`.${ROOT_CLASS}`)) return;
        const steps = sections(root);
        if (steps.length < 3) return;
        const identity = location.pathname;
        if (initializedFor === identity) return;
        initializedFor = identity;
        let current = 0;
        const nativeSubmit = root.querySelector("button[type='submit'], .btn-primary[type='button'], .submit-btn");
        const nav = document.createElement("nav");
        nav.className = ROOT_CLASS;
        nav.setAttribute("aria-label", __("Form progress"));
        const progress = document.createElement("ol");
        const controls = document.createElement("div");
        controls.className = "experience-webform-steps__controls";
        const back = document.createElement("button"); back.type = "button"; back.className = "btn btn-default"; back.textContent = __("Back");
        const next = document.createElement("button"); next.type = "button"; next.className = "btn btn-primary";
        controls.append(back, next); nav.append(progress, controls); root.prepend(nav);

        function title(section, index) {
            return section.querySelector(".section-head, .section-title, h2, h3, h4")?.textContent?.trim() || `${__("Step")} ${index + 1}`;
        }
        function render() {
            steps.forEach((section, index) => {
                section.hidden = index !== current;
                section.setAttribute("aria-hidden", index === current ? "false" : "true");
            });
            progress.innerHTML = steps.map((section, index) => `<li data-state="${index < current ? "complete" : index === current ? "current" : "upcoming"}" ${index === current ? 'aria-current="step"' : ""}><span>${index + 1}</span><small>${frappe.utils.escape_html(title(section, index))}</small></li>`).join("");
            back.hidden = current === 0;
            next.textContent = current === steps.length - 1 ? __("Submit") : __("Next");
            nativeSubmit?.classList.toggle("experience-step-native-submit", true);
            steps[current].scrollIntoView({behavior: "smooth", block: "start"});
        }
        back.addEventListener("click", () => { if (current > 0) { current -= 1; render(); } });
        next.addEventListener("click", () => {
            if (!validateSection(steps[current])) return;
            if (current < steps.length - 1) { current += 1; render(); return; }
            nativeSubmit?.click();
        });
        render();
    }

    frappe.ready(init);
    frappe.after_ajax?.(init);
    new MutationObserver(() => requestAnimationFrame(init)).observe(document.documentElement, {childList: true, subtree: true});
})();
