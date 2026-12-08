"""
search_component.py
-------------------
Company search (sidebar): a plain input with a floating suggestion window.
Clicking a suggestion (or pressing Enter) loads the company right away.

Built as a Streamlit v2 component (rendered directly in the page, no iframe), so the
suggestion window can sit on top of the content below instead of pushing it down.

Data flow:
  * German companies (local list) are filtered in the browser, so they appear instantly.
  * The typed query is sent to Python (debounced); Python adds Yahoo search results and
    passes them back in ``data["yahoo"]``.
  * Choosing a suggestion sends its ticker to Python as the trigger ``load``.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

import streamlit as st

HTML = """
<div class="cs">
  <div class="cs-field">
    <input class="cs-input" type="text" autocomplete="off" spellcheck="false" />
    <div class="cs-list" role="listbox" hidden></div>
  </div>
</div>
"""

CSS = """
.cs { font-family: var(--st-font, "Source Sans Pro", sans-serif); }
.cs-field { position: relative; }
.cs-input {
  box-sizing: border-box; width: 100%; height: 40px; padding: 0 12px;
  font: inherit; font-size: 1rem; color: var(--st-text-color, #31333F);
  background: #fff;
  border: 1px solid #CBD5E1; border-radius: 8px; outline: none;
}
.cs-input:focus { border-color: var(--st-primary-color, #0B1F3A); }
.cs-list {
  position: absolute; z-index: 1000; top: calc(100% + 4px); left: 0; right: 0;
  max-height: 320px; overflow-y: auto; padding: 4px 0;
  background: #fff; border: 1px solid #E2E8F0; border-radius: 8px;
  box-shadow: 0 8px 24px rgba(11, 31, 58, .14);
}
.cs-list[hidden] { display: none; }
.cs-opt { padding: 7px 12px; cursor: pointer; line-height: 1.3; }
.cs-opt.active { background: #EEF2F7; }
.cs-name { display: block; color: #0B1F3A; font-weight: 600; }
.cs-meta { display: block; color: #475569; font-size: .78rem; margin-top: 1px; font-variant-numeric: tabular-nums; }
.cs-exch { color: #94A3B8; }
.cs-sep { border-top: 1px solid #E2E8F0; margin: 4px 0; }
"""

JS = """
export default function (component) {
  const { data, setStateValue, setTriggerValue, parentElement: root } = component;
  const input = root.querySelector(".cs-input");
  const list = root.querySelector(".cs-list");
  const MIN = data.min_chars;

  // State survives reruns (the DOM is kept; this function is called again with new data).
  const s = root.__cs || (root.__cs = { items: [], active: -1, timer: null, sent: "" });
  s.data = data;

  input.placeholder = data.labels.placeholder;

  const fold = (x) => String(x).normalize("NFKD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();

  function suggestions() {
    const q = input.value.trim();
    if (q.length < MIN) return [];
    const f = fold(q);
    const items = s.data.companies
      .filter((c) => fold(c.ticker).startsWith(f) || fold(c.name).startsWith(f))
      .map((c) => ({ ...c, source: "local" }));
    const seen = new Set(items.map((i) => i.ticker));
    const y = s.data.yahoo;
    if (y && y.query === q) {
      for (const r of y.results) if (!seen.has(r.ticker)) { seen.add(r.ticker); items.push(r); }
    }
    const t = q.toUpperCase();
    if (!q.includes(" ") && !seen.has(t)) items.push({ ticker: t, name: null, source: "direct" });
    return items;
  }

  function render(open) {
    s.items = open ? suggestions() : [];
    if (s.active >= s.items.length) s.active = s.items.length - 1;
    list.replaceChildren();
    s.items.forEach((it, i) => {
      if (it.source !== "local" && i > 0 && s.items[i - 1].source === "local") {
        const sep = document.createElement("div"); sep.className = "cs-sep"; list.appendChild(sep);
      }
      const o = document.createElement("div");
      o.className = "cs-opt" + (i === s.active ? " active" : "");
      o.setAttribute("role", "option");
      const name = document.createElement("span"); name.className = "cs-name";
      o.append(name);
      if (it.source === "direct") {
        name.textContent = s.data.labels.direct.replace("{ticker}", it.ticker);
      } else {
        name.textContent = it.name;
        const meta = document.createElement("span"); meta.className = "cs-meta"; meta.textContent = it.ticker;
        if (it.source === "yahoo" && it.exchange) {
          const ex = document.createElement("span"); ex.className = "cs-exch"; ex.textContent = " · " + it.exchange;
          meta.append(ex);
        }
        o.append(meta);
      }
      o.addEventListener("mousedown", (e) => { e.preventDefault(); choose(i); });  // before input blur
      o.addEventListener("mousemove", () => { if (s.active !== i) { s.active = i; render(true); } });
      list.appendChild(o);
    });
    list.hidden = s.items.length === 0;
  }

  function choose(i) {
    const it = s.items[i];
    if (!it) return;
    clearTimeout(s.timer);
    input.value = ""; s.active = -1; s.sent = "";
    render(false);
    input.blur();
    setTriggerValue("load", it.ticker);  // Python loads the company
  }

  function sendQuery() {
    const q = input.value.trim();
    if (q.length >= MIN && q !== s.sent) { s.sent = q; setStateValue("query", q); }
  }

  if (!s.init) {
    s.init = true;
    input.addEventListener("input", () => {
      s.active = -1;
      render(true);
      clearTimeout(s.timer); s.timer = setTimeout(sendQuery, 300);
    });
    input.addEventListener("focus", () => render(true));
    input.addEventListener("blur", () => render(false));
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" && s.items.length) { e.preventDefault(); s.active = (s.active + 1) % s.items.length; render(true); }
      else if (e.key === "ArrowUp" && s.items.length) { e.preventDefault(); s.active = (s.active - 1 + s.items.length) % s.items.length; render(true); }
      else if (e.key === "Enter") {
        e.preventDefault();
        if (s.items.length) choose(s.active >= 0 ? s.active : 0);
      }
      else if (e.key === "Escape") { s.active = -1; render(false); }
    });
  }

  // Called again after each rerun (e.g. Yahoo results arrived): refresh the open list.
  const focused = (root.activeElement || document.activeElement) === input;
  render(focused);
}
"""

_component = st.components.v2.component("company_search", html=HTML, css=CSS, js=JS)


def company_search(key: str, companies: List[Dict[str, str]], labels: Dict[str, str],
                   yahoo_search: Callable[[str], List[Dict[str, str]]], min_chars: int = 2) -> Optional[str]:
    """Render the search. Returns the ticker to load when a suggestion was chosen, else None."""
    yahoo_key = f"{key}__yahoo"

    def on_query_change():
        q = (st.session_state[key].get("query") or "").strip()
        st.session_state[yahoo_key] = {"query": q, "results": yahoo_search(q) if len(q) >= min_chars else []}

    result = _component(
        key=key,
        data={"companies": companies, "labels": labels, "min_chars": min_chars,
              "yahoo": st.session_state.get(yahoo_key)},
        on_query_change=on_query_change,
        on_load_change=lambda: None,
    )
    return result.load or None
