(() => {
    "use strict";

    const call = (method, args = {}) => frappe.call({method, args}).then((response) => response.message || {});
    const LABEL = __("Checkin");
    const TOOLTIP = __("Open web attendance");
    let configPromise = null;

    function getConfig() {
        if (!configPromise) {
            configPromise = call("qorg.qorg.design_system.api.get_available_languages").catch((error) => {
                configPromise = null;
                throw error;
            });
        }
        return configPromise;
    }

    function openAttendance() {
        const tab = window.open("/mobile-attendance", "_blank", "noopener,noreferrer");
        if (tab) tab.opener = null;
    }

    async function register() {
        const data = await getConfig();
        if (!data.show_checkin_action) {
            window.qorgActionRail?.unregister("checkin");
            return;
        }
        window.qorgActionRail?.register({
            id: "checkin",
            label: LABEL,
            tooltip: TOOLTIP,
            icon: "checkin",
            variant: "checkin",
            order: 30,
            onClick: openAttendance,
        });
    }

    function start() {
        if (window.qorgActionRail) void register();
        else window.addEventListener("qorg-action-rail-ready", register, {once: true});
    }

    frappe.router?.on?.("change", () => requestAnimationFrame(start));
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, {once: true});
    else start();
})();
