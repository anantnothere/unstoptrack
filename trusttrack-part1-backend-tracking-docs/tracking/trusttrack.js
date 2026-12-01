/*! TrustTrack browser tracker v1.0.0 | Unstop affiliate attribution | no secrets in this file */
(function (w, d) {
  "use strict";
  var VERSION = "1.0.0";
  if (w.TrustTrack && w.TrustTrack.__loaded) return; // never initialise twice

  // ------------------------------------------------------------------ config
  var stub = w.TrustTrack || {};
  var queued = (stub.q || []).slice();
  var user = w.TrustTrackConfig || {};
  var script = d.currentScript || (function () {
    var s = d.getElementsByTagName("script");
    for (var i = s.length - 1; i >= 0; i--) if (/trusttrack(\.min)?\.js/.test(s[i].src || "")) return s[i];
    return null;
  })();
  function attr(n) { return script ? script.getAttribute("data-" + n) : null; }
  function scriptOrigin() {
    try { return script && script.src ? new URL(script.src, w.location.href).origin : ""; } catch (e) { return ""; }
  }
  var cfg = {
    endpoint: (user.endpoint || attr("endpoint") || scriptOrigin()).replace(/\/+$/, ""),
    cookieDomain: user.cookieDomain || attr("cookie-domain") || "",
    attributionDays: Math.min(Math.max(parseInt(user.attributionDays || attr("attribution-days") || "30", 10) || 30, 1), 365),
    maxClicks: 5,
    requireConsent: !!(user.requireConsent || attr("require-consent") === "true"),
    cleanUrl: user.cleanUrl !== false,
    sendWithoutClickId: user.sendWithoutClickId !== false,
    debug: !!(user.debug || attr("debug") === "true" || /[?&]tt_debug=1/.test(w.location.search))
  };
  var KEY = "tt_attr", FIRED = "tt_fired", PENDING = "tt_pending", COOKIE = "_tt_attr";
  var CLICK_RE = /^CLK_[0-9a-z]{6,12}_[a-z2-9]{10}_[a-z2-7]{10}$/;
  var EVENT_RE = /^[a-z0-9_]{3,64}$/;
  var DAY = 864e5;

  function log() {
    if (!cfg.debug || !w.console) return;
    var a = ["%c[TrustTrack " + VERSION + "]", "color:#174A80;font-weight:600"];
    for (var i = 0; i < arguments.length; i++) a.push(arguments[i]);
    w.console.log.apply(w.console, a);
  }

  // ------------------------------------------------------------------ storage (localStorage -> cookie -> memory)
  var memory = {};
  var ls = (function () {
    try { var k = "__tt_t"; w.localStorage.setItem(k, "1"); w.localStorage.removeItem(k); return w.localStorage; }
    catch (e) { return null; }
  })();
  function lsGet(k) { try { return ls ? ls.getItem(k) : memory[k] || null; } catch (e) { return memory[k] || null; } }
  function lsSet(k, v) { try { if (ls) ls.setItem(k, v); else memory[k] = v; } catch (e) { memory[k] = v; } }
  function lsDel(k) { try { if (ls) ls.removeItem(k); } catch (e) {} delete memory[k]; }
  function json(s, fb) { try { return s ? JSON.parse(s) : fb; } catch (e) { return fb; } }

  function cookieGet(name) {
    var m = d.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return m ? decodeURIComponent(m[1]) : null;
  }
  function cookieSet(name, value, maxAgeSec) {
    var c = name + "=" + encodeURIComponent(value) + "; Path=/; Max-Age=" + maxAgeSec + "; SameSite=Lax";
    if (w.location.protocol === "https:") c += "; Secure";
    if (cfg.cookieDomain) c += "; Domain=" + cfg.cookieDomain;
    try { d.cookie = c; } catch (e) {}
  }

  // Attribution record: ordered list of {id, ts} (oldest first). Mirrored to a first-party
  // cookie so it survives subdomain hops (when cookieDomain is set) and localStorage loss.
  function readClicks() {
    var fromLs = json(lsGet(KEY), null);
    var list = (fromLs && fromLs.clicks) || [];
    var ck = cookieGet(COOKIE);
    if (ck) ck.split("|").forEach(function (p) {
      var bits = p.split("~");
      if (CLICK_RE.test(bits[0]) && !list.some(function (c) { return c.id === bits[0]; }))
        list.push({ id: bits[0], ts: parseInt(bits[1], 10) || Date.now() });
    });
    var cutoff = Date.now() - cfg.attributionDays * DAY;
    list = list.filter(function (c) { return CLICK_RE.test(c.id) && c.ts >= cutoff; });
    list.sort(function (a, b) { return a.ts - b.ts; });
    return list.slice(-cfg.maxClicks);
  }
  function writeClicks(list) {
    lsSet(KEY, JSON.stringify({ v: 1, clicks: list, updated: Date.now() }));
    cookieSet(COOKIE, list.map(function (c) { return c.id + "~" + c.ts; }).join("|"), cfg.attributionDays * 86400);
  }

  var consentGranted = !cfg.requireConsent;
  var pendingClick = null; // held in memory until consent when requireConsent=true

  // ------------------------------------------------------------------ capture
  function capture() {
    var id = null;
    try { id = new URL(w.location.href).searchParams.get("tt_click_id"); } catch (e) {
      var m = w.location.search.match(/[?&]tt_click_id=([^&#]+)/); id = m ? decodeURIComponent(m[1]) : null;
    }
    if (!id) return;
    if (!CLICK_RE.test(id)) { log("ignored malformed tt_click_id", id); return; }
    if (!consentGranted) { pendingClick = { id: id, ts: Date.now() }; log("click id held until consent"); }
    else store({ id: id, ts: Date.now() });
    if (cfg.cleanUrl && w.history && w.history.replaceState) {
      try {
        var u = new URL(w.location.href); u.searchParams.delete("tt_click_id");
        w.history.replaceState(w.history.state, "", u.pathname + u.search + u.hash);
      } catch (e) {}
    }
  }
  function store(click) {
    var list = readClicks();
    // A new click is APPENDED, never overwrites: the server applies the campaign's
    // first-click / last-click model across this history.
    if (!list.some(function (c) { return c.id === click.id; })) list.push(click);
    writeClicks(list.slice(-cfg.maxClicks));
    log("stored click id", click.id, "history:", list.length);
  }

  // ------------------------------------------------------------------ dedupe + delivery
  function firedMap() { return json(lsGet(FIRED), {}); }
  function markFired(eid) {
    var m = firedMap(); m[eid] = Date.now();
    var keys = Object.keys(m);
    if (keys.length > 300) keys.sort(function (a, b) { return m[a] - m[b]; }).slice(0, keys.length - 300).forEach(function (k) { delete m[k]; });
    lsSet(FIRED, JSON.stringify(m));
  }
  function rand(n) {
    var s = "", chars = "abcdefghijkmnpqrstuvwxyz23456789", a;
    if (w.crypto && w.crypto.getRandomValues) { a = new Uint8Array(n); w.crypto.getRandomValues(a); }
    for (var i = 0; i < n; i++) s += chars[(a ? a[i] : Math.floor(Math.random() * 256)) % chars.length];
    return s;
  }
  function safe(s) { return String(s).replace(/[^A-Za-z0-9_\-:.]/g, "-").slice(0, 80); }

  function buildEventId(event, opts, latest) {
    if (opts.event_id) return safe(opts.event_id);
    // Stable ids make reloads of a success page idempotent
    if (opts.dedupe_key) return "EVT_" + event + "_" + safe(opts.dedupe_key);
    if (latest) return "EVT_" + event + "_" + latest.id;
    return "EVT_" + event + "_" + Date.now().toString(36) + rand(8);
  }

  function pixelUrl(path, p) {
    var q = [];
    for (var k in p) if (p[k] !== undefined && p[k] !== null && p[k] !== "") q.push(encodeURIComponent(k) + "=" + encodeURIComponent(p[k]));
    return cfg.endpoint + path + "?" + q.join("&");
  }

  function send(params, attempt) {
    attempt = attempt || 0;
    return new Promise(function (resolve) {
      if (!cfg.endpoint) { log("no endpoint configured"); return resolve({ status: "not_sent", reason: "no_endpoint" }); }
      if (cfg.debug && w.fetch) {
        w.fetch(pixelUrl("/pixel.json", params), { credentials: "omit", keepalive: true, mode: "cors" })
          .then(function (r) { return r.json(); })
          .then(function (j) { log("server:", j.status, j.detail || ""); resolve({ status: j.status, detail: j.detail }); })
          .catch(function () { retry(); });
        return;
      }
      var img = new Image(1, 1);
      var done = false;
      var timer = setTimeout(function () { if (!done) { done = true; retry(); } }, 8000);
      img.onload = function () { if (done) return; done = true; clearTimeout(timer); resolve({ status: "sent" }); };
      img.onerror = function () { if (done) return; done = true; clearTimeout(timer); retry(); };
      img.referrerPolicy = "no-referrer-when-downgrade";
      img.src = pixelUrl("/pixel.gif", params);

      function retry() {
        if (attempt < 2) {
          setTimeout(function () { send(params, attempt + 1).then(resolve); }, 800 * Math.pow(2, attempt));
        } else {
          // keep for the next page load (network down, page closing, ad-blocking proxies...)
          var pend = json(lsGet(PENDING), []);
          if (!pend.some(function (x) { return x.event_id === params.event_id; })) pend.push(params);
          lsSet(PENDING, JSON.stringify(pend.slice(-20)));
          log("delivery failed; queued for retry", params.event_id);
          resolve({ status: "queued" });
        }
      }
    });
  }

  function flushPending() {
    var pend = json(lsGet(PENDING), []);
    if (!pend.length) return;
    lsDel(PENDING);
    pend.forEach(function (p) { send(p, 1); });
  }

  // ------------------------------------------------------------------ public API
  function track(event, opts) {
    opts = opts || {};
    if (typeof event !== "string" || !EVENT_RE.test(event)) {
      log("invalid event name", event);
      return Promise.resolve({ status: "invalid_event" });
    }
    var clicks = readClicks();
    var latest = clicks[clicks.length - 1] || null;
    if (!latest && !cfg.sendWithoutClickId && !opts.test) {
      log("no click id stored; not sending", event);
      return Promise.resolve({ status: "no_click_id" });
    }
    var eventId = buildEventId(event, opts, latest);
    if (!opts.test && firedMap()[eventId]) {
      log("duplicate suppressed (already fired in this browser)", eventId);
      return Promise.resolve({ status: "skipped_duplicate", event_id: eventId });
    }
    var params = {
      event: event, event_id: eventId,
      click_id: latest ? latest.id : "",
      cids: clicks.length > 1 ? clicks.map(function (c) { return c.id; }).join(",") : "",
      ts: Date.now(), v: VERSION,
      url: w.location.origin + w.location.pathname, // no query string: avoids leaking PII
      value: opts.value !== undefined ? Number(opts.value) : "",
      test: opts.test ? "1" : ""
    };
    if (!opts.test) markFired(eventId);
    log("track", event, params);
    return send(params);
  }

  var api = {
    __loaded: true,
    version: VERSION,
    track: track,
    test: function (event) { return track(event, { test: true }); },
    getClickId: function () { var c = readClicks(); return c.length ? c[c.length - 1].id : null; },
    getAttribution: function () { return { clicks: readClicks(), consent: consentGranted, endpoint: cfg.endpoint }; },
    setConsent: function (granted) {
      consentGranted = !!granted;
      if (consentGranted && pendingClick) { store(pendingClick); pendingClick = null; }
      if (!consentGranted) { lsDel(KEY); cookieSet(COOKIE, "", 0); }
    },
    debug: function (on) { cfg.debug = on !== false; return cfg; },
    reset: function () { lsDel(KEY); lsDel(FIRED); lsDel(PENDING); cookieSet(COOKIE, "", 0); log("reset"); },
    q: []
  };
  w.TrustTrack = api;

  capture();
  flushPending();
  // replay calls made before the script loaded (async snippet stub)
  for (var i = 0; i < queued.length; i++) {
    try { track.apply(null, queued[i]); } catch (e) { log("queued call failed", e); }
  }
  log("ready", cfg);
  try { w.dispatchEvent(new CustomEvent("trusttrack:ready", { detail: { version: VERSION } })); } catch (e) {}
})(window, document);
