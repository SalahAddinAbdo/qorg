(() => {
  "use strict";

  const RUNTIME_VERSION = "2.3.0";
  if (window.__qorgBrowserPageNumberingVersion === RUNTIME_VERSION) return;
  window.__qorgBrowserPageNumberingVersion = RUNTIME_VERSION;
  window.__qorgBrowserPageNumberingLoaded = true;

  const API = "qorg.printing.browser_page_numbering.get_effective_settings";
  const NUMBER_CLASS = "qorg-browser-page-number";
  const PAGE_CLASS = "qorg-numbered-print-page";
  const PHYSICAL_PAGE_CLASS = "qorg-physical-print-page";
  const FALLBACK_ROOT_CLASS = "qorg-fallback-print-root";
  const cache = new Map();
  let bootTimer = null;
  let observer = null;
  let routerBound = false;
  const nativePrint = window.print.bind(window);
  let printGateRunning = false;

  function isPrintView() {
    return location.pathname === "/printview" || Boolean(document.querySelector(".print-format, .print-preview, .print-page"));
  }

  function parseSettings(url) {
    try {
      return JSON.parse(url.searchParams.get("settings") || "{}");
    } catch (error) {
      console.warn("QOrg: invalid print settings JSON", error);
      return {};
    }
  }

  function getDeskPrintContext() {
    if (!window.frappe || typeof window.frappe.get_route !== "function") return {};
    const route = window.frappe.get_route() || [];
    if (route[0] !== "print") return {};

    const field = document.querySelector('[data-fieldname="print_format"]');
    const input = field && field.querySelector("input, select");
    const selected = input && (input.value || input.getAttribute("value"));
    return {
      doctype: route[1] || "",
      print_format: selected || "",
    };
  }

  function getContext() {
    const url = new URL(location.href);
    const settings = parseSettings(url);
    const node = document.querySelector("#qorg-browser-print-context");
    const frappeParams = (window.frappe && window.frappe.query_params) || {};
    const desk = getDeskPrintContext();
    return {
      doctype: (node && node.dataset.doctype) || url.searchParams.get("doctype") || frappeParams.doctype || settings.doctype || desk.doctype || "",
      print_format: (node && node.dataset.printFormat) || url.searchParams.get("format") || url.searchParams.get("print_format") || frappeParams.format || frappeParams.print_format || settings.print_format || settings.format || desk.print_format || "",
    };
  }

  async function requestSettings(context) {
    const key = context.doctype + "::" + context.print_format;
    if (cache.has(key)) return cache.get(key);

    let value;
    if (window.frappe && typeof window.frappe.call === "function") {
      const response = await window.frappe.call({ method: API, args: context });
      value = response.message;
    } else {
      const params = new URLSearchParams({
        doctype: context.doctype || "",
        print_format: context.print_format || "",
      });
      const response = await fetch(`/api/method/${API}?${params.toString()}`, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const payload = await response.json();
      value = payload.message;
    }

    cache.set(key, value);
    return value;
  }

  function uniqueElements(elements) {
    return Array.from(new Set(elements.filter(Boolean)));
  }

  function getPageInfo(config) {
    let pages = [];
    let source = "";

    if (config.selector) {
      try {
        pages = Array.from(document.querySelectorAll(config.selector));
        if (pages.length) source = "custom-selector";
      } catch (error) {
        console.warn("QOrg: invalid page selector", config.selector, error);
      }
    }
    if (!pages.length) {
      pages = Array.from(document.querySelectorAll(".qorg-browser-print-page"));
      if (pages.length) source = "qorg-page";
    }
    if (!pages.length) {
      pages = Array.from(document.querySelectorAll(".print-page"));
      if (pages.length) source = "print-page";
    }
    if (!pages.length && ["Automatic", "Each Page Break Is a Page Container"].includes(config.interpretation)) {
      pages = Array.from(document.querySelectorAll(".page-break")).filter((node) => node.children.length || (node.textContent || "").trim());
      if (pages.length) source = "page-break";
    }
    if (!pages.length) {
      const root = document.querySelector(".print-format, .print-preview");
      if (root) {
        pages = [root];
        source = "fallback-root";
      }
    }

    return {
      pages: uniqueElements(pages),
      source,
      physicalContainers: source !== "fallback-root" && Boolean(source),
    };
  }

  function getPages(config) {
    return getPageInfo(config).pages;
  }

  function getLanguage(config) {
    if (config.language === "Arabic") return "ar";
    if (config.language === "English") return "en";
    return (document.documentElement.lang || "").toLowerCase().startsWith("ar") || document.documentElement.dir === "rtl" ? "ar" : "en";
  }

  function getLabel(config, current, total) {
    const arabic = getLanguage(config) === "ar";
    switch (config.format) {
      case "Number": return String(current);
      case "Number of Total": return current + " / " + total;
      case "Page Number": return arabic ? "الصفحة " + current : "Page " + current;
      default: return arabic ? "الصفحة " + current + " من " + total : "Page " + current + " of " + total;
    }
  }

  function resolveAnchor(config) {
    if (config.anchor && config.anchor !== "Automatic" && config.anchor !== "Use Global") return config.anchor;
    return String(config.position || "").startsWith("Top") ? "Below Header" : "Above Footer";
  }

  function removeNumbers() {
    document.querySelectorAll("." + NUMBER_CLASS).forEach((node) => node.remove());
    document.querySelectorAll("." + PAGE_CLASS).forEach((node) => {
      node.classList.remove(PAGE_CLASS, PHYSICAL_PAGE_CLASS, FALLBACK_ROOT_CLASS);
    });
  }

  function setManagedVariable(node, name, value) {
    if (value == null || value === "") return;
    node.style.setProperty(name, value, "important");
  }


  const PAGE_SIZES_MM = {
    A3: [297, 420],
    A4: [210, 297],
    A5: [148, 210],
    LETTER: [215.9, 279.4],
    LEGAL: [215.9, 355.6],
    TABLOID: [279.4, 431.8],
  };

  function lengthToMm(value) {
    const match = String(value || "").trim().match(/^([0-9]+(?:\.[0-9]+)?)\s*(mm|cm|in|pt|px)$/i);
    if (!match) return null;
    const number = Number(match[1]);
    const factors = { mm: 1, cm: 10, in: 25.4, pt: 25.4 / 72, px: 25.4 / 96 };
    return number * factors[match[2].toLowerCase()];
  }

  function parsePageSizeDeclaration(value) {
    const text = String(value || "").trim().replace(/\s*!important\s*$/i, "");
    if (!text || /^(auto|initial|inherit)$/i.test(text)) return null;
    const orientationMatch = text.match(/\b(portrait|landscape)\b/i);
    const orientation = orientationMatch ? orientationMatch[1].toLowerCase() : null;
    const withoutOrientation = text.replace(/\b(portrait|landscape)\b/i, " ").trim();
    const named = PAGE_SIZES_MM[withoutOrientation.toUpperCase()];
    if (named) return { width: named[0], height: named[1], orientation };
    const parts = withoutOrientation.split(/\s+/).filter(Boolean);
    if (parts.length === 2) {
      const width = lengthToMm(parts[0]);
      const height = lengthToMm(parts[1]);
      if (width && height) return { width, height, orientation };
    }
    return null;
  }

  function readPageRuleSize() {
    let detected = null;
    function inspectRules(rules) {
      for (const rule of Array.from(rules || [])) {
        if (rule.type === 6 || String(rule.cssText || "").trim().toLowerCase().startsWith("@page")) {
          const parsed = parsePageSizeDeclaration(rule.style && rule.style.getPropertyValue("size"));
          if (parsed) detected = parsed;
        }
        if (rule.cssRules) inspectRules(rule.cssRules);
      }
    }
    for (const sheet of Array.from(document.styleSheets || [])) {
      try { inspectRules(sheet.cssRules); } catch (error) { /* Cross-origin stylesheets are intentionally skipped. */ }
    }
    if (detected) return detected;
    for (const style of Array.from(document.querySelectorAll("style"))) {
      const matches = String(style.textContent || "").matchAll(/@page(?:\s+[^\{]+)?\s*\{[^\}]*?\bsize\s*:\s*([^;\}]+)/gi);
      for (const match of matches) {
        const parsed = parsePageSizeDeclaration(match[1]);
        if (parsed) detected = parsed;
      }
    }
    return detected;
  }

  function resolvePageGeometry(config) {
    const detected = readPageRuleSize();
    const configuredSize = String(config.page_size || "A4").toUpperCase();
    const configuredOrientation = String(config.page_orientation || "Portrait").toLowerCase();
    let width;
    let height;
    let orientation = configuredOrientation;
    let source = "settings";

    if (detected) {
      width = detected.width;
      height = detected.height;
      orientation = detected.orientation || (width > height ? "landscape" : "portrait");
      source = "css-page-rule";
    } else if (configuredSize !== "CUSTOM" && PAGE_SIZES_MM[configuredSize]) {
      [width, height] = PAGE_SIZES_MM[configuredSize];
    } else {
      return {
        printableHeight: Number(config.printable_page_height || 277),
        source: "custom-fallback",
        size: "Custom",
        orientation,
      };
    }

    const longSide = Math.max(width, height);
    const shortSide = Math.min(width, height);
    const physicalHeight = orientation === "landscape" ? shortSide : longSide;
    const topMargin = Math.max(0, Number(config.page_top_margin == null ? 10 : config.page_top_margin));
    const bottomMargin = Math.max(0, Number(config.page_bottom_margin == null ? 10 : config.page_bottom_margin));
    const printableHeight = Math.max(20, physicalHeight - topMargin - bottomMargin);
    return { printableHeight, physicalHeight, source, size: configuredSize, orientation };
  }

  function configurePageGeometry(page, config, geometry) {
    const footerReserve = Number(config.footer_reserve_height == null ? 12 : config.footer_reserve_height);
    const footerGap = Number(config.footer_gap == null ? 3 : config.footer_gap);
    const printableHeight = Number(geometry.printableHeight || 277);

    // These are effective QOrg settings, not decorative defaults. Apply them
    // inline with priority so Letter Head and Print Format CSS cannot silently
    // shadow values saved in Print Settings.
    setManagedVariable(page, "--qorg-letter-footer-height", footerReserve + "mm");
    setManagedVariable(page, "--qorg-page-number-footer-gap", footerGap + "mm");
    setManagedVariable(page, "--qorg-printable-page-height", printableHeight + "mm");
    page.style.setProperty("min-height", printableHeight + "mm", "important");
    page.dataset.qorgEffectiveFooterReserve = String(footerReserve);
    page.dataset.qorgEffectiveFooterGap = String(footerGap);
    page.dataset.qorgEffectivePrintableHeight = String(printableHeight);
  }

  function applyEffectiveAnchor(number, config, position, anchor) {
    const safe = Number(config.safe_edge_margin == null ? 3 : config.safe_edge_margin);
    const footerReserve = Number(config.footer_reserve_height == null ? 12 : config.footer_reserve_height);
    const footerGap = Number(config.footer_gap == null ? 3 : config.footer_gap);
    if (position.startsWith("bottom")) {
      const bottom = anchor === "above-footer" ? footerReserve + footerGap : safe;
      number.style.setProperty("bottom", bottom + "mm", "important");
      number.style.removeProperty("top");
      number.dataset.qorgEffectiveBottom = String(bottom);
    } else if (position.startsWith("top") && anchor === "page-edge") {
      number.style.setProperty("top", safe + "mm", "important");
      number.style.removeProperty("bottom");
    }
  }

  function render(config) {
    removeNumbers();
    if (!config || !config.enabled || !isPrintView()) return 0;

    const pageInfo = getPageInfo(config);
    const pages = pageInfo.pages;
    const total = pages.length;
    if (!total) return 0;
    const geometry = resolvePageGeometry(config);

    pages.forEach((page, index) => {
      page.classList.add(PAGE_CLASS);
      page.classList.add(pageInfo.physicalContainers ? PHYSICAL_PAGE_CLASS : FALLBACK_ROOT_CLASS);
      configurePageGeometry(page, config, geometry);

      if (index === 0 && !config.show_first_page) return;

      const number = document.createElement("div");
      const position = String(config.position || "Bottom Center").toLowerCase().replace(/\s+/g, "-");
      const anchor = resolveAnchor(config).toLowerCase().replace(/\s+/g, "-");
      number.className = NUMBER_CLASS + " qorg-pos-" + position + " qorg-anchor-" + anchor;
      number.dir = getLanguage(config) === "ar" ? "rtl" : "ltr";
      number.textContent = getLabel(config, index + 1, total);
      number.style.setProperty("--qorg-pn-x", String(config.horizontal_offset || 0) + (config.offset_unit || "mm"));
      number.style.setProperty("--qorg-pn-y", String(config.vertical_offset || 0) + (config.offset_unit || "mm"));
      number.style.setProperty("--qorg-pn-size", String(config.font_size || 10) + "px");
      number.style.setProperty("--qorg-pn-safe", String(config.safe_edge_margin == null ? 3 : config.safe_edge_margin) + "mm");
      applyEffectiveAnchor(number, config, position, anchor);
      page.appendChild(number);
    });

    const count = document.querySelectorAll("." + NUMBER_CLASS).length;
    document.documentElement.dataset.qorgPageNumberCount = String(count);
    document.documentElement.dataset.qorgPageContainerSource = pageInfo.source;
    document.documentElement.dataset.qorgPageGeometrySource = geometry.source;
    document.documentElement.dataset.qorgPrintablePageHeight = String(geometry.printableHeight);
    document.documentElement.dataset.qorgPageOrientation = geometry.orientation;
    return count;
  }

  async function refresh() {
    if (!isPrintView()) return 0;
    const context = getContext();
    if (!context.doctype) return 0;
    const config = await requestSettings(context);
    return render(config);
  }

  async function prepareAndPrint() {
    if (printGateRunning) return;
    printGateRunning = true;
    try {
      cache.clear();
      await refresh();
      // Let layout and print CSS settle before Chromium snapshots the page.
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      nativePrint();
    } catch (error) {
      console.error("QOrg could not prepare page numbering before print", error);
      nativePrint();
    } finally {
      printGateRunning = false;
    }
  }

  function installPrintGate() {
    if (window.__qorgNativePrintGateVersion === RUNTIME_VERSION) return;
    window.__qorgNativePrintGateVersion = RUNTIME_VERSION;
    window.print = function qorgPreparedPrint() {
      void prepareAndPrint();
    };
  }

  function scheduleRefresh(delay) {
    clearTimeout(bootTimer);
    bootTimer = setTimeout(() => {
      refresh().catch((error) => console.error("QOrg page numbering failed", error));
    }, delay == null ? 100 : delay);
  }

  function start() {
    if (!isPrintView()) return;
    if (observer) observer.disconnect();
    scheduleRefresh(0);
    const root = document.querySelector(".print-format, .print-preview") || document.body;
    observer = new MutationObserver(() => scheduleRefresh(80));
    observer.observe(root, { childList: true, subtree: true });
    setTimeout(() => { if (observer) observer.disconnect(); }, 8000);
  }

  function startDeskPrintWhenReady() {
    [0, 100, 300, 700].forEach((delay) => setTimeout(start, delay));
  }

  function bindDeskPrintLifecycle() {
    if (routerBound || !window.frappe || !window.frappe.router || typeof window.frappe.router.on !== "function") return;
    routerBound = true;
    window.frappe.router.on("change", startDeskPrintWhenReady);
  }

  installPrintGate();
  bindDeskPrintLifecycle();

  window.qorgBrowserPageNumbering = {
    render,
    refresh: () => { cache.clear(); return refresh(); },
    pages: getPages,
    pageInfo: getPageInfo,
    context: getContext,
    geometry: resolvePageGeometry,
    version: RUNTIME_VERSION,
    prepareAndPrint,
  };

  window.addEventListener("beforeprint", () => {
    // beforeprint is synchronous. Render cached settings immediately when
    // available; the print gate has already awaited a fresh render.
    const context = getContext();
    const key = context.doctype + "::" + context.print_format;
    if (cache.has(key)) render(cache.get(key));
  });
  window.addEventListener("afterprint", removeNumbers);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
