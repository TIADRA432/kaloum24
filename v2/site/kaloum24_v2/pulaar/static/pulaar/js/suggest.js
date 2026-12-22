(function () {
  "use strict";
  const input = document.querySelector(".tc-recherche input[data-suggest-url]");
  if (!input || !window.fetch) return;
  const form = input.closest("form");
  const endpoint = input.getAttribute("data-suggest-url");
  if (!form || !endpoint) return;

  const list = document.createElement("ul");
  list.className = "tc-suggest";
  list.setAttribute("role", "listbox");
  list.id = "tc-suggest-list";
  list.hidden = true;
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-expanded", "false");
  input.parentNode.insertBefore(list, input.nextSibling);

  let timer = null;
  let controller = null;
  let items = [];
  let active = -1;

  function porteeActive() {
    const r = form.querySelector('input[name="portee"]:checked');
    return r ? r.value : "tout";
  }

  function close() {
    list.hidden = true;
    list.innerHTML = "";
    items = [];
    active = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  function render(data) {
    list.innerHTML = "";
    items = (data && Array.isArray(data.results)) ? data.results : [];
    active = -1;
    if (!items.length) {
      close();
      return;
    }
    items.forEach(function (it, idx) {
      const li = document.createElement("li");
      li.className = "tc-suggest__item";
      li.setAttribute("role", "option");
      li.id = "tc-suggest-opt-" + idx;
      const a = document.createElement("a");
      a.href = it.url;
      const main = document.createElement("span");
      main.className = "tc-suggest__lemma";
      main.setAttribute("lang", "ff");
      main.textContent = it.lemma;
      a.appendChild(main);
      const detail = [];
      if (it.pos) detail.push(it.pos);
      if (it.translation) detail.push(it.translation);
      if (detail.length) {
        const sub = document.createElement("span");
        sub.className = "tc-suggest__meta";
        sub.textContent = " — " + detail.join(" · ");
        a.appendChild(sub);
      }
      if (it.raison && it.raison !== "mot exact") {
        const badge = document.createElement("span");
        badge.className = "tc-suggest__raison";
        badge.textContent = it.raison;
        a.appendChild(badge);
      }
      li.appendChild(a);
      list.appendChild(li);
    });
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  function setActive(idx) {
    const nodes = list.querySelectorAll(".tc-suggest__item");
    if (!nodes.length) return;
    if (active >= 0 && nodes[active]) nodes[active].classList.remove("is-active");
    active = (idx + nodes.length) % nodes.length;
    nodes[active].classList.add("is-active");
    input.setAttribute("aria-activedescendant", nodes[active].id);
  }

  function fetchSuggestions() {
    const q = input.value.trim();
    if (q.length < 2) {
      close();
      return;
    }
    if (controller) controller.abort();
    controller = new AbortController();
    const url = endpoint + "?q=" + encodeURIComponent(q) + "&portee=" + encodeURIComponent(porteeActive());
    fetch(url, { signal: controller.signal, credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { if (data) render(data); })
      .catch(function () {});
  }

  input.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(fetchSuggestions, 180);
  });

  form.querySelectorAll('input[name="portee"]').forEach(function (r) {
    r.addEventListener("change", fetchSuggestions);
  });

  input.addEventListener("keydown", function (e) {
    if (list.hidden) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive(active + 1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive(active - 1);
    } else if (e.key === "Escape") {
      close();
    } else if (e.key === "Enter" && active >= 0 && items[active]) {
      e.preventDefault();
      window.location.href = items[active].url;
    }
  });

  document.addEventListener("click", function (e) {
    if (!form.contains(e.target)) close();
  });
})();
