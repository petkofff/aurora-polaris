"use strict";
const TOKEN = new URLSearchParams(location.search).get("t") || "";
const HEAD = {"X-Notebook-Token": TOKEN, "Content-Type": "application/json"};
const MAX_TRIES = 3;
const SAVED = document.getElementById("saved");   // set in a saved notebook file: read-only
const itemsEl = document.getElementById("items");
const rendered = new Map();   // item id -> {key, el}
let version = -1, sessionKey = null, firstLoad = true;
const SMOOTH = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";

function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  }
  for (const k of kids) if (k != null && k !== false) e.append(k);
  return e;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
function store(fn) { try { return fn(); } catch (e) { return null; } }

// --- a small, safe Markdown subset: paragraphs, lists, tables, **bold**, *italic*, `code` ---
function inline(text) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|_[^_\s][^_]*_|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (t.startsWith("**")) out.push(el("strong", {}, ...inline(t.slice(2, -2))));
    else if (t.startsWith("`")) out.push(el("code", {}, t.slice(1, -1)));
    else out.push(el("em", {}, ...inline(t.slice(1, -1))));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
function cells(line) { return line.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim()); }
function markdown(src) {
  const frag = document.createDocumentFragment();
  const blocks = src.replace(/\r/g, "").split(/\n\s*\n/);
  for (const block of blocks) {
    const lines = block.split("\n").filter(l => l.trim());
    if (!lines.length) continue;
    if (lines.every(l => l.trim().startsWith("|"))) {
      const table = el("table");
      const rows = lines.filter(l => !/^\s*\|?[\s:|-]+\|?\s*$/.test(l));
      const hasHead = lines.length > 1 && /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[1]);
      rows.forEach((l, i) => {
        const tag = hasHead && i === 0 ? "th" : "td";
        table.append(el("tr", {}, ...cells(l).map(c => el(tag, {}, ...inline(c)))));
      });
      frag.append(el("div", {class: "table"}, table));
    } else if (lines.every(l => /^\s*[-*]\s+/.test(l))) {
      frag.append(el("ul", {}, ...lines.map(l => el("li", {}, ...inline(l.replace(/^\s*[-*]\s+/, ""))))));
    } else if (lines.every(l => /^\s*\d+[.)]\s+/.test(l))) {
      frag.append(el("ol", {}, ...lines.map(l => el("li", {}, ...inline(l.replace(/^\s*\d+[.)]\s+/, ""))))));
    } else if (lines.length === 1 && /^#+\s+/.test(lines[0])) {
      frag.append(el("h3", {}, ...inline(lines[0].replace(/^#+\s+/, ""))));
    } else {
      const p = el("p");
      lines.forEach((l, i) => { if (i) p.append(el("br")); p.append(...inline(l)); });
      frag.append(p);
    }
  }
  return frag;
}

function scoreText(score, done) {
  const [first, final, total] = score;
  if (!total) return "";
  let t = first + " of " + total + " right first try";
  if (final !== first && done) t += ", " + final + " of " + total + " after rewriting";
  return t;
}

// --- items ---
function renderItem(item) {
  if (item.kind === "title") return el("h2", {class: "divider"}, item.text);
  if (item.kind === "note") {
    return el("section", {class: "note"}, item.title ? el("h2", {}, item.title) : null, markdown(item.text));
  }
  if (item.kind === "summary") {
    const [first, final, total] = item.score;
    return el("section", {class: "summary"}, el("h2", {}, "Session score"),
      el("p", {class: "grade"}, total ? first + " of " + total + " right first try" : "No marked answers"),
      total && final !== first ? el("p", {}, final + " of " + total + " after rewriting") : null);
  }
  return renderBatch(item);
}

// A mark written after the answer, in the teacher's ink. The row's ✓ or ✗ goes in the margin.
function markEl(mark, k) {
  if (mark.ok) return mark.note || k ? el("span", {class: "good"}, "✓" + (mark.note ? " " + mark.note : "")) : null;
  return el("span", {class: "fix"}, el("strong", {}, mark.correct), mark.note ? el("span", {class: "why"}, mark.note) : null);
}
function stateEl(row) {
  const last = row.attempts.filter(a => a.text !== null).pop();
  if (!last || !last.mark) return null;
  return el("span", {class: "state " + (last.mark.ok ? "ok" : "bad")},
    el("span", {"aria-hidden": "true"}, last.mark.ok ? "✓" : "✗"), el("span", {class: "sr"}, last.mark.ok ? "right" : "wrong"));
}

function renderBatch(batch) {
  const open = batch.status === "open" && !SAVED;
  const inputs = [];
  const card = el("section", {class: "batch"});
  const draftKey = (row, k) => "nb-draft-" + batch.id + "-" + row + "-" + k;
  card.append(el("header", {}, el("h2", {}, batch.title || "Questions"),
    el("span", {class: "score"}, scoreText(batch.score, batch.status === "done"))));
  const list = el("ol", {class: "rows"});
  batch.rows.forEach((row, r) => {
    const body = el("div", {class: "body"});
    row.attempts.forEach((a, k) => {
      if (a.text === null) {
        if (!open) return;
        const input = el("input", {type: "text", lang: "__LANG__", autocomplete: "off", autocapitalize: "off",
          autocorrect: "off", spellcheck: "false", "aria-label": (k ? "Rewrite " : "Answer ") + (r + 1) + ": " + row.prompt,
          placeholder: k ? "Write it again" + (k === MAX_TRIES - 1 ? " (last try)" : "") : ""});
        input.value = store(() => sessionStorage.getItem(draftKey(r, k))) || "";
        input.addEventListener("input", () => store(() => sessionStorage.setItem(draftKey(r, k), input.value)));
        input.dataset.row = r; input.dataset.k = k;
        inputs.push(input);
        body.append(input);
        return;
      }
      const line = el("div", {class: "attempt"});
      if (k) line.append(el("span", {class: "try"}, "try " + (k + 1)));
      line.append(a.text ? el("span", {class: a.mark && !a.mark.ok ? "wrong" : ""}, a.text)
                         : el("span", {class: "muted"}, "(no answer)"));
      const m = a.mark && markEl(a.mark, k);
      if (m) line.append(m);
      body.append(line);
    });
    list.append(el("li", {}, el("span", {class: "n"}, stateEl(row), (r + 1) + "."),
      el("span", {class: "prompt"}, row.prompt), body));
  });
  card.append(list);

  const foot = el("div", {class: "foot"});
  if (open) {
    const button = el("button", {type: "button", class: "send"}, "Send");
    const err = el("span", {class: "error", role: "status"});
    const send = async () => {
      button.disabled = true; button.textContent = "Sending…"; err.textContent = "";
      try {
        const res = await fetch("/api/submit", {method: "POST", headers: HEAD, body: JSON.stringify({
          id: batch.id, rows: inputs.map(i => Number(i.dataset.row)), answers: inputs.map(i => i.value)})});
        if (!res.ok) throw new Error((await res.json()).error || "HTTP " + res.status);
        inputs.forEach(i => store(() => sessionStorage.removeItem(draftKey(i.dataset.row, i.dataset.k))));
      } catch (e) {
        err.textContent = "Couldn’t send: " + e.message;
        button.disabled = false; button.textContent = "Send";
      }
    };
    button.addEventListener("click", send);
    inputs.forEach((input, i) => input.addEventListener("keydown", ev => {
      if (ev.key !== "Enter" || ev.isComposing) return;
      ev.preventDefault();
      if (i + 1 < inputs.length) inputs[i + 1].focus(); else send();
    }));
    foot.append(el("div", {class: "actions"}, button,
      el("span", {class: "muted"}, "Enter goes to the next line. On the last line it sends."), err));
  } else if (SAVED && batch.status === "open") {
    foot.append(el("p", {class: "muted"}, "Not answered."));
  } else if (batch.status === "answered") {
    foot.append(el("p", {class: "muted"}, SAVED ? "Not marked." : "Sent. The tutor is checking…"));
  } else if (batch.status === "cancelled") {
    foot.append(el("p", {class: "muted"}, "Answered in the terminal."));
  }
  if (batch.comment) foot.append(el("p", {}, ...inline(batch.comment)));
  card.append(foot);
  card.focusFirst = () => inputs.length && inputs[0].focus({preventScroll: true});
  return card;
}

function render(st) {
  document.getElementById("title").textContent = st.title || "Notebook";
  document.getElementById("session").textContent = "Session " + st.session + ", " + st.day;
  const key = st.day + "/" + st.session;
  if (key !== sessionKey) { sessionKey = key; rendered.clear(); itemsEl.replaceChildren(); }
  let added = null, asking = null;   // the last new item; a card that now waits for input
  const seen = new Set();
  for (const item of st.items) {
    seen.add(item.id);
    const k = JSON.stringify(item);
    const old = rendered.get(item.id);
    if (old && old.key === k) continue;
    const node = renderItem(item);
    if (old) old.el.replaceWith(node); else { itemsEl.append(node); added = node; }
    rendered.set(item.id, {key: k, el: node});
    if (node.querySelector && node.querySelector("input")) asking = node;
  }
  for (const [id, r] of rendered) if (!seen.has(id)) { r.el.remove(); rendered.delete(id); }
  document.getElementById("empty").hidden = st.items.length > 0;
  const waiting = st.items.some(i => i.kind === "batch" && i.status === "open");
  document.title = (waiting ? "● " : "") + (st.title || "Notebook");
  if (firstLoad) {
    window.scrollTo(0, document.body.scrollHeight);
    const open = [...itemsEl.children].reverse().find(n => n.querySelector && n.querySelector("input"));
    if (open) { open.scrollIntoView({block: "start"}); open.focusFirst(); }
  } else if (asking) {
    asking.scrollIntoView({behavior: SMOOTH, block: "start"});
    asking.focusFirst();
  } else if (added) {
    added.scrollIntoView({behavior: SMOOTH, block: "start"});
  }
  firstLoad = false;
}

function setConn(ok) {
  const c = document.getElementById("conn");
  c.textContent = ok ? "" : "can’t reach the tutor — retrying…";
  c.className = ok ? "" : "off";
}

async function loop() {
  for (;;) {
    try {
      const r = await fetch("/api/state?since=" + version + "&timeout=25", {headers: HEAD});
      if (r.status === 403) {
        setConn(false);
        itemsEl.replaceChildren(el("p", {}, "This link is out of date. Ask the tutor for the notebook link."));
        return;
      }
      if (!r.ok) throw new Error("HTTP " + r.status);
      const st = await r.json();
      setConn(true);
      version = st.version;
      render(st);
    } catch (e) {
      setConn(false);
      await sleep(2000);
    }
  }
}
function showSaved(data) {
  const name = "Notebook, " + data.day;
  document.title = name;
  document.getElementById("title").textContent = name;
  document.getElementById("conn").hidden = true;
  document.getElementById("session").textContent =
    data.sessions.length + (data.sessions.length === 1 ? " session" : " sessions");
  for (const s of data.sessions) {
    itemsEl.append(el("h2", {class: "session"}, "Session " + s.number));
    for (const item of s.items) itemsEl.append(renderItem(item));
  }
  document.getElementById("empty").hidden = data.sessions.length > 0;
}

if (SAVED) showSaved(JSON.parse(SAVED.textContent)); else loop();
