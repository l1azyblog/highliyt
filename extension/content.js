// highliyt — belgilangan bo'lakni kontekstda izohlash, saqlash va sahifada highlight qilish
(() => {
  if (window.__highliyt) return;
  window.__highliyt = true;

  const MAX_LEN = 1500;
  const PARA = "p, li, td, th, dd, dt, blockquote, figcaption, caption, h1, h2, h3, h4, h5, h6";
  const BLOCKS = PARA + ", article, section, div";
  const SKIP = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "TEMPLATE", "SELECT", "OPTION"]);
  const HTML_NS = "http://www.w3.org/1999/xhtml";
  const STOP = new Set(["of", "and", "the", "for", "in", "on", "to", "a", "an", "by", "with"]);
  const MARK_CSS = "background:rgba(255,214,10,.45);color:inherit;border-radius:2px;cursor:pointer;" +
                   "box-decoration-break:clone;-webkit-box-decoration-break:clone;";

  let host = null, root = null, bubbleEl = null, cardEl = null;
  let sel = null;      // { kind, text, range, context, url, rect, tooLong }
  let result = null;   // izoh natijasi
  let seq = 0;         // eski javoblarni e'tiborsiz qoldirish uchun
  let S = {};          // tarjimalar
  let docCache = null, defsCache = null;
  const highlightInfo = new Map();   // id → { id, kind, title, short, expansion }

  // ---------- yordamchilar ----------
  function send(type, payload = {}) {
    return new Promise((resolve, reject) => {
      const dead = () => reject(new Error(S.extUpdated || "The extension was updated — reload the page."));
      try {
        chrome.runtime.sendMessage({ type, ...payload }, (res) => {
          if (chrome.runtime.lastError || !res) return dead();
          if (res.ok) resolve(res.data);
          else reject(Object.assign(new Error(res.error), { status: res.status }));
        });
      } catch { dead(); }
    });
  }
  const t = (key, vars = {}) => (S[key] || key).replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? "");
  send("strings").then((s) => { S = s || {}; }).catch(() => {});

  function h(tag, attrs = {}, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v);
    }
    for (const c of children.flat()) if (c != null && c !== false) el.append(c);   // matn — textNode, xavfsiz
    return el;
  }

  const collapse = (s) => s.replace(/\s+/g, " ");
  const inside = (e) => host && e.composedPath().includes(host);
  const pageUrl = () => location.origin + location.pathname;
  const docRect = (r) => ({ top: r.top + scrollY, bottom: r.bottom + scrollY, left: r.left + scrollX, right: r.right + scrollX });

  function ensureHost() {
    if (host) return;
    host = document.createElement("highliyt-root");
    host.style.cssText = "all:initial;position:absolute;top:0;left:0;width:0;height:0;z-index:2147483647;";
    root = host.attachShadow({ mode: "closed" });
    root.append(h("style", {}, CSS));
    document.documentElement.append(host);
  }

  // ---------- sahifa matni indeksi (highlight uchun) ----------
  function buildIndex() {
    const nodes = [];
    let text = "";
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
      acceptNode(n) {
        const p = n.parentElement;
        if (!p || SKIP.has(p.tagName) || p.namespaceURI !== HTML_NS) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      nodes.push({ node: n, start: text.length, end: text.length + n.data.length });
      text += n.data;
    }
    return { nodes, text };
  }

  function pointToOffset(index, container, offset) {
    if (container.nodeType === Node.TEXT_NODE) {
      const n = index.nodes.find((x) => x.node === container);
      if (n) return n.start + offset;
    }
    const probe = document.createRange();
    probe.setStart(container, offset);
    for (const n of index.nodes) if (probe.comparePoint(n.node, 0) >= 0) return n.start;
    return index.text.length;
  }

  function makeAnchor(range) {
    try {
      const index = buildIndex();
      const start = pointToOffset(index, range.startContainer, range.startOffset);
      const end = pointToOffset(index, range.endContainer, range.endOffset);
      if (end <= start) return null;
      const exact = index.text.slice(start, end);
      if (!exact.trim() || exact.length > 2000) return null;
      return {
        index, start, end,
        anchor: { exact, prefix: index.text.slice(Math.max(0, start - 40), start), suffix: index.text.slice(end, end + 40), start },
      };
    } catch {
      return null;
    }
  }

  function findAnchor(index, a) {
    if (!a?.exact) return null;
    const pre = a.prefix || "";
    const i = index.text.indexOf(pre + a.exact + (a.suffix || ""));
    if (i >= 0) return [i + pre.length, i + pre.length + a.exact.length];
    // Sahifa biroz o'zgargan bo'lsa: eski joyiga eng yaqin uchrashuv
    let best = -1, bestDist = Infinity;
    for (let j = index.text.indexOf(a.exact); j >= 0; j = index.text.indexOf(a.exact, j + 1)) {
      const dist = Math.abs(j - (a.start || 0));
      if (dist < bestDist) { best = j; bestDist = dist; }
    }
    return best >= 0 ? [best, best + a.exact.length] : null;
  }

  function wrapOffsets(index, start, end, id) {
    for (const n of index.nodes) {
      const a = Math.max(start, n.start), b = Math.min(end, n.end);
      if (a >= b) continue;
      let node = n.node;
      const from = a - n.start, to = b - n.start;
      if (!node.data.slice(from, to).trim()) continue;
      if (to < node.data.length) node.splitText(to);
      if (from > 0) node = node.splitText(from);
      const mark = document.createElement("hl-mark");
      mark.dataset.hlId = id;
      mark.style.cssText = MARK_CSS;
      node.parentNode.insertBefore(mark, node);
      mark.appendChild(node);
    }
  }

  const marksOf = (id) => document.querySelectorAll(`hl-mark[data-hl-id="${CSS.escape(String(id))}"]`);

  function unwrap(id) {
    const parents = new Set();
    marksOf(id).forEach((m) => { parents.add(m.parentNode); m.replaceWith(...m.childNodes); });
    parents.forEach((p) => p?.normalize());
  }

  function relabel(from, to) {
    marksOf(from).forEach((m) => { m.dataset.hlId = to; });
  }

  // ---------- butun matn konteksti ----------
  function docInfo() {
    if (docCache) return docCache;
    const meta = (n) => document.querySelector(`meta[name="${n}"], meta[property="${n}"]`)?.content?.trim() || "";
    const title = meta("citation_title") || meta("og:title") || document.querySelector("h1")?.textContent || document.title;
    let about = meta("citation_abstract") || meta("dc.description") || meta("description") || meta("og:description");
    if (about.length < 120) {
      const abs = document.querySelector("#abstract, .abstract, [class*='abstract' i]");
      const firstP = [...document.querySelectorAll("p")].find((p) => (p.textContent || "").trim().length > 200);
      about = collapse((abs || firstP)?.textContent || about).trim();
    }
    const headings = [...document.querySelectorAll("h2, h3")]
      .map((x) => collapse(x.textContent || "").trim())
      .filter((s) => s && s.length < 120)
      .slice(0, 8);
    docCache = { title: collapse(title || "").trim().slice(0, 300), about: about.slice(0, 800), headings };
    return docCache;
  }

  function initialsOf(words) {
    return words
      .flatMap((w) => w.split(/[-–]/))
      .filter((w) => w && !STOP.has(w.toLowerCase()))
      .map((w) => w[0].toLowerCase())
      .join("");
  }

  /** Sahifadagi qisqartma ta'riflari: "compressed natural gas (CNG)" va "CNG (compressed natural gas)". */
  function pageDefinitions() {
    if (defsCache) return defsCache;
    const text = (document.body?.innerText || "").slice(0, 300000);
    const defs = {};
    for (const m of text.matchAll(/((?:\p{L}[\p{L}'’-]*\s+){1,8})\(([A-Z][A-Za-z0-9]{1,11})\)/gu)) {
      const abbr = m[2];
      if (defs[abbr]) continue;
      const letters = abbr.replace(/[^A-Z]/g, "").toLowerCase();
      if (letters.length < 2) continue;
      const words = m[1].trim().split(/\s+/);
      for (let k = 1; k <= words.length; k++) {
        const cand = words.slice(-k);
        if (initialsOf(cand) === letters) { defs[abbr] = cand.join(" "); break; }
      }
    }
    for (const m of text.matchAll(/(?<![\p{L}\p{N}])([A-Z][A-Za-z0-9]{1,11})\s*\((\p{Ll}[\p{L}'’ -]{3,80})\)/gu)) {
      const abbr = m[1];
      if (defs[abbr]) continue;
      const letters = abbr.replace(/[^A-Z]/g, "").toLowerCase();
      if (letters.length >= 2 && initialsOf(m[2].trim().split(/\s+/)) === letters) defs[abbr] = m[2].trim();
    }
    return (defsCache = defs);
  }

  function relevantDefs(text, context) {
    const out = {};
    const hay = `${text} ${context}`;
    for (const [abbr, full] of Object.entries(pageDefinitions())) {
      const rx = new RegExp(`(?<![\\p{L}\\p{N}])${abbr.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\p{L}\\p{N}])`, "u");
      if (rx.test(hay)) out[abbr] = full;
      if (Object.keys(out).length >= 8) break;
    }
    return out;
  }

  function getContext(range) {
    try {
      let el = range.commonAncestorContainer;
      if (el.nodeType !== 1) el = el.parentElement;
      const block = el.closest(PARA) || el.closest(BLOCKS) || el;
      const full = collapse(block.textContent || "").trim();
      if (full.length <= 1500) return full;
      const before = document.createRange();
      before.setStart(block, 0);
      before.setEnd(range.startContainer, range.startOffset);
      const start = collapse(before.toString()).trimStart().length;
      return full.slice(Math.max(0, start - 700), start + 800).trim();
    } catch {
      return "";
    }
  }

  // ---------- bo'lak turini taxmin qilish (AI keyin aniqlashtiradi) ----------
  function cleanFragment(raw) {
    if (raw.length > 64 || /\s/.test(raw)) return raw;
    const s = raw.replace(/^[\s"'“”‘’(\[{,.;:]+|[\s"'“”‘’)\]},.;:]+$/g, "").replace(/['’]s$/i, "");
    return s || raw;
  }

  function classify(text) {
    const words = text.split(/\s+/).length;
    if (/[=<>≤≥≈±×÷∑∏∫√∂∆∇^]|[₀-₉⁰-⁹]/.test(text)) return "formula";
    if (/\d/.test(text) && /\p{L}/u.test(text) && words <= 3 && text.length <= 40) return "formula";
    if (words <= 6 && text.length <= 80 && !/[.!?]\s/.test(text)) return "term";
    return "passage";
  }

  // ---------- belgilash ----------
  function onSelection() {
    const s = window.getSelection();
    if (!s || s.isCollapsed || !s.rangeCount) return;
    const raw = collapse(s.toString()).trim();
    if (!raw || !/[\p{L}\p{N}]/u.test(raw)) return;

    const range = s.getRangeAt(0);
    const node = range.commonAncestorContainer;
    const anchorEl = node.nodeType === 1 ? node : node.parentElement;
    if (anchorEl?.closest("input, textarea, [contenteditable]:not([contenteditable='false'])")) return;

    const r = range.getBoundingClientRect();
    if (!r.width && !r.height) return;

    const text = cleanFragment(raw);
    sel = {
      kind: classify(text),
      text: text.slice(0, MAX_LEN),
      range: range.cloneRange(),
      context: getContext(range),
      url: pageUrl(),
      rect: docRect(r),
      tooLong: raw.length > MAX_LEN,
    };
    showBubble();
  }

  document.addEventListener("mouseup", (e) => {
    if (e.button !== 0 || inside(e)) return;
    setTimeout(onSelection, 0);
  }, true);

  document.addEventListener("keyup", (e) => {
    if (e.shiftKey && !inside(e)) setTimeout(onSelection, 0);   // klaviatura bilan belgilash
  }, true);

  document.addEventListener("mousedown", (e) => {
    if (inside(e)) return;
    hideBubble();
    closeCard();
  }, true);

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { hideBubble(); closeCard(); }
  }, true);

  document.addEventListener("click", (e) => {
    const mark = e.target instanceof Element ? e.target.closest("hl-mark") : null;
    if (!mark || inside(e) || mark.closest("a") || !window.getSelection().isCollapsed) return;
    e.preventDefault();
    e.stopPropagation();
    openMarkCard(mark);
  }, true);

  // ---------- bubble ----------
  function showBubble() {
    ensureHost();
    hideBubble();
    bubbleEl = h("button", {
      class: "hl-bubble",
      title: "highliyt",
      onmousedown: (e) => e.preventDefault(),   // belgilash yo'qolmasin
      onclick: openCard,
    }, "h.");
    bubbleEl.style.top = `${sel.rect.bottom + 6}px`;
    bubbleEl.style.left = `${Math.min(sel.rect.right, scrollX + innerWidth - 48)}px`;
    root.append(bubbleEl);
  }

  function hideBubble() { bubbleEl?.remove(); bubbleEl = null; }

  // ---------- karta ----------
  function closeCard() {
    seq++;
    cardEl?.remove();
    cardEl = null;
  }

  function place(el, rect) {
    const W = Math.min(380, innerWidth - 16);
    el.style.width = `${W}px`;
    el.style.left = `${Math.min(Math.max(rect.left, scrollX + 8), scrollX + innerWidth - W - 8)}px`;
    const spaceBelow = scrollY + innerHeight - rect.bottom;
    if (spaceBelow < 300 && rect.top - scrollY > 300) {
      el.style.top = `${rect.top - 10}px`;
      el.style.transform = "translateY(-100%)";
    } else {
      el.style.top = `${rect.bottom + 10}px`;
    }
  }

  function header(kind, title) {
    const badge = h("span", { class: "hl-badge" }, t(kind));
    const head = h("div", { class: "hl-head" },
      badge,
      h("span", { class: "hl-title", title }, title),
      h("button", { class: "hl-x", title: t("close"), onclick: closeCard }, "×"));
    return { head, badge };
  }

  function openCard() {
    hideBubble();
    closeCard();
    ensureHost();
    const my = ++seq;
    const s = sel;
    result = null;

    const { head, badge } = header(s.kind, s.text);
    const body = h("div", { class: "hl-body" });
    const footer = h("div", { class: "hl-footer" });
    cardEl = h("div", { class: "hl-card", role: "dialog" }, head, body, footer);
    root.append(cardEl);
    place(cardEl, s.rect);

    if (s.tooLong) {
      body.append(h("div", { class: "hl-error" }, t("tooLong", { n: MAX_LEN })));
      footer.remove();
      return;
    }
    const defs = relevantDefs(s.text, s.context);
    const local = defs[s.text];
    if (local) body.append(h("div", { class: "hl-expansion" }, local), h("div", { class: "hl-muted hl-small" }, t("definedInText")));
    body.append(h("div", { class: "hl-muted hl-loading" }, t("loading")));
    load(s, my, body, footer, defs, badge);
  }

  async function load(s, my, body, footer, defs, badge) {
    try {
      const r = await send("explain", { text: s.text, kind: s.kind, context: s.context, doc: docInfo(), defs });
      if (my !== seq) return;
      result = r;
      badge.textContent = t(r.type);
      body.replaceChildren(renderResult(r));
      renderFooter(footer, s, my);
    } catch (e) {
      if (my !== seq) return;
      body.querySelector(".hl-loading")?.remove();
      body.append(h("div", { class: "hl-error" }, e.message));
      footer.remove();
    }
  }

  function renderResult(r) {
    const wrap = h("div", { class: "hl-result" });
    if (r.expansion) wrap.append(h("div", { class: "hl-expansion" }, r.expansion));
    if (r.phonetic) wrap.append(h("div", { class: "hl-muted" }, r.phonetic));
    if (r.explanation) wrap.append(h("p", { class: "hl-text" }, r.explanation));
    else if (r.short && !r.senses?.length) wrap.append(h("p", { class: "hl-text" }, r.short));
    if (r.senses?.length) {
      wrap.append(h("ol", { class: "hl-senses" }, r.senses.map((x) =>
        h("li", {}, x.part_of_speech ? h("em", {}, `${x.part_of_speech} — `) : null, x.definition || ""))));
    }
    if (r.examples?.length) wrap.append(h("div", { class: "hl-muted hl-small" }, r.examples[0]));
    if (r.tags?.length) wrap.append(h("div", { class: "hl-tags" }, r.tags.map((x) => h("span", { class: "hl-tag" }, "#" + x))));
    const src = r.source === "ai" ? t("sourceAi", { model: r.model || "" })
      : r.source === "dictionary" ? t("sourceDictionary") : t("definedInText");
    wrap.append(h("div", { class: "hl-muted hl-small hl-source" }, src));
    return wrap;
  }

  // ---------- saqlash ----------
  async function renderFooter(footer, s, my) {
    footer.replaceChildren(h("span", { class: "hl-muted hl-small" }, t("loadingNotebooks")));
    let nb;
    try {
      nb = await send("notebooks");
    } catch (e) {
      if (my === seq) footer.replaceChildren(h("span", { class: "hl-muted hl-small" }, e.message));
      return;
    }
    if (my !== seq) return;
    if (!nb.list.length) { footer.replaceChildren(newNotebookForm(footer, s, my)); return; }

    const select = h("select", { class: "hl-select" },
      nb.list.map((n) => h("option", { value: String(n.id) }, n.name)),
      h("option", { value: "__new" }, t("newNotebook")));
    if (nb.lastId != null) select.value = String(nb.lastId);
    select.addEventListener("change", () => {
      if (select.value === "__new") footer.replaceChildren(newNotebookForm(footer, s, my));
    });
    const hlBtn = h("button", { class: "hl-btn hl-primary" }, t("highlightSave"));
    const saveBtn = h("button", { class: "hl-btn" }, t("save"));
    const btns = [hlBtn, saveBtn];
    hlBtn.addEventListener("click", () => save(footer, s, my, select.value, true, btns));
    saveBtn.addEventListener("click", () => save(footer, s, my, select.value, false, btns));
    footer.replaceChildren(select, h("div", { class: "hl-row" }, hlBtn, saveBtn));
  }

  function newNotebookForm(footer, s, my) {
    const input = h("input", { class: "hl-input", placeholder: t("notebookName"), maxlength: "100" });
    const err = h("div", { class: "hl-error hl-small" });
    const btn = h("button", {
      class: "hl-btn",
      onclick: async () => {
        btn.disabled = true;
        err.textContent = "";
        try {
          await send("createNotebook", { name: input.value });
          if (my === seq) renderFooter(footer, s, my);
        } catch (e) {
          btn.disabled = false;
          err.textContent = e.message;
        }
      },
    }, t("create"));
    input.addEventListener("keydown", (e) => {
      e.stopPropagation();   // sahifa klaviatura yorliqlari ushlab qolmasin
      if (e.key === "Enter") btn.click();
    });
    setTimeout(() => input.focus(), 0);
    return h("div", { class: "hl-col" }, h("div", { class: "hl-row" }, input, btn), err);
  }

  async function save(footer, s, my, notebookId, withHighlight, btns) {
    if (!result || !notebookId || notebookId === "__new") return;
    footer.querySelector(".hl-error")?.remove();
    btns.forEach((b) => { b.disabled = true; });
    btns[withHighlight ? 0 : 1].textContent = t("saving");

    let anchor = null;
    const tempId = `tmp-${my}`;
    if (withHighlight) {
      const a = makeAnchor(s.range);
      if (a) { anchor = a.anchor; wrapOffsets(a.index, a.start, a.end, tempId); }
    }

    const r = result;
    try {
      const { id } = await send("saveItem", {
        notebookId, kind: r.type, text: s.text, title: r.title,
        meaning: {
          short: r.short, explanation: r.explanation, expansion: r.expansion, senses: r.senses,
          examples: r.examples, phonetic: r.phonetic, source: r.source === "ai" ? "ai" : r.source,
        },
        context: s.context, url: s.url, docTitle: docInfo().title, highlight: anchor, tags: r.tags,
      });
      if (anchor && id != null) {
        relabel(tempId, String(id));
        highlightInfo.set(String(id), { id, kind: r.type, title: r.title, short: r.short, expansion: r.expansion });
      }
      if (my !== seq) return;
      footer.replaceChildren(h("div", { class: "hl-row hl-center" },
        h("span", { class: "hl-ok" }, t("saved")),
        id != null ? h("button", { class: "hl-btn", onclick: () => send("openItem", { id }) }, t("open")) : null));
    } catch (e) {
      if (anchor) unwrap(tempId);
      if (my !== seq) return;
      btns.forEach((b) => { b.disabled = false; });
      btns[0].textContent = t("highlightSave");
      btns[1].textContent = t("save");
      footer.append(h("div", { class: "hl-error hl-small" }, e.message));
    }
  }

  // ---------- saqlangan belgini bosganda ----------
  function openMarkCard(mark) {
    hideBubble();
    closeCard();
    ensureHost();
    seq++;
    const id = mark.dataset.hlId;
    const info = highlightInfo.get(id) || {};
    const { head } = header(info.kind || "term", info.title || collapse(mark.textContent || ""));
    const body = h("div", { class: "hl-body" },
      info.expansion ? h("div", { class: "hl-expansion" }, info.expansion) : null,
      info.short ? h("p", { class: "hl-text" }, info.short) : null);
    const removeBtn = h("button", { class: "hl-btn" }, t("remove"));
    removeBtn.addEventListener("click", async () => {
      removeBtn.disabled = true;
      try {
        await send("removeItem", { id });
        unwrap(id);
        highlightInfo.delete(id);
        closeCard();
      } catch (e) {
        removeBtn.disabled = false;
        body.append(h("div", { class: "hl-error hl-small" }, e.message));
      }
    });
    const footer = h("div", { class: "hl-footer" }, h("div", { class: "hl-row" },
      h("button", { class: "hl-btn hl-primary", onclick: () => send("openItem", { id }) }, t("open")),
      removeBtn));
    cardEl = h("div", { class: "hl-card", role: "dialog" }, head, body, footer);
    root.append(cardEl);
    place(cardEl, docRect(mark.getBoundingClientRect()));
  }

  // ---------- sahifa ochilganda belgilarni tiklash ----------
  function applyHighlights(list) {
    const missing = [];
    for (const item of list) {
      const id = String(item.id);
      highlightInfo.set(id, item);
      if (marksOf(id).length) continue;
      const index = buildIndex();
      const pos = findAnchor(index, item.highlight);
      if (pos) wrapOffsets(index, pos[0], pos[1], id);
      else missing.push(item);
    }
    return missing;
  }

  async function restoreHighlights() {
    if (!document.body) return;
    if (window.top !== window && (document.body.innerText || "").length < 1500) return;   // reklama iframe'lari
    let list;
    try {
      list = await send("highlights", { url: pageUrl() });
    } catch {
      return;
    }
    if (!list?.length) return;
    const missing = applyHighlights(list);
    if (missing.length) setTimeout(() => applyHighlights(missing), 3000);   // kech yuklanadigan matn uchun
  }
  setTimeout(restoreHighlights, 800);

  // ---------- uslub ----------
  const CSS = `
    :host { all: initial; }
    * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
    .hl-bubble { position:absolute; height:28px; padding:0 11px; border:none; border-radius:999px; cursor:pointer;
      background:#0B0B1A; color:#fff; font-size:13px; font-weight:700; letter-spacing:-.02em;
      box-shadow:0 4px 14px rgba(0,0,0,.25); }
    .hl-bubble:hover { background:#3B7BFF; }
    .hl-card { position:absolute; background:#fff; color:#111114; border:1px solid #E4E4E7; border-radius:14px;
      box-shadow:0 16px 40px rgba(16,24,40,.18); font-size:14px; line-height:1.55; overflow:hidden; }
    .hl-head { display:flex; align-items:center; gap:8px; padding:12px 14px; border-bottom:1px solid #F0F0F2; }
    .hl-badge { flex:none; padding:2px 8px; border-radius:6px; background:#E8F0FF; color:#2563EB; font-size:11px; font-weight:600; }
    .hl-title { flex:1; min-width:0; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    .hl-x { border:none; background:none; color:#888; font-size:20px; line-height:1; cursor:pointer; padding:0 4px; }
    .hl-body { padding:12px 14px; max-height:320px; overflow:auto; }
    .hl-expansion { font-weight:700; margin-bottom:4px; }
    .hl-text { margin:0 0 8px; white-space:pre-wrap; }
    .hl-senses { margin:4px 0 8px; padding-left:20px; }
    .hl-senses em { color:#2563EB; font-style:normal; }
    .hl-tags { display:flex; flex-wrap:wrap; gap:4px; margin:6px 0; }
    .hl-tag { padding:1px 8px; border:1px solid #E4E4E7; border-radius:6px; font-size:12px; }
    .hl-source { margin-top:6px; }
    .hl-footer { display:flex; flex-direction:column; gap:8px; padding:12px 14px; border-top:1px solid #F0F0F2; background:#FAFAFA; }
    .hl-row { display:flex; gap:8px; align-items:center; }
    .hl-row > .hl-btn, .hl-row > .hl-input { flex:1; }
    .hl-center { justify-content:space-between; }
    .hl-center > .hl-btn { flex:none; }
    .hl-col { display:flex; flex-direction:column; gap:4px; }
    .hl-select, .hl-input { width:100%; min-width:0; height:36px; padding:0 10px; border:1px solid #D4D4D8; border-radius:9px;
      background:#fff; color:inherit; font-size:13px; }
    .hl-btn { height:36px; padding:0 12px; border:1px solid #D4D4D8; border-radius:9px; background:#fff; color:inherit;
      font-size:13px; font-weight:500; cursor:pointer; white-space:nowrap; }
    .hl-btn:disabled { opacity:.6; cursor:default; }
    .hl-primary { background:#3B7BFF; border-color:#3B7BFF; color:#fff; }
    .hl-muted { color:#71717A; }
    .hl-small { font-size:12px; }
    .hl-error { color:#DC2626; }
    .hl-ok { color:#15803D; font-weight:600; }
    @media (prefers-color-scheme: dark) {
      .hl-card { background:#1C1C1F; color:#EEE; border-color:#333; }
      .hl-head, .hl-footer { border-color:#2A2A2E; }
      .hl-footer { background:#161618; }
      .hl-select, .hl-input, .hl-btn { background:#26262A; border-color:#3A3A40; }
      .hl-primary { background:#3B7BFF; border-color:#3B7BFF; }
      .hl-badge { background:#1E2A4A; color:#9FB4FF; }
      .hl-tag { border-color:#3A3A40; }
      .hl-muted { color:#A1A1AA; }
    }
  `;
})();
