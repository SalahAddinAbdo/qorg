(() => {
    "use strict";
    const root = document.documentElement;
    // Standalone print is a document, not a themed application surface.
    // Its own Print Settings, Letter Head and Print Format control appearance.
    if (window.location.pathname.replace(/\/+$/, "") === "/printview") {
        root.dataset.qorgScope = "print";
        return;
    }
    const cacheKey = "qorg-ui-tokens-v1.2.2";

    function resolveScope() {
        const path = window.location.pathname.replace(/\/+$/, "") || "/";
        return path === "/app" || path.startsWith("/app/") ||
            path === "/desk" || path.startsWith("/desk/")
            ? "desk"
            : "web";
    }

    // qorg_ui_tokens.js is the first Q Org runtime file in both app_include_js
    // and web_include_js. Correct the scope synchronously before any cached
    // tokens, theme requests, widgets, or route callbacks can paint.
    root.dataset.qorgScope = resolveScope();
    if (root.dataset.qorgScope === "desk") {
        root.dataset.qorgThemeMode = "desk";
    }

    function apply(tokens = {}) {
        const map = {
            "--primary-color": tokens.primary_color,
            "--primary": tokens.primary_color,
            "--brand-color": tokens.primary_color,
            "--qorg-secondary-color": tokens.secondary_color,
            // Compatibility aliases for Frappe components that still read the
            // framework-wide variables. The modern visible Q Org fields remain
            // the only runtime source of truth; hidden legacy values are ignored.
            "--bg-color": "var(--qorg-page-bg)",
            "--fg-color": "var(--qorg-surface-bg)",
            "--card-bg": "var(--qorg-surface-bg)",
            "--control-bg": "var(--qorg-control-bg)",
            "--text-color": "var(--qorg-text)",
            "--text-muted": "var(--qorg-muted-text)",
            "--link-color": "var(--qorg-link, var(--primary-color))",
            "--border-color": "var(--qorg-border)",
            "--light-border-color": "var(--qorg-border)",
            "--border-radius": "var(--qorg-default-field-radius)",
            "--border-radius-lg": "var(--qorg-default-card-radius)",
            "--card-border-radius": "var(--qorg-default-card-radius)",
            "--font-size-xs": tokens.font_size_xs ? `${tokens.font_size_xs}px` : null,
            "--font-size-sm": tokens.font_size_sm ? `${tokens.font_size_sm}px` : null,
            "--font-size-base": tokens.font_size_base ? `${tokens.font_size_base}px` : null,
            "--font-size-lg": tokens.font_size_lg ? `${tokens.font_size_lg}px` : null,
            "--qorg-font-size-h5": tokens.font_size_h5 ? `${tokens.font_size_h5}px` : null,
            "--qorg-font-size-h6": tokens.font_size_h6 ? `${tokens.font_size_h6}px` : null,
            "--font-size-xl": tokens.font_size_h4 ? `${tokens.font_size_h4}px` : null,
            "--font-size-2xl": tokens.font_size_h3 ? `${tokens.font_size_h3}px` : null,
            "--font-size-3xl": tokens.font_size_h2 ? `${tokens.font_size_h2}px` : null,
            "--font-size-4xl": tokens.font_size_h1 ? `${tokens.font_size_h1}px` : null,
            "--font-size-6xl": tokens.font_size_display ? `${tokens.font_size_display}px` : null,
            "--qorg-font-family": tokens.font_family,
            "--font-stack": tokens.font_family,
            "--qorg-body-line-height": tokens.body_line_height,
            "--qorg-paragraph-line-height": tokens.paragraph_line_height,
            "--qorg-heading-line-height": tokens.heading_line_height,
            "--qorg-font-weight-regular": tokens.font_weights?.[0],
            "--qorg-font-weight-medium": tokens.font_weights?.[Math.min(1, (tokens.font_weights?.length || 1) - 1)],
            "--qorg-font-weight-semibold": tokens.font_weights?.[Math.min(2, (tokens.font_weights?.length || 1) - 1)],
            "--qorg-font-weight-bold": tokens.font_weights?.[(tokens.font_weights?.length || 1) - 1],
        };
        Object.entries(map).forEach(([name, value]) => {
            if (value !== null && value !== undefined && value !== "") root.style.setProperty(name, value);
        });
        if (Object.prototype.hasOwnProperty.call(tokens, "font_family")) {
            root.dataset.qorgCustomFont = tokens.font_family ? "1" : "0";
            if (!tokens.font_family) {
                root.style.removeProperty("--qorg-font-family");
                root.style.removeProperty("--font-stack");
            }
        }
        root.dataset.qorgTokens = "1";
        const oldLink = document.querySelector("link[data-qorg-ui-font]");
        if (!tokens.font_stylesheet_url) {
            oldLink?.remove();
        } else if (!oldLink || oldLink.href !== tokens.font_stylesheet_url) {
            oldLink?.remove();
            const link = document.createElement("link");
            link.rel = "stylesheet";
            link.href = tokens.font_stylesheet_url;
            link.dataset.qorgUiFont = "1";
            document.head.append(link);
        }
        // Local font families added to public/fonts become usable after build/reload.
        // All values come from a server-side filename allowlist, not user CSS.
        if (Array.isArray(tokens.local_font_faces)) {
            const safe = tokens.local_font_faces.filter(f =>
                /^[A-Za-z][A-Za-z0-9_-]{1,60}$/.test(f.family || '') &&
                Number.isInteger(f.weight) && f.weight >= 100 && f.weight <= 900 &&
                /^\/assets\/qorg\/fonts\/[A-Za-z0-9_.-]+\.(woff2|woff|ttf|otf)$/.test(f.url || '')
            );
            const css = safe.filter(f => f.family !== 'Almarai').map(f => {
                const subset = f.subset === 'arabic' ? 'unicode-range:U+0600-06FF,U+0750-077F,U+FB50-FDFF,U+FE70-FEFC;' :
                    f.subset === 'latin' ? 'unicode-range:U+0000-024F;' : '';
                return `@font-face{font-family:"${f.family}";font-weight:${f.weight};font-style:normal;font-display:swap;${subset}src:url("${f.url}")}`;
            }).join('\n');
            let style = document.getElementById('qorg-local-font-faces');
            if (!style) {style = document.createElement('style');style.id='qorg-local-font-faces';document.head.append(style);}
            if (style.textContent !== css) style.textContent = css;
        }
    }

    let loginConfiguration = null;
    try {
        const embedded = JSON.parse(document.getElementById("qorg-login-bootstrap")?.textContent || "null");
        if (embedded?.ui_tokens && embedded?.theme) {
            loginConfiguration = {...embedded.ui_tokens, theme: embedded.theme,
                font_stylesheet_url: embedded.font_stylesheet_url,
                local_font_faces: embedded.local_font_faces, user_theme_mode: "Light"};
        }
        apply(loginConfiguration || JSON.parse(localStorage.getItem(cacheKey) || "null") || {});
    } catch (_) {}

    // Both runtime consumers use the same configuration for this document.
    // On failure release the promise so subsequent calls can retry.
    let configurationRequest;
    function requestConfiguration() {
        if (loginConfiguration) return Promise.resolve(loginConfiguration);
        if (!configurationRequest) {
            configurationRequest = Promise.resolve()
                .then(() => frappe.call({method: "qorg.qorg.design_system.api.get_ui_configuration", type: "GET"}))
                .then(response => response.message || {})
                .catch(error => {
                    configurationRequest = null;
                    throw error;
                });
        }
        return configurationRequest;
    }
    window.qorgUIConfiguration = {load: requestConfiguration, apply, initial: loginConfiguration};

    const load = () => requestConfiguration()
        .then(tokens => {
            apply(tokens);
            try { localStorage.setItem(cacheKey, JSON.stringify(tokens)); } catch (_) {}
        })
        .catch(error => console.error("Unable to load design tokens.", error));

    if (window.frappe?.after_ajax) frappe.after_ajax(load);
    else if (window.frappe?.call) load();
})();
