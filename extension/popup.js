import { SERVER } from "./config.js";
import { PROVIDERS } from "./providers.js";
import { STRINGS } from "./i18n.js";

const $ = (id) => document.getElementById(id);
const local = chrome.storage.local;
let lang = "en";
let ai = { provider: "gemini", keys: {}, models: {}, base: "" };

const T = (k, v = {}) => (STRINGS[lang]?.[k] ?? STRINGS.en[k] ?? k).replace(/\{(\w+)\}/g, (_, x) => v[x] ?? "");

function send(type, payload = {}) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendMessage({ type, ...payload }, (res) => {
      if (chrome.runtime.lastError) return reject(new Error(chrome.runtime.lastError.message));
      res?.ok ? resolve(res.data) : reject(new Error(res?.error || T("unknown")));
    });
  });
}

function msg(el, text, kind = "") {
  el.textContent = text;
  el.className = `msg ${kind}`;
}

function applyStrings() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = T(el.dataset.t); });
  document.querySelectorAll("[data-ph]").forEach((el) => { el.placeholder = T(el.dataset.ph); });
}

function fillModels(list) {
  $("models").replaceChildren(...list.map((m) => new Option(m, m)));
}

function renderAi() {
  const sel = $("provider");
  if (!sel.options.length) for (const [id, p] of Object.entries(PROVIDERS)) sel.append(new Option(p.label, id));
  if (!PROVIDERS[ai.provider]) ai.provider = "gemini";
  sel.value = ai.provider;
  const p = PROVIDERS[ai.provider];
  const hasKey = !!ai.keys?.[ai.provider];
  $("baseRow").hidden = ai.provider !== "custom";
  $("base").value = ai.base || "";
  $("key").value = "";
  $("key").placeholder = hasKey ? T("keySaved") : (p.keyHint || T("optional"));
  $("removeKey").hidden = !hasKey;
  $("model").value = ai.models?.[ai.provider] || p.suggest[0] || "";
  fillModels(p.suggest);
  $("keyLink").hidden = !p.keyUrl;
  if (p.keyUrl) $("keyLink").href = p.keyUrl;
}

async function refresh() {
  const st = await send("status").catch(() => ({ loggedIn: false, user: null, uiLang: "en" }));
  const s = await local.get(["ai", "explainLang"]);
  lang = STRINGS[st.uiLang] ? st.uiLang : "en";
  applyStrings();

  $("loggedIn").hidden = !st.loggedIn;
  $("loggedOut").hidden = st.loggedIn;
  $("name").textContent = st.user?.name ?? "";
  $("who").textContent = st.user?.email ?? "";
  $("avatar").textContent = (st.user?.name || st.user?.email || "?").slice(0, 1).toUpperCase();

  ai = { provider: "gemini", keys: {}, models: {}, base: "", ...(s.ai || {}) };
  $("explainLang").value = s.explainLang || "en";
  $("uiLang").value = lang;
  renderAi();
}

const currentForm = () => ({
  provider: $("provider").value,
  key: $("key").value.trim(),
  base: $("base").value.trim(),
  model: $("model").value.trim().replace(/^models\//, ""),
});

// Custom (masalan, Ollama) manzil uchun ruxsat — foydalanuvchi bosgan paytda so'raladi
async function ensurePermission({ provider, base }) {
  if (provider !== "custom") return true;
  let origin;
  try { origin = new URL(base).origin; } catch { return false; }
  return chrome.permissions.request({ origins: [`${origin}/*`] });
}

// ---------- Akkaunt ----------
$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.submitter;
  btn.disabled = true;
  msg($("accountMsg"), T("signingIn"));
  try {
    await send("login", { email: $("email").value.trim(), password: $("password").value });
    $("password").value = "";
    msg($("accountMsg"), "");
    await refresh();
  } catch (err) {
    msg($("accountMsg"), err.message, "err");
  } finally {
    btn.disabled = false;
  }
});

$("google").addEventListener("click", () => {
  chrome.tabs.create({ url: `${SERVER}/auth/google?remember=1` });   // sessiya cookie orqali o'zi ulanadi
  window.close();
});

$("logout").addEventListener("click", async () => {
  await send("logout").catch(() => {});
  await refresh();
});

document.querySelectorAll("[data-open]").forEach((el) =>
  el.addEventListener("click", (e) => {
    e.preventDefault();
    chrome.tabs.create({ url: SERVER + el.dataset.open });
  }));

// ---------- AI ----------
$("provider").addEventListener("change", () => {
  ai.provider = $("provider").value;
  renderAi();
  msg($("aiMsg"), "");
});

$("loadModels").addEventListener("click", async () => {
  const f = currentForm();
  if (!(await ensurePermission(f))) return msg($("aiMsg"), T("permDenied"), "err");
  msg($("aiMsg"), T("testing"));
  try {
    const list = await send("listModels", f);
    fillModels(list);
    msg($("aiMsg"), T("modelsLoaded", { n: list.length }), "ok");
  } catch (err) {
    msg($("aiMsg"), err.message, "err");
  }
});

$("testAi").addEventListener("click", async () => {
  const f = currentForm();
  if (!(await ensurePermission(f))) return msg($("aiMsg"), T("permDenied"), "err");
  msg($("aiMsg"), T("testing"));
  try {
    const r = await send("testKey", f);
    msg($("aiMsg"), T("works", { model: r.model }), "ok");
  } catch (err) {
    msg($("aiMsg"), err.message, "err");
  }
});

$("saveAi").addEventListener("click", async () => {
  const f = currentForm();
  if (!(await ensurePermission(f))) return msg($("aiMsg"), T("permDenied"), "err");
  if (!f.model) return msg($("aiMsg"), T("needModel"), "err");
  ai = {
    ...ai,
    provider: f.provider,
    base: f.base,
    keys: { ...ai.keys, ...(f.key ? { [f.provider]: f.key } : {}) },
    models: { ...ai.models, [f.provider]: f.model },
  };
  await local.set({ ai });
  renderAi();
  msg($("aiMsg"), T("savedOk"), "ok");
});

$("removeKey").addEventListener("click", async (e) => {
  e.preventDefault();
  const keys = { ...ai.keys };
  delete keys[ai.provider];
  ai = { ...ai, keys };
  await local.set({ ai });
  renderAi();
  msg($("aiMsg"), T("keyRemoved"), "ok");
});

// ---------- Til ----------
$("explainLang").addEventListener("change", () => local.set({ explainLang: $("explainLang").value }));
$("uiLang").addEventListener("change", async () => {
  lang = $("uiLang").value;
  await local.set({ uiLang: lang });
  applyStrings();
  renderAi();
});

refresh();
