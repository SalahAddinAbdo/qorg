(() => {
    const root = document.querySelector("#qorg-attendance");
    if (!root) return;
    const find = (selector) => root.querySelector(selector);
    let busy = false;
    let permissionState = "unknown";
    let serverOffsetMs = 0;
    let cooldownEndsAtMs = 0;
    let dashboardData = null;
    let persistentStatus = null;
    let loadPromise = null;
    let loadGeneration = 0;
    const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[character]);
    function waitForFrappeApi(timeoutMs = 10000) {
        if (typeof window.frappe?.call === "function") return Promise.resolve();
        return new Promise((resolve, reject) => {
            const startedAt = Date.now();
            const timer = window.setInterval(() => {
                if (typeof window.frappe?.call === "function") {
                    window.clearInterval(timer);
                    resolve();
                } else if (Date.now() - startedAt >= timeoutMs) {
                    window.clearInterval(timer);
                    reject(new Error(__("The application API did not finish loading. Reload the page and try again.")));
                }
            }, 50);
        });
    }

    async function call(method, args = {}, type = "GET") {
        await waitForFrappeApi();
        const response = await window.frappe.call({ method, args, type });
        return response.message;
    }

    function browserFamily() {
        const agent = navigator.userAgent;
        if (/Edg\//.test(agent)) return "edge";
        if (/Firefox\//.test(agent)) return "firefox";
        if (/CriOS\//.test(agent)) return "chrome-ios";
        if (/Chrome\//.test(agent)) return /Android/.test(agent) ? "chrome-android" : "chrome";
        if (/Safari\//.test(agent) && /Mobile\//.test(agent)) return "safari-ios";
        if (/Safari\//.test(agent)) return "safari-macos";
        return /Android/.test(agent) ? "android" : "other";
    }

    function browserInstructions() {
        const origin = escapeHtml(window.location.host);
        const instructions = {
            "safari-ios": [
                __("Open Settings → Privacy & Security → Location Services and turn Location Services on."),
                __("In Location Services, open Safari Websites and choose While Using the App with Precise Location enabled."),
                __("Return to Safari, reload {0}, then select Try location again.", [origin]),
            ],
            "chrome-ios": [
                __("Open Settings → Privacy & Security → Location Services and turn Location Services on."),
                __("Open Chrome in the Location Services list and choose While Using the App with Precise Location enabled."),
                __("Return to Chrome, reload {0}, then select Try location again.", [origin]),
            ],
            "safari-macos": [
                __("In Safari, open Safari → Settings → Websites → Location and set {0} to Allow.", [origin]),
                __("If Safari is not listed or location still fails, open System Settings → Privacy & Security → Location Services and enable Safari."),
                __("Reload this page, then select Try location again."),
            ],
            chrome: [
                __("Select the site controls icon beside the address bar → Site settings → Location → Allow."),
                __("Reload {0}, then select Try location again.", [origin]),
                __("If Location is unavailable, enable location access for the browser in the operating-system Privacy settings."),
            ],
            edge: [
                __("Select the site controls icon beside the address bar → Permissions for this site → Location → Allow."),
                __("Reload {0}, then select Try location again.", [origin]),
                __("If Location is unavailable, enable location access for Microsoft Edge in the operating-system Privacy settings."),
            ],
            firefox: [
                __("Select the padlock beside the address bar and clear the blocked Location permission, or open Page Info → Permissions → Access Your Location → Allow."),
                __("Reload {0}, then select Try location again.", [origin]),
                __("If no prompt appears, enable location access for Firefox in the operating-system Privacy settings."),
            ],
            "chrome-android": [
                __("Select the site controls icon beside the address bar → Permissions → Location → Allow."),
                __("Open Android Settings → Location and turn Use location on. Also allow Location for Chrome in Settings → Apps → Chrome → Permissions."),
                __("Return to Chrome, reload {0}, then select Try location again.", [origin]),
            ],
            android: [
                __("Open the browser site permissions and set Location to Allow."),
                __("Open Android Settings → Location and turn Use location on, then allow Location for this browser under App permissions."),
                __("Reload {0}, then select Try location again.", [origin]),
            ],
            other: [
                __("Open this site's permissions from the address bar and set Location to Allow."),
                __("Enable Location Services for the browser in the device privacy settings."),
                __("Reload {0}, then select Try location again.", [origin]),
            ],
        };
        return instructions[browserFamily()] || instructions.other;
    }

    function showLocationHelp(kind, detail = "") {
        const panel = find("[data-location-help]");
        const title = find("[data-location-title]");
        const summary = find("[data-location-summary]");
        const steps = find("[data-location-steps]");
        const secure = window.isSecureContext;
        const messages = {
            denied: __("Location access is blocked"),
            unavailable: __("The device could not determine a location"),
            timeout: __("Location request timed out"),
            insecure: __("A secure HTTPS connection is required"),
            unsupported: __("This browser does not provide geolocation"),
            prompt: __("Location permission is required"),
        };
        title.textContent = messages[kind] || messages.prompt;
        summary.textContent = detail || (secure
            ? __("Attendance cannot be recorded until the browser can provide an accurate location.")
            : __("Open the secure HTTPS version of this page. Browsers block location access on non-secure pages."));
        steps.innerHTML = browserInstructions().map((step) => `<li>${escapeHtml(step)}</li>`).join("");
        panel.hidden = false;
        panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function hideLocationHelp() {
        find("[data-location-help]").hidden = true;
    }

    async function inspectPermission() {
        if (!window.isSecureContext) {
            permissionState = "insecure";
            showLocationHelp("insecure");
            return;
        }
        if (!navigator.geolocation) {
            permissionState = "unsupported";
            showLocationHelp("unsupported");
            return;
        }
        if (!navigator.permissions?.query) return;
        try {
            const status = await navigator.permissions.query({ name: "geolocation" });
            permissionState = status.state;
            status.addEventListener("change", () => {
                permissionState = status.state;
                if (status.state === "granted") hideLocationHelp();
                if (status.state === "denied") showLocationHelp("denied");
            });
            if (status.state === "denied") showLocationHelp("denied");
        } catch (_) {
            // Safari versions that do not expose geolocation through Permissions API
            // still show the native prompt when getCurrentPosition is called by a click.
        }
    }

    function restrictedByPermission() {
        return ["denied", "insecure", "unsupported"].includes(permissionState);
    }
    function showStatus(title, message, kind = "warning", persistent = true) {
        const status = find("[data-status]");
        persistentStatus = persistent ? { title, message, kind } : null;
        status.hidden = false;
        status.className = `qa-status qa-status-${kind}`;
        status.innerHTML = title
            ? `<strong>${escapeHtml(title)}</strong>${message ? `<br>${escapeHtml(message)}` : ""}`
            : escapeHtml(message || "");
    }
    function clearStatus(force = false) {
        if (persistentStatus && !force) return;
        persistentStatus = null;
        const status = find("[data-status]");
        status.hidden = true;
        status.textContent = "";
        status.className = "qa-status";
    }


    function updateLiveState() {
        if (!dashboardData) return;
        const now = Date.now() + serverOffsetMs;
        const remaining = Math.max(0, Math.ceil((cooldownEndsAtMs - now) / 1000));
        find("[data-clock]").textContent = new Date(now).toLocaleTimeString([], {
            hour: "2-digit", minute: "2-digit", second: "2-digit",
        });
        const button = find("[data-submit]");
        const isOut = dashboardData.next_log_type === "OUT";
        button.classList.toggle("qa-check-out", isOut);
        button.classList.toggle("qa-check-in", !isOut);
        const readiness = dashboardData.readiness || { allowed: true };
        if (!readiness.allowed) {
            button.textContent = readiness.title || __("Attendance unavailable");
            button.disabled = true;
            hideLocationHelp();
            showStatus(readiness.title || __("Attendance unavailable"), readiness.message || "", "warning", true);
        } else {
            button.textContent = remaining
                ? (isOut ? __("Check out in {0}s", [remaining]) : __("Check in in {0}s", [remaining]))
                : (isOut ? __("Check out") : __("Check in"));
            button.disabled = busy || remaining > 0 || restrictedByPermission();
            if (remaining) showStatus("", __("Please wait {0} seconds.", [remaining]), "info", false);
            else clearStatus();
        }
        if (!remaining && dashboardData.remaining_cooldown_seconds) dashboardData.remaining_cooldown_seconds = 0;
    }

    function render(data) {
        dashboardData = data;
        persistentStatus = null;
        find("[data-load-retry]").hidden = true;
        serverOffsetMs = Number(data.server_epoch_ms || Date.now()) - Date.now();
        cooldownEndsAtMs = Number(data.server_epoch_ms || Date.now()) + (Number(data.remaining_cooldown_seconds) || 0) * 1000;
        const employee = data.employee;
        const logs = data.logs || [];
        const last = logs[0];
        find("[data-name]").textContent = employee.employee_name || employee.name;
        find("[data-role]").textContent = employee.designation || __("No designation");
        find("[data-department]").textContent = employee.department || "—";
        find("[data-branch]").textContent = employee.branch || "—";
        find("[data-shift]").textContent = employee.default_shift || (last && last.shift) || "—";
        find("[data-current-status]").textContent = data.next_log_type === "OUT" ? __("Checked in") : __("Checked out");
        find("[data-next-action]").textContent = data.next_log_type === "OUT" ? __("Check out") : __("Check in");
        find("[data-last-activity]").textContent = last ? frappe.datetime.str_to_user(last.time) : __("No activity today");
        find("[data-location]").textContent = (last && last.qorg_attendance_location) || __("Verified when submitting");
        const avatarFallback = find("[data-avatar-fallback]");
        const avatarImage = find("[data-avatar-image]");
        avatarFallback.textContent = (employee.employee_name || "A").trim().charAt(0).toUpperCase();
        avatarImage.hidden = true;
        avatarFallback.hidden = false;
        avatarImage.removeAttribute("src");
        if (employee.image) {
            avatarImage.onload = () => {
                avatarImage.hidden = false;
                avatarFallback.hidden = true;
            };
            avatarImage.onerror = () => {
                avatarImage.hidden = true;
                avatarFallback.hidden = false;
                avatarImage.removeAttribute("src");
            };
            avatarImage.src = employee.image;
        }
        find("[data-count]").textContent = logs.length;
        find("[data-logs]").innerHTML = logs.length
            ? logs.map((log) => `<article class="qa-log"><strong class="qa-badge">${escapeHtml(log.log_type || "")}</strong><span>${escapeHtml(log.qorg_attendance_location || log.shift || __("Attendance"))}</span><time>${escapeHtml(frappe.datetime.str_to_user(log.time))}</time></article>`).join("")
            : `<p class="qa-empty">${__("No attendance activity yet.")}</p>`;
        updateLiveState();
        root.setAttribute("aria-busy", "false");
    }

    async function load({ force = false, silent = false } = {}) {
        if (loadPromise && !force) return loadPromise;
        const generation = ++loadGeneration;
        if (!silent) root.setAttribute("aria-busy", "true");
        const request = call("qorg.qorg.attendance.api.dashboard")
            .then((data) => {
                if (generation === loadGeneration) render(data);
                return data;
            })
            .catch((error) => {
                if (generation !== loadGeneration || silent) return null;
                hideLocationHelp();
                showStatus(__("Attendance data could not be loaded"), error?.message || __("Check the connection and try again."), "error", true);
                find("[data-load-retry]").hidden = false;
                root.setAttribute("aria-busy", "false");
                return null;
            })
            .finally(() => {
                if (loadPromise === request) loadPromise = null;
            });
        loadPromise = request;
        return request;
    }

    function position() {
        return new Promise((resolve, reject) => {
            if (!window.isSecureContext) return reject({ code: "INSECURE" });
            if (!navigator.geolocation) return reject({ code: "UNSUPPORTED" });
            navigator.geolocation.getCurrentPosition(resolve, reject, {
                enableHighAccuracy: true,
                timeout: 15000,
                maximumAge: 15000,
            });
        });
    }

    function explainLocationError(error) {
        if (error?.code === "INSECURE") return showLocationHelp("insecure");
        if (error?.code === "UNSUPPORTED") return showLocationHelp("unsupported");
        if (error?.code === error?.PERMISSION_DENIED || error?.code === 1) {
            permissionState = "denied";
            return showLocationHelp("denied", __("The browser denied this site's location request. Change the site permission, then retry."));
        }
        if (error?.code === error?.POSITION_UNAVAILABLE || error?.code === 2) {
            return showLocationHelp("unavailable", __("Move to an area with a clearer GPS, Wi-Fi, or mobile signal, confirm device Location Services are on, then retry."));
        }
        if (error?.code === error?.TIMEOUT || error?.code === 3) {
            return showLocationHelp("timeout", __("Keep Location Services on, move near a window or outdoors if possible, and retry."));
        }
        showLocationHelp("prompt", error?.message || "");
    }


    function confirmCheckOut() {
        if (dashboardData?.next_log_type !== "OUT") return Promise.resolve(true);
        return new Promise((resolve) => {
            const message = __("Do you want to record your check-out now?");
            if (typeof window.frappe?.confirm === "function") {
                window.frappe.confirm(message, () => resolve(true), () => resolve(false));
                return;
            }
            resolve(window.confirm(message));
        });
    }
    function applySuccessfulSubmission(result) {
        if (!dashboardData || !result?.checkin) return;
        const recorded = result.checkin;
        const logs = [recorded, ...(dashboardData.logs || []).filter((row) => row.name !== recorded.name)].slice(0, 20);
        dashboardData = {
            ...dashboardData,
            logs,
            next_log_type: recorded.log_type === "IN" ? "OUT" : "IN",
            remaining_cooldown_seconds: Number(result.cooldown_seconds) || 0,
            server_epoch_ms: Date.now() + serverOffsetMs,
        };
        render(dashboardData);
        showStatus("", recorded.log_type === "OUT" ? __("Check-out recorded successfully.") : __("Check-in recorded successfully."), "info", false);
    }
    async function submit() {
        if (busy || dashboardData?.readiness?.allowed === false) return;
        if (!(await confirmCheckOut())) return;
        busy = true;
        const button = find("[data-submit]");
        button.disabled = true;
        clearStatus(true);
        showStatus("", __("Requesting accurate location…"), "info", false);
        try {
            const coordinates = await position();
            permissionState = "granted";
            hideLocationHelp();
            showStatus("", __("Verifying location…"), "info", false);
            const requestId = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
            const result = await call("qorg.qorg.attendance.api.submit", {
                latitude: coordinates.coords.latitude,
                longitude: coordinates.coords.longitude,
                accuracy: coordinates.coords.accuracy,
                client_request_id: requestId,
                client_platform: navigator.userAgent,
            }, "POST");
            if (result?.ok === false) {
                hideLocationHelp();
                showStatus(result.error?.title || __("Attendance unavailable"), result.error?.message || __("Attendance could not be recorded."), "warning", true);
                button.disabled = restrictedByPermission();
                return;
            }
            applySuccessfulSubmission(result);
            void load({ force: true, silent: true });
        } catch (error) {
            const browserLocationError = typeof error?.code === "number" || ["INSECURE", "UNSUPPORTED"].includes(error?.code);
            if (browserLocationError) {
                explainLocationError(error);
                showStatus(__("Location could not be obtained"), error?.message || __("Follow the location instructions and try again."), "warning", true);
            } else {
                hideLocationHelp();
                showStatus(__("Attendance could not be recorded"), error?.message || __("Try again. If the problem continues, contact your administrator."), "error", true);
            }
            button.disabled = restrictedByPermission();
        } finally {
            busy = false;
            updateLiveState();
        }
    }

    find("[data-submit]").addEventListener("click", submit);
    find("[data-load-retry]").addEventListener("click", load);
    find("[data-location-retry]").addEventListener("click", async () => {
        permissionState = "unknown";
        await inspectPermission();
        await submit();
    });
    find("[data-location-dismiss]").addEventListener("click", hideLocationHelp);
    setInterval(updateLiveState, 1000);
    document.addEventListener("visibilitychange", () => {
        if (!document.hidden && dashboardData) load();
    });
    window.addEventListener("pageshow", (event) => {
        if (event.persisted && dashboardData) load();
    });
    window.addEventListener("online", () => load());
    // Dashboard data must never wait for the Permissions API. Some browsers
    // leave geolocation permission inspection pending until user interaction.
    void load();
    void inspectPermission();
})();
