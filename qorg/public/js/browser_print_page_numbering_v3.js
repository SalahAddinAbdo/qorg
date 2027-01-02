(() => {
  "use strict";

  const RUNTIME_VERSION = "2.7.0";
  if (window.__qorgBrowserPageNumberingVersion === RUNTIME_VERSION) return;
  window.__qorgBrowserPageNumberingVersion = RUNTIME_VERSION;
  window.__qorgBrowserPageNumberingLoaded = true;

  const API = "qorg.printing.browser_page_numbering.get_effective_settings";
  const NUMBER_CLASS = "qorg-browser-page-number";
  const PAGE_CLASS = "qorg-numbered-print-page";
  const PHYSICAL_PAGE_CLASS = "qorg-physical-print-page";
  const FALLBACK_ROOT_CLASS = "qorg-fallback-print-root";
  const NATIVE_STYLE_ID = "qorg-native-print-page-counters";
  const LETTERHEAD_STYLE_ID = "qorg-native-print-letterhead";
  const LETTERHEAD_LAYER = "qorg-repeated-letterhead";
  const repeatedSources = new Set();
  const printFlowSources = new Set();
  const repeatedLayers = new Set();
  let letterheadFrame = null;
  let nativeFrameFooterMove = null;
  const movedLetterheadRoots = new WeakSet();
  const cache = new Map();
  const pendingSettings = new Map();
  const terminalBreaks = new Set();
  let nativePrintActive = false;
  let bootTimer = null;
  let observer = null;
  let routerBound = false;
  let refreshRevision = 0;
  const managedPages = new Map();
  const managedProperties = ["--qorg-letter-footer-height", "--qorg-page-number-footer-gap",
    "--qorg-printable-page-height", "min-height"];
  const nativePrint = window.print.bind(window);
  let printGateRunning = false;

  function isDeskPreviewFrame() {
    // Frappe v16 renders the actual classic print document in a srcdoc iframe.
    // The parent route and server-supplied marker must both identify printing.
    try {
      return window.parent && window.parent !== window &&
        location.href === "about:srcdoc" &&
        window.parent.frappe?.get_route?.()[0] === "print" &&
        !!document.querySelector("#qorg-browser-print-context");
    } catch (_) { return false; }
  }

  function isPrintView() {
    const path = location.pathname.replace(/\/+$/, "");
    if (path === "/printview" || isDeskPreviewFrame()) return true;
    const route = window.frappe?.get_route?.() || [];
    // Desk pages are cached in the DOM even after leaving their route.
    if (/^\/(desk|app)(\/|$)/.test(path)) return route[0] === "print" || (!route.length && /^\/(desk|app)\/print(\/|$)/.test(path));
    // Server-side PDF engines may render the same markup on a different URL.
    return false;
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

    const fields = [...document.querySelectorAll('[data-fieldname="print_format"]')];
    const field = fields.find(node => node.getClientRects().length) || fields[0];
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
    // Never let a cached print-format's embedded context override the active
    // format selected by the native Desk toolbar.
    if (desk.doctype) return desk;
    return {
      doctype: (node && node.dataset.doctype) || url.searchParams.get("doctype") || frappeParams.doctype || settings.doctype || desk.doctype || "",
      print_format: (node && node.dataset.printFormat) || url.searchParams.get("format") || url.searchParams.get("print_format") || frappeParams.format || frappeParams.print_format || settings.print_format || settings.format || desk.print_format || "",
    };
  }

  async function requestSettings(context) {
    const key = context.doctype + "::" + context.print_format;
    if (pendingSettings.has(key)) return pendingSettings.get(key);
    const request = (async () => {
      let value;
      // A srcdoc preview has no independent network origin. Prefer the
      // authenticated same-origin Desk API, not a fetch from about:srcdoc.
      const rpc = window.frappe?.call ? window.frappe :
        (isDeskPreviewFrame() ? window.parent.frappe : null);
      if (rpc?.call) {
        const response = await rpc.call({ method: API, args: context });
        value = response.message;
      } else {
        const params = new URLSearchParams({
          doctype: context.doctype || "",
          print_format: context.print_format || "",
        });
        const endpoint = `/api/method/${API}?${params.toString()}`;
        const url = isDeskPreviewFrame() ? window.parent.location.origin + endpoint : endpoint;
        const response = await fetch(url, {
          credentials: "same-origin",
          headers: { Accept: "application/json" },
          cache: "no-store",
        });
        if (!response.ok) throw new Error("HTTP " + response.status);
        const payload = await response.json();
        value = payload.message;
      }
      if (!value || typeof value.enabled !== "boolean") throw new Error("Invalid print policy");
      cache.set(key, value);
      return value;
    })().catch(error => {
      // Transient fetch cancellation when the print dialog opens must not
      // discard a valid policy already loaded for THIS document format.
      if (cache.has(key) && (error?.name === "TypeError" || error?.name === "AbortError" || error?.status === 0))
        return cache.get(key);
      throw error;
    });
    pendingSettings.set(key, request);
    try { return await request; }
    finally { if (pendingSettings.get(key) === request) pendingSettings.delete(key); }
  }

  function uniqueElements(elements) {
    return Array.from(new Set(elements.filter(Boolean)));
  }

  function printRoot() {
    if (!isDeskPreviewFrame() && /^\/(desk|app)(\/|$)/.test(location.pathname) &&
        document.querySelector(".preview-beta-wrapper iframe")) return null;
    const roots = [...document.querySelectorAll(".print-format, .print-preview")].filter(node => !node.classList?.contains(LETTERHEAD_LAYER));
    return roots.find(node => node.getClientRects().length) || roots[0] ||
      (document.body?.classList?.contains("print-format-doc") ? document.body : null);
  }

  function getPageInfo(config) {
    const active = printRoot();
    if (!active) return {pages: [], source: "", physicalContainers: false};
    const candidates = selector => Array.from(document.querySelectorAll(selector)).filter(node =>
      !active || active === node || active.contains(node) || node.contains(active));
    let pages = [];
    let source = "";

    if (config.selector) {
      try {
        pages = candidates(config.selector);
        if (pages.length) source = "custom-selector";
      } catch (error) {
        console.warn("QOrg: invalid page selector", config.selector, error);
      }
    }
    if (!pages.length && config.interpretation === "Each Page Break Is a Page Container") {
      pages = candidates(".page-break").filter(node => node.children.length || (node.textContent || "").trim());
      if (pages.length) source = "page-break";
    }
    if (!pages.length) {
      pages = candidates(".qorg-browser-print-page");
      if (pages.length) source = "qorg-page";
    }
    if (!pages.length) {
      pages = candidates(".print-page");
      if (pages.length) source = "print-page";
    }
    if (!pages.length && ["Automatic", "Each Page Break Is a Page Container"].includes(config.interpretation)) {
      pages = candidates(".page-break").filter((node) => node.children.length || (node.textContent || "").trim());
      if (pages.length) source = "page-break";
    }
    if (!pages.length) {
      const root = active;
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
    const fields = [...document.querySelectorAll('[data-fieldname="language"] input, [data-fieldname="language"] select')];
    const value = fields.find(node => node.getClientRects().length)?.value;
    const root = printRoot();
    const lang = String(value || root?.getAttribute("lang") || document.documentElement.lang || "").toLowerCase();
    if (/^(ar|arab)|العرب/.test(lang)) return "ar";
    if (/^(en|english)|الإنجل/.test(lang)) return "en";
    return (root?.closest('[dir="rtl"]') || document.documentElement.dir === "rtl") ? "ar" : "en";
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
    const top = String(config.position || "").startsWith("Top");
    if (config.anchor === "Page Edge" || config.anchor === (top ? "Below Header" : "Above Footer")) return config.anchor;
    return top ? "Below Header" : "Above Footer";
  }

  function markTerminalBreak(root) {
    if (!root?.querySelectorAll) return;
    const pages = [...root.querySelectorAll(".page-break")];
    if (root.matches?.(".page-break")) pages.unshift(root);
    const last = pages[pages.length - 1];
    if (!last) return;
    const decoration = "script,style,link,[hidden],#footer-html,.letter-head-footer,.print-frame-footer,.print-footer-once,.qorg-repeated-letterhead,.qorg-browser-page-number";
    // Do not cancel a real explicit break before later fields, signatures,
    // images or arbitrary user content. Only the terminal marker is redundant.
    for (let node = last; node && node !== root; node = node.parentNode) {
      for (let next = node.nextSibling; next; next = next.nextSibling) {
        if (next.nodeType === 3 && next.textContent.trim()) return;
        if (next.nodeType !== 1 || next.matches(decoration)) continue;
        if (next.textContent.trim() || next.matches("img,svg,canvas,table,hr,iframe,object") ||
            next.querySelector("img,svg,canvas,table,hr,iframe,object")) return;
      }
    }
    last.setAttribute("data-qorg-terminal-break", "1");
    terminalBreaks.add(last);
  }

  function removeNumbers() {
    for (const node of terminalBreaks) node.removeAttribute("data-qorg-terminal-break");
    terminalBreaks.clear();
    document.getElementById?.(NATIVE_STYLE_ID)?.remove();
    document.getElementById?.(LETTERHEAD_STYLE_ID)?.remove();
    document.documentElement.classList?.remove("qorg-repeated-letterhead-active", "qorg-overlay-numbering-active");
    for (const node of repeatedSources) node.removeAttribute("data-qorg-repeat-source");
    for (const node of printFlowSources) node.removeAttribute("data-qorg-print-flow");
    printFlowSources.clear();
    if (nativeFrameFooterMove) {
      const {frame, footer, next} = nativeFrameFooterMove;
      if (next?.parentNode === frame) frame.insertBefore(footer, next);
      nativeFrameFooterMove = null;
    }
    if (letterheadFrame) {
      const {frame, root} = letterheadFrame;
      if (frame.parentNode) {
        if (letterheadFrame.builderBody) {
          while (root.firstChild) frame.parentNode.insertBefore(root.firstChild, frame);
        } else frame.parentNode.insertBefore(root, frame);
      }
      frame.remove();
      letterheadFrame = null;
    }
    for (const node of repeatedLayers) node.remove();
    repeatedSources.clear();
    repeatedLayers.clear();
    document.documentElement.classList?.remove("qorg-native-page-counters", "qorg-physical-print-layout");
    document.querySelectorAll("." + NUMBER_CLASS).forEach((node) => node.remove());
    for (const [node, saved] of managedPages) {
      node.classList.remove(PAGE_CLASS, PHYSICAL_PAGE_CLASS, FALLBACK_ROOT_CLASS);
      for (const [name, value, priority] of saved) {
        if (value) node.style.setProperty(name, value, priority);
        else node.style.removeProperty(name);
      }
      delete node.dataset.qorgEffectiveFooterReserve;
      delete node.dataset.qorgEffectiveFooterGap;
      delete node.dataset.qorgEffectivePrintableHeight;
    }
    managedPages.clear();
    for (const key of ["qorgPageNumberCount", "qorgPageContainerSource", "qorgPageGeometrySource",
      "qorgPrintablePageHeight", "qorgPageOrientation"]) delete document.documentElement.dataset[key];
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
        physicalHeight: Number(config.printable_page_height || 277) +
          Number(config.page_top_margin ?? 10) + Number(config.page_bottom_margin ?? 10),
        physicalWidth: Number(config.custom_page_width || 210),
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
    return { printableHeight, physicalHeight, physicalWidth: orientation === "landscape" ? longSide : shortSide, source, size: configuredSize, orientation };
  }

  function configurePageGeometry(page, config, geometry) {
    if (!managedPages.has(page)) managedPages.set(page, managedProperties.map(name => [
      name, page.style.getPropertyValue(name), page.style.getPropertyPriority(name)
    ]));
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

  function applyOffsetsAndClamp(number, page, config) {
    const unit = config.offset_unit || "mm";
    const bounds = page.getBoundingClientRect?.();
    const x = Number(config.horizontal_offset || 0);
    const y = Number(config.vertical_offset || 0);
    // CSS percentages on translate normally use the number's own box, not
    // the page. Print settings describe a percentage of the page container.
    number.style.setProperty("--qorg-pn-x", unit === "%" && bounds ? (x * bounds.width / 100) + "px" : x + unit);
    number.style.setProperty("--qorg-pn-y", unit === "%" && bounds ? (y * bounds.height / 100) + "px" : y + unit);
    if (!bounds?.width || !bounds?.height || !number.getBoundingClientRect) return;
    const rect = number.getBoundingClientRect();
    const safe = Number(config.safe_edge_margin == null ? 3 : config.safe_edge_margin) * 96 / 25.4;
    const clamp = (start, end, min, max) => start < min ? min - start : end > max ? max - end : 0;
    number.style.setProperty("--qorg-pn-clamp-x", clamp(rect.left, rect.right, bounds.left + safe, bounds.right - safe) + "px");
    number.style.setProperty("--qorg-pn-clamp-y", clamp(rect.top, rect.bottom, bounds.top + safe, bounds.bottom - safe) + "px");
  }


  const bounded = (value, fallback, low, high) => {
    const n = value == null || value === "" ? fallback : Number(value);
    return Math.min(high, Math.max(low, Number.isFinite(n) ? n : fallback));
  };

  function shouldRepeatLetterhead(config) {
    const marker = document.querySelector("#qorg-browser-letterhead-policy");
    if (marker?.dataset?.noLetterhead === "1" && !document.body?.classList?.contains("print-format-doc")) return false;
    if (config.repeat_header_footer !== undefined) return config.repeat_header_footer === true || Number(config.repeat_header_footer) === 1;
    return marker?.dataset?.repeat === "1";
  }

  function nonemptyLetterhead(node) {
    return Boolean(node?.textContent?.trim() || node?.querySelector?.("img, svg, canvas, object, table"));
  }

  const letterheadDefinitions = [
    ["top", ".letter-head-container, .letter-head", "#header-html"],
    ["bottom", ".letter-head-footer", "#footer-html"]
  ];

  function letterheadSources(root, selector, fallback) {
    let sources = [...root.querySelectorAll(selector)].filter(nonemptyLetterhead);
    sources = sources.filter(node => !sources.some(other => other !== node && other.contains(node)));
    if (!sources.length && getContext().print_format !== "Standard") sources = [...root.querySelectorAll(fallback)].filter(node => {
      const copy = node.cloneNode(true);
      copy.querySelectorAll("p.page-number.visible-pdf").forEach(n => n.remove());
      return nonemptyLetterhead(copy);
    });
    return sources;
  }

  function fixedLetterheadNodes(source) {
    const nodes = [source, ...source.querySelectorAll("*")];
    const fixed = new Set(nodes.filter(node =>
      window.getComputedStyle(node).position === "fixed" || /position\s*:\s*fixed/i.test(node.getAttribute("style") || "")));
    // A Letter Head may declare position:fixed in @media print rather than
    // inline. Detect matching authored rules while the screen preview is open.
    function inspect(rules) {
      for (const rule of Array.from(rules || [])) {
        if (rule.selectorText && rule.style?.getPropertyValue("position").trim() === "fixed") {
          for (const node of nodes) {
            try { if (node.matches(rule.selectorText)) fixed.add(node); } catch (_) { /* unsupported selector */ }
          }
        }
        if (rule.cssRules) inspect(rule.cssRules);
      }
    }
    for (const sheet of Array.from(document.styleSheets || [])) {
      try { inspect(sheet.cssRules); } catch (_) { /* external stylesheet */ }
    }
    return [...fixed];
  }

  function nativeBuilderFrame(root) {
    if (!root?.classList?.contains("print-format-doc")) return null;
    return root.querySelector(".print-repeating-frame");
  }

  function builderInlineSources(root, side) {
    const selectors = side === "top" ? ":scope > header, :scope > .document-header-content"
      : ":scope > .print-footer-once, :scope > footer";
    return [...root.querySelectorAll(selectors)].filter(nonemptyLetterhead);
  }

  function markNativeFixedFlow(node) {
    for (const item of fixedLetterheadNodes(node)) {
      item.setAttribute("data-qorg-print-flow", "single");
      printFlowSources.add(item);
    }
  }

  function prepareSingleLetterhead(config, root) {
    if (!root?.querySelectorAll || shouldRepeatLetterhead(config) ||
        (document.querySelector("#qorg-browser-letterhead-policy")?.dataset?.noLetterhead === "1" && !root.classList?.contains("print-format-doc"))) return false;
    let changed = false;
    if (root.classList?.contains("print-format-doc")) {
      const frame = nativeBuilderFrame(root);
      const footer = frame?.querySelector(":scope > tfoot");
      if (footer && footer.nextElementSibling) {
        nativeFrameFooterMove = {frame, footer, next: footer.nextSibling};
        movedLetterheadRoots.add(footer);
        frame.appendChild(footer);
      }
      for (const node of frame ? [frame] : [...builderInlineSources(root, "top"), ...builderInlineSources(root, "bottom")])
        markNativeFixedFlow(node);
      return Boolean(frame || printFlowSources.size);
    }
    for (const [side, selector, fallback] of letterheadDefinitions) {
      const sources = letterheadSources(root, selector, fallback);
      const keep = side === "top" ? sources[0] : sources[sources.length - 1];
      for (const source of sources) {
        if (source !== keep) {
          source.setAttribute("data-qorg-print-flow", "hide");
          printFlowSources.add(source);
          changed = true;
        } else {
          const wrapper = source.closest(fallback);
          // Native wrappers can be PDF-only and a customer's footer can be
          // fixed. Print the chosen official block once in document flow.
          for (const node of new Set([source, ...(wrapper ? [wrapper] : []), ...fixedLetterheadNodes(source)])) {
            node.setAttribute("data-qorg-print-flow", "single");
            printFlowSources.add(node);
            changed = true;
          }
        }
      }
    }
    return changed;
  }

  function prepareRepeatedLetterhead(config, geometry) {
    const root = printRoot();
    const bands = {};
    if (!root?.querySelectorAll || !document.body || !shouldRepeatLetterhead(config)) return bands;
    const frame = nativeBuilderFrame(root);
    if (frame) {
      // Frappe's visual editor supplies a real repeating frame. Reuse it:
      // wrapping another table would duplicate headers and degrade pagination.
      for (const [edge, selector] of [["top", ":scope > thead > tr > td"], ["bottom", ":scope > tfoot > tr > td"]]) {
        const cell = frame.querySelector(selector);
        if (!nonemptyLetterhead(cell)) continue;
        const height = Math.ceil(Math.max(cell.getBoundingClientRect().height, cell.scrollHeight) * 25.4 / 96 * 10) / 10;
        if (height > 0 && height < (geometry.physicalHeight || 297) / 2) bands[edge] = {height, native: true};
      }
      return bands;
    }
    const builder = root.classList?.contains("print-format-doc");
    for (const [edge, selector, fallback] of letterheadDefinitions) {
      const sources = builder ? builderInlineSources(root, edge) : letterheadSources(root, selector, fallback);
      if (!sources.length) continue;
      const layer = document.createElement("div");
      layer.className = LETTERHEAD_LAYER + " qorg-repeat-" + edge;
      layer.setAttribute("aria-hidden", "true");
      const fixedCopies = [];
      const copies = [];
      for (const source of builder ? sources : [sources[0]]) {
        const clone = source.cloneNode(true);
        const sourceNodes = [source, ...source.querySelectorAll("*")];
        const cloneNodes = [clone, ...clone.querySelectorAll("*")];
        fixedCopies.push(...fixedLetterheadNodes(source).map(node => cloneNodes[sourceNodes.indexOf(node)]).filter(Boolean));
        clone.removeAttribute("id");
        clone.classList.remove("hidden-pdf", "visible-pdf");
        clone.querySelectorAll("script, p.page-number.visible-pdf").forEach(node => node.remove());
        copies.push(clone);
        layer.appendChild(clone);
      }
      // Measure before activating print-only positioning. Use a conservative
      // content width and keep the clone in the same document styling scope.
      const rootWidth = root.getBoundingClientRect().width;
      const paperWidth = Math.max(30, (geometry.physicalWidth || 210) - 30) * 96 / 25.4;
      const width = Math.min(rootWidth || paperWidth, paperWidth);
      layer.style.cssText = "position:absolute!important;visibility:hidden!important;pointer-events:none!important;" +
        "left:0!important;top:0!important;width:" + width + "px!important;display:block!important;box-sizing:border-box!important;";
      root.appendChild(layer);
      repeatedLayers.add(layer);
      // Some customer Letter Heads already contain a fixed element. On our
      // repeating copy it must participate in the band's measured height.
      for (const node of new Set([...fixedCopies, ...copies.flatMap(fixedLetterheadNodes)])) {
        node.style.setProperty("position", "relative", "important");
        node.style.setProperty("inset", "auto", "important");
        for (const prop of ["top", "right", "bottom", "left"]) node.style.setProperty(prop, "auto", "important");
        node.style.setProperty("transform", "none", "important");
      }
      const mm = Math.ceil(Math.max(layer.getBoundingClientRect().height, layer.scrollHeight) * 25.4 / 96 * 10) / 10;
      if (!Number.isFinite(mm) || mm <= 0 || mm >= (geometry.physicalHeight || 297) / 2) {
        layer.remove();
        repeatedLayers.delete(layer);
        continue;
      }
      const originalNodes = builder ? sources : sources.map(node => {
        const wrapper = node.closest(fallback);
        if (!wrapper || wrapper === node) return node;
        const rest = wrapper.cloneNode(true);
        rest.querySelectorAll(selector + ", p.page-number.visible-pdf").forEach(el => el.remove());
        // Hide a now-empty native wrapper as well, avoiding a blank footer
        // margin/fixed shell. A standard header may still contain a title.
        return nonemptyLetterhead(rest) ? node : wrapper;
      });
      bands[edge] = {height: mm, layer, sources: originalNodes};
    }
    return bands;
  }

  function physicalLayout(config, geometry, bands = {}, counters = true) {
    const position = /^(Top|Bottom) (Left|Center|Right)$/.test(config.position)
      ? config.position.toLowerCase().split(" ") : ["bottom", "center"];
    const [edge, align] = position;
    const anchor = resolveAnchor(config);
    const safe = bounded(config.safe_edge_margin, 3, 0, 15);
    const size = bounded(config.font_size, 10, 8, 24);
    const gap = bounded(config.footer_gap, 3, 0, 15);
    const line = size * 25.4 / 96 * 1.5;
    const limit = config.offset_unit === "%" ? 20 : 30;
    const offset = (value, distance) => bounded(value, 0, -limit, limit) *
      (config.offset_unit === "%" ? distance / 100 : 1);
    const x = offset(config.horizontal_offset, geometry.physicalWidth || 210);
    const y = offset(config.vertical_offset, geometry.physicalHeight || 297);
    const result = {edge, align, safe, size, x, padding: safe, margins: {}, bandStarts: {},
      bandSpace: {}, bandHeights: {}, innerShift: 0};
    for (const side of ["top", "bottom"]) {
      const band = bands[side];
      const h = band ? band.height : 0;
      const bandHeight = side === "bottom" && band ? Math.max(h, bounded(config.footer_reserve_height, 12, 0, 40)) : h;
      result.bandHeights[side] = bandHeight;
      const configuredMargin = bounded(config[side === "top" ? "page_top_margin" : "page_bottom_margin"], 10, 0, 100);
      const inner = counters && side === edge && anchor !== "Page Edge";
      const inwardOffset = Math.max(0, side === "top" ? y : -y);
      result.bandStarts[side] = safe;
      if (band) {
        // Repeating table bands already reserve their own size. Margin boxes
        // live in the page margin; negative opposite margins move inner
        // anchors into the reserved gap, supported by Chromium printing.
        let margin = configuredMargin;
        result.bandSpace[side] = side === "top" ? Math.max(2, safe) : gap;
        if (counters && side === edge) {
          if (inner) {
            margin = Math.max(margin, safe + line + 2);
            result.padding = safe;
            result.innerShift = margin + bandHeight + gap + inwardOffset - safe;
            result.bandSpace[side] = gap + line + inwardOffset + 2;
          } else {
            result.padding = safe + inwardOffset;
            margin = Math.max(margin, result.padding + line + 2);
            result.bandStarts[side] = result.padding + line + gap;
          }
        }
        result.margins[side] = margin;
      } else {
        let numberEnd = 0;
        if (counters && side === edge) {
          const fallbackReserve = side === "bottom" ? bounded(config.footer_reserve_height, 12, 0, 40) : 18;
          const minPadding = inner ? safe + fallbackReserve + gap : safe;
          result.padding = minPadding + inwardOffset;
          numberEnd = result.padding + line;
        }
        result.margins[side] = Math.max(configuredMargin, numberEnd ? numberEnd + 2 : 0);
      }
    }
    return result;
  }

  // Chromium margin boxes count physical sheets, including automatic breaks.
  // The original QOrg overlay is hidden in print only after CSSOM confirms
  // that the replacement counter is actually supported.
  function existingPageCounterBoxes() {
    const boxes = new Set();
    function scan(rules) {
      for (const rule of Array.from(rules || [])) {
        const match = /^@(top|bottom)-(left|center|right)\b/.exec(String(rule.cssText || ""));
        const value = rule.style?.getPropertyValue("content") || "";
        if (match && /counter\(pages?\)/.test(value)) boxes.add(match[0]);
        if (rule.cssRules) scan(rule.cssRules);
      }
    }
    for (const sheet of Array.from(document.styleSheets || [])) {
      try { scan(sheet.cssRules); } catch (_) { /* external styles */ }
    }
    return [...boxes];
  }

  function physicalPageCSS(config, geometry, bands = {}, counters = true) {
    const layout = physicalLayout(config, geometry, bands, counters);
    const {edge, align, safe, size, x, padding, margins} = layout;
    const paper = geometry.source !== "css-page-rule" && geometry.physicalWidth && geometry.physicalHeight
      ? "size:" + geometry.physicalWidth + "mm " + geometry.physicalHeight + "mm;" : "";
    // Reserved official bands are a minimum even if the Print Format has
    // previously set a conflicting margin for the first or following pages.
    const priority = Object.keys(bands).length ? "!important" : "";
    const page = "@media print { @page {" + paper + "margin-top:" + margins.top +
      "mm" + priority + ";margin-bottom:" + margins.bottom + "mm" + priority + ";";
    if (!counters) return page + "} }";
    const arabic = getLanguage(config) === "ar";
    const counter = "counter(page)";
    const total = "counter(pages)";
    const content = {
      "Number": counter,
      "Number of Total": counter + ' " / " ' + total,
      "Page Number": (arabic ? '"الصفحة " ' : '"Page " ') + counter,
      "Page Number of Total": (arabic ? '"الصفحة " ' : '"Page " ') + counter +
        (arabic ? ' " من " ' : ' " of " ') + total
    }[config.format] || '"Page " ' + counter + ' " of " ' + total;
    const box = "@" + edge + "-" + align;
    const left = align === "left" ? Math.max(safe, safe + x) : align === "center" ? Math.max(0, x * 2) : 0;
    const right = align === "right" ? Math.max(safe, safe - x) : align === "center" ? Math.max(0, -x * 2) : 0;
    const shift = layout.innerShift ? (edge === "top" ?
      "margin-top:" + layout.innerShift + "mm;margin-bottom:-" + layout.innerShift + "mm;" :
      "margin-bottom:" + layout.innerShift + "mm;margin-top:-" + layout.innerShift + "mm;") : "";
    const replacedBoxes = (config.nativeCounterBoxes || []).filter(name => name !== box)
      .map(name => name + "{content:none!important;}").join("");
    return page + replacedBoxes + box + "{content:" + content + "!important;" + shift + "font-size:" + size + "px;line-height:1.2;font-weight:600;" +
      "color:#111;direction:" + (arabic ? "rtl" : "ltr") + ";text-align:" + align + ";vertical-align:" + edge + ";" +
      "padding-" + edge + ":" + padding + "mm;padding-left:" + left + "mm;padding-right:" + right + "mm;}" +
      "}" + (!config.show_first_page ? "@page :first {" + box + "{content:none!important;}}" : "") +
      "html.qorg-native-page-counters ." + NUMBER_CLASS + "{display:none!important;}" +
      "html.qorg-native-page-counters p.text-center.small.page-number.visible-pdf{display:none!important;} }";
  }

  function hasPhysicalCounter(style) {
    function contains(rules) {
      return Array.from(rules || []).some(rule => {
        const content = rule.style?.getPropertyValue("content") || "";
        return (content.includes("counter(page)") && /^@(top|bottom)-/.test(String(rule.cssText))) ||
          (rule.cssRules && contains(rule.cssRules));
      });
    }
    try { return contains(style.sheet?.cssRules); } catch (_) { return false; }
  }

  function activateRepeatedLetterhead(style, bands, layout, geometry) {
    if (!Object.keys(bands).length) return;
    const root = printRoot();
    if (!root?.parentNode) return;
    const nativeFrame = nativeBuilderFrame(root);
    if (nativeFrame && Object.values(bands).every(band => band.native)) {
      for (const node of [nativeFrame.querySelector(":scope > thead"), nativeFrame.querySelector(":scope > tfoot"),
                          root.querySelector(".print-frame-footer")].filter(Boolean)) {
        // Only nested fixed elements are normalized. Frappe's own fixed
        // frame-footer container must stay fixed and is NOT normalized.
        for (const child of fixedLetterheadNodes(node).filter(item => item !== node)) {
          child.setAttribute("data-qorg-print-flow", "single");
          printFlowSources.add(child);
        }
      }
      style.textContent += "@media print{" +
        ".print-repeating-frame>thead>tr>td{padding-bottom:" + (layout.bandSpace.top || 0) + "mm!important;}" +
        ".print-repeating-frame>tfoot>tr>td{height:" + ((layout.bandHeights.bottom || 0) + (layout.bandSpace.bottom || 0)) + "mm!important;}" +
        ".print-frame-footer{min-height:" + (layout.bandHeights.bottom || 0) + "mm!important;}" +
        "[data-qorg-print-flow=single]{position:static!important;inset:auto!important;transform:none!important;}}";
      return;
    }

    // Chromium clips negative-position fixed headers on a short last sheet.
    // A real table header repeats in the page content area and reserves its
    // height in each fragment, including automatically split child tables.
    // Display contents keeps the normal preview layout, without duplicating
    // the original header. Restore the original DOM on every refresh.
    const builderBody = root === document.body;
    const contentRoot = builderBody ? document.createElement("div") : root;
    const frame = document.createElement("table");
    frame.className = "qorg-letterhead-print-frame";

    const body = frame.createTBody();
    const cell = body.insertRow().insertCell();
    movedLetterheadRoots.add(root);
    if (builderBody) {
      contentRoot.className = "qorg-builder-inline-content";
      const children = [...root.children].filter(node => !node.matches("script,style,link,[hidden],." + LETTERHEAD_LAYER));
      root.insertBefore(frame, children[0] || null);
      for (const child of children) {
        movedLetterheadRoots.add(child);
        contentRoot.appendChild(child);
      }
    } else root.parentNode.insertBefore(frame, root);
    cell.appendChild(contentRoot);
    letterheadFrame = {frame, root: contentRoot, builderBody};
    for (const [side, {layer, sources}] of Object.entries(bands)) {
      const group = side === "top" ? frame.createTHead() : frame.createTFoot();
      const bandCell = group.insertRow().insertCell();
      layer.classList.add("print-format");
      layer.style.cssText = "";
      if (side === "bottom") {
        // The fixed copy stays INSIDE the printable area, never beyond the
        // paper margin (which Chromium clips). The repeated tfoot is a
        // spacer so rows cannot occupy the footer/number area on any sheet.
        layer.style.setProperty("min-height", layout.bandHeights.bottom + "mm");
        bandCell.style.setProperty("height", (layout.bandHeights.bottom + layout.bandSpace.bottom) + "mm", "important");
        bandCell.classList.add("qorg-letterhead-footer-spacer");
        document.body.insertBefore(layer, document.body.firstChild);
      } else bandCell.appendChild(layer);
      for (const node of sources) {
        node.setAttribute("data-qorg-repeat-source", side);
        repeatedSources.add(node);
      }
    }
    style.textContent +=
      "@media screen{.qorg-letterhead-print-frame,.qorg-letterhead-print-frame>tbody," +
      ".qorg-letterhead-print-frame>tbody>tr,.qorg-letterhead-print-frame>tbody>tr>td{display:contents!important;}" +
      ".qorg-letterhead-print-frame>thead,.qorg-letterhead-print-frame>tfoot,." + LETTERHEAD_LAYER + "{display:none!important;}}" +
      "@media print{html.qorg-repeated-letterhead-active [data-qorg-repeat-source]{display:none!important;}" +
      ".qorg-letterhead-print-frame{display:table!important;width:100%!important;table-layout:fixed!important;" +
      "border-collapse:collapse!important;border:0!important;margin:0!important;}" +
      ".qorg-letterhead-print-frame>thead{display:table-header-group!important;break-inside:avoid!important;}" +
      ".qorg-letterhead-print-frame>tfoot{display:table-footer-group!important;break-inside:avoid!important;}" +
      ".qorg-letterhead-print-frame>tbody{display:table-row-group!important;}" +
      ".qorg-letterhead-print-frame>thead>tr,.qorg-letterhead-print-frame>tfoot>tr,.qorg-letterhead-print-frame>tbody>tr{display:table-row!important;break-inside:auto!important;}" +
      ".qorg-letterhead-print-frame>thead>tr>td,.qorg-letterhead-print-frame>tfoot>tr>td,.qorg-letterhead-print-frame>tbody>tr>td{display:table-cell!important;" +
      "height:auto!important;vertical-align:top!important;border:0!important;padding:0!important;break-inside:auto!important;}" +
      ".qorg-letterhead-print-frame>thead>tr>td{padding-bottom:" + (layout.bandSpace.top || 0) + "mm!important;}" +
      ".qorg-letterhead-print-frame>tfoot>tr>td.qorg-letterhead-footer-spacer{padding:0!important;height:" +
      ((layout.bandHeights.bottom || 0) + (layout.bandSpace.bottom || 0)) + "mm!important;}" +
      "html.qorg-repeated-letterhead-active .print-format{overflow:visible!important;}" +
      "html.qorg-repeated-letterhead-active ." + LETTERHEAD_LAYER + "{display:block!important;visibility:visible!important;" +
      "position:static!important;width:100%!important;margin:0!important;padding:0!important;box-sizing:border-box!important;}" +
      "html.qorg-repeated-letterhead-active .qorg-repeat-bottom{position:fixed!important;bottom:0!important;top:auto!important;left:0!important;right:0!important;z-index:1000!important;break-inside:avoid!important;}}";
    document.documentElement.classList.add("qorg-repeated-letterhead-active");
  }

  function installPhysicalCounters(config, geometry) {
    if (!document.head) return false;
    const single = prepareSingleLetterhead(config, printRoot());
    config = {...config, nativeCounterBoxes: existingPageCounterBoxes()};
    let bands = prepareRepeatedLetterhead(config, geometry);
    let counters = Boolean(config.enabled && window.CSSMarginRule);
    let layout = physicalLayout(config, geometry, bands, counters);
    if (layout.margins.top + layout.margins.bottom + Object.values(layout.bandHeights).reduce((a,b)=>a+b,0) + Object.values(layout.bandSpace).reduce((a,b)=>a+b,0) > (geometry.physicalHeight || 297) - 20) {
      // Preserve the original layout if the official content is too large for
      // the paper; never hide the only letterhead in this fallback.
      for (const {layer} of Object.values(bands)) { if (layer) { layer.remove(); repeatedLayers.delete(layer); } }
      bands = {};
      layout = physicalLayout(config, geometry, bands, counters);
    }
    if (!counters && !Object.keys(bands).length && !single) return false;
    let style = document.createElement("style");
    style.id = counters ? NATIVE_STYLE_ID : LETTERHEAD_STYLE_ID;
    style.textContent = physicalPageCSS(config, geometry, bands, counters);
    document.head.appendChild(style);
    if (counters && !hasPhysicalCounter(style)) {
      // CSS feature probing must prove a real counter exists before replacing
      // the app's DOM overlay. Repetition can still work with basic @page.
      style.remove();
      counters = false;
      if (!Object.keys(bands).length && !single) return false;
      layout = physicalLayout(config, geometry, bands, false);
      style = document.createElement("style");
      style.id = LETTERHEAD_STYLE_ID;
      style.textContent = physicalPageCSS(config, geometry, bands, false);
      document.head.appendChild(style);
    }
    if (counters && isDeskPreviewFrame() && geometry.physicalWidth && geometry.physicalHeight) {
      const top = Math.max(0, Number(config.page_top_margin ?? 10));
      const bottom = Math.max(0, Number(config.page_bottom_margin ?? 10));
      style.textContent += "@media screen { html.qorg-native-page-counters body {" +
        "width:" + geometry.physicalWidth + "mm!important;min-height:" + geometry.physicalHeight +
        "mm!important;box-sizing:border-box!important;padding-top:" + top +
        "mm!important;padding-bottom:" + bottom + "mm!important;} }";
    }
    if (single && nativeBuilderFrame(printRoot())) style.textContent +=
      "@media print{.print-repeating-frame>thead,.print-repeating-frame>tfoot{display:table-row-group!important;}" +
      ".print-repeating-frame>tfoot>tr>td{visibility:visible!important;}.print-frame-footer{display:none!important;}}";
    if (single) style.textContent += "@media print{[data-qorg-print-flow=hide]{display:none!important;}" +
      "[data-qorg-print-flow=single]{position:static!important;inset:auto!important;transform:none!important;visibility:visible!important;display:block!important;}}";
    document.documentElement.classList.add("qorg-physical-print-layout");
    markTerminalBreak(printRoot());
    style.textContent += "@media print{[data-qorg-terminal-break]{break-after:auto!important;page-break-after:auto!important;}" +
      "html.qorg-physical-print-layout,html.qorg-physical-print-layout body{height:auto!important;min-height:0!important;}" +
      "html.qorg-physical-print-layout .print-format-gutter{min-height:0!important;height:auto!important;}" +
      "html.qorg-native-page-counters .qorg-numbered-print-page{min-height:0!important;}}";
    activateRepeatedLetterhead(style, bands, layout, {...geometry, footerReserve:config.footer_reserve_height, footerGap:config.footer_gap});
    if (counters) document.documentElement.classList.add("qorg-native-page-counters");
    return counters;
  }

  function suspendPreviewFloor() {
    if (!document.documentElement.classList?.contains("qorg-native-page-counters")) return;
    for (const node of managedPages.keys()) {
      node.classList.remove(PHYSICAL_PAGE_CLASS, FALLBACK_ROOT_CLASS);
      node.style.setProperty("min-height", "0", "important");
    }
  }

  function render(config) {
    removeNumbers();
    if (!config || !isPrintView()) return 0;

    const pageInfo = getPageInfo(config);
    const pages = pageInfo.pages;
    const total = pages.length;
    if (!total) return 0;
    const geometry = resolvePageGeometry(config);
    const physicalCounters = installPhysicalCounters(config, geometry);
    if (!config.enabled) return 0;
    // Keep the application preview number visible. If the logical container
    // overflows, its exact physical total is unknown until native print.
    const exceedsSheet = physicalCounters && pages.some(page => page.scrollHeight > geometry.printableHeight * 96 / 25.4 + 2);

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
      number.textContent = getLabel(config, index + 1, exceedsSheet ? "…" : total);
      number.style.setProperty("--qorg-pn-size", String(config.font_size || 10) + "px");
      number.style.setProperty("--qorg-pn-safe", String(config.safe_edge_margin == null ? 3 : config.safe_edge_margin) + "mm");
      applyEffectiveAnchor(number, config, position, anchor);
      page.appendChild(number);
      applyOffsetsAndClamp(number, page, config);
    });

    const count = document.querySelectorAll("." + NUMBER_CLASS).length;
    if (count && !physicalCounters) document.documentElement.classList?.add("qorg-overlay-numbering-active");
    document.documentElement.dataset.qorgPageNumberCount = String(count);
    document.documentElement.dataset.qorgPageContainerSource = pageInfo.source;
    document.documentElement.dataset.qorgPageGeometrySource = geometry.source;
    document.documentElement.dataset.qorgPrintablePageHeight = String(geometry.printableHeight);
    document.documentElement.dataset.qorgPageOrientation = geometry.orientation;
    return count;
  }

  async function refresh() {
    const revision = ++refreshRevision;
    if (nativePrintActive) return 0;
    if (!isPrintView()) { removeNumbers(); return 0; }
    const context = getContext();
    if (!context.doctype || !printRoot()) { removeNumbers(); return 0; }
    const config = await requestSettings(context);
    const current = getContext();
    if (revision !== refreshRevision || nativePrintActive || !isPrintView() || current.doctype !== context.doctype ||
        current.print_format !== context.print_format) return 0;
    return render(config);
  }

  async function prepareAndPrint() {
    if (printGateRunning) return;
    printGateRunning = true;
    try {
      await refresh();
      // Letter Head logos and fonts must be measured after they finish loading.
      if (document.fonts?.ready) await Promise.race([document.fonts.ready, new Promise(resolve => setTimeout(resolve, 1200))]);
      const images = [...(printRoot()?.querySelectorAll?.("img") || [])].filter(img => !img.complete);
      if (images.length) await Promise.race([Promise.allSettled(images.map(img => img.decode?.())), new Promise(resolve => setTimeout(resolve, 1200))]);
      // Let layout and print CSS settle before Chromium snapshots the page.
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      nativePrint();
    } catch (error) {
      console.error("QOrg could not prepare page numbering before print", error);
      nativePrint();
    } finally {
      printGateRunning = false;
      if (!nativePrintActive && isPrintView()) scheduleRefresh(0);
    }
  }

  function installPrintGate() {
    if (window.__qorgNativePrintGateVersion === RUNTIME_VERSION) return;
    window.__qorgNativePrintGateVersion = RUNTIME_VERSION;
    window.print = function qorgPreparedPrint() {
      if (!isPrintView()) return nativePrint();
      void prepareAndPrint();
    };
  }

  function scheduleRefresh(delay) {
    if (nativePrintActive || printGateRunning) return;
    clearTimeout(bootTimer);
    bootTimer = setTimeout(() => {
      refresh().catch((error) => {
        if (!nativePrintActive && isPrintView() && !document.hidden) console.warn("QOrg print policy unavailable; will retry on next preview refresh", error);
      });
    }, delay == null ? 100 : delay);
  }

  function start() {
    if (observer) observer.disconnect();
    if (!isPrintView()) { refreshRevision++; removeNumbers(); return; }
    scheduleRefresh(0);
    const root = printRoot() || document.body;
    observer = new MutationObserver(records => {
      // Rendering the numbering itself must not re-trigger the renderer.
      if (records.some(record => [...record.addedNodes, ...record.removedNodes].some(
        node => ![NATIVE_STYLE_ID, LETTERHEAD_STYLE_ID].includes(node.id) && !node.classList?.contains(NUMBER_CLASS) && !node.classList?.contains(LETTERHEAD_LAYER) && !node.classList?.contains("qorg-letterhead-print-frame") && !movedLetterheadRoots.has(node)))) scheduleRefresh(80);
    });
    observer.observe(root.parentElement || root, { childList: true, subtree: true });
    // Keep observing for delayed format or language changes. The observer is
    // disconnected and replaced when leaving the current print route.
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
    refresh,
    pages: getPages,
    pageInfo: getPageInfo,
    context: getContext,
    geometry: resolvePageGeometry,
    physicalPageCSS,
    physicalLayout,
    version: RUNTIME_VERSION,
    prepareAndPrint,
  };

  window.addEventListener("beforeprint", () => {
    nativePrintActive = true;
    refreshRevision++;
    clearTimeout(bootTimer);
    // beforeprint is synchronous. Render cached settings immediately when
    // available; the print gate has already awaited a fresh render.
    const context = getContext();
    const key = context.doctype + "::" + context.print_format;
    if (cache.has(key)) render(cache.get(key));
    suspendPreviewFloor();
  });
  window.addEventListener("afterprint", () => {
    nativePrintActive = false;
    // Preserve the numbered preview after the native dialog closes.
    if (isPrintView()) scheduleRefresh(0);
    else removeNumbers();
  });
  window.addEventListener("focus", () => { if (isPrintView()) scheduleRefresh(0); });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && isPrintView()) scheduleRefresh(0);
  });
  document.addEventListener("change", event => {
    if (isPrintView() && event.target.closest?.('[data-fieldname="print_format"],[data-fieldname="language"]')) {
      refreshRevision++;
      scheduleRefresh(100);
    }
  }, true);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();

