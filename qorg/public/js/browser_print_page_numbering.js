(() => {
  "use strict";

  if (window.__qorgBrowserPageNumberingLoaded) return;
  window.__qorgBrowserPageNumberingLoaded = true;

  const API = "qorg.printing.browser_page_numbering.get_effective_settings";
  const NUMBER_CLASS = "qorg-browser-page-number";
  const PAGE_CLASS = "qorg-numbered-print-page";
  const cache = new Map();
  let bootTimer = null;
  let observer = null;

  function isPrintView() {
    return location.pathname === "/printview" || Boolean(document.querySelector(".print-format, .print-preview, .print-page"));
  }

  function parseUrlSettings(url) {
    try {
      return JSON.parse(url.searchParams.get("settings") || "{}");
    } catch (error) {
      console.warn("QOrg: invalid print settings JSON", error);
      return {};
    }
  }

  function getContext() {
    const url = new URL(location.href);
    const settings = parseUrlSettings(url);
    const node = document.querySelector("#qorg-browser-print-context");
    return {
      doctype: (node && node.dataset.doctype) || url.searchParams.get("doctype") || "",
      print_format: (node && node.dataset.printFormat) || url.searchParams.get("format") || url.searchParams.get("print_format") || settings.print_format || settings.format || "",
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
      const response = await fetch("/api/method/" + API + "?" + params.toString(), {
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

  function getPages(config) {
    let pages = [];
    if (config.selector) {
      try {
        pages = Array.from(document.querySelectorAll(config.selector));
      } catch (error) {
        console.warn("QOrg: invalid page selector", config.selector, error);
      }
    }
    if (!pages.length) pages = Array.from(document.querySelectorAll(".qorg-browser-print-page"));
    if (!pages.length) pages = Array.from(document.querySelectorAll(".print-page"));
    if (!pages.length && ["Automatic", "Each Page Break Is a Page Container"].includes(config.interpretation)) {
      pages = Array.from(document.querySelectorAll(".page-break")).filter((node) => node.children.length || (node.textContent || "").trim());
    }
    if (!pages.length) {
      const root = document.querySelector(".print-format, .print-preview");
      if (root) pages = [root];
    }
    return uniqueElements(pages);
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
  }

  function render(config) {
    removeNumbers();
    if (!config || !config.enabled || !isPrintView()) return 0;

    const pages = getPages(config);
    const total = pages.length;
    if (!total) return 0;

    pages.forEach((page, index) => {
      if (index === 0 && !config.show_first_page) return;
      page.classList.add(PAGE_CLASS);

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
      page.appendChild(number);
    });

    document.documentElement.dataset.qorgPageNumberCount = String(document.querySelectorAll("." + NUMBER_CLASS).length);
    return document.querySelectorAll("." + NUMBER_CLASS).length;
  }

  async function refresh() {
    if (!isPrintView()) return 0;
    const context = getContext();
    if (!context.doctype) return 0;
    const config = await requestSettings(context);
    return render(config);
  }

  function scheduleRefresh(delay) {
    clearTimeout(bootTimer);
    bootTimer = setTimeout(() => {
      refresh().catch((error) => console.error("QOrg page numbering failed", error));
    }, delay == null ? 100 : delay);
  }

  function start() {
    if (!isPrintView()) return;
    scheduleRefresh(0);
    const root = document.querySelector(".print-format, .print-preview") || document.body;
    observer = new MutationObserver(() => scheduleRefresh(80));
    observer.observe(root, { childList: true, subtree: true });
    setTimeout(() => { if (observer) observer.disconnect(); }, 8000);
  }

  window.qorgBrowserPageNumbering = {
    render,
    refresh: () => { cache.clear(); return refresh(); },
    pages: getPages,
    context: getContext,
  };

  window.addEventListener("beforeprint", () => scheduleRefresh(0));
  window.addEventListener("afterprint", removeNumbers);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
