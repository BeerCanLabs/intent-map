"""Optional live render (v0.10.0).

A live page is the normal HTML render plus one small script, inserted just before
</body>. The script reloads the page on a timer, which works when the page is opened
as a file:// URL in Chrome and Safari (where fetch and XHR of local files are usually
blocked). Just before each reload it saves the window scroll position, the scroll
position of the map frame, the detail tray and the tables, and the selected demo in
sessionStorage; the next load restores them. Normal renders never include the script,
so they stay byte-identical.
"""
from __future__ import annotations

DEFAULT_RELOAD_SECONDS = 2.0
MIN_RELOAD_SECONDS = 0.5
MAX_RELOAD_SECONDS = 3600.0

_LIVE_JS = """<script id="intent-map-live">
(function () {
  "use strict";
  var RELOAD_MS = __RELOAD_MS__;
  var KEY = "intent-map-live:" + location.pathname;
  var store = null;
  try {
    store = window.sessionStorage;
    store.setItem(KEY + ":probe", "1");
    store.removeItem(KEY + ":probe");
  } catch (e) {
    store = null;
  }
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";

  function scrollers() {
    return Array.prototype.slice.call(document.querySelectorAll(
      ".map-frame, .detail-panel, .table-wrap, .contract-schema-body, .sample-output, pre"));
  }

  function selectedCard() {
    return document.querySelector(".map-card.is-selected");
  }

  function save() {
    if (!store) return;
    var sel = selectedCard();
    var state = {
      x: window.scrollX || window.pageXOffset || 0,
      y: window.scrollY || window.pageYOffset || 0,
      selected: sel ? sel.getAttribute("data-card-id") : null,
      boxes: scrollers().map(function (el) { return [el.scrollTop || 0, el.scrollLeft || 0]; }),
      at: Date.now()
    };
    try { store.setItem(KEY, JSON.stringify(state)); } catch (e) {}
  }

  function restore() {
    if (!store) return;
    var raw = null;
    try { raw = store.getItem(KEY); } catch (e) {}
    if (!raw) return;
    var st;
    try { st = JSON.parse(raw); } catch (e) { return; }
    if (!st || typeof st !== "object") return;
    if (st.selected) {
      var cards = document.querySelectorAll(".map-card");
      for (var i = 0; i < cards.length; i++) {
        if (cards[i].getAttribute("data-card-id") === st.selected) {
          // Cards are SVG <g> elements, which have no click() method; dispatch a click instead.
          if (!cards[i].classList.contains("is-selected")) {
            cards[i].dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window }));
          }
          break;
        }
      }
    }
    var boxes = scrollers();
    var saved = Array.isArray(st.boxes) ? st.boxes : [];
    for (var j = 0; j < boxes.length && j < saved.length; j++) {
      if (Array.isArray(saved[j])) {
        boxes[j].scrollTop = saved[j][0] || 0;
        boxes[j].scrollLeft = saved[j][1] || 0;
      }
    }
    window.scrollTo(st.x || 0, st.y || 0);
  }

  try { restore(); } catch (e) {}
  window.addEventListener("load", function () { try { restore(); } catch (e) {} });
  window.addEventListener("pagehide", save);
  window.addEventListener("beforeunload", save);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") save();
  });
  setInterval(save, 250);

  var timer = null;
  function schedule() {
    if (timer) clearTimeout(timer);
    timer = setTimeout(function () {
      // Do not reload while the reader is typing or choosing in a form control.
      var a = document.activeElement;
      if (a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) { schedule(); return; }
      save();
      location.reload();
    }, RELOAD_MS);
  }
  schedule();
})();
</script>
"""


def check_reload_seconds(value: float) -> float:
    v = float(value)
    if not (MIN_RELOAD_SECONDS <= v <= MAX_RELOAD_SECONDS):
        raise ValueError(
            f"reload interval must be between {MIN_RELOAD_SECONDS:g} and {MAX_RELOAD_SECONDS:g} seconds, got {value}"
        )
    return v


def live_script(reload_seconds: float = DEFAULT_RELOAD_SECONDS) -> str:
    ms = int(round(check_reload_seconds(reload_seconds) * 1000))
    return _LIVE_JS.replace("__RELOAD_MS__", str(ms))


def make_live(html: str, reload_seconds: float = DEFAULT_RELOAD_SECONDS) -> str:
    """Return the normal HTML render with the live-reload script added before </body>."""
    marker = "</body>"
    idx = html.rfind(marker)
    if idx < 0:
        raise ValueError("rendered HTML has no </body> tag")
    return html[:idx] + live_script(reload_seconds) + html[idx:]
