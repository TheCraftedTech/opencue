// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* Wegweiser der KI (MCP-Funktion show_user_guide): eine kleine Karte unten rechts mit nummerierten Schritten. "Zeigen" oeffnet den Ort eines Schritts (Einstellungsseite, Menue,
 * Anleitung, Panel) und laesst ihn kurz aufleuchten - bedient wird nichts, das macht der Mensch selbst. Server: app/mcp/signpost.py. Klassisches Skript. */
(function () {
  "use strict";
  const t = (key, fallback) => { try { const v = typeof i18n === "function" ? i18n(key) : ""; return v && v !== key ? v : fallback; } catch (err) { return fallback; } };
  const el = (tag, cls, text) => { const node = document.createElement(tag); if (cls) node.className = cls; if (text !== undefined) node.textContent = text; return node; };
  let card = null;

  function close() {
    if (card) card.remove();
    card = null;
  }

  function flash(node) {
    if (!node) return;
    node.scrollIntoView({ block: "nearest", inline: "nearest" });
    node.classList.remove("ai-flash");
    void node.offsetWidth;                                   // Animation von vorn
    node.classList.add("ai-flash");
    setTimeout(() => node.classList.remove("ai-flash"), 3200);
  }

  /** Die Karte am Titel wegziehen, wenn sie etwas verdeckt. */
  function draggable(node, handle) {
    let from = null;
    handle.addEventListener("pointerdown", (event) => {
      if (event.target.closest("button")) return;
      const r = node.getBoundingClientRect();
      from = { x: event.clientX - r.left, y: event.clientY - r.top };
      handle.setPointerCapture(event.pointerId);
    });
    handle.addEventListener("pointermove", (event) => {
      if (!from) return;
      const left = Math.min(Math.max(0, event.clientX - from.x), window.innerWidth - node.offsetWidth);
      const top = Math.min(Math.max(0, event.clientY - from.y), window.innerHeight - node.offsetHeight);
      Object.assign(node.style, { left: left + "px", top: top + "px", right: "auto", bottom: "auto" });
    });
    for (const type of ["pointerup", "pointercancel"]) handle.addEventListener(type, () => { from = null; });
  }

  function missing() {
    if (typeof _showToast === "function") _showToast(t("MCP_GUIDE_NOT_HERE", "This is not visible right now."), "info", 3500);
  }

  function showSettings(page) {
    const modal = document.querySelector(".modal--settings");
    const isOpen = typeof Modal !== "undefined" && Modal.isOpen("settings");
    if (!isOpen) {
      const opener = document.querySelector('[data-action="open-settings-modal"]');
      if (opener) opener.click();
    }
    setTimeout(() => {
      const tab = modal && modal.querySelector('[data-settings-category="' + page + '"]');
      if (!tab || tab.hidden) { missing(); return; }
      tab.click();
      flash(tab);
    }, isOpen ? 0 : 150);
  }

  function showMenu(action) {
    const item = document.querySelector('.menubar [data-action="' + action + '"]');
    const menu = item && item.closest(".menu");
    if (!menu) { missing(); return; }
    setTimeout(() => {
      if (!menu.classList.contains("menu--open")) menu.querySelector(".menu__trigger").click();
      for (let up = item.parentElement; up && up !== menu; up = up.parentElement) if (up.dataset.submenu) up.classList.add("menu__item--submenu-open");
      flash(item.offsetParent ? item : menu.querySelector(".menu__trigger"));
    }, 0);
  }

  function showPlace(place) {
    const cut = place.indexOf(":");
    const kind = place.slice(0, cut), name = place.slice(cut + 1);
    if (kind === "settings") showSettings(name);
    else if (kind === "menu") showMenu(name);
    else if (kind === "guide") { if (window.OCHelp) window.OCHelp.open({ page: name }); }
    else if (kind === "panel") {
      const panels = document.querySelectorAll('.workspace-panel[data-panel-type="' + name + '"]');
      if (!panels.length) missing();
      panels.forEach(flash);
    }
  }

  function show(data) {
    close();
    const steps = (data && data.steps) || [];
    if (!steps.length) return;
    card = el("div", "ai-signpost");
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-label", data.title || t("MCP_GUIDE_TITLE", "Signpost"));
    card.addEventListener("click", (event) => event.stopPropagation());                  // sonst schliesst der Klick das gerade geoeffnete Menue
    const head = el("div", "ai-signpost__head");
    head.appendChild(el("span", "ai-signpost__title", data.title || t("MCP_GUIDE_TITLE", "Signpost")));
    const x = el("button", "ai-signpost__close", "✕");
    x.type = "button";
    x.title = t("CLOSE", "Close");
    x.addEventListener("click", close);
    head.appendChild(x);
    draggable(card, head);
    const list = el("ol", "ai-signpost__steps");
    steps.forEach((step) => {
      const row = el("li", "ai-signpost__step");
      const text = el("span", "ai-signpost__text", step.text);
      text.addEventListener("click", () => row.classList.toggle("ai-signpost__step--done"));
      row.appendChild(text);
      if (step.place) {
        const go = el("button", "modal__button ai-signpost__go", t("MCP_GUIDE_SHOW", "Show"));
        go.type = "button";
        go.dataset.place = step.place;
        go.addEventListener("click", () => { row.classList.add("ai-signpost__step--done"); showPlace(step.place); });
        row.appendChild(go);
      }
      list.appendChild(row);
    });
    card.append(head, list, el("div", "ai-signpost__from", t("MCP_GUIDE_FROM", "From the AI (MCP server)")));
    document.body.appendChild(card);
  }

  /** open_dialog: ein Fenster des Programms zeigen. Menueeintraege werden angeklickt (nur solche, die ein Fenster oeffnen - die Liste steht beim Server). */
  function open(target) {
    const cut = target.indexOf(":");
    const kind = target.slice(0, cut), name = target.slice(cut + 1);
    if (kind === "menu") {
      const item = document.querySelector('.menubar [data-action="' + name + '"]');
      if (item) item.click(); else missing();
    } else if (kind === "files") { if (window.OCFileManager) window.OCFileManager.open(name); }
    else if (kind === "panel") { if (!window.OCPanelWindow || !window.OCPanelWindow.open(name)) missing(); }
    else showPlace(target);
  }

  // ---- ask_user: eigene Frage der KI mit Knoepfen (Dialog "ai-ask")
  let question = null;

  function reply(id, button) {
    fetch("/api/mcp/answer", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, button }) }).catch(() => {});
  }

  function ask(data) {
    if (!data) return;
    if (data.done) {                                                     // woanders beantwortet
      if (question === data.id) { question = null; delete Modal._hooks["ai-ask"]; Modal.close("ai-ask", true); }
      return;
    }
    const title = document.getElementById("ai-ask-title");
    const footer = document.getElementById("ai-ask-buttons");
    if (!title || !footer) return;
    title.textContent = data.title || t("MCP_ASK_TITLE", "Question from the AI");
    document.getElementById("ai-ask-text").textContent = data.text;
    footer.textContent = "";
    question = data.id;
    data.buttons.forEach((label, index) => {
      const button = el("button", "modal__button" + (index === 0 ? " modal__button--primary" : ""), label);
      button.type = "button";
      button.addEventListener("click", () => { question = null; delete Modal._hooks["ai-ask"]; Modal.close("ai-ask", true); reply(data.id, label); });
      footer.appendChild(button);
    });
    Modal.open("ai-ask");
    Modal._hooks["ai-ask"] = () => { if (question === data.id) { question = null; reply(data.id, null); } };          // X / Esc
  }

  window.OCSignpost = { show, close, open, ask };
})();
