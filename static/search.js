// SPDX-License-Identifier: GPL-2.0-only
(() => {
  "use strict";

  const index = Array.isArray(window.SEARCH_INDEX) ? window.SEARCH_INDEX : [];
  const form = document.getElementById("search-form");
  const input = document.getElementById("query");
  const results = document.getElementById("results");
  const clearButton = document.getElementById("clear");

  if (!form || !input || !results || !clearButton) {
    return;
  }

  const normalize = (value) => String(value).toLocaleLowerCase();
  const tagText = (entry) => (Array.isArray(entry.tags) ? entry.tags : []).join(" ");

  function words(query) {
    return normalize(query).split(/\s+/).filter(Boolean);
  }

  function score(entry, terms) {
    const title = normalize(entry.title);
    const tags = normalize(tagText(entry));
    const text = normalize(entry.text);
    let total = 0;

    for (const term of terms) {
      let current = 0;
      if (title.includes(term)) current += 10;
      if (tags.includes(term)) current += 5;
      if (text.includes(term)) current += 1;
      if (current === 0) return 0;
      total += current;
    }

    return total;
  }

  function snippet(entry, terms) {
    const text = String(entry.text).replace(/\s+/g, " ").trim();
    const lower = text.toLocaleLowerCase();
    let position = -1;

    for (const term of terms) {
      const found = lower.indexOf(term);
      if (found !== -1 && (position === -1 || found < position)) {
        position = found;
      }
    }

    if (position === -1) {
      return text.slice(0, 140);
    }

    const start = Math.max(0, position - 48);
    const end = Math.min(text.length, position + 96);
    const prefix = start > 0 ? "…" : "";
    const suffix = end < text.length ? "…" : "";
    return prefix + text.slice(start, end).trim() + suffix;
  }

  function addResult(entry, terms) {
    const line = document.createElement("p");
    line.className = "result";

    const link = document.createElement("a");
    link.href = entry.url;
    link.textContent = `[${entry.title}]`;

    const meta = document.createElement("span");
    meta.className = "meta";
    const tags = Array.isArray(entry.tags) && entry.tags.length
      ? `  ${entry.tags.join(", ")}`
      : "";
    meta.textContent = ` ${entry.updated}${tags}`;

    const body = document.createElement("span");
    body.className = "snippet";
    body.textContent = `    ${snippet(entry, terms)}`;

    line.append(link, meta, body);
    results.append(line);
  }

  function render() {
    const terms = words(input.value);
    results.replaceChildren();
    if (terms.length === 0) return;

    const matches = index
      .map((entry) => ({ entry, score: score(entry, terms) }))
      .filter((match) => match.score > 0)
      .sort((a, b) => {
        if (a.score !== b.score) return b.score - a.score;
        return b.entry.updated.localeCompare(a.entry.updated);
      });

    if (matches.length === 0) {
      const message = document.createElement("p");
      message.className = "result";
      message.textContent = "No matches.";
      results.append(message);
      return;
    }

    for (const match of matches) {
      addResult(match.entry, terms);
    }
  }

  function syncUrl() {
    const url = new URL(window.location.href);
    const query = input.value.trim();
    if (query) {
      url.searchParams.set("q", query);
    } else {
      url.searchParams.delete("q");
    }
    history.replaceState(null, "", url.toString());
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    render();
    syncUrl();
  });

  input.addEventListener("input", () => {
    render();
    syncUrl();
  });

  clearButton.addEventListener("click", () => {
    input.value = "";
    render();
    syncUrl();
    input.focus();
  });

  const initial = new URLSearchParams(window.location.search).get("q");
  if (initial) {
    input.value = initial;
    render();
  }
})();
