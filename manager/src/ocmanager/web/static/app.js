// OpenCylinder Manager — tiny progressive enhancements (CSP: no inline scripts).
(function () {
  // CSRF token for every htmx request
  document.body.addEventListener("htmx:configRequest", function (e) {
    var meta = document.querySelector('meta[name="csrf-token"]');
    if (meta) e.detail.headers["X-CSRF-Token"] = meta.content;
  });

  // Never fail silently: show a message when an htmx request errors or the
  // server cannot be reached (htmx does not swap error responses by itself).
  function showError(msg) {
    var main = document.querySelector("main") || document.body;
    var box = document.createElement("div");
    box.className = "flash error";
    box.setAttribute("role", "alert");
    box.textContent = msg;
    main.insertBefore(box, main.firstChild);
    window.scrollTo(0, 0);
  }
  document.body.addEventListener("htmx:responseError", function (e) {
    var x = e.detail.xhr;
    showError("Request failed (HTTP " + x.status + "). " + (x.status === 403
      ? "Not allowed or the page is outdated — reload the page." : "Reload the page and try again."));
  });
  document.body.addEventListener("htmx:sendError", function () {
    showError("The manager is not reachable — is it still running (python3 manager/app.py)?");
  });

  // Long actions (reading / writing a card) say what they do, with a running timer,
  // and lock the station until done — visible wherever the page is scrolled.
  var busyTimer = null;
  function showBusy(msg) {
    var box = document.getElementById("busy-box");
    if (!box) {
      box = document.createElement("div");
      box.id = "busy-box";
      box.setAttribute("role", "status");
      box.innerHTML = '<span class="spinner"></span><span class="busy-msg"></span><span class="busy-sec"></span>';
      document.body.appendChild(box);
    }
    box.querySelector(".busy-msg").textContent = msg;
    var t0 = Date.now(), sec = box.querySelector(".busy-sec");
    sec.textContent = "";
    clearInterval(busyTimer);
    busyTimer = setInterval(function () { sec.textContent = Math.round((Date.now() - t0) / 1000) + " s"; }, 500);
    box.className = "show";
    var st = document.getElementById("station");
    if (st) st.classList.add("is-busy");
  }
  function hideBusy() {
    clearInterval(busyTimer);
    var box = document.getElementById("busy-box");
    if (box) box.className = "";
    var st = document.getElementById("station");
    if (st) st.classList.remove("is-busy");
  }
  document.body.addEventListener("htmx:beforeRequest", function (e) {
    var src = e.detail.elt && e.detail.elt.closest && e.detail.elt.closest("[data-busy]");
    if (src) showBusy(src.getAttribute("data-busy"));
  });
  document.body.addEventListener("htmx:afterRequest", hideBusy);

  // <input type="checkbox" data-enables="#button"> — the button works only when ticked
  document.addEventListener("change", function (e) {
    var sel = e.target.getAttribute && e.target.getAttribute("data-enables");
    if (!sel) return;
    var b = document.querySelector(sel);
    if (b) { b.disabled = !e.target.checked; b.title = e.target.checked ? "" : b.title; }
  });

  // Card station: detect cards by themselves. Every 2 s ask the reader for the UID
  // in the field (cheap); re-read the card only when it changed. Paused while any
  // request runs, and when "detect cards" is unticked.
  var inflight = 0;
  document.body.addEventListener("htmx:beforeRequest", function () { inflight++; });
  document.body.addEventListener("htmx:afterRequest", function () { inflight = Math.max(0, inflight - 1); });
  function stationRead() {
    var st = document.getElementById("station");
    if (!st || !window.htmx) return;
    htmx.ajax("POST", st.getAttribute("data-station") + "/read",
              {source: "#station-prefill", target: "#station", swap: "innerHTML"});
  }
  function poll() {
    var st = document.getElementById("station"), auto = document.getElementById("auto-detect");
    var bar = st && st.querySelector(".statusbar");
    if (!st || !bar || !auto || !auto.checked || inflight > 0 || document.hidden) return;
    if (bar.getAttribute("data-read") === "no") { stationRead(); return; }
    fetch(st.getAttribute("data-station") + "/presence", {credentials: "same-origin"})
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d.busy || d.error || inflight > 0) return;
        var now = d.uid || "";
        if (now !== (bar.getAttribute("data-uid") || "")) stationRead();
      }).catch(function () {});
  }
  setInterval(poll, 2000);
  document.addEventListener("DOMContentLoaded", function () { setTimeout(poll, 100); });

  // <form data-confirm="..."> asks before submitting (works with and without htmx)
  document.addEventListener("submit", function (e) {
    var msg = e.target.getAttribute && e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);

  // <select data-nav> navigates to the selected option's value
  document.addEventListener("change", function (e) {
    if (e.target.matches && e.target.matches("select[data-nav]") && e.target.value) {
      window.location = e.target.value;
    }
  });

  // <button data-print="#id"> prints only that element (e.g. a backup code)
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-print]");
    if (!b) return;
    var el = document.querySelector(b.getAttribute("data-print"));
    if (!el) return;
    document.body.classList.add("print-one");
    el.classList.add("print-target");
    window.addEventListener("afterprint", function done() {
      document.body.classList.remove("print-one");
      el.classList.remove("print-target");
      window.removeEventListener("afterprint", done);
    });
    window.print();
  });

  // <button data-copy="#id"> copies the text of an element
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-copy]");
    if (!b) return;
    var el = document.querySelector(b.getAttribute("data-copy"));
    if (el && navigator.clipboard) {
      navigator.clipboard.writeText(el.innerText).then(function () {
        var t = b.textContent; b.textContent = "Copied"; setTimeout(function () { b.textContent = t; }, 1200);
      });
    }
  });
})();
