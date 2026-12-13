"""Prob Edge branding: header logo + browser/home-screen icons.

Icons are served from ./static (server.enableStaticServing = true) at <app root>/app/static/.
On Streamlit Community Cloud the visible page is a wrapper (sma-cross-study.streamlit.app/) that hosts the app in a
same-origin iframe (/~/+/). iOS "Add to Home Screen" reads the apple-touch-icon of the TOP document, and the wrapper
ships Streamlit's own apple-touch-icon. A zero-height component iframe runs JS that rewrites the icon links in the
app document and (same origin) the wrapper document to the bull icons.
"""
import json
import os

import streamlit as st

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, "static")
HEADER_LOGO = os.path.join(APP_DIR, "assets", "logo_header.png")   # full "ProbEdge WEEKLY" poster, trimmed

_JS = r"""
(function () {
  var APP = window.parent;                       // the Streamlit app document (iframe on Community Cloud)
  function appRoot() {
    // ".../~/+/" on Community Cloud, ".../" when served directly
    return new URL("./", APP.location.href);
  }
  var root = appRoot();
  var icon = function (name) { return new URL("app/static/" + name, root).href; };
  var TOP = APP;
  try { if (APP.parent && APP.parent !== APP && APP.parent.location.origin === APP.location.origin) TOP = APP.parent; }
  catch (e) { TOP = APP; }

  function setLink(doc, rel, href, sizes, type) {
    var links = Array.prototype.slice.call(doc.head.querySelectorAll('link[rel~="' + rel.split(" ")[0] + '"]'))
      .filter(function (l) { return l.getAttribute("rel") === rel || rel === "icon" && /(^|s)icon(s|$)/.test(l.rel); });
    if (!links.length) {
      var l = doc.createElement("link"); l.rel = rel; doc.head.appendChild(l); links = [l];
    }
    links.forEach(function (l) {
      if (l.getAttribute("href") !== href) l.setAttribute("href", href);
      if (sizes) l.setAttribute("sizes", sizes);
      if (type) l.setAttribute("type", type);
      l.setAttribute("data-prob-edge", "bull");
    });
  }
  function patch(doc, isTop) {
    try {
      setLink(doc, "apple-touch-icon", icon("apple-touch-icon.png"), "180x180");
      setLink(doc, "icon", icon("favicon-64.png"), "64x64", "image/png");
      setLink(doc, "alternate icon", icon("favicon-32.png"), "32x32", "image/png");
      setLink(doc, "shortcut icon", icon("favicon-64.png"), "64x64", "image/png");
      if (isTop) {
        var man = {
          name: "Prob Edge", short_name: "Prob Edge", start_url: TOP.location.href.split("#")[0].split("?")[0],
          display: "standalone", background_color: "#b3c0c8", theme_color: "#12365a",
          icons: [
            { src: icon("icon-192.png"), sizes: "192x192", type: "image/png" },
            { src: icon("icon-512.png"), sizes: "512x512", type: "image/png" },
            { src: icon("apple-touch-icon.png"), sizes: "180x180", type: "image/png" }
          ]
        };
        var href = "data:application/manifest+json," + encodeURIComponent(JSON.stringify(man));
        var m = doc.head.querySelector('link[rel="manifest"]');
        if (!m) { m = doc.createElement("link"); m.rel = "manifest"; doc.head.appendChild(m); }
        if (m.getAttribute("data-prob-edge") !== "bull") { m.setAttribute("href", href); m.setAttribute("data-prob-edge", "bull"); }
        var t = doc.head.querySelector('meta[name="apple-mobile-web-app-title"]');
        if (!t) { t = doc.createElement("meta"); t.name = "apple-mobile-web-app-title"; doc.head.appendChild(t); }
        t.content = "Prob Edge";
      }
    } catch (e) { /* never break the app */ }
  }
  function run() { patch(APP.document, TOP === APP); if (TOP !== APP) patch(TOP.document, true); }
  run();
  // Streamlit / the Cloud wrapper can rewrite head tags after load: keep ours in place.
  [APP, TOP].forEach(function (w) {
    try { new MutationObserver(run).observe(w.document.head, { childList: true, subtree: true, attributes: true, attributeFilter: ["href"] }); }
    catch (e) {}
  });
  var n = 0, iv = setInterval(function () { run(); if (++n > 40) clearInterval(iv); }, 500);
})();
"""


def inject_icons() -> None:
    """Zero-height component that points favicon / apple-touch-icon / manifest at the bull icons."""
    if not os.path.isfile(os.path.join(STATIC_DIR, "apple-touch-icon.png")):
        return
    st.iframe("<script>" + _JS + "</script>", height=1, width=1)
