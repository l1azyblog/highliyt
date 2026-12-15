// highliyt: sahifa interaktivligi (framework'siz)
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const PLUS = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>';

  async function api(method, url, body) {
    const res = await fetch(url, {
      method,
      credentials: "same-origin",
      headers: body !== undefined ? { "Content-Type": "application/json" } : {},
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (res.status === 401) { location.href = "/login"; throw new Error("401"); }
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error((data && typeof data.detail === "string" && data.detail) || `Error ${res.status}`);
    return data;
  }

  // ---------- Umumiy bosishlar: menyu, dialog, yulduzcha, mobil panel ----------
  const sidebar = $("#sidebar");
  document.addEventListener("click", async (e) => {
    const menuBtn = e.target.closest("[data-menu]");
    $$(".menu").forEach((m) => { if (!menuBtn || m.id !== menuBtn.dataset.menu) m.hidden = true; });
    if (menuBtn) {
      const m = document.getElementById(menuBtn.dataset.menu);
      if (m) m.hidden = !m.hidden;
    }

    const opener = e.target.closest("[data-dialog]");
    if (opener) {
      const d = document.getElementById(opener.dataset.dialog);
      d?.showModal();
      d?.querySelector("input")?.focus();
    }
    const closer = e.target.closest("[data-close]");
    if (closer) closer.closest("dialog")?.close();

    if (e.target.closest(".menu-toggle")) sidebar?.classList.toggle("is-open");
    else if (sidebar?.classList.contains("is-open") && !e.target.closest("#sidebar")) sidebar.classList.remove("is-open");

    const star = e.target.closest("[data-star]");
    if (star) {
      e.preventDefault();
      const on = !star.classList.contains("is-on");
      const set = (v) => { star.classList.toggle("is-on", v); star.setAttribute("aria-pressed", String(v)); };
      set(on);
      try { await api("PATCH", `/api/items/${star.dataset.star}`, { starred: on }); }
      catch { set(!on); }
    }
  });

  document.addEventListener("submit", (e) => {
    const f = e.target.closest("form[data-confirm]");
    if (f && !confirm(f.dataset.confirm)) e.preventDefault();
  });

  // ---------- Grid / List ----------
  $$("[data-view-btn]").forEach((b) => b.addEventListener("click", () => {
    document.documentElement.dataset.view = b.dataset.viewBtn;
    try { localStorage.setItem("view", b.dataset.viewBtn); } catch {}
  }));

  // ---------- Yozuv sahifasi ----------
  const page = $("[data-item-page]");
  if (page) initItem(page);

  function initItem(page) {
    const data = JSON.parse($("#item-data").textContent);
    const { id, t: T } = data;

    // Tahrirlash rejimi
    const titleInput = $(".title-input", page);
    const explInput = $(".explanation-input", page);
    const nbSelect = $(".notebook-select", page);
    const initial = { title: titleInput.value, expl: explInput.value, nb: nbSelect.value };
    const setEditing = (on) => {
      page.classList.toggle("is-editing", on);
      $$("[data-edit-only]", page).forEach((n) => (n.hidden = !on));
      $$("[data-view-only]", page).forEach((n) => (n.hidden = on));
      if (on) titleInput.focus();
    };
    $("[data-edit]", page).addEventListener("click", () => setEditing(true));
    $("[data-cancel]", page).addEventListener("click", () => {
      titleInput.value = initial.title; explInput.value = initial.expl; nbSelect.value = initial.nb;
      setEditing(false);
    });
    $("[data-save]", page).addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const it = await api("PATCH", `/api/items/${id}`, {
          title: titleInput.value.trim(), explanation: explInput.value, notebook_id: Number(nbSelect.value),
        });
        if (String(it.notebook_id) !== initial.nb) return location.reload();   // chap paneldagi sonlar yangilansin
        $("[data-title]", page).textContent = it.title;
        $("[data-explanation]", page).textContent = it.meaning.explanation;
        Object.assign(initial, { title: it.title, expl: it.meaning.explanation });
        setEditing(false);
      } catch (err) {
        alert(err.message || T.error);
      } finally {
        btn.disabled = false;
      }
    });

    // Teglar
    const tagsEl = $("[data-tags]", page);
    let tags = data.tags.slice();
    const addBtn = el("button", "tag-add");
    addBtn.type = "button";
    addBtn.innerHTML = PLUS;
    addBtn.setAttribute("aria-label", T.addTag);
    addBtn.addEventListener("click", () => {
      const input = el("input", "tag-input");
      input.placeholder = T.tagPlaceholder;
      input.maxLength = 32;
      addBtn.replaceWith(input);
      input.focus();
      let done = false;
      const finish = (save) => {
        if (done) return;
        done = true;
        const v = input.value.trim();
        if (save && v) saveTags([...tags, v]); else renderTags();
      };
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); finish(true); }
        if (e.key === "Escape") finish(false);
      });
      input.addEventListener("blur", () => finish(true));
    });
    function renderTags() {
      tagsEl.replaceChildren(...tags.map((name) => {
        const chip = el("span", "tag", "#" + name);
        const x = el("button", "tag-x", "×");
        x.type = "button";
        x.setAttribute("aria-label", T.removeTag);
        x.addEventListener("click", () => saveTags(tags.filter((v) => v !== name)));
        chip.append(x);
        return chip;
      }), addBtn);
    }
    async function saveTags(next) {
      try { tags = (await api("PUT", `/api/items/${id}/tags`, { tags: next })).tags; }
      catch (err) { alert(err.message || T.error); }
      renderTags();
    }
    renderTags();

    // Own Notes (stikerlar)
    const COLORS = ["yellow", "pink", "blue", "green"];
    const notesEl = $("[data-notes]", page);
    let notes = data.notes.slice();
    const addTile = el("button", "note-add");
    addTile.type = "button";
    addTile.innerHTML = PLUS;
    addTile.setAttribute("aria-label", T.addNote);
    addTile.addEventListener("click", async () => {
      try {
        const n = await api("POST", `/api/items/${id}/notes`, { body: "", color: COLORS[notes.length % COLORS.length] });
        notes.push(n);
        renderNotes();
        editNote(n.id);
      } catch (err) { alert(err.message || T.error); }
    });

    function renderNotes() { notesEl.replaceChildren(...notes.map(noteEl), addTile); }

    function noteEl(n) {
      const box = el("div", `note note-${n.color}`);
      box.dataset.id = n.id;
      box.tabIndex = 0;
      const body = el("div", "note-body");
      if (n.body.trim()) renderMarkdown(body, n.body);
      else body.append(el("span", "note-empty", T.emptyNote));
      const tools = el("div", "note-tools");
      COLORS.forEach((c) => {
        const b = el("button", `dot note-${c}`);
        b.type = "button";
        b.setAttribute("aria-label", c);
        b.addEventListener("click", (e) => { e.stopPropagation(); updateNote(n.id, { color: c }); });
        tools.append(b);
      });
      const del = el("button", "del", "×");
      del.type = "button";
      del.setAttribute("aria-label", T.deleteNote);
      del.addEventListener("click", async (e) => {
        e.stopPropagation();
        if (!confirm(T.confirmDeleteNote)) return;
        try {
          await api("DELETE", `/api/notes/${n.id}`);
          notes = notes.filter((x) => x.id !== n.id);
          renderNotes();
        } catch (err) { alert(err.message || T.error); }
      });
      tools.append(del);
      box.append(body, tools);
      box.addEventListener("click", () => editNote(n.id));
      box.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && e.target === box) { e.preventDefault(); editNote(n.id); }
      });
      return box;
    }

    function editNote(noteId) {
      const n = notes.find((x) => x.id === noteId);
      const box = notesEl.querySelector(`[data-id="${noteId}"]`);
      if (!n || !box || box.querySelector("textarea")) return;
      const ta = el("textarea");
      ta.value = n.body;
      ta.maxLength = 5000;
      ta.placeholder = T.notePlaceholder;
      box.querySelector(".note-body").replaceWith(ta);
      ta.focus();
      ta.addEventListener("blur", () => (ta.value !== n.body ? updateNote(noteId, { body: ta.value }) : renderNotes()));
      ta.addEventListener("keydown", (e) => { if (e.key === "Escape") ta.blur(); });
    }

    async function updateNote(noteId, patch) {
      try {
        const updated = await api("PATCH", `/api/notes/${noteId}`, patch);
        notes = notes.map((x) => (x.id === noteId ? updated : x));
      } catch (err) { alert(err.message || T.error); }
      renderNotes();
    }

    // Oddiy markdown: **qalin**, "1." va "-" ro'yxatlar. Faqat textContent, shuning uchun XSS bo'lmaydi.
    function renderMarkdown(root, text) {
      let list = null;
      for (const line of text.split("\n")) {
        const ol = line.match(/^\s*\d+[.)](?:\s+(.*))?$/);
        const ul = line.match(/^\s*[-*]\s+(.*)$/);
        if (ol || ul) {
          const tag = ol ? "OL" : "UL";
          if (!list || list.tagName !== tag) { list = document.createElement(tag); root.append(list); }
          const li = document.createElement("li");
          inline(li, (ol || ul)[1] || "");
          list.append(li);
        } else {
          list = null;
          if (line.trim()) { const p = document.createElement("p"); inline(p, line); root.append(p); }
        }
      }
    }
    function inline(node, text) {
      text.split(/(\*\*[^*]+\*\*)/).forEach((part) => {
        if (/^\*\*[^*]+\*\*$/.test(part)) node.append(el("strong", null, part.slice(2, -2)));
        else if (part) node.append(part);
      });
    }

    renderNotes();
  }
})();
