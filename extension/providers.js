// AI provayderlari: bitta interfeys, uch xil API (Gemini, Anthropic, OpenAI-mos).
export class AIError extends Error {
  constructor(code, status = 0, detail = "") {
    super(code);
    this.code = code;     // key | limit | model | network | blocked | http
    this.status = status;
    this.detail = detail;
  }
}

export const PROVIDERS = {
  gemini: {
    label: "Google Gemini", kind: "gemini", base: "https://generativelanguage.googleapis.com/v1beta",
    keyUrl: "https://aistudio.google.com/apikey", keyHint: "AIza…",
    suggest: ["gemini-3.5-flash-lite", "gemini-3.8-flash"],
  },
  openai: {
    label: "OpenAI", kind: "openai", base: "https://api.openai.com/v1",
    keyUrl: "https://platform.openai.com/api-keys", keyHint: "sk-…", suggest: [],
  },
  anthropic: {
    label: "Anthropic (Claude)", kind: "anthropic", base: "https://api.anthropic.com/v1",
    keyUrl: "https://console.anthropic.com/settings/keys", keyHint: "sk-ant-…",
    suggest: ["claude-haiku-5-5", "claude-sonnet-5-5"],
  },
  openrouter: {
    label: "OpenRouter", kind: "openai", base: "https://openrouter.ai/api/v1",
    keyUrl: "https://openrouter.ai/keys", keyHint: "sk-or-…", suggest: [],
  },
  deepseek: {
    label: "DeepSeek", kind: "openai", base: "https://api.deepseek.com/v1",
    keyUrl: "https://platform.deepseek.com/api_keys", keyHint: "sk-…", suggest: [],
  },
  groq: {
    label: "Groq", kind: "openai", base: "https://api.groq.com/openai/v1",
    keyUrl: "https://console.groq.com/keys", keyHint: "gsk_…", suggest: [],
  },
  custom: {
    label: "Custom (OpenAI-compatible)", kind: "openai", base: "",
    keyUrl: "", keyHint: "", suggest: [], keyOptional: true,
  },
};

const anthropicHeaders = (key) => ({
  "x-api-key": key,
  "anthropic-version": "2023-06-01",
  "anthropic-dangerous-direct-browser-access": "true",
});

function rootOf(provider, base) {
  return (provider === "custom" ? base : PROVIDERS[provider].base).replace(/\/+$/, "");
}

async function http(url, init = {}) {
  let res;
  try {
    res = await fetch(url, init);
  } catch {
    throw new AIError("network");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.error?.message || data?.message || "";
    const code =
      res.status === 401 || res.status === 403 || /api.?key|unauthori[sz]ed|authentication/i.test(detail) ? "key"
      : res.status === 429 ? "limit"
      : res.status === 404 || /model.*(not found|does not exist)/i.test(detail) ? "model"
      : "http";
    throw new AIError(code, res.status, detail);
  }
  return data;
}

/** Provayderdagi mavjud modellar ro'yxati (kalitni ham tekshiradi, token sarflamaydi). */
export async function listModels({ provider, key, base }) {
  const p = PROVIDERS[provider];
  const root = rootOf(provider, base);
  if (p.kind === "gemini") {
    const d = await http(`${root}/models?pageSize=1000`, { headers: { "x-goog-api-key": key } });
    return (d?.models || [])
      .filter((m) => (m.supportedGenerationMethods || []).includes("generateContent"))
      .map((m) => m.name.replace(/^models\//, ""));
  }
  if (p.kind === "anthropic") {
    const d = await http(`${root}/models?limit=100`, { headers: anthropicHeaders(key) });
    return (d?.data || []).map((m) => m.id);
  }
  const d = await http(`${root}/models`, { headers: key ? { Authorization: `Bearer ${key}` } : {} });
  return (d?.data || d?.models || []).map((m) => m.id || m.name).filter(Boolean).sort();
}

/** Bitta so'rov: system + user matni → model javobi (matn). */
export async function complete({ provider, key, model, base }, system, user) {
  const p = PROVIDERS[provider];
  const root = rootOf(provider, base);
  const m = model.replace(/^models\//, "");

  if (p.kind === "gemini") {
    const d = await http(`${root}/models/${encodeURIComponent(m)}:generateContent`, {
      method: "POST",
      headers: { "x-goog-api-key": key, "Content-Type": "application/json" },
      body: JSON.stringify({
        systemInstruction: { parts: [{ text: system }] },
        contents: [{ role: "user", parts: [{ text: user }] }],
        generationConfig: { responseMimeType: "application/json" },
      }),
    });
    const cand = d?.candidates?.[0];
    if (!cand && d?.promptFeedback?.blockReason) throw new AIError("blocked");
    if (cand?.finishReason === "SAFETY") throw new AIError("blocked");
    return (cand?.content?.parts || []).filter((x) => !x.thought).map((x) => x.text || "").join("");
  }

  if (p.kind === "anthropic") {
    const d = await http(`${root}/messages`, {
      method: "POST",
      headers: { ...anthropicHeaders(key), "Content-Type": "application/json" },
      body: JSON.stringify({ model: m, max_tokens: 1024, system, messages: [{ role: "user", content: user }] }),
    });
    return (d?.content || []).filter((b) => b.type === "text").map((b) => b.text).join("");
  }

  const headers = { "Content-Type": "application/json" };
  if (key) headers.Authorization = `Bearer ${key}`;
  if (provider === "openrouter") headers["X-Title"] = "highliyt";
  const d = await http(`${root}/chat/completions`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      model: m,
      messages: [{ role: "system", content: system }, { role: "user", content: user }],
    }),
  });
  return d?.choices?.[0]?.message?.content || "";
}
