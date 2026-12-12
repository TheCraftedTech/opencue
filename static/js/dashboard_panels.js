// Copyright (C) 2026 Samuel Zenker
// SPDX-License-Identifier: GPL-3.0-or-later
/* Gestaltungs-Panels fuer eigene Dashboards: TRENNLINIE ("divider") und TEXTFELD ("textbox").
 * Beide liegen ohne Titelleiste, Rahmen und Hintergrund auf der Arbeitsflaeche (mit "Rahmen und Hintergrund" gelten die Farben aus den Panel-Eigenschaften) und
 * lassen im Betrieb Klicks durch; bewegt und eingestellt werden sie wie jedes Panel im Bearbeitungsmodus (Rechtsklick -> Eigenschaften). Stil: style.css, Abschnitt "Gestaltungs-Panels". */
(function () {
  "use strict";

  var HEX = /^#[0-9a-fA-F]{6}$/;
  var LINE_COLOR = "#6b6b73";          // Vorgabe der Linie (gespeichert als "" = Vorgabe)
  var TEXT_COLOR = "#ededf0";          // Vorgabe der Schrift (gespeichert als "" = Textfarbe des Panels)
  var inheritedColor = TEXT_COLOR;     // die Farbe, die "Vorgabe" gerade bedeutet (Design / Textfarbe des Panels) - das Farbfeld zeigt sie an
  var toHex = function (css) {
    var m = /^rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(css || "");
    return m ? "#" + [m[1], m[2], m[3]].map(function (v) { return ("0" + Number(v).toString(16)).slice(-2); }).join("") : TEXT_COLOR;
  };

  var clamp = function (value, low, high, fallback) {
    var n = parseFloat(value);
    return Number.isFinite(n) ? Math.max(low, Math.min(high, n)) : fallback;
  };
  var pick = function (value, options) { return options.indexOf(value) >= 0 ? value : options[0]; };
  var valueOf = function (id) { var node = document.getElementById(id); return node ? node.value : ""; };
  var checked = function (id) { var node = document.getElementById(id); return !!(node && node.checked); };
  var colorOf = function (id, standard) {
    var value = (valueOf(id) || "").trim().toLowerCase();
    return HEX.test(value) && value !== standard ? value : "";
  };

  // ------------------------------------------------------------------------------------------ Felder der Eigenschaften
  function form(api) {
    var frag = document.createDocumentFragment();
    var row = function (id, labelKey, control, extra) {
      var line = document.createElement("div");
      line.className = "modal__field modal__field--aligned";
      var label = document.createElement("label");
      label.htmlFor = id;
      label.textContent = api.i18n(labelKey);
      line.appendChild(label);
      line.appendChild(control);
      if (extra) line.appendChild(extra);
      frag.appendChild(line);
    };
    var input = function (id, type, value) {
      var node = document.createElement(type === "textarea" ? "textarea" : "input");
      if (type !== "textarea") node.type = type;
      node.id = id;
      node.className = "modal__input";
      node.value = value;
      return node;
    };
    return {
      frag: frag,
      text: function (id, labelKey, value) { row(id, labelKey, input(id, "text", value || "")); },
      area: function (id, labelKey, value) {
        var node = input(id, "textarea", value || "");
        node.rows = 4;
        node.maxLength = 2000;
        row(id, labelKey, node);
      },
      number: function (id, labelKey, value, low, high, step) {
        var node = input(id, "number", value);
        node.min = low;
        node.max = high;
        node.step = step;
        row(id, labelKey, node);
      },
      select: function (id, labelKey, options, value) {
        var node = document.createElement("select");
        node.id = id;
        node.className = "modal__input";
        options.forEach(function (pair) {
          var option = document.createElement("option");
          option.value = pair[0];
          option.textContent = api.i18n(pair[1]);
          node.appendChild(option);
        });
        node.value = value;
        row(id, labelKey, node);
      },
      color: function (prefix, labelKey, value) {
        var swatch = input(prefix + "-sw", "color", value);
        swatch.className = "color-swatch-input";
        var hex = input(prefix + "-hex", "text", value);
        hex.className = "color-hex-input";
        hex.maxLength = 7;
        row(prefix + "-hex", labelKey, swatch, hex);
      },
      toggle: function (id, labelKey, on) {
        var line = document.createElement("div");
        line.className = "modal__field modal__field--checkbox";
        var sw = makeToggleSwitch(id, on);
        var label = document.createElement("label");
        label.htmlFor = id;
        label.textContent = api.i18n(labelKey);
        line.appendChild(sw.label);
        line.appendChild(label);
        frag.appendChild(line);
      },
    };
  }

  // ------------------------------------------------------------------------------------------ Trennlinie
  function paintDivider(wrap, mc) {
    var style = pick(mc.line_style, ["solid", "dashed", "dotted", "double"]);
    var thickness = clamp(mc.thickness, 1, 40, 2);
    if (style === "double") thickness = Math.max(3, thickness);
    wrap.dataset.orientation = pick(mc.orientation, ["auto", "horizontal", "vertical"]);
    wrap.dataset.align = pick(mc.label_align, ["center", "start", "end"]);
    wrap.style.setProperty("--dash-color", HEX.test(mc.line_color || "") ? mc.line_color : LINE_COLOR);
    wrap.style.setProperty("--dash-width", thickness + "px");
    wrap.style.setProperty("--dash-style", style);
    wrap.classList.toggle("dash--framed", !!mc.frame);
    var caption = wrap.querySelector(".dash__caption");
    caption.textContent = mc.label || "";
    caption.hidden = !mc.label;
    caption.style.fontSize = clamp(mc.font_size, 0.4, 5, 0.85) + "rem";
    caption.style.color = HEX.test(mc.line_color || "") ? mc.line_color : "";
    orient(wrap);
  }
  function orient(wrap) {
    var mode = wrap.dataset.orientation;
    var vertical = mode === "vertical" || (mode === "auto" && wrap.clientHeight > wrap.clientWidth);
    wrap.classList.toggle("dash--vertical", vertical);
  }
  var watcher = window.ResizeObserver ? new ResizeObserver(function (entries) { entries.forEach(function (e) { orient(e.target); }); }) : null;

  window.__panelPlugins.register({
    type: "divider",
    buildContent: function (panel) {
      var wrap = document.createElement("div");
      wrap.className = "dash dash--line";
      var before = document.createElement("span");
      before.className = "dash__line dash__line--before";
      var caption = document.createElement("span");
      caption.className = "dash__caption";
      var after = document.createElement("span");
      after.className = "dash__line dash__line--after";
      wrap.appendChild(before);
      wrap.appendChild(caption);
      wrap.appendChild(after);
      paintDivider(wrap, panel.module_config || {});
      if (watcher) watcher.observe(wrap);
      return wrap;
    },
    onModuleConfigChanged: function (panelEl, mc) {
      var wrap = panelEl.querySelector(".dash--line");
      if (wrap) paintDivider(wrap, mc || {});
    },
    buildPropertiesPane: function (mc, api) {
      var f = form(api);
      mc = mc || {};
      f.color("panel-divider-color", "DASH_LINE_COLOR", HEX.test(mc.line_color || "") ? mc.line_color : LINE_COLOR);
      f.number("panel-divider-thickness", "DASH_THICKNESS", clamp(mc.thickness, 1, 40, 2), 1, 40, 1);
      f.select("panel-divider-style", "DASH_LINE_STYLE", [["solid", "DASH_STYLE_SOLID"], ["dashed", "DASH_STYLE_DASHED"], ["dotted", "DASH_STYLE_DOTTED"], ["double", "DASH_STYLE_DOUBLE"]],
        pick(mc.line_style, ["solid", "dashed", "dotted", "double"]));
      f.select("panel-divider-orientation", "DASH_ORIENTATION", [["auto", "DASH_ORIENT_AUTO"], ["horizontal", "DASH_ORIENT_H"], ["vertical", "DASH_ORIENT_V"]],
        pick(mc.orientation, ["auto", "horizontal", "vertical"]));
      f.text("panel-divider-label", "DASH_CAPTION", mc.label);
      f.select("panel-divider-align", "DASH_CAPTION_POS", [["center", "DASH_POS_CENTER"], ["start", "DASH_POS_START"], ["end", "DASH_POS_END"]], pick(mc.label_align, ["center", "start", "end"]));
      f.number("panel-divider-fontsize", "BUTTON_SETTINGS_FONT_SIZE", clamp(mc.font_size, 0.4, 5, 0.85), 0.4, 5, 0.05);
      f.toggle("panel-divider-frame", "DASH_FRAME", !!mc.frame);
      return f.frag;
    },
    afterPropertiesPaneInserted: function (paneEl, panelId, api) {
      api.wireColorPair("panel-divider-color-sw", "panel-divider-color-hex", function () {});
      window.__widgetPreviewWiring(paneEl, panelId, "divider");
    },
    readPropertiesPane: function () {
      return {
        line_color: colorOf("panel-divider-color-hex", LINE_COLOR),
        thickness: clamp(valueOf("panel-divider-thickness"), 1, 40, 2),
        line_style: valueOf("panel-divider-style") || "solid",
        orientation: valueOf("panel-divider-orientation") || "auto",
        label: valueOf("panel-divider-label"),
        label_align: valueOf("panel-divider-align") || "center",
        font_size: clamp(valueOf("panel-divider-fontsize"), 0.4, 5, 0.85),
        frame: checked("panel-divider-frame"),
      };
    },
  });

  // ------------------------------------------------------------------------------------------ Textfeld
  function paintText(wrap, mc) {
    var body = wrap.querySelector(".dash__text");
    body.textContent = mc.text || "";
    body.style.fontSize = clamp(mc.font_size, 0.4, 12, 1) + "rem";
    body.style.color = HEX.test(mc.color || "") ? mc.color : "";
    body.style.textAlign = pick(mc.align, ["left", "center", "right"]);
    body.style.fontWeight = mc.bold ? "700" : "400";
    wrap.dataset.valign = pick(mc.valign, ["middle", "top", "bottom"]);
    wrap.classList.toggle("dash--framed", !!mc.frame);
  }

  window.__panelPlugins.register({
    type: "textbox",
    buildContent: function (panel) {
      var wrap = document.createElement("div");
      wrap.className = "dash dash--textbox";
      var body = document.createElement("div");
      body.className = "dash__text";
      body.dataset.i18nAria = "DASH_TEXT_PLACEHOLDER";          // Sprachwechsel haelt das aria-label aktuell; im Bearbeitungsmodus zeigt ein leeres Feld es an (CSS)
      body.setAttribute("aria-label", i18n("DASH_TEXT_PLACEHOLDER"));
      wrap.appendChild(body);
      paintText(wrap, panel.module_config || {});
      return wrap;
    },
    onModuleConfigChanged: function (panelEl, mc) {
      var wrap = panelEl.querySelector(".dash--textbox");
      if (wrap) paintText(wrap, mc || {});
    },
    buildPropertiesPane: function (mc, api) {
      var f = form(api);
      mc = mc || {};
      f.area("panel-textbox-text", "DASH_TEXT", mc.text);
      f.number("panel-textbox-fontsize", "BUTTON_SETTINGS_FONT_SIZE", clamp(mc.font_size, 0.4, 12, 1), 0.4, 12, 0.1);
      f.color("panel-textbox-color", "DASH_TEXT_COLOR", HEX.test(mc.color || "") ? mc.color : TEXT_COLOR);
      f.select("panel-textbox-align", "DASH_ALIGN", [["left", "DASH_ALIGN_LEFT"], ["center", "DASH_ALIGN_CENTER"], ["right", "DASH_ALIGN_RIGHT"]], pick(mc.align, ["left", "center", "right"]));
      f.select("panel-textbox-valign", "DASH_VALIGN", [["top", "DASH_VALIGN_TOP"], ["middle", "DASH_VALIGN_MIDDLE"], ["bottom", "DASH_VALIGN_BOTTOM"]], pick(mc.valign, ["middle", "top", "bottom"]));
      f.toggle("panel-textbox-bold", "DASH_BOLD", !!mc.bold);
      f.toggle("panel-textbox-frame", "DASH_FRAME", !!mc.frame);
      return f.frag;
    },
    afterPropertiesPaneInserted: function (paneEl, panelId, api) {
      api.wireColorPair("panel-textbox-color-sw", "panel-textbox-color-hex", function () {});
      var wrap = document.querySelector('[data-panel-id="' + panelId + '"] .dash--textbox');
      inheritedColor = wrap ? toHex(getComputedStyle(wrap).color) : TEXT_COLOR;
      var body = wrap && wrap.querySelector(".dash__text");
      if (body && !body.style.color) {                       // keine eigene Farbe: das Feld zeigt die wirklich sichtbare
        document.getElementById("panel-textbox-color-sw").value = inheritedColor;
        document.getElementById("panel-textbox-color-hex").value = inheritedColor;
      }
      window.__widgetPreviewWiring(paneEl, panelId, "textbox");
    },
    readPropertiesPane: function () {
      return {
        text: valueOf("panel-textbox-text"),
        font_size: clamp(valueOf("panel-textbox-fontsize"), 0.4, 12, 1),
        color: colorOf("panel-textbox-color-hex", inheritedColor),
        align: valueOf("panel-textbox-align") || "left",
        valign: valueOf("panel-textbox-valign") || "middle",
        bold: checked("panel-textbox-bold"),
        frame: checked("panel-textbox-frame"),
      };
    },
  });
})();
