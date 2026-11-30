/* Digitale Visitenkarte: Parameter lesen und prüfen, Karte anzeigen.
   © 2026 Samuel Zenker (TheCraftedTech) · https://thecraftedtech.github.io/ */
(function () {
  'use strict';

  var CFG = window.TCT_CARD_CONFIG;
  var $ = function (id) { return document.getElementById(id); };
  var embedded = window.parent !== window;

  var DEFAULTS = {
    layout: 'card', theme: 'dark', bg: 'grid', style: 'boxes', radius: '22', accent: 'ffa51f', accent2: '3b82ff',
    bgcolor: '', textcolor: '', font: 'sans',
    name: 'TheCraftedTech', title: 'Technische Betreuung', text: '', avatar: 'logo', logolink: '0', vcard: '0',
    width: '', height: '', scale: '100', logosize: '', qrsize: '148', shape: 'rounded', align: 'center', namestyle: 'white', border: '1', footer: '1'
  };
  // Alte Einzelparameter; sie gelten, solange keine Feldliste (f=…) angegeben ist.
  var LEGACY = { email: '', phone: '', website: 'thecraftedtech.github.io', github: 'TheCraftedTech' };
  var CHOICES = {
    layout: ['card', 'row', 'compact', 'square', 'badge'], theme: ['dark', 'light', 'sand'], bg: ['grid', 'glow', 'beams', 'logo', 'plain'],
    style: ['boxes', 'plain', 'icons'], font: ['sans', 'mono'], shape: ['rounded', 'circle', 'square'],
    align: ['center', 'left'], namestyle: ['white', 'gradient']
  };
  var LAYOUT_WIDTH = { card: 400, row: 640, compact: 560, square: 360, badge: 460 };
  // Feste Formate: immer gleich groß, auf schmalen Seiten als Ganzes verkleinert.
  var FIXED = { compact: { w: 560, h: 280 }, square: { w: 360, h: 360 } };
  var MAX_FIELDS = 20;

  /* ===== Symbole (SVG-Pfade, auch für den Bild-Export) ===================== */
  var ICONS = {
    mail: { d: 'M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM22 7l-10 6L2 7' },
    phone: { d: 'M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.900 .7 2.800a2 2 0 0 1-.5 2.100L8.100 9.900a16 16 0 0 0 6 6l1.300-1.300a2 2 0 0 1 2.100-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.700 2z' },
    chat: { d: 'M21 11.500a8.400 8.400 0 0 1-9 8.400 8.900 8.900 0 0 1-3.800-.9L3 21l1.900-4.800A8.400 8.400 0 0 1 3.600 11.500a8.500 8.500 0 0 1 8.700-8.400A8.400 8.400 0 0 1 21 11.500z' },
    web: { d: 'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20' },
    link: { d: 'M10 13a5 5 0 0 0 7.500.5l3-3a5 5 0 0 0-7-7l-1.700 1.700M14 11a5 5 0 0 0-7.500-.5l-3 3a5 5 0 0 0 7 7l1.700-1.700' },
    github: { fill: true, box: 16, d: 'M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z' },
    instagram: { d: 'M7 2h10a5 5 0 0 1 5 5v10a5 5 0 0 1-5 5H7a5 5 0 0 1-5-5V7a5 5 0 0 1 5-5zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM17.500 6.500h.01' },
    youtube: { d: 'M4 6h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2zM10 9l5 3-5 3z' },
    linkedin: { d: 'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM8 11v6M8 7.500h.01M12 17v-6M12 13.500a2.500 2.500 0 0 1 5 0V17' },
    xcom: { d: 'M4 4l16 16M20 4L4 20' },
    send: { d: 'M22 2L11 13M22 2l-7 20-4-9-9-4z' },
    users: { d: 'M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM23 21v-2a4 4 0 0 0-3-3.900M16 3.100a4 4 0 0 1 0 7.800' },
    // Discord-Symbol (Vektor: Simple Icons, CC0). Marke von Discord: laut discord.com/branding
    // nicht umfärben (color) und nur digital verwenden (Druckformate: siehe export.js).
    discord: { fill: true, color: '#5865f2', d: 'M20.317 4.3698a19.7913 19.7913 0 00-4.8851-1.5152.0741.0741 0 00-.0785.0371c-.211.3753-.4447.8648-.6083 1.2495-1.8447-.2762-3.68-.2762-5.4868 0-.1636-.3933-.4058-.8742-.6177-1.2495a.077.077 0 00-.0785-.037 19.7363 19.7363 0 00-4.8852 1.515.0699.0699 0 00-.0321.0277C.5334 9.0458-.319 13.5799.0992 18.0578a.0824.0824 0 00.0312.0561c2.0528 1.5076 4.0413 2.4228 5.9929 3.0294a.0777.0777 0 00.0842-.0276c.4616-.6304.8731-1.2952 1.226-1.9942a.076.076 0 00-.0416-.1057c-.6528-.2476-1.2743-.5495-1.8722-.8923a.077.077 0 01-.0076-.1277c.1258-.0943.2517-.1923.3718-.2914a.0743.0743 0 01.0776-.0105c3.9278 1.7933 8.18 1.7933 12.0614 0a.0739.0739 0 01.0785.0095c.1202.099.246.1981.3728.2924a.077.077 0 01-.0066.1276 12.2986 12.2986 0 01-1.873.8914.0766.0766 0 00-.0407.1067c.3604.698.7719 1.3628 1.225 1.9932a.076.076 0 00.0842.0286c1.961-.6067 3.9495-1.5219 6.0023-3.0294a.077.077 0 00.0313-.0552c.5004-5.177-.8382-9.6739-3.5485-13.6604a.061.061 0 00-.0312-.0286zM8.02 15.3312c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9555-2.4189 2.157-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.9555 2.4189-2.1569 2.4189zm7.9748 0c-1.1825 0-2.1569-1.0857-2.1569-2.419 0-1.3332.9554-2.4189 2.1569-2.4189 1.2108 0 2.1757 1.0952 2.1568 2.419 0 1.3332-.946 2.4189-2.1568 2.4189Z' },
    pin: { d: 'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0zM12 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6z' },
    text: { d: 'M4 6h16M4 12h16M4 18h10' },
    heading: { d: 'M6 4v16M18 4v16M6 12h12' },
    minus: { d: 'M4 12h16' },
    qr: { d: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h3v3h-3zM21 14v.01M17 21h4v-4' },
    copy: { d: 'M11 9h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2zM5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1' },
    check: { d: 'M5 12l5 5 9-10' },
    save: { d: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM19 8v6M22 11h-6' }
  };
  function iconSvg(name) {
    var i = ICONS[name], box = i.box || 24;
    var own = i.color ? ' style="color:' + i.color + '"' : '';     // feste Markenfarbe
    return '<svg class="ic' + (i.fill ? ' fill' : '') + '"' + own + ' viewBox="0 0 ' + box + ' ' + box + '" aria-hidden="true"><path d="' + i.d + '"/></svg>';
  }

  /* ===== Feldarten ========================================================= */
  function httpsUrl(v) {
    if (!v) return null;
    if (!/^[a-z][a-z0-9+.-]*:/i.test(v)) v = 'https://' + v;
    try {
      var u = new URL(v);
      return (u.protocol === 'https:' && !u.username && !u.password && u.hostname.indexOf('.') > 0) ? u : null;
    } catch (e) { return null; }
  }
  function shortUrl(u) { return (u.host + u.pathname + u.search).replace(/\/$/, ''); }
  function isPhone(v) { return /^\+?[0-9 ()\/-]{3,30}$/.test(v); }
  function isEmail(v) {
    if (!/^[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,80}\.[A-Za-z]{2,}$/.test(v)) return false;
    var list = CFG.allowedEmails || [];
    return !list.length || list.some(function (a) { return a.toLowerCase() === v.toLowerCase(); });
  }
  // Benutzername -> Profil-Link
  function profile(pattern, base, prefix) {
    return function (v) {
      v = v.replace(/^@/, '');
      return pattern.test(v) ? { text: prefix + v, href: base + v } : null;
    };
  }

  // parse() liefert { text, href?, copy? } oder null (= wird nicht angezeigt)
  var TYPES = {
    email: { label: 'E-Mail', icon: 'mail', hint: 'name@domain.de', parse: function (v) { return isEmail(v) ? { text: v, href: 'mailto:' + v, copy: v } : null; } },
    phone: { label: 'Telefon', icon: 'phone', hint: '+49 170 1234567', parse: function (v) { return isPhone(v) ? { text: v, href: 'tel:' + v.replace(/[^0-9+]/g, ''), copy: v } : null; } },
    whatsapp: { label: 'WhatsApp', icon: 'chat', hint: '+49 170 1234567 (mit Vorwahl +…)', parse: function (v) {
      if (!isPhone(v) || !/^(\+|00)/.test(v)) return null;
      return { text: v, href: 'https://wa.me/' + v.replace(/[^0-9]/g, '').replace(/^00/, ''), copy: v };
    } },
    website: { label: 'Website', icon: 'web', hint: 'meine-domain.de', parse: function (v) { var u = httpsUrl(v); return u ? { text: shortUrl(u), href: u.href } : null; } },
    link: { label: 'Eigener Link', icon: 'link', hint: 'https://…', parse: function (v) { var u = httpsUrl(v); return u ? { text: shortUrl(u), href: u.href } : null; } },
    github: { label: 'GitHub', icon: 'github', hint: 'Benutzer oder Benutzer/Repo', parse: profile(/^[A-Za-z0-9][A-Za-z0-9-]{0,38}(\/[A-Za-z0-9._-]{1,100})?$/, 'https://github.com/', 'github.com/') },
    instagram: { label: 'Instagram', icon: 'instagram', hint: 'Benutzername', parse: profile(/^[A-Za-z0-9._]{1,30}$/, 'https://www.instagram.com/', '@') },
    youtube: { label: 'YouTube', icon: 'youtube', hint: 'Kanal-Handle', parse: profile(/^[A-Za-z0-9._-]{3,30}$/, 'https://www.youtube.com/@', '@') },
    linkedin: { label: 'LinkedIn', icon: 'linkedin', hint: 'Profilname aus der URL', parse: profile(/^[A-Za-z0-9\u00C0-\u017F_-]{3,100}$/, 'https://www.linkedin.com/in/', 'linkedin.com/in/') },
    x: { label: 'X', icon: 'xcom', hint: 'Benutzername', parse: profile(/^[A-Za-z0-9_]{1,15}$/, 'https://x.com/', '@') },
    telegram: { label: 'Telegram', icon: 'send', hint: 'Benutzername', parse: profile(/^[A-Za-z0-9_]{4,32}$/, 'https://t.me/', '@') },
    discord: { label: 'Discord', icon: 'discord', hint: 'Benutzername', parse: function (v) { return /^[A-Za-z0-9._]{2,32}$/.test(v) ? { text: v, copy: v } : null; } },
    address: { label: 'Adresse / Ort', icon: 'pin', hint: 'Straße, Ort', parse: function (v) {
      v = v.slice(0, 120);
      return v ? { text: v, href: 'https://www.openstreetmap.org/search?query=' + encodeURIComponent(v), copy: v } : null;
    } },
    text: { label: 'Text', icon: 'text', hint: 'Freier Text', block: true, noLabel: true, parse: function (v) { return v ? { text: v.slice(0, 240) } : null; } },
    heading: { label: 'Überschrift', icon: 'heading', hint: 'z. B. Kontakt', block: true, noLabel: true, parse: function (v) { return v ? { text: v.slice(0, 60) } : null; } },
    divider: { label: 'Trennlinie', icon: 'minus', block: true, noLabel: true, noValue: true, parse: function () { return { text: '' }; } },
    qr: { label: 'QR-Code', icon: 'qr', hint: 'https://…', block: true, parse: function (v) {
      if (v === 'card' || v === 'contact') return { text: v };
      var u = httpsUrl(v);
      return u ? { text: u.href, href: u.href } : null;
    } }
  };

  // 'typ:Wert|Beschriftung' -> { type, value, label }
  function splitField(entry) {
    var s = String(entry), c = s.indexOf(':');
    var type = (c < 0 ? s : s.slice(0, c)).trim().toLowerCase(), rest = c < 0 ? '' : s.slice(c + 1), label = '';
    if (!Object.prototype.hasOwnProperty.call(TYPES, type)) return null;
    if (!TYPES[type].noLabel) {
      var p = rest.indexOf('|');
      if (p > -1) { label = rest.slice(p + 1).trim().slice(0, 60); rest = rest.slice(0, p); }
    }
    return { type: type, value: rest.trim().slice(0, 300), label: label };
  }

  function rawFields(q) {
    if (q.has('f')) return q.getAll('f').map(splitField).filter(Boolean).slice(0, MAX_FIELDS);
    return ['email', 'phone', 'website', 'github'].map(function (k) {
      var v = (q.has(k) ? q.get(k) : LEGACY[k]).trim();
      return v ? { type: k, value: v, label: '' } : null;
    }).filter(Boolean);
  }

  function resolveField(f) {
    var def = TYPES[f.type], r = def.parse(f.value);
    if (!r) return null;
    return { type: f.type, icon: def.icon, block: !!def.block, label: f.label, plain: r.text, text: f.label || r.text, href: r.href || '', copy: r.copy || '' };
  }

  /* ===== Farben ============================================================ */
  var THEMES = {
    dark: { bg: '#0d0f14', fg: '#f4f5f7', dim: '#9aa0ab', line: '#262b36', field: 'rgba(7,8,11,.55)', grid: '#1e222b' },
    light: { bg: '#ffffff', fg: '#10131a', dim: '#5a6270', line: '#dde1e8', field: 'rgba(244,245,248,.85)', grid: '#e8ebf0' },
    sand: { bg: '#e3d2ae', fg: '#241d12', dim: '#66583e', line: '#c9b58c', field: 'rgba(255,250,238,.62)', grid: '#d5c197' }
  };
  function hex(value, fallback) {
    var v = String(value).replace(/^#/, '');
    if (!/^([0-9a-f]{3}|[0-9a-f]{6})$/i.test(v)) return fallback;
    return '#' + (v.length === 3 ? v.replace(/./g, '$&$&') : v).toLowerCase();
  }
  function rgb(h) { return [1, 3, 5].map(function (i) { return parseInt(h.substr(i, 2), 16); }); }
  function mix(a, b, share) {
    var x = rgb(a), y = rgb(b);
    return '#' + x.map(function (v, i) { return ('0' + Math.round(v * share + y[i] * (1 - share)).toString(16)).slice(-2); }).join('');
  }
  function rgba(h, alpha) { return 'rgba(' + rgb(h).join(',') + ',' + alpha + ')'; }
  function luminance(h) {
    var c = rgb(h).map(function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  }
  // Dunkle oder weiße Schrift, je nachdem, was auf der Farbe besser lesbar ist.
  function textOn(h) { return luminance(h) > 0.18 ? '#0a0b0e' : '#ffffff'; }

  function palette(theme, bgcolor, textcolor, accent) {
    var p = {}, base = THEMES[theme];
    Object.keys(base).forEach(function (k) { p[k] = base[k]; });
    if (bgcolor || textcolor) {
      if (bgcolor) { p.bg = bgcolor; p.fg = luminance(bgcolor) > 0.18 ? '#10131a' : '#f4f5f7'; }
      if (textcolor) p.fg = textcolor;
      p.dim = mix(p.fg, p.bg, 0.66);
      p.line = mix(p.fg, p.bg, 0.16);
      p.grid = mix(p.fg, p.bg, 0.07);
      p.field = rgba(mix(p.fg, p.bg, 0.04), 0.72);
    }
    p.light = luminance(p.bg) > 0.4;
    p.accent = accent;
    p.accentText = p.light ? mix(accent, '#000000', 0.62) : accent;     // lesbar auch auf hellem Grund
    p.button = p.light ? p.fg : accent;
    p.buttonText = p.light ? (luminance(p.fg) > 0.4 ? '#10131a' : '#ffffff') : textOn(accent);
    return p;
  }

  /* ===== Parameter -> Modell =============================================== */
  function intIn(value, min, max, fallback) { var n = parseInt(value, 10); return isNaN(n) ? fallback : Math.min(max, Math.max(min, n)); }
  // '480', '480px' oder '80%' -> { n, unit } ; alles andere -> null
  function parseSize(value, minPx, maxPx) {
    var m = /^(\d{1,4})\s*(px|%)?$/.exec(String(value).trim());
    if (!m) return null;
    var unit = m[2] || 'px', n = +m[1];
    return { unit: unit, n: unit === '%' ? Math.min(100, Math.max(10, n)) : Math.min(maxPx, Math.max(minPx, n)) };
  }

  function avatarSrc(value, gh) {
    if (value === 'none' || value === '') return '';
    if (value === 'logo') return 'assets/img/logo-512.png';
    if (value === 'github') return gh ? 'https://avatars.githubusercontent.com/' + gh + '?size=320' : '';
    if (/^[A-Za-z0-9_-]+\.(png|jpe?g|webp|svg)$/i.test(value)) return 'assets/img/' + value;
    try {
      var u = new URL(value), hosts = CFG.imageHosts || [];
      if (u.protocol === 'https:' && !u.username && !u.password && (hosts.indexOf('*') > -1 || hosts.indexOf(u.hostname) > -1)) return u.href;
    } catch (e) { /* ungültige Adresse: kein Bild */ }
    return '';
  }

  // Ziel beim Klick aufs Bild: '1' = erstes Website-Feld (sonst eigener Link), oder eine https-Adresse
  function logoTarget(value, fields) {
    if (value === '1') {
      var field = fields.filter(function (f) { return f.type === 'website'; })[0] || fields.filter(function (f) { return f.type === 'link'; })[0];
      return field ? field.href : '';
    }
    var u = value && value !== '0' ? httpsUrl(value) : null;
    return u ? u.href : '';
  }

  // Lesbare Query: ':', '@', '/' und ',' bleiben stehen.
  function query(params) {
    var out = [];
    params.forEach(function (v, k) {
      out.push(encodeURIComponent(k) + '=' + encodeURIComponent(v).replace(/%3A/g, ':').replace(/%40/g, '@').replace(/%2F/g, '/').replace(/%2C/g, ',').replace(/%20/g, '+'));
    });
    return out.length ? '?' + out.join('&') : '';
  }

  function model(q, publicName) {
    var raw = function (k) { return (q.has(k) ? q.get(k) : DEFAULTS[k]).trim(); };
    var m = {};
    Object.keys(CHOICES).forEach(function (k) { var v = raw(k); m[k] = CHOICES[k].indexOf(v) > -1 ? v : DEFAULTS[k]; });
    m.radius = intIn(raw('radius'), 0, 48, 22);
    m.accent = hex(raw('accent'), '#ffa51f');
    m.accent2 = hex(raw('accent2'), '#3b82ff');
    m.palette = palette(m.theme, hex(raw('bgcolor'), ''), hex(raw('textcolor'), ''), m.accent);
    m.border = raw('border') !== '0';
    m.footer = raw('footer') !== '0';
    m.scale = intIn(raw('scale'), 50, 150, 100) / 100;
    m.logosize = intIn(raw('logosize'), 24, 240, null);
    m.qrsize = intIn(raw('qrsize'), 80, 320, 148);
    m.width = parseSize(raw('width'), 160, 1200);
    m.height = parseSize(raw('height'), 56, 1600);
    m.name = raw('name').slice(0, 60);
    m.title = raw('title').slice(0, 60);
    m.text = raw('text').slice(0, 160);
    m.fields = rawFields(q).map(resolveField).filter(Boolean);

    var ghField = m.fields.filter(function (f) { return f.type === 'github'; })[0];
    // Ohne Feldliste gilt der frühere Standardname, sonst nur, was auf der Karte steht.
    var gh = ghField ? ghField.plain.replace('github.com/', '').split('/')[0] : (q.get('github') || (q.has('f') ? '' : LEGACY.github)).replace(/^@/, '');
    if (!/^[A-Za-z0-9][A-Za-z0-9-]{0,38}$/.test(gh)) gh = '';
    m.avatar = avatarSrc(raw('avatar'), gh);
    m.avatarCustom = !!m.avatar && ['logo', 'github'].indexOf(raw('avatar')) < 0;
    m.fixed = FIXED[m.layout] || null;
    m.logoLink = logoTarget(raw('logolink'), m.fields);
    m.showSave = raw('vcard') !== '0' && !!m.name && m.fields.some(function (f) { return !f.block; });

    // Link zur digitalen Karte (für QR-Codes)
    var own = new URLSearchParams();
    q.forEach(function (v, k) { if (['builder', 'image', 'width', 'height'].indexOf(k) < 0) own.append(k, v); });
    m.cardUrl = publicName ? publicUrl(publicName, m.layout) : CFG.publicUrl + query(own);
    m.publicName = publicName || '';
    return m;
  }

  /* ===== vCard und QR-Inhalt =============================================== */
  function vcard(m) {
    var esc = function (s) { return String(s).replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/([;,])/g, '\\$1'); };
    var lines = ['BEGIN:VCARD', 'VERSION:3.0', 'N:' + esc(m.name) + ';;;;', 'FN:' + esc(m.name)];
    if (m.title) lines.push('TITLE:' + esc(m.title));
    m.fields.forEach(function (f) {
      if (f.type === 'email') lines.push('EMAIL;TYPE=INTERNET:' + esc(f.plain));
      else if (f.type === 'phone') lines.push('TEL:' + esc(f.plain));
      else if (f.type === 'address') lines.push('ADR:;;' + esc(f.plain) + ';;;;');
      else if (!f.block && f.href) lines.push('URL:' + f.href);
    });
    lines.push('END:VCARD');
    return lines.join('\r\n') + '\r\n';
  }

  function qrContent(m, target) { return target === 'card' ? m.cardUrl : target === 'contact' ? vcard(m) : target; }

  // Lange Inhalte: weniger Fehlerkorrektur, dafür gröbere und besser scanbare Module.
  function qrMatrix(text) { return window.TCTQR.matrix(text, text.length > 180 ? 'L' : 'M'); }

  function qrSvg(text) {
    var p = window.TCTQR.path(qrMatrix(text), 3);
    return '<svg xmlns="http://www.w3.org/2000/svg" class="qr" viewBox="0 0 ' + p.size + ' ' + p.size + '" shape-rendering="crispEdges" role="img" aria-label="QR-Code">' +
      '<rect width="' + p.size + '" height="' + p.size + '" fill="#fff"/><path d="' + p.d + '" fill="#0a0b0e"/></svg>';
  }

  /* ===== Hilfen ============================================================ */
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function copyText(value) {
    function fallback() {
      var ta = el('textarea');
      ta.value = value; ta.style.cssText = 'position:fixed;top:-1000px';
      document.body.appendChild(ta); ta.select();
      var ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
      document.body.removeChild(ta);
      return ok ? Promise.resolve() : Promise.reject();
    }
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(value).catch(fallback);
    return fallback();
  }
  // Bild in die Zwischenablage; blobPromise liefert ein PNG. Safari braucht das Versprechen direkt beim Klick.
  function copyImage(blobPromise) {
    if (!(window.ClipboardItem && navigator.clipboard && navigator.clipboard.write)) return Promise.reject(new Error('nicht unterstützt'));
    function write(data) { return navigator.clipboard.write([new ClipboardItem({ 'image/png': data })]); }
    function retry() { return blobPromise.then(write); }
    try { return write(blobPromise).catch(retry); } catch (e) { return retry(); }
  }
  function download(blob, filename) {
    var url = URL.createObjectURL(blob), a = el('a');
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }
  function fileName(m) { return m.name.replace(/[^\wäöüÄÖÜß-]+/g, '_').replace(/^_+|_+$/g, '') || 'visitenkarte'; }

  /* ===== Karte anzeigen ==================================================== */
  function fieldItem(m, f) {
    var li = el('li', 'item t-' + f.type + (f.block ? ' block' : ' link'));
    if (f.type === 'text') li.appendChild(el('p', '', f.plain));
    else if (f.type === 'heading') li.appendChild(el('h2', '', f.plain));
    else if (f.type === 'divider') li.appendChild(el('hr'));
    else if (f.type === 'qr') {
      var fig = el('figure'), box = el(f.href ? 'a' : 'div', 'qrbox');
      try { box.innerHTML = qrSvg(qrContent(m, f.plain)); } catch (e) { box.textContent = e.message; }
      if (f.href) { box.href = f.href; box.target = '_blank'; box.rel = 'noopener noreferrer'; }
      fig.appendChild(box);
      if (f.label) fig.appendChild(el('figcaption', '', f.label));
      li.appendChild(fig);
    } else {
      var a = el(f.href ? 'a' : 'div', 'entry');
      if (f.href) { a.href = f.href; a.target = '_blank'; a.rel = 'noopener noreferrer'; }
      a.title = f.label ? f.label + ': ' + f.plain : f.plain;
      a.innerHTML = iconSvg(f.icon);
      a.appendChild(el('span', '', f.text));
      li.appendChild(a);
      if (!f.href && f.copy) {                   // ohne Link (z. B. Discord): Antippen kopiert
        a.setAttribute('role', 'button');
        a.tabIndex = 0;
        var tap = function () {
          copyText(f.copy).then(function () {
            a.classList.add('done');
            setTimeout(function () { a.classList.remove('done'); }, 1500);
          }, function () {});
        };
        a.addEventListener('click', tap);
        a.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); tap(); } });
      }
      if (f.copy) {
        var b = el('button', 'copy');
        b.type = 'button'; b.innerHTML = iconSvg('copy');
        b.setAttribute('aria-label', f.plain + ' kopieren'); b.title = 'Kopieren';
        b.addEventListener('click', function () {
          copyText(f.copy).then(function () {
            b.classList.add('done'); b.innerHTML = iconSvg('check');
            setTimeout(function () { b.classList.remove('done'); b.innerHTML = iconSvg('copy'); }, 1500);
          }, function () {});
        });
        li.appendChild(b);
      }
    }
    return li;
  }

  function isShort(f) { return f.text.length <= 13; }

  function applyLook(card, m) {
    var p = m.palette, style = card.style;
    var vars = {
      '--radius': m.radius + 'px', '--accent': m.accent, '--accent2': m.accent2, '--bg': p.bg, '--fg': p.fg, '--dim': p.dim,
      '--line': p.line, '--field': p.field, '--gridline': p.grid, '--accent-text': p.accentText, '--button': p.button,
      '--button-text': p.buttonText, '--qr': m.qrsize + 'px'
    };
    Object.keys(vars).forEach(function (k) { style.setProperty(k, vars[k]); });
    if (m.logosize) style.setProperty('--avatar', m.logosize + 'px');
  }

  function renderCard(m) {
    var card = $('card');
    card.className = ['card', 'layout-' + m.layout, 'bg-' + m.bg, 'style-' + m.style, 'font-' + m.font, 'shape-' + m.shape,
      'align-' + m.align, 'name-' + m.namestyle, m.border ? '' : 'no-border', m.footer ? '' : 'no-foot'].join(' ').trim();
    applyLook(card, m);

    var inner = $('inner');
    inner.textContent = '';
    var head = el('div', 'head'), who = el('div', 'who');
    if (m.avatar) {
      var img = el('img', 'avatar'), picture = img;
      if (m.logoLink) {
        picture = el('a', 'avatar-link');
        picture.href = m.logoLink; picture.target = '_blank'; picture.rel = 'noopener noreferrer';
        picture.title = 'Website öffnen';
        picture.setAttribute('aria-label', 'Website öffnen');
        picture.appendChild(img);
      }
      img.alt = m.name ? 'Profilbild von ' + m.name : 'Profilbild';
      img.referrerPolicy = 'no-referrer';
      img.onerror = function () {
        img.onerror = null;
        if (m.avatarCustom) picture.remove(); else img.src = 'assets/img/logo-512.png';
        window.dispatchEvent(new Event('resize'));          // Größe neu berechnen
      };
      img.src = m.avatar;
      head.appendChild(picture);
    }
    // Texte ausschließlich über textContent setzen (kein HTML aus der URL).
    if (m.title) who.appendChild(el('p', 'role', m.title));
    if (m.name) who.appendChild(el('h1', 'name', m.name));
    if (m.text) who.appendChild(el('p', 'text', m.text));
    head.appendChild(who);
    inner.appendChild(head);

    var fields = m.fields;
    if (m.layout === 'badge') fields = fields.filter(function (f) { return !f.block && f.href; }).slice(0, 5);
    var side = el('div', 'side'), list = el('ul', 'contacts');
    fields.forEach(function (f) { list.appendChild(fieldItem(m, f)); });
    if (m.layout === 'square') {               // zwei Spalten nur für kurze Beschriftungen
      var run = [], wide = function (i) { list.children[i].classList.add('wide'); };
      [].concat(fields, [{ block: true }]).forEach(function (f, i) {
        if (!f.block && isShort(f)) { run.push(i); return; }
        if (run.length % 2) wide(run[run.length - 1]);      // einzelnes Feld geht über beide Spalten
        run = [];
        if (!f.block) wide(i);
      });
    }
    if (fields.length) side.appendChild(list);
    if (m.showSave && m.layout !== 'badge') {
      var save = el('button', 'save');
      save.type = 'button'; save.innerHTML = iconSvg('save') + '<span>Kontakt speichern</span>';
      save.addEventListener('click', function () { download(new Blob([vcard(m)], { type: 'text/vcard;charset=utf-8' }), fileName(m) + '.vcf'); });
      side.appendChild(save);
    }
    if (side.firstChild) inner.appendChild(side); else card.classList.add('no-contacts');
    var foot = el('a', 'foot', 'thecraftedtech.github.io');
    foot.href = 'https://thecraftedtech.github.io/'; foot.target = '_blank'; foot.rel = 'noopener';
    inner.appendChild(foot);

    document.title = (m.name || 'Visitenkarte') + (m.title ? ' - ' + m.title : '');
    $('stage').hidden = false;
    return setupSize(card, m);
  }

  /* ===== Größe ============================================================= */
  // Inhalt verkleinern, bis er in die vorgegebene Höhe passt.
  function shrinkToFit(card, inner, height, start) {
    var zoom = start, css = getComputedStyle(card);
    var room = height - parseFloat(css.paddingTop) - parseFloat(css.paddingBottom) - 2;
    inner.style.zoom = zoom;
    for (var i = 0; i < 6; i++) {            // mehrfach, weil sich beim Verkleinern der Umbruch ändert
      var needed = inner.getBoundingClientRect().height;
      if (needed <= room + 0.5 || zoom <= 0.3) break;
      zoom = Math.max(0.3, zoom * room / needed);
      inner.style.zoom = zoom;
    }
  }
  function refitOn(inner, fit) {
    fit();
    window.addEventListener('resize', fit);
    window.addEventListener('load', fit);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
    var img = inner.querySelector('.avatar');
    if (img) img.addEventListener('load', fit);
  }
  // Feste Formate: Inhalt in die Karte einpassen, dann die ganze Karte auf den Platz skalieren.
  function setupFixed(card, m) {
    var inner = $('inner'), W = m.fixed.w, H = m.fixed.h;
    document.documentElement.classList.add('fixed');
    card.style.width = W + 'px';
    card.style.height = H + 'px';
    card.style.maxWidth = 'none';
    refitOn(inner, function () {
      card.style.zoom = 1;
      shrinkToFit(card, inner, H, m.scale);
      var gap = embedded ? 4 : 48;
      var cap = !m.width ? 1 : m.width.unit === 'px' ? m.width.n / W : Infinity;
      card.style.zoom = Math.max(0.2, Math.min(cap, (window.innerWidth - gap) / W, (window.innerHeight - (embedded ? 3 : gap)) / H));
    });
    return 'fixed';
  }

  function setupSize(card, m) {
    if (m.fixed) return setupFixed(card, m);
    var inner = $('inner'), w = m.width, h = m.height;
    card.style.width = '';
    if (!w) card.style.maxWidth = Math.round(LAYOUT_WIDTH[m.layout] * Math.max(1, m.scale)) + 'px';
    else if (w.unit === 'px') card.style.maxWidth = w.n + 'px';
    else {                                   // Prozent: im iframe regelt das die einbettende Seite
      card.style.maxWidth = 'none';
      if (!embedded) card.style.width = w.n + '%';
    }

    refitOn(inner, function () {
      inner.style.zoom = m.scale;
      card.style.height = '';
      if (!h) return;
      var target = h.unit === 'px' ? h.n : Math.round(embedded ? window.innerHeight - 4 : window.innerHeight * h.n / 100 - (h.n === 100 ? 48 : 0));
      shrinkToFit(card, inner, target, m.scale);
      card.style.height = target + 'px';
    });
    return h;
  }

  /* ===== Hinweis: Karte nicht gefunden ===================================== */
  function renderNotFound() {
    var m = model(new URLSearchParams({ f: '' })), card = $('card');
    card.className = 'card notice layout-card bg-grid font-sans';
    applyLook(card, m);
    $('inner').innerHTML = '<img class="avatar" src="assets/img/logo-192.png" alt="">' +
      '<h1 class="name">Karte nicht gefunden</h1><p class="text">Diese Visitenkarte gibt es nicht.</p>' +
      '<div class="notice-actions"><a href="https://thecraftedtech.github.io/" target="_blank" rel="noopener">Zur Website</a></div>';
    document.title = 'Karte nicht gefunden - TheCraftedTech';
    $('stage').hidden = false;
    return setupSize(card, m);
  }

  /* ===== Nur als Bild anzeigen (?image=card|print|…) ======================= */
  function renderImage(m, format) {
    var stage = $('stage'), formats = window.TCTExport.FORMATS;
    if (!Object.prototype.hasOwnProperty.call(formats, format)) format = 'card';
    stage.textContent = '';
    stage.classList.add('image');
    stage.hidden = false;
    document.title = (m.name || 'Visitenkarte') + ' - ' + formats[format].label;
    window.TCTExport.render(m, format, { scale: 2 }).then(function (canvas) {   // Anzeige klein, Download groß
      var img = el('img');
      img.id = 'export';
      img.alt = 'Visitenkarte ' + m.name;
      img.style.maxWidth = (m.width && m.width.unit === 'px' ? m.width.n : format === 'card' ? LAYOUT_WIDTH[m.layout] : formats[format].show) + 'px';
      img.src = canvas.toDataURL('image/png');
      stage.appendChild(img);
      img.addEventListener('load', reportHeight);
      if (!embedded) {
        var full = function () { return window.TCTExport.render(m, format).then(function (c) { return window.TCTExport.png(c, format); }); };
        var copy = el('button', 'save', 'Bild kopieren');
        copy.type = 'button';
        copy.addEventListener('click', function () {
          copyImage(full()).then(function () { copy.textContent = 'Kopiert ✓'; }, function () { copy.textContent = 'Kopieren nicht möglich'; });
        });
        stage.appendChild(copy);
        var b = el('button', 'save', 'PNG herunterladen');
        b.type = 'button';
        b.addEventListener('click', function () {
          full().then(function (blob) { download(blob, fileName(m) + '-' + format + '.png'); });
        });
        stage.appendChild(b);
      }
    }).catch(function () {
      stage.appendChild(el('p', 'image-error', 'Das Bild konnte nicht erzeugt werden. Der Export funktioniert online oder über einen lokalen Server, nicht per Doppelklick auf die Datei.'));
    });
  }

  /* ===== Höhe an die einbettende Seite melden ============================== */
  var observing = false;
  function reportHeight() {
    if (!embedded) return;
    var send = function () {
      // Übertragen wird nur die Höhe, keine Inhalte – daher ist '*' als Ziel unkritisch.
      window.parent.postMessage({ type: 'tct-card', height: Math.ceil($('stage').getBoundingClientRect().height) }, '*');
    };
    if (!observing) {
      observing = true;
      if ('ResizeObserver' in window) new ResizeObserver(send).observe($('stage'));
      window.addEventListener('load', send);
    }
    send();
  }

  /* ===== Öffentliche Karten ================================================ */
  function isPublic(name) { return Object.prototype.hasOwnProperty.call(CFG.publicCards, name); }
  function isBar(name) { return isPublic(name) && CFG.publicCards[name].layout === 'badge'; }
  function publicShape(layout) { return layout === 'square' ? 'square' : 'compact'; }
  // Kurze Adresse: business-card.html?NAME
  function publicUrl(name, layout) { return CFG.publicUrl + '?' + encodeURIComponent(name) + (layout === 'square' ? '&layout=square' : ''); }
  // ?NAME oder ?card=NAME  ->  NAME ; sonst null
  function publicName(q) {
    if (q.has('card')) return q.get('card');
    var found = null;
    q.forEach(function (v, k) { if (v === '' && isPublic(k)) found = k; });
    return found;
  }
  function publicParams(name, layout) {
    if (!isPublic(name)) return null;
    var preset = CFG.publicCards[name], p = new URLSearchParams();
    Object.keys(preset).forEach(function (k) {
      if (k === 'fields') { preset.fields.forEach(function (f) { p.append('f', f); }); if (!preset.fields.length) p.append('f', ''); }
      else if (k !== 'label') p.set(k, preset[k]);
    });
    p.set('layout', isBar(name) ? 'badge' : publicShape(layout));       // Leisten haben nur ein Format
    return p;
  }

  /* ===== Start ============================================================= */
  function boot() {
    var q = new URLSearchParams(location.search), size, name = publicName(q);
    if (name === null && q.has('builder')) return window.TCTBuilder.run(q);
    if (!embedded) document.documentElement.classList.add('standalone');

    if (name !== null) {                       // fertige Karte: Inhalt steht fest
      // Direkt am Handy geöffnet (z. B. per QR-Code) ist das Quadrat besser lesbar.
      var narrow = !embedded && !q.has('image') && window.innerWidth < 600;
      var p = publicParams(name, q.get('layout') || (narrow ? 'square' : ''));
      if (!p) size = renderNotFound();
      else {
        // Leisten dürfen sich zusätzlich an helle oder dunkle Seiten anpassen.
        (isBar(name) ? ['width', 'scale', 'theme'] : ['width', 'scale']).forEach(function (k) { if (q.has(k)) p.set(k, q.get(k)); });
        var pm = model(p, name);
        if (q.has('image')) return renderImage(pm, q.get('image'));
        size = renderCard(pm);
      }
    } else if (q.has('image')) return renderImage(model(q), q.get('image'));
    else size = renderCard(model(q));
    // Feste Formate und Höhe in %: Hier bestimmt die einbettende Seite die Höhe – nichts melden.
    if (!(size === 'fixed' || (size && size.unit === '%'))) reportHeight();
  }

  window.TCTCard = {
    boot: boot, model: model, query: query, rawFields: rawFields, resolveField: resolveField, publicParams: publicParams, publicUrl: publicUrl,
    isBar: isBar, parseSize: parseSize, vcard: vcard, qrContent: qrContent, qrSvg: qrSvg, qrMatrix: qrMatrix, isShort: isShort, iconSvg: iconSvg, el: el, copyText: copyText,
    download: download, copyImage: copyImage, fileName: fileName, rgba: rgba, mix: mix,
    TYPES: TYPES, ICONS: ICONS, DEFAULTS: DEFAULTS, LAYOUT_WIDTH: LAYOUT_WIDTH, FIXED: FIXED, MAX_FIELDS: MAX_FIELDS, embedded: embedded
  };
})();
