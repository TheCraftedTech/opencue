/*
 * OpenCue website – pages/film.js
 * The video on the home page (section #film). Two sources, set on #film-box:
 *   data-src      a file in assets/video/ (played with the browser's own player), or
 *   data-youtube  a YouTube video id (a poster with a play button; YouTube is only contacted after the visitor presses play,
 *                 through youtube-nocookie.com).
 * The section stays hidden until a source really exists, so a page without the video file shows nothing broken.
 */
(function () {
  "use strict";

  var sec = document.getElementById("film");
  var box = document.getElementById("film-box");
  var frame = document.getElementById("film-frame");
  var poster = document.getElementById("film-poster");
  var play = document.getElementById("film-play");
  var note = document.getElementById("film-note");
  if (!sec || !box || !frame || !play) { return; }

  var ROOT = (window.OC && OC.root) || "";
  var file = (box.getAttribute("data-src") || "").trim();
  var yt = (box.getAttribute("data-youtube") || "").trim();
  var posterUrl = (box.getAttribute("data-poster") || "").trim();
  var useYouTube = /^[\w-]{6,20}$/.test(yt);

  function t(key, fallback) { return (window.OC && OC.t) ? OC.t(key, fallback) : fallback; }

  function reveal() {
    if (posterUrl) { poster.src = ROOT + posterUrl; }
    if (useYouTube && note) { note.hidden = false; }
    sec.hidden = false;
  }

  function fail() {
    var msg = document.createElement("p");
    msg.className = "film-error";
    msg.setAttribute("data-i18n", "film.error");
    msg.textContent = t("film.error", "The video could not be loaded.");
    frame.appendChild(msg);
  }

  var started = false;

  function start() {
    if (started) { return; }
    started = true;
    frame.classList.remove("is-idle");
    play.hidden = true;
    poster.hidden = true;
    if (useYouTube) {
      var f = document.createElement("iframe");
      f.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(yt) + "?autoplay=1&rel=0&modestbranding=1&playsinline=1";
      f.title = (document.getElementById("film-title") || {}).textContent || "OpenCue";
      f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
      f.allowFullscreen = true;
      f.referrerPolicy = "strict-origin-when-cross-origin";
      frame.appendChild(f);
      return;
    }
    var v = document.createElement("video");
    v.controls = true;
    v.autoplay = true;
    v.playsInline = true;
    v.preload = "auto";
    if (posterUrl) { v.poster = ROOT + posterUrl; }
    v.addEventListener("error", function () { v.remove(); fail(); });
    v.src = ROOT + file;
    frame.appendChild(v);
    v.play && v.play().catch(function () { /* the controls stay: the visitor can start it */ });
    v.focus();
  }

  // a click anywhere on the poster starts the video, not only the round button (the button stays for keyboard and screen readers)
  frame.classList.add("is-idle");
  frame.addEventListener("click", start);

  if (useYouTube) {
    reveal();
  } else if (file) {
    // is the file there? (works from a server and from disk: only the header of the file is read)
    var probe = document.createElement("video");
    probe.preload = "metadata";
    probe.muted = true;
    probe.addEventListener("loadedmetadata", function () { reveal(); probe.removeAttribute("src"); probe.load(); }, { once: true });
    probe.addEventListener("error", function () { /* no file: the section stays hidden */ }, { once: true });
    probe.src = ROOT + file;
  }
})();
