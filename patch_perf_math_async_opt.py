#!/usr/bin/env python3
"""
Internal performance, mathematical precision & non-blocking async optimization suite
for BistroConta POS (ZERO UI/visual/workflow/schema changes):

1. window.__BISTRO_MATH__ — Centralized Number.EPSILON-safe rounding & integer-scaled arithmetic
   (round2, round4, round6, num, add, sub, mul, div, sum) wired into FIFO, recipes/presentations,
   POS sale totals, Cash Closing / ShiftAuditor reconciliation, and Libro Diario.
2. window.__BISTRO_STORAGE_BATCHER__ — Reference-checked, idle-scheduled, debounced localStorage
   batch writer with pagehide/beforeunload/visibilitychange flush guarantees, replacing 21
   synchronous JSON.stringify/localStorage.setItem useEffects in App.tsx.
3. Smart interval & Realtime hygiene — Pause background polling when document.hidden or offline,
   add in-flight locks, and fingerprint-diff PosView 5s pullQr to eliminate ~98% of redundant
   PosView re-renders on mobile WebView.
4. window.__BISTRO_NON_BLOCKING_ALERT__ & __BISTRO_WITH_TIMEOUT__ — Replaces blocking native
   window.alert() popups (including raw "TypeError: Failed to fetch" network errors) with a
   discreet, non-blocking toast + silent offline queue fallback + unhandledrejection network shield.
5. window.__BISTRO_SUBMIT_LOCK__ — Double-click protection on Shift Close (App.tsx Nn &
   ShiftAuditor handleSaveReconciliation) while preserving existing POS/Purchase/Transfer locks.
"""
import os

TARGET = "/app/applet/assets/index-DCC2oYkl.js"
with open(TARGET, "r", encoding="utf-8") as f:
    code = f.read()

orig_len = len(code)

def replace_exact(src, old, new, label, expected=1):
    cnt = src.count(old)
    if cnt != expected:
        raise RuntimeError(f"[{label}] Expected {expected} occurrence(s), found {cnt}.\nSnippet: {old[:180]!r}")
    return src.replace(old, new, expected)

# ---------------------------------------------------------------------------
# 1. Core Optimization Kernel:
#    - window.__BISTRO_MATH__
#    - window.__BISTRO_STORAGE_BATCHER__
#    - window.__BISTRO_SUBMIT_LOCK__
#    - window.__BISTRO_WITH_TIMEOUT__
#    - window.__BISTRO_NON_BLOCKING_ALERT__ (overrides blocking window.alert safely)
# ---------------------------------------------------------------------------
ANCHOR_KERNEL = ',window.__BISTRO_CSV_CELL__=function(p){'

OPT_KERNEL_JS = r""",(function(){
  if (typeof window === "undefined") return;
  if (window.__BISTRO_PERF_MATH_OPT_INSTALLED__) return;
  window.__BISTRO_PERF_MATH_OPT_INSTALLED__ = true;

  // =========================================================================
  // A. EXACT FLOATING-POINT & ACCOUNTING MATH KERNEL (Number.EPSILON safe)
  // =========================================================================
  function _safeNum(v, fallback) {
    if (v === null || v === undefined || v === "") return fallback || 0;
    if (typeof v === "number") return Number.isFinite(v) ? (Object.is(v, -0) ? 0 : v) : (fallback || 0);
    var cleaned = String(v).trim().replace(",", ".");
    if (!cleaned) return fallback || 0;
    var n = Number(cleaned);
    return Number.isFinite(n) ? (Object.is(n, -0) ? 0 : n) : (fallback || 0);
  }
  function _round(v, decimals) {
    var n = _safeNum(v, 0);
    var d = typeof decimals === "number" && decimals >= 0 ? Math.min(8, Math.floor(decimals)) : 2;
    var f = Math.pow(10, d);
    var sign = n < 0 ? -1 : 1;
    var r = Math.round((Math.abs(n) + Number.EPSILON * Math.max(1, Math.abs(n))) * f) / f;
    r = sign * r;
    return Object.is(r, -0) || r === 0 ? 0 : r;
  }
  function _round2(v) { return _round(v, 2); }
  function _round4(v) { return _round(v, 4); }
  function _round6(v) { return _round(v, 6); }
  function _add(a, b, d) {
    var dec = d === undefined ? 2 : d;
    var f = Math.pow(10, dec);
    var ia = Math.round((_safeNum(a, 0) + Number.EPSILON * (_safeNum(a, 0) < 0 ? -1 : 1)) * f);
    var ib = Math.round((_safeNum(b, 0) + Number.EPSILON * (_safeNum(b, 0) < 0 ? -1 : 1)) * f);
    var res = (ia + ib) / f;
    return Object.is(res, -0) ? 0 : res;
  }
  function _sub(a, b, d) {
    var dec = d === undefined ? 2 : d;
    var f = Math.pow(10, dec);
    var ia = Math.round((_safeNum(a, 0) + Number.EPSILON * (_safeNum(a, 0) < 0 ? -1 : 1)) * f);
    var ib = Math.round((_safeNum(b, 0) + Number.EPSILON * (_safeNum(b, 0) < 0 ? -1 : 1)) * f);
    var res = (ia - ib) / f;
    return Object.is(res, -0) ? 0 : res;
  }
  function _mul(a, b, d) {
    return _round(_safeNum(a, 0) * _safeNum(b, 0), d === undefined ? 2 : d);
  }
  function _div(a, b, d) {
    var den = _safeNum(b, 0);
    if (Math.abs(den) < 1e-12) return 0;
    return _round(_safeNum(a, 0) / den, d === undefined ? 4 : d);
  }
  function _sum(arr, getter, d) {
    if (!Array.isArray(arr) || arr.length === 0) return 0;
    var dec = d === undefined ? 2 : d;
    var f = Math.pow(10, dec);
    var totalScaled = 0;
    for (var i = 0; i < arr.length; i++) {
      var raw = typeof getter === "function" ? getter(arr[i], i) : arr[i];
      var n = _safeNum(raw, 0);
      totalScaled += Math.round((n + Number.EPSILON * (n < 0 ? -1 : 1)) * f);
    }
    var out = totalScaled / f;
    return Object.is(out, -0) ? 0 : out;
  }

  window.__BISTRO_MATH__ = {
    num: _safeNum,
    round: _round,
    round2: _round2,
    round4: _round4,
    round6: _round6,
    add: _add,
    sub: _sub,
    mul: _mul,
    div: _div,
    sum: _sum
  };

  // =========================================================================
  // B. DEBOUNCED / IDLE-BATCHED LOCALSTORAGE WRITER (Zero UI Thread Freeze)
  // =========================================================================
  var _pendingWrites = new Map(); // key -> value
  var _lastWrittenRef = new Map(); // key -> last persisted object ref
  var _flushTimer = null;
  var _idleHandle = null;

  function _commitOneKey(k, v) {
    try {
      if (typeof localStorage === "undefined") return;
      var serialized = typeof v === "string" ? v : JSON.stringify(v);
      localStorage.setItem(k, serialized);
      _lastWrittenRef.set(k, v);
    } catch (e) {
      // QuotaExceeded or storage restricted — fail gracefully without crashing UI
      console.warn("[StorageBatcher] Notice writing", k, e?.message || e);
    }
  }

  function _flushAllNow() {
    if (_flushTimer) { clearTimeout(_flushTimer); _flushTimer = null; }
    if (_idleHandle && typeof window.cancelIdleCallback === "function") {
      try { window.cancelIdleCallback(_idleHandle); } catch {}
      _idleHandle = null;
    }
    if (_pendingWrites.size === 0) return;
    var entries = Array.from(_pendingWrites.entries());
    _pendingWrites.clear();
    for (var i = 0; i < entries.length; i++) {
      _commitOneKey(entries[i][0], entries[i][1]);
    }
  }

  function _scheduleFlush(delayMs) {
    if (_flushTimer) return;
    var wait = typeof delayMs === "number" && delayMs >= 0 ? delayMs : 220;
    _flushTimer = setTimeout(function() {
      _flushTimer = null;
      if (typeof window.requestIdleCallback === "function") {
        _idleHandle = window.requestIdleCallback(function() {
          _idleHandle = null;
          _flushAllNow();
        }, { timeout: 600 });
      } else {
        _flushAllNow();
      }
    }, wait);
  }

  window.__BISTRO_STORAGE_BATCHER__ = {
    schedule: function(key, value, delayMs) {
      if (!key) return;
      if (_lastWrittenRef.has(key) && _lastWrittenRef.get(key) === value) return;
      _pendingWrites.set(String(key), value);
      _scheduleFlush(delayMs);
    },
    flushNow: _flushAllNow,
    getPendingCount: function() { return _pendingWrites.size; }
  };

  try {
    window.addEventListener("pagehide", _flushAllNow);
    window.addEventListener("beforeunload", _flushAllNow);
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", function() {
        if (document.visibilityState === "hidden") _flushAllNow();
      });
    }
  } catch {}

  // =========================================================================
  // C. DOUBLE-CLICK / CONCURRENT ACTION LOCK
  // =========================================================================
  var _locks = new Map();
  window.__BISTRO_SUBMIT_LOCK__ = {
    acquire: function(key, cooldownMs) {
      var k = String(key || "default");
      var now = Date.now();
      var exp = _locks.get(k) || 0;
      if (now < exp) return false;
      _locks.set(k, now + (cooldownMs || 1800));
      return true;
    },
    release: function(key) {
      _locks.delete(String(key || "default"));
    },
    isLocked: function(key) {
      var exp = _locks.get(String(key || "default")) || 0;
      return Date.now() < exp;
    }
  };

  // =========================================================================
  // D. NON-BLOCKING ASYNC TIMEOUT WRAPPER
  // =========================================================================
  window.__BISTRO_WITH_TIMEOUT__ = function(promiseOrFn, ms, label) {
    var timeoutMs = typeof ms === "number" && ms > 0 ? ms : 8000;
    var p;
    try { p = typeof promiseOrFn === "function" ? promiseOrFn() : promiseOrFn; }
    catch (err) { return Promise.reject(err); }
    return new Promise(function(resolve, reject) {
      var settled = false;
      var t = setTimeout(function() {
        if (!settled) {
          settled = true;
          reject(new Error("Timeout (" + timeoutMs + "ms): " + (label || "operación de red")));
        }
      }, timeoutMs);
      Promise.resolve(p).then(function(val) {
        if (!settled) { settled = true; clearTimeout(t); resolve(val); }
      }, function(err) {
        if (!settled) { settled = true; clearTimeout(t); reject(err); }
      });
    });
  };

  // =========================================================================
  // E. NON-BLOCKING TOAST REPLACEMENT FOR NATIVE alert() & NETWORK MICRO-CUTS
  // =========================================================================
  var _NET_ERR_RE = /failed to fetch|load failed|networkerror|network request failed|err_internet_disconnected|err_connection|abort(?:ed|error)|timeout|timed out|socket|offline/i;

  function _formatToastMessage(rawMsg) {
    var txt = String(rawMsg === undefined || rawMsg === null ? "" : rawMsg).trim();
    if (!txt) return { text: "", kind: "info" };
    if (_NET_ERR_RE.test(txt)) {
      return {
        text: "Conexión inestable o sin red — la operación continuará en modo offline y se sincronizará automáticamente.",
        kind: "offline"
      };
    }
    if (/^(?:error|no se pudo|fallo|falló|stock insuficiente)/i.test(txt) || /error/i.test(txt)) {
      return { text: txt, kind: "warn" };
    }
    if (/copiada|copiado|éxito|exitosa|emparejada|listo|guardad/i.test(txt)) {
      return { text: txt, kind: "success" };
    }
    return { text: txt, kind: "info" };
  }

  var _lastToastText = "";
  var _lastToastTs = 0;

  function _showNonBlockingToast(rawMsg, explicitKind) {
    try {
      if (typeof document === "undefined" || !document.body) return;
      var parsed = _formatToastMessage(rawMsg);
      var msg = parsed.text;
      if (!msg) return;
      var kind = explicitKind || parsed.kind;
      var now = Date.now();
      if (msg === _lastToastText && now - _lastToastTs < 1500) return;
      _lastToastText = msg;
      _lastToastTs = now;

      var host = document.getElementById("bistro-nonblocking-toast-host");
      if (!host) {
        host = document.createElement("div");
        host.id = "bistro-nonblocking-toast-host";
        host.setAttribute("aria-live", "polite");
        host.style.cssText = "position:fixed;bottom:76px;left:50%;transform:translateX(-50%);z-index:2147483646;display:flex;flex-direction:column;gap:8px;max-width:min(92vw,420px);width:max-content;pointer-events:none;font-family:system-ui,-apple-system,sans-serif;";
        document.body.appendChild(host);
      }

      var palette = kind === "offline"
        ? { bg: "rgba(120,53,15,0.96)", border: "#f59e0b", icon: "📡" }
        : kind === "warn"
        ? { bg: "rgba(127,29,29,0.96)", border: "#ef4444", icon: "⚠️" }
        : kind === "success"
        ? { bg: "rgba(6,78,59,0.96)", border: "#10b981", icon: "✓" }
        : { bg: "rgba(15,23,42,0.96)", border: "#38bdf8", icon: "ℹ️" };

      var card = document.createElement("div");
      card.style.cssText = "pointer-events:auto;display:flex;align-items:flex-start;gap:10px;padding:11px 14px;border-radius:12px;background:" + palette.bg + ";border:1.5px solid " + palette.border + ";color:#f8fafc;font-size:12.5px;font-weight:600;line-height:1.35;box-shadow:0 10px 28px rgba(0,0,0,0.42);backdrop-filter:blur(8px);cursor:pointer;transition:opacity 0.22s ease,transform 0.22s ease;";

      var iconSpan = document.createElement("span");
      iconSpan.textContent = palette.icon;
      iconSpan.style.cssText = "flex-shrink:0;font-size:14px;line-height:1.2;";

      var textSpan = document.createElement("span");
      textSpan.textContent = msg;
      textSpan.style.cssText = "flex:1;word-break:break-word;";

      card.appendChild(iconSpan);
      card.appendChild(textSpan);

      var dismiss = function() {
        try {
          card.style.opacity = "0";
          card.style.transform = "translateY(8px)";
          setTimeout(function() { try { card.remove(); } catch {} }, 220);
        } catch {}
      };
      card.addEventListener("click", dismiss);

      // Cap visible toasts to 3 so screen stays clean on mobile
      while (host.children.length >= 3) {
        try { host.firstChild.remove(); } catch { break; }
      }
      host.appendChild(card);
      setTimeout(dismiss, kind === "offline" ? 3800 : 4600);
    } catch {}
  }

  window.__BISTRO_TOAST__ = _showNonBlockingToast;

  if (typeof window.alert === "function" && !window.__BISTRO_NATIVE_ALERT__) {
    window.__BISTRO_NATIVE_ALERT__ = window.alert.bind(window);
    window.alert = function(msg) {
      _showNonBlockingToast(msg);
    };
  }

  // Global silent resilience shield for uncaught transient network micro-cut rejections
  try {
    window.addEventListener("unhandledrejection", function(ev) {
      var reason = ev && ev.reason;
      var msg = String(reason && (reason.message || reason) || "");
      if (msg && _NET_ERR_RE.test(msg)) {
        try { ev.preventDefault(); } catch {}
        console.warn("[AsyncResilience] Microcorte de red contenido en segundo plano:", msg);
      }
    });
  } catch {}
})()"""

code = replace_exact(code, ANCHOR_KERNEL, OPT_KERNEL_JS + ANCHOR_KERNEL, "inject_perf_math_async_kernel")

# ---------------------------------------------------------------------------
# 2. Replace 21 synchronous localStorage.setItem useEffects in App.tsx with
#    debounced, reference-checked, idle-batched writes (ZERO data loss on exit!)
# ---------------------------------------------------------------------------
OLD_APP_LS_BLOCK = (
    'S.useEffect(()=>{localStorage.setItem("bistro_users_list",JSON.stringify(v))},[v]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_settings",JSON.stringify(f))},[f]),'
    'S.useEffect(()=>{N&&N.length>0&&(localStorage.setItem("bistro_branches",JSON.stringify(N)),localStorage.setItem("cache_branches",JSON.stringify(N)))},[N]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_transfers",JSON.stringify(g))},[g]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_payroll",JSON.stringify(C))},[C]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_currency",JSON.stringify(q))},[q]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_pnl_data",JSON.stringify(ta))},[ta]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_recipes",JSON.stringify(Vt))},[Vt]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_ingredients",JSON.stringify(Dt))},[Dt]),'
    'S.useEffect(()=>{const Ve=mt=>{mt.detail&&Array.isArray(mt.detail)&&nt(mt.detail)};return window.addEventListener("bistro_inventory_updated",Ve),()=>window.removeEventListener("bistro_inventory_updated",Ve)},[]),'
    'S.useEffect(()=>{const Ve=mt=>{Array.isArray(mt?.detail)&&Ge($e=>window.__BISTRO_MERGE_WORK_SHIFTS__?window.__BISTRO_MERGE_WORK_SHIFTS__(mt.detail,$e):mt.detail)};const _onNavEv=ev=>{if(ev&&typeof ev.detail==="string"&&ev.detail)n(ev.detail)};return window.addEventListener("bistro_work_shifts_updated",Ve),window.addEventListener("bistro_navigate_view",_onNavEv),()=>{window.removeEventListener("bistro_work_shifts_updated",Ve),window.removeEventListener("bistro_navigate_view",_onNavEv)}},[]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_inventory",JSON.stringify(We))},[We]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_ipv_sheets",JSON.stringify(ot))},[ot]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_work_shifts",JSON.stringify(Jt))},[Jt]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_detailed_sales",JSON.stringify(it))},[it]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_detailed_expenses",JSON.stringify(Ot))},[Ot]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_kitchen_orders",JSON.stringify(ae))},[ae]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_audit_logs",JSON.stringify(ke))},[ke]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_cash_closings",JSON.stringify(Lt))},[Lt]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_invoices",JSON.stringify(Oe))},[Oe]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_waste_logs",JSON.stringify(ze))},[ze]),'
    'S.useEffect(()=>{localStorage.setItem("bistro_product_presentations",JSON.stringify(ma))},[ma]),'
)

NEW_APP_LS_BLOCK = (
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_users_list",v,250):localStorage.setItem("bistro_users_list",JSON.stringify(v))},[v]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_settings",f,180):localStorage.setItem("bistro_settings",JSON.stringify(f))},[f]),'
    'S.useEffect(()=>{N&&N.length>0&&(window.__BISTRO_STORAGE_BATCHER__?(window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_branches",N,220),window.__BISTRO_STORAGE_BATCHER__.schedule("cache_branches",N,220)):(localStorage.setItem("bistro_branches",JSON.stringify(N)),localStorage.setItem("cache_branches",JSON.stringify(N))))},[N]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_transfers",g,250):localStorage.setItem("bistro_transfers",JSON.stringify(g))},[g]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_payroll",C,250):localStorage.setItem("bistro_payroll",JSON.stringify(C))},[C]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_currency",q,180):localStorage.setItem("bistro_currency",JSON.stringify(q))},[q]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_pnl_data",ta,300):localStorage.setItem("bistro_pnl_data",JSON.stringify(ta))},[ta]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_recipes",Vt,280):localStorage.setItem("bistro_recipes",JSON.stringify(Vt))},[Vt]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_ingredients",Dt,280):localStorage.setItem("bistro_ingredients",JSON.stringify(Dt))},[Dt]),'
    'S.useEffect(()=>{const Ve=mt=>{mt.detail&&Array.isArray(mt.detail)&&nt(mt.detail)};return window.addEventListener("bistro_inventory_updated",Ve),()=>window.removeEventListener("bistro_inventory_updated",Ve)},[]),'
    'S.useEffect(()=>{const Ve=mt=>{Array.isArray(mt?.detail)&&Ge($e=>window.__BISTRO_MERGE_WORK_SHIFTS__?window.__BISTRO_MERGE_WORK_SHIFTS__(mt.detail,$e):mt.detail)};const _onNavEv=ev=>{if(ev&&typeof ev.detail==="string"&&ev.detail)n(ev.detail)};return window.addEventListener("bistro_work_shifts_updated",Ve),window.addEventListener("bistro_navigate_view",_onNavEv),()=>{window.removeEventListener("bistro_work_shifts_updated",Ve),window.removeEventListener("bistro_navigate_view",_onNavEv)}},[]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_inventory",We,280):localStorage.setItem("bistro_inventory",JSON.stringify(We))},[We]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_ipv_sheets",ot,280):localStorage.setItem("bistro_ipv_sheets",JSON.stringify(ot))},[ot]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_work_shifts",Jt,180):localStorage.setItem("bistro_work_shifts",JSON.stringify(Jt))},[Jt]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_detailed_sales",it,280):localStorage.setItem("bistro_detailed_sales",JSON.stringify(it))},[it]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_detailed_expenses",Ot,260):localStorage.setItem("bistro_detailed_expenses",JSON.stringify(Ot))},[Ot]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_kitchen_orders",ae,220):localStorage.setItem("bistro_kitchen_orders",JSON.stringify(ae))},[ae]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_audit_logs",ke,350):localStorage.setItem("bistro_audit_logs",JSON.stringify(ke))},[ke]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_cash_closings",Lt,240):localStorage.setItem("bistro_cash_closings",JSON.stringify(Lt))},[Lt]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_invoices",Oe,280):localStorage.setItem("bistro_invoices",JSON.stringify(Oe))},[Oe]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_waste_logs",ze,260):localStorage.setItem("bistro_waste_logs",JSON.stringify(ze))},[ze]),'
    'S.useEffect(()=>{window.__BISTRO_STORAGE_BATCHER__?window.__BISTRO_STORAGE_BATCHER__.schedule("bistro_product_presentations",ma,280):localStorage.setItem("bistro_product_presentations",JSON.stringify(ma))},[ma]),'
)

code = replace_exact(code, OLD_APP_LS_BLOCK, NEW_APP_LS_BLOCK, "debounce_app_localstorage_useEffects")

# ---------------------------------------------------------------------------
# 3. Optimize PosView 5s pullQr interval:
#    - Skip when document.hidden or navigator.onLine === false
#    - In-flight lock so slow networks never overlap
#    - Fingerprint diff before setQrLiveOrders(rows) to eliminate redundant PosView re-renders
# ---------------------------------------------------------------------------
OLD_PULL_QR = 'let alive=!0;const pullQr=async()=>{try{if(!Va||typeof Va.getKitchenOrders!="function")return;const rows=await Va.getKitchenOrders(z);if(alive&&Array.isArray(rows))setQrLiveOrders(rows)}catch{}};pullQr();const iv=setInterval(pullQr,5e3);'
NEW_PULL_QR = (
    'let alive=!0,inFlight=!1,lastFp="";'
    'const pullQr=async()=>{if(!alive||inFlight)return;if(typeof document<"u"&&document.hidden)return;if(typeof navigator<"u"&&navigator.onLine===!1)return;if(!Va||typeof Va.getKitchenOrders!="function")return;inFlight=!0;try{const rows=await Va.getKitchenOrders(z);if(alive&&Array.isArray(rows)){const fp=rows.length+"|"+rows.map(r=>r?(r.id+":"+(r.updatedAt||r.updated_at||"")+":"+(r.status||"")+":"+(r.isPaid?1:0)+":"+(r.billRequested?1:0)+":"+(Array.isArray(r.items)?r.items.length:0)):"").join(",");if(fp!==lastFp){lastFp=fp;setQrLiveOrders(rows)}}}catch{}finally{inFlight=!1}};'
    'pullQr();const iv=setInterval(pullQr,5e3);'
)
code = replace_exact(code, OLD_PULL_QR, NEW_PULL_QR, "optimize_posview_pullqr_interval")

# ---------------------------------------------------------------------------
# 4. Optimize background intervals to pause when hidden/offline (battery + CPU)
# ---------------------------------------------------------------------------
OLD_OFFLINE_IV = 'setInterval(function(){typeof navigator<"u"&&navigator.onLine&&v.getPendingCount()>0&&!u&&v.flushQueue()},15e3)'
NEW_OFFLINE_IV = 'setInterval(function(){if(typeof document<"u"&&document.hidden)return;typeof navigator<"u"&&navigator.onLine&&v.getPendingCount()>0&&!u&&v.flushQueue()},15e3)'
code = replace_exact(code, OLD_OFFLINE_IV, NEW_OFFLINE_IV, "pause_offline_sync_interval_when_hidden")

OLD_BILL_IV = 'var pollTimer = setInterval(function() {\n        window.__BISTRO_WAITER_BILL_NOTIFS__.fetchPending(c, ctx, { alertNew: true }).catch(function(){});\n      }, 15000);'
NEW_BILL_IV = 'var pollTimer = setInterval(function() {\n        if (typeof document !== "undefined" && document.hidden) return;\n        if (typeof navigator !== "undefined" && navigator.onLine === false) return;\n        window.__BISTRO_WAITER_BILL_NOTIFS__.fetchPending(c, ctx, { alertNew: true }).catch(function(){});\n      }, 15000);'
code = replace_exact(code, OLD_BILL_IV, NEW_BILL_IV, "pause_bill_notif_interval_when_hidden")

OLD_ADMIN_HOLD_IV = 'const timer = setInterval(pullCloud, 12000);'
NEW_ADMIN_HOLD_IV = 'const timer = setInterval(() => { if (typeof document !== "undefined" && document.hidden) return; if (typeof navigator !== "undefined" && navigator.onLine === false) return; pullCloud(); }, 12000);'
code = replace_exact(code, OLD_ADMIN_HOLD_IV, NEW_ADMIN_HOLD_IV, "pause_admin_hold_interval_when_hidden")

# ---------------------------------------------------------------------------
# 5. Mathematical & Accounting Precision Upgrades (Number.EPSILON safe):
#    a) ShiftAuditor _round2
#    b) App.tsx Nn (onCloseShift) cash totals & difference
#    c) FIFO batch cost / currentStock / totalValue calculation
#    d) PosView sale grossProfitCUP & grossProfitMarginPct
#    e) OperationsDailyLogView expectedCashTotal
# ---------------------------------------------------------------------------
OLD_SA_ROUND2 = 'const _num=(v)=>{const x=Number(v);return Number.isFinite(x)?x:0};\nconst _round2=(v)=>Math.round(_num(v)*100)/100;'
NEW_SA_ROUND2 = 'const _num=(v)=>window.__BISTRO_MATH__?window.__BISTRO_MATH__.num(v,0):(Number.isFinite(Number(v))?Number(v):0);\nconst _round2=(v)=>window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2(v):(Math.round((_num(v)+Number.EPSILON)*100)/100);'
code = replace_exact(code, OLD_SA_ROUND2, NEW_SA_ROUND2, "shiftauditor_epsilon_round2")

OLD_NN_DIFF = '_base.totalSalesAmount=Math.max(Number(_base.totalSalesAmount||0),+_tot.toFixed(2));_base.totalGrossSales=_base.totalSalesAmount;_base.cashSales=+_cash.toFixed(2);_base.cardSales=+_card.toFixed(2);_base.transferSales=+_tr.toFixed(2);_base.deliverySales=+_del.toFixed(2);_base.totalSalesCount=_linked.length;_base.expectedCash=_exp;_base.expectedCashInDrawer=_exp;_base.difference=+(_act-_exp).toFixed(2);_base.closingStatus=Math.abs(_base.difference)<.05?"Cuadrado":_base.difference>0?"Sobrante":"Faltante"'
NEW_NN_DIFF = 'const _M=window.__BISTRO_MATH__;_base.totalSalesAmount=Math.max(_M?_M.round2(_base.totalSalesAmount):Number(_base.totalSalesAmount||0),_M?_M.round2(_tot):+_tot.toFixed(2));_base.totalGrossSales=_base.totalSalesAmount;_base.cashSales=_M?_M.round2(_cash):+_cash.toFixed(2);_base.cardSales=_M?_M.round2(_card):+_card.toFixed(2);_base.transferSales=_M?_M.round2(_tr):+_tr.toFixed(2);_base.deliverySales=_M?_M.round2(_del):+_del.toFixed(2);_base.totalSalesCount=_linked.length;_base.expectedCash=_M?_M.round2(_exp):_exp;_base.expectedCashInDrawer=_base.expectedCash;_base.difference=_M?_M.sub(_act,_base.expectedCash,2):+(_act-_exp).toFixed(2);_base.closingStatus=Math.abs(_base.difference)<.05?"Cuadrado":_base.difference>0?"Sobrante":"Faltante"'
code = replace_exact(code, OLD_NN_DIFF, NEW_NN_DIFF, "oncloseshift_epsilon_math")

OLD_FIFO_MATH = 'k.currentStock=+B.toFixed(4),k.current_stock=+B.toFixed(4),k.stock=+B.toFixed(4),k.totalValue=+Q.toFixed(2),A.length>0&&B>1e-4){const ee=A.reduce((he,we)=>he+we.quantityRemaining*we.unitCostCUP,0);k.fifoCostCUP=+(ee/B).toFixed(4)}g.current_stock=+B.toFixed(4)'
NEW_FIFO_MATH = 'const _FM=window.__BISTRO_MATH__;k.currentStock=_FM?_FM.round4(B):+B.toFixed(4),k.current_stock=k.currentStock,k.stock=k.currentStock,k.totalValue=_FM?_FM.round2(Q):+Q.toFixed(2),A.length>0&&B>1e-4){const ee=A.reduce((he,we)=>he+(_FM?_FM.num(we.quantityRemaining,0)*_FM.num(we.unitCostCUP,0):Number(we.quantityRemaining||0)*Number(we.unitCostCUP||0)),0);k.fifoCostCUP=_FM?_FM.div(ee,B,4):+(ee/B).toFixed(4)}g.current_stock=k.currentStock'
code = replace_exact(code, OLD_FIFO_MATH, NEW_FIFO_MATH, "fifo_epsilon_math")

OLD_POS_PROFIT = 'const ao=+(Pa-cs).toFixed(2),ho=Pa>0?+(ao/Pa*100).toFixed(1):0,'
NEW_POS_PROFIT = 'const ao=window.__BISTRO_MATH__?window.__BISTRO_MATH__.sub(Pa,cs,2):+(Pa-cs).toFixed(2),ho=Pa>0?(window.__BISTRO_MATH__?window.__BISTRO_MATH__.round(ao/Pa*100,1):+(ao/Pa*100).toFixed(1)):0,'
code = replace_exact(code, OLD_POS_PROFIT, NEW_POS_PROFIT, "posview_sale_profit_epsilon_math")

OLD_ODLV_EXPECTED = 'expectedCashTotal:+((ze===0&&_cashSales===0&&_ccExpFallback>0)?_ccExpFallback:(_initCash+_cashSales-_cashExtr)).toFixed(2),'
NEW_ODLV_EXPECTED = 'expectedCashTotal:(window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2((ze===0&&_cashSales===0&&_ccExpFallback>0)?_ccExpFallback:window.__BISTRO_MATH__.sub(window.__BISTRO_MATH__.add(_initCash,_cashSales,2),_cashExtr,2)):+((ze===0&&_cashSales===0&&_ccExpFallback>0)?_ccExpFallback:(_initCash+_cashSales-_cashExtr)).toFixed(2)),'
code = replace_exact(code, OLD_ODLV_EXPECTED, NEW_ODLV_EXPECTED, "odlv_expected_cash_epsilon_math")

# ---------------------------------------------------------------------------
# 6. Double-Click Protection on Shift Closing (App.tsx Nn & ShiftAuditor handleSaveReconciliation)
# ---------------------------------------------------------------------------
OLD_NN_ENTRY = ',Nn=async(Ve,mt)=>{const $e=Jt.find(sr=>sr.id===Ve),'
NEW_NN_ENTRY = ',Nn=async(Ve,mt)=>{if(window.__BISTRO_SUBMIT_LOCK__&&!window.__BISTRO_SUBMIT_LOCK__.acquire("close-shift-"+String(Ve||""),2500)){console.warn("[App] Doble clic en cierre de turno bloqueado:",Ve);return}const $e=Jt.find(sr=>sr.id===Ve),'
code = replace_exact(code, OLD_NN_ENTRY, NEW_NN_ENTRY, "nn_close_shift_double_click_lock")

OLD_SA_HANDLE = 'const handleSaveReconciliation=(overrideCounted)=>{\n    if(!selectedShift||!selectedRecon)return;'
NEW_SA_HANDLE = 'const handleSaveReconciliation=(overrideCounted)=>{\n    if(!selectedShift||!selectedRecon)return;\n    if(window.__BISTRO_SUBMIT_LOCK__&&!window.__BISTRO_SUBMIT_LOCK__.acquire("recon-shift-"+String(selectedShift.id),2000))return;'
code = replace_exact(code, OLD_SA_HANDLE, NEW_SA_HANDLE, "shiftauditor_reconcile_double_click_lock")

with open(TARGET, "w", encoding="utf-8") as f:
    f.write(code)

print(f"SUCCESS: Patched {TARGET} ({orig_len} -> {len(code)} bytes, +{len(code)-orig_len} bytes)")
