import { SERVER, SITE_COOKIE } from "./config.js";
import { AIError, PROVIDERS, complete, listModels } from "./providers.js";
import { LANG_NAMES, STRINGS } from "./i18n.js";

const local = chrome.storage.local;
const POPUP_ONLY = new Set(["login", "logout", "testKey", "listModels"]);
const KINDS = ["term", "formula", "passage"];
const SERVER_HOST = new URL(SERVER).hostname;
let notebookCache = null; // { at, list }
let uiLang = "en";

const ready = local.get("uiLang").then(({ uiLang: l }) => { if (STRINGS[l]) uiLang = l; });
chrome.storage.onChanged.addListener((ch, area) => {
  if (area === "local" && ch.uiLang) uiLang = STRINGS[ch.uiLang.newValue] ? ch.uiLang.newValue : "en";
});

class AppError extends Error {
  constructor(message, status = 0) { super(message); this.status = status; }
}
const T = (key, vars = {}) =>
  (STRINGS[uiLang]?.[key] ?? STRINGS.en[key] ?? key).replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? "");
const clip = (s, n) => (s || "").slice(0, n);

// ---------------- Server API ----------------
async function api(path, { method = "GET", body, auth = "required" } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth === "required") {
    const { token } = await local.get("token");
    if (!token) throw new AppError(T("loginRequired"), 401);
    headers.Authorization = `Bearer ${token}`;
  }
  let res;
  try {
    res = await fetch(SERVER + path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  } catch {
    throw new AppError(T("serverDown"));
  }
  const data = await res.json().catch(() => null);
  if (res.status === 401 && headers.Authorization) {
    await clearSession();
    throw new AppError(T("sessionExpired"), 401);
  }
  if (!res.ok) throw new AppError(serverError(data) || T("serverError", { status: res.status }), res.status);
  return data;
}

function serverError(data) {
  if (!data) return "";
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) return data.detail.map((d) => d.msg).join("; ");
  return "";
}

// ---------------- Sessiya (sayt bilan sinxron) ----------------
async function setSession(token) {
  await local.set({ token });
  notebookCache = null;
  try {
    const user = await api("/api/me");
    const { uiLang: chosen } = await local.get("uiLang");
    await local.set({ user, ...(chosen ? {} : { uiLang: STRINGS[user?.lang] ? user.lang : "en" }) });
    return user;
  } catch (e) {
    await clearSession({ keepCookie: true });
    throw e;
  }
}

async function clearSession({ keepCookie = false } = {}) {
  notebookCache = null;
  await local.remove(["token", "user", "lastNotebookId"]);
  if (!keepCookie) await chrome.cookies.remove({ url: SERVER, name: SITE_COOKIE }).catch(() => {});
}

async function setSiteCookie(token) {
  try {
    await chrome.cookies.set({
      url: SERVER, name: SITE_COOKIE, value: token, path: "/",
      httpOnly: true, secure: SERVER.startsWith("https://"), sameSite: "lax",
      expirationDate: Math.floor(Date.now() / 1000) + 30 * 86400,
    });
  } catch (e) {
    console.warn("Sayt cookie'sini o'rnatib bo'lmadi:", e);
  }
}

let syncing = null;
function syncFromCookie() {
  syncing ??= (async () => {
    try {
      const cookie = await chrome.cookies.get({ url: SERVER, name: SITE_COOKIE }).catch(() => null);
      const { token } = await local.get("token");
      if (!cookie) {
        if (token) await clearSession({ keepCookie: true });   // saytdan chiqildi
        return;
      }
      if (cookie.value !== token) await setSession(cookie.value).catch(() => {});   // saytga kirildi
    } finally {
      syncing = null;
    }
  })();
  return syncing;
}

chrome.cookies.onChanged.addListener(({ cookie, removed, cause }) => {
  if (cookie.name !== SITE_COOKIE || cookie.domain.replace(/^\./, "") !== SERVER_HOST) return;
  if (removed && cause === "overwrite") return;
  syncFromCookie();
});
chrome.runtime.onStartup.addListener(syncFromCookie);
chrome.runtime.onInstalled.addListener(async () => {
  // Eski (faqat Gemini) sozlamalarni yangi formatga ko'chirish
  const old = await local.get(["geminiKey", "geminiModel", "explainLang", "ai"]);
  if (!old.ai && old.geminiKey) {
    await local.set({
      ai: { provider: "gemini", keys: { gemini: old.geminiKey },
            models: old.geminiModel ? { gemini: old.geminiModel } : {}, base: "" },
    });
  }
  await local.remove(["geminiKey", "geminiModel"]);
  if (!old.explainLang) await local.set({ explainLang: "en" });
  syncFromCookie();
});

async function login({ email, password }) {
  email = (email || "").trim();
  if (!email || !password) throw new AppError(T("emailPassword"));
  const data = await api("/api/login", { method: "POST", body: { email, password, remember: true }, auth: "none" });
  if (!data?.token) throw new AppError(T("noToken"));
  const user = await setSession(data.token);
  await setSiteCookie(data.token);
  return user;
}

async function logout() {
  try { await api("/api/logout", { method: "POST" }); } catch { /* baribir chiqamiz */ }
  await clearSession();
}

// ---------------- Daftarlar va yozuvlar ----------------
async function getNotebooks({ force } = {}) {
  if (!force && notebookCache && Date.now() - notebookCache.at < 60_000) return withLast(notebookCache.list);
  const data = await api("/api/notebooks");
  const list = (Array.isArray(data) ? data : []).map((n) => ({ id: n.id, name: n.name }));
  notebookCache = { at: Date.now(), list };
  return withLast(list);
}

async function withLast(list) {
  const { lastNotebookId } = await local.get("lastNotebookId");
  const valid = list.some((n) => n.id === lastNotebookId);
  return { list, lastId: valid ? lastNotebookId : list[0]?.id ?? null };
}

async function createNotebook({ name }) {
  name = clip((name || "").trim(), 100);
  if (!name) throw new AppError(T("notebookNameRequired"));
  const nb = await api("/api/notebooks", { method: "POST", body: { name } });
  if (nb?.id != null) await local.set({ lastNotebookId: nb.id });
  return getNotebooks({ force: true });
}

async function saveItem({ notebookId, kind, text, title, meaning, context, url, docTitle, highlight, tags }) {
  const nid = Number(notebookId);
  if (!nid) throw new AppError(T("chooseNotebook"));
  try {
    const data = await api("/api/items", {
      method: "POST",
      body: {
        notebook_id: nid,
        kind: KINDS.includes(kind) ? kind : "passage",
        text: clip(text, 2000),
        title: clip(title, 200) || null,
        meaning,
        context: clip(context, 2000) || null,
        source_url: url && url.length <= 2000 ? url : null,
        doc_title: clip(docTitle, 300) || null,
        highlight: highlight || null,
        tags: (tags || []).slice(0, 10),
      },
    });
    await local.set({ lastNotebookId: nid });
    return { id: data?.id ?? null };
  } catch (e) {
    if (e.status === 404) {          // daftar saytda o'chirilgan
      notebookCache = null;
      await local.remove("lastNotebookId");
    }
    throw e;
  }
}

async function highlights({ url }) {
  const { token } = await local.get("token");
  if (!token || !url) return [];
  try {
    return await api(`/api/highlights?url=${encodeURIComponent(url)}`);
  } catch {
    return [];
  }
}

function numericItemId(value) {
  const id = typeof value === "number" ? value
    : typeof value === "string" && /^\d+$/.test(value) ? Number(value) : NaN;
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

async function resolveItemId(value, sender) {
  const id = numericItemId(value);
  if (id !== null) return id;

  const label = String(value ?? "").trim().toLocaleLowerCase();
  const url = sender?.tab?.url;
  if (label && url) {
    const items = await highlights({ url });
    const matches = items.filter((item) => [item.title, item.highlight?.exact].some((text) =>
      typeof text === "string" && text.trim().toLocaleLowerCase() === label));
    const ids = [...new Set(matches.map((item) => numericItemId(item.id)).filter((itemId) => itemId !== null))];
    if (ids.length === 1) return ids[0];
  }

  throw new AppError("Could not identify this saved highlight. Reload the page and try again.");
}

async function removeItem({ id }, sender) {
  const itemId = await resolveItemId(id, sender);
  await api(`/api/items/${itemId}`, { method: "DELETE" });
  notebookCache = null;
  return { ok: true };
}

// ---------------- AI ----------------
async function aiSettings() {
  const { ai } = await local.get("ai");
  const p = PROVIDERS[ai?.provider];
  if (!p) return null;
  const key = ai.keys?.[ai.provider] || "";
  const model = ai.models?.[ai.provider] || p.suggest[0] || "";
  if ((!key && !p.keyOptional) || !model) return null;
  if (ai.provider === "custom" && !ai.base) return null;
  return { provider: ai.provider, key, model, base: ai.provider === "custom" ? ai.base : "" };
}

function aiError(e) {
  if (e instanceof AppError) return e;
  if (!(e instanceof AIError)) return new AppError(T("unknown"));
  const map = { key: "aiKeyBad", limit: "aiLimit", model: "aiModel", network: "aiNetwork", blocked: "aiBlocked" };
  if (map[e.code]) return new AppError(T(map[e.code]), e.status);
  return new AppError(T("aiError", { status: e.status }) + (e.detail ? `: ${e.detail.slice(0, 160)}` : ""), e.status);
}

function buildPrompt({ text, kind, context, doc, defs }, lang) {
  const system = `You help readers understand difficult fragments of what they read (articles, papers, reports, documentation).
Answer in ${LANG_NAMES[lang]}. Decide what the FRAGMENT means in THIS document: prefer the field-specific meaning that fits the DOCUMENT and PARAGRAPH over the everyday one. If the page itself defines the fragment, follow that definition.

Return ONLY one JSON object, no markdown:
{"type": "term" | "formula" | "passage", "expansion": string or null, "title": string, "short": string, "explanation": string, "tags": [string]}

- type: "formula" for equations, units, chemical or math notation (e.g. MtCO2eq, E = mc^2); "term" for words, names and abbreviations; "passage" for sentences.
- expansion: the full form if the fragment is an abbreviation, unit or symbol, in the document's language; otherwise null.
- title: a short label for a notebook (max 80 characters): the fragment itself, plus a translation in brackets if the answer language differs.
- short: one sentence with the meaning in this document.
- explanation: 2-4 short, plain sentences for a first-year student. Explain the meaning, not the grammar. Keep technical terms in their original form in brackets. No markdown.
- tags: 2-3 topic tags in English, lowercase, words joined by "-".`;

  const parts = [];
  if (doc.title) parts.push(`DOCUMENT TITLE: ${clip(doc.title, 200)}`);
  if (doc.about) parts.push(`ABOUT THE DOCUMENT: ${clip(doc.about, 800)}`);
  if (doc.headings?.length) parts.push(`SECTIONS: ${doc.headings.slice(0, 8).join(" | ")}`);
  const d = Object.entries(defs || {}).slice(0, 8);
  if (d.length) parts.push(`DEFINED IN THE PAGE: ${d.map(([a, b]) => `${a} = ${b}`).join("; ")}`);
  parts.push(`PARAGRAPH:\n"""${clip(context, 1500)}"""`);
  parts.push(`FRAGMENT (${kind}):\n"""${clip(text, 1500)}"""`);
  return { system, user: parts.join("\n\n") };
}

function parseJson(text) {
  const s = text.replace(/```(?:json)?/gi, "").trim();
  const a = s.indexOf("{");
  const b = s.lastIndexOf("}");
  if (a < 0 || b <= a) throw new Error("no json");
  return JSON.parse(s.slice(a, b + 1));
}

function normalize(d, { text, kind }) {
  const str = (v, n) => (typeof v === "string" ? v.trim().slice(0, n) : "");
  const explanation = str(d.explanation, 4000);
  const short = str(d.short, 400) || explanation.split(/(?<=[.!?])\s/)[0] || "";
  if (!explanation && !short) throw new AppError(T("aiEmpty"));
  let expansion = str(d.expansion, 200);
  if (!expansion || expansion.toLowerCase() === "null") expansion = null;
  const tags = Array.isArray(d.tags)
    ? d.tags.map((x) => str(x, 32).toLowerCase().replace(/\s+/g, "-")).filter(Boolean).slice(0, 3)
    : [];
  return {
    type: KINDS.includes(d.type) ? d.type : kind,
    title: str(d.title, 120) || text.slice(0, 120),
    short, explanation, expansion, tags, senses: [], examples: [], phonetic: null,
  };
}

async function aiExplain(cfg, req, lang) {
  const { system, user } = buildPrompt(req, lang);
  let out;
  try {
    out = await complete(cfg, system, user);
  } catch (e) {
    throw aiError(e);
  }
  if (!out.trim()) throw new AppError(T("aiEmpty"));
  let data;
  try {
    data = parseJson(out);
  } catch {
    throw new AppError(T("aiBadJson"));
  }
  return normalize(data, req);
}

function dictResult(d, expansion) {
  return {
    type: "term", title: d.word, short: d.senses[0].definition, explanation: "",
    expansion: expansion || null, tags: [], senses: d.senses, examples: d.examples || [],
    phonetic: d.phonetic || null, source: "dictionary",
  };
}

async function explain(payload) {
  const text = clip((payload.text || "").trim(), 1500);
  const kind = KINDS.includes(payload.kind) ? payload.kind : "passage";
  const req = { text, kind, context: payload.context || "", doc: payload.doc || {}, defs: payload.defs || {} };

  const cfg = await aiSettings();
  if (cfg) {
    const { explainLang } = await local.get("explainLang");
    const lang = LANG_NAMES[explainLang] ? explainLang : "en";
    return { ...(await aiExplain(cfg, req, lang)), source: "ai", model: cfg.model };
  }

  // AI kaliti yo'q: lug'at (bitta inglizcha so'z) yoki sahifadagi ta'rif
  const def = req.defs[text] || null;
  if (kind !== "passage" && /^[\p{L}'’-]{1,64}$/u.test(text)) {
    const d = await api("/api/lookup", { method: "POST", body: { text }, auth: "none" }).catch(() => null);
    if (d?.found && d.senses?.length) return dictResult(d, def);
  }
  if (def) {
    return { type: kind, title: text, short: def, explanation: "", expansion: def, tags: [],
             senses: [], examples: [], phonetic: null, source: "page" };
  }
  throw new AppError(kind === "passage" ? T("needKey") : T("notFoundAddKey"));
}

// Popup uchun: modellar ro'yxati va kalitni tekshirish (token sarflamaydi)
async function resolveCfg({ provider, key, base }) {
  const p = PROVIDERS[provider];
  if (!p) throw new AppError(T("unknown"));
  let k = (key || "").trim();
  if (!k) {
    const { ai } = await local.get("ai");
    k = ai?.keys?.[provider] || "";
  }
  if (!k && !p.keyOptional) throw new AppError(T("needKeyField"));
  if (provider === "custom" && !base) throw new AppError(T("needBase"));
  return { provider, key: k, base: provider === "custom" ? base : "" };
}

async function popupListModels(args) {
  const cfg = await resolveCfg(args);
  try {
    return await listModels(cfg);
  } catch (e) {
    throw aiError(e);
  }
}

async function testKey(args) {
  const models = await popupListModels(args);
  const m = (args.model || "").trim().replace(/^models\//, "");
  if (!m) throw new AppError(T("needModel"));
  if (models.length && !models.includes(m)) throw new AppError(T("modelNotInList", { model: m }));
  return { model: m };
}

// ---------------- Xabarlar ----------------
const handlers = {
  strings: async () => ({ ...STRINGS.en, ...STRINGS[uiLang] }),
  status: async () => {
    await syncFromCookie();
    const s = await local.get(["token", "user", "uiLang"]);
    return { loggedIn: !!s.token, user: s.user ?? null, uiLang: STRINGS[s.uiLang] ? s.uiLang : "en" };
  },
  login, logout, testKey, explain, createNotebook, saveItem, highlights, removeItem,
  listModels: popupListModels,
  notebooks: getNotebooks,
  openItem: async ({ id }, sender) => {
    const itemId = await resolveItemId(id, sender);
    await chrome.tabs.create({ url: `${SERVER}/item/${itemId}` });
  },
};

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  const handler = handlers[msg?.type];
  if (!handler) return false;
  if (POPUP_ONLY.has(msg.type) && sender.tab) {
    sendResponse({ ok: false, error: T("noPermission") });
    return false;
  }
  ready
    .then(() => handler(msg, sender))
    .then(
      (data) => sendResponse({ ok: true, data: data ?? null }),
      (err) => sendResponse({ ok: false, error: err?.message || String(err), status: err?.status ?? 0 }),
    );
  return true; // javob asinxron
});