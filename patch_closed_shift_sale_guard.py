#!/usr/bin/env python3
"""
Implements:
1. Guaranteed Supabase shift_id persistence on work_shifts (schema-safe) & every sale synced to that shift_id.
2. Cloud closed-shift interception across ALL sale sync paths (PosView live checkout, Va.createSale, Bv unified sync, __BISTRO_OFFLINE_SYNC__.flushQueue).
3. Multi-device Admin Hold Manager (via append-only accounting_audit_log) with audible alert, banner, and Admin-only Decision Modal:
   - Cancelar venta: ZERO operations performed, complete deletion from local caches/queues/state, immutable entry in Libro Diario.
   - Procesar venta aún: Admin-authorized sync to Supabase linked to shift_id, stock reconciliation, immutable entry in Libro Diario.
4. Direct display of Closed-Shift Admin decisions inside OperationsDailyLogView (Libro Diario).
"""
import os, sys

TARGET = "/app/applet/assets/index-DCC2oYkl.js"
with open(TARGET, "r", encoding="utf-8") as f:
    code = f.read()

orig_len = len(code)

def replace_exact(src, old, new, label, expected=1):
    cnt = src.count(old)
    if cnt != expected:
        raise RuntimeError(f"[{label}] Expected {expected} occurrence(s), found {cnt}.\nSnippet: {old[:160]!r}")
    return src.replace(old, new, expected)

# ---------------------------------------------------------------------------
# 1. Global Closed-Shift Guard, Hold Manager & Admin Decision Modal Component
#    Inject right after window.__BISTRO_AUDIT_LOG__=(function(){...})()
# ---------------------------------------------------------------------------
ANCHOR_AUDIT = ',window.__BISTRO_CSV_CELL__=function(p){'

CLOSED_SHIFT_ENGINE_JS = r""",(function(){
  if (typeof window === "undefined") return;
  if (window.__BISTRO_CLOSED_SHIFT_GUARD_INSTALLED__) return;
  window.__BISTRO_CLOSED_SHIFT_GUARD_INSTALLED__ = true;

  var HOLDS_KEY = "bistro_closed_shift_sale_holds";
  var DAILY_LOG_KEY = "bistro_closed_shift_daily_log";
  var SHIFT_CACHE = {}; // shiftId -> { closed, shift, ts }

  function _readJson(k, defVal) {
    try {
      if (typeof localStorage === "undefined") return defVal;
      var raw = localStorage.getItem(k);
      if (!raw) return defVal;
      var parsed = JSON.parse(raw);
      return parsed !== null && parsed !== undefined ? parsed : defVal;
    } catch { return defVal; }
  }
  function _writeJson(k, val) {
    try {
      if (typeof localStorage !== "undefined") localStorage.setItem(k, JSON.stringify(val));
    } catch {}
  }
  function _isAdmin(u) {
    if (!u) return false;
    if (typeof window.__BISTRO_IS_ADMIN_USER__ === "function") {
      try { return !!window.__BISTRO_IS_ADMIN_USER__(u); } catch {}
    }
    var r = String(u.role || "").toLowerCase();
    var rt = String(u.roleTitle || "").toLowerCase();
    return r === "admin" || r === "administrador" || rt.includes("admin");
  }
  function _getClient(explicitClient) {
    if (explicitClient) return explicitClient;
    if (window.__BISTRO_SUPABASE_CLIENT__) return window.__BISTRO_SUPABASE_CLIENT__;
    return null;
  }
  function _playAdminAlertChime() {
    try {
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      var ctx = new AC();
      var now = ctx.currentTime;
      [660, 880, 660].forEach(function(freq, i) {
        var osc = ctx.createOscillator();
        var gain = ctx.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(freq, now + i * 0.16);
        gain.gain.setValueAtTime(0.14, now + i * 0.16);
        gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.16 + 0.14);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + i * 0.16);
        osc.stop(now + i * 0.16 + 0.15);
      });
      setTimeout(function() { try { ctx.close(); } catch {} }, 800);
    } catch {}
  }

  function _removeSaleFromLocalStores(saleId) {
    var sid = String(saleId || "").trim();
    if (!sid) return;
    try {
      if (typeof window.__BISTRO_PURGE_SYNCED_RECORD__ === "function") {
        window.__BISTRO_PURGE_SYNCED_RECORD__("sale", sid);
      }
    } catch {}
    try {
      if (window.__CONTA_OFFLINE_DB__ && typeof window.__CONTA_OFFLINE_DB__.markSaleSynced === "function") {
        window.__CONTA_OFFLINE_DB__.markSaleSynced(sid);
      }
    } catch {}
    ["bistro_detailed_sales", "cache_sales", "bistro_sales"].forEach(function(k) {
      try {
        var arr = _readJson(k, null);
        if (Array.isArray(arr)) {
          var next = arr.filter(function(x) { return x && String(x.id || "") !== sid; });
          if (next.length !== arr.length) _writeJson(k, next);
        }
      } catch {}
    });
    // Also remove from tenant-prefixed fallback cache keys
    try {
      if (typeof localStorage !== "undefined") {
        for (var i = 0; i < localStorage.length; i++) {
          var lk = localStorage.key(i);
          if (lk && (lk.endsWith("_sales") || lk === "bistro_cache_sales")) {
            var arr2 = _readJson(lk, null);
            if (Array.isArray(arr2)) {
              var next2 = arr2.filter(function(x) { return x && String(x.id || "") !== sid; });
              if (next2.length !== arr2.length) _writeJson(lk, next2);
            }
          }
        }
      }
    } catch {}
    // Also purge from all offline queue arrays directly
    ["bistro_sync_queue", "contaresto_pending_sales", "bistro_pending_sales", "offline_sales", "pending_sales", "bistro_offline_sync_queue", "sync_queue"].forEach(function(qk) {
      try {
        var q = _readJson(qk, null);
        if (Array.isArray(q)) {
          var fq = q.filter(function(item) {
            if (!item || typeof item !== "object") return false;
            var id1 = String(item.id || "");
            var id2 = String(item.recordId || "");
            var id3 = String(item.sale?.id || item.payload?.sale?.id || item.data?.id || "");
            return id1 !== sid && id2 !== sid && id3 !== sid;
          });
          if (fq.length !== q.length) _writeJson(qk, fq);
        }
      } catch {}
    });
    try {
      window.dispatchEvent(new CustomEvent("bistro_remove_local_sale", { detail: { saleId: sid } }));
    } catch {}
  }

  function _lookupLocalShift(shiftId) {
    var sid = String(shiftId || "").trim();
    if (!sid) return null;
    var keys = ["bistro_work_shifts", "cache_work_shifts"];
    for (var i = 0; i < keys.length; i++) {
      var list = _readJson(keys[i], []);
      if (Array.isArray(list)) {
        var found = list.find(function(x) { return x && String(x.id || "") === sid; });
        if (found) return found;
      }
    }
    return null;
  }

  function _normalizeShiftInfo(row) {
    if (!row || typeof row !== "object") return null;
    var raw = row.data || row.raw_data || {};
    if (typeof raw === "string") { try { raw = JSON.parse(raw); } catch { raw = {}; } }
    if (!raw || typeof raw !== "object") raw = {};
    var status = (String(row.status || "").toLowerCase() === "closed" || String(raw.status || "").toLowerCase() === "closed" || Boolean(row.closed_at || raw.closedAt)) ? "closed" : (row.status || raw.status || "open");
    var closedByName = raw.closedByName || row.closed_by_name || row.closed_by || raw.closedBy || "Administrador";
    var closedByRole = String(raw.closedByRole || "").toLowerCase();
    var closedByAdmin = raw.closedByAdmin === true || closedByRole === "admin" || closedByRole === "administrador" || status === "closed";
    return {
      id: String(row.id || raw.id || ""),
      status: status,
      closedAt: row.closed_at || raw.closedAt || null,
      closedBy: row.closed_by || raw.closedBy || null,
      closedByName: closedByName,
      closedByRole: closedByRole || (closedByAdmin ? "admin" : "staff"),
      closedByAdmin: closedByAdmin,
      branchId: row.branch_id || raw.branchId || "branch-main",
      branchName: row.branch_name || raw.branchName || "Sucursal Principal",
      shiftType: row.shift_type || raw.shiftType || "Turno",
      cashierName: row.cashier_name || raw.cashierName || raw.openedByName || "Cajero",
      date: row.date || raw.date || ""
    };
  }

  window.__BISTRO_MARK_SHIFT_CLOSED_GUARD_CACHE__ = function(shiftObj) {
    if (!shiftObj || !shiftObj.id) return;
    var info = _normalizeShiftInfo(shiftObj);
    if (info && info.status === "closed") {
      SHIFT_CACHE[info.id] = { closed: true, shift: info, ts: Date.now() };
    }
  };

  window.__BISTRO_CHECK_SHIFT_CLOSED_IN_CLOUD__ = async function(client, shiftId, saleId, opts) {
    var sid = String(shiftId || "").trim();
    if (!sid) return { closed: false, alreadyInCloudSales: false, shift: null };
    var c = _getClient(client);
    var now = Date.now();
    var cached = SHIFT_CACHE[sid];
    var shiftInfo = null;

    if (!opts?.forceFresh && cached) {
      if (cached.closed) {
        shiftInfo = cached.shift;
      } else if (now - cached.ts < 2500) {
        return { closed: false, alreadyInCloudSales: false, shift: cached.shift };
      }
    }

    if (!shiftInfo && c && (typeof navigator === "undefined" || navigator.onLine !== false)) {
      try {
        var res = await c.from("work_shifts").select("id,status,closed_at,closed_by,branch_id,branch_name,shift_type,cashier_name,date,data").eq("id", sid).maybeSingle();
        if (res && res.error && typeof window.__BISTRO_GET_SB_ANON__ === "function") {
          try {
            res = await window.__BISTRO_GET_SB_ANON__().from("work_shifts").select("id,status,closed_at,closed_by,branch_id,branch_name,shift_type,cashier_name,date,data").eq("id", sid).maybeSingle();
          } catch {}
        }
        if (res && !res.error && res.data) {
          shiftInfo = _normalizeShiftInfo(res.data);
          SHIFT_CACHE[sid] = { closed: shiftInfo.status === "closed", shift: shiftInfo, ts: Date.now() };
        }
      } catch (e) {
        console.warn("[ClosedShiftGuard] Error consultando work_shifts en Supabase:", e?.message || e);
      }
    }

    if (!shiftInfo) {
      var localSh = _lookupLocalShift(sid);
      if (localSh) {
        var locInfo = _normalizeShiftInfo(localSh);
        if (locInfo && locInfo.status === "closed") {
          shiftInfo = locInfo;
          SHIFT_CACHE[sid] = { closed: true, shift: locInfo, ts: Date.now() };
        }
      }
    }

    if (!shiftInfo || shiftInfo.status !== "closed") {
      return { closed: false, alreadyInCloudSales: false, shift: shiftInfo };
    }

    // Historical-edit safeguard: if this exact saleId is ALREADY in Supabase public.sales, do not block edits/updates
    var alreadyInCloud = false;
    if (saleId && c && (typeof navigator === "undefined" || navigator.onLine !== false)) {
      try {
        var sRes = await c.from("sales").select("id").eq("id", String(saleId)).maybeSingle();
        if (sRes && sRes.error && typeof window.__BISTRO_GET_SB_ANON__ === "function") {
          try {
            sRes = await window.__BISTRO_GET_SB_ANON__().from("sales").select("id").eq("id", String(saleId)).maybeSingle();
          } catch {}
        }
        if (sRes && !sRes.error && sRes.data && sRes.data.id) {
          alreadyInCloud = true;
        }
      } catch {}
    }

    return {
      closed: true,
      alreadyInCloudSales: alreadyInCloud,
      shift: shiftInfo,
      closedByName: shiftInfo.closedByName,
      closedAt: shiftInfo.closedAt,
      closedByAdmin: shiftInfo.closedByAdmin
    };
  };

  function _getLocalHolds() {
    var list = _readJson(HOLDS_KEY, []);
    return Array.isArray(list) ? list : [];
  }
  function _saveLocalHolds(list) {
    _writeJson(HOLDS_KEY, Array.isArray(list) ? list.slice(0, 150) : []);
    try {
      window.dispatchEvent(new CustomEvent("bistro_closed_shift_holds_updated", { detail: { count: (list || []).filter(function(h) { return h && h.status === "pending"; }).length } }));
    } catch {}
  }
  function _getDailyLogEntries() {
    var list = _readJson(DAILY_LOG_KEY, []);
    var map = new Map();
    if (Array.isArray(list)) {
      list.forEach(function(e) { if (e && e.id) map.set(String(e.id), e); });
    }
    try {
      if (window.__BISTRO_AUDIT_LOG__ && typeof window.__BISTRO_AUDIT_LOG__.getLocal === "function") {
        var aud = window.__BISTRO_AUDIT_LOG__.getLocal() || [];
        aud.forEach(function(ev) {
          if (!ev || !ev.id) return;
          if (ev.event_type === "CLOSED_SHIFT_SALE_CANCELLED" || ev.event_type === "CLOSED_SHIFT_SALE_APPROVED") {
            if (!map.has(String(ev.id))) {
              var md = ev.metadata || {};
              map.set(String(ev.id), {
                id: String(ev.id),
                event_type: ev.event_type,
                holdId: md.holdId || null,
                saleId: md.saleId || ev.entity_id || null,
                saleNumber: md.saleNumber || "",
                shiftId: md.shiftId || "",
                shiftType: md.shiftType || "Turno",
                branchId: ev.branch_id || md.branchId || "branch-main",
                branchName: md.branchName || "Sucursal Principal",
                cashierName: md.cashierName || "Dependiente",
                adminName: ev.actor_name || md.adminName || "Administrador",
                closedByName: md.closedByName || "Administrador",
                totalAmount: Number(md.totalAmount || 0),
                paymentMethod: md.paymentMethod || "Efectivo",
                itemsSummary: md.itemsSummary || "",
                itemsCount: Number(md.itemsCount || 0),
                summary: ev.summary || "",
                date: md.date || (window.__BISTRO_LOCAL_DATE_STR__ ? window.__BISTRO_LOCAL_DATE_STR__(ev.created_at) : String(ev.created_at || "").slice(0, 10)),
                time: md.time || (window.__BISTRO_LOCAL_TIME_24__ ? window.__BISTRO_LOCAL_TIME_24__(ev.created_at) : "--:--"),
                createdAt: ev.created_at || new Date().toISOString()
              });
            }
          }
        });
      }
    } catch {}
    return Array.from(map.values()).sort(function(a, b) {
      return String(b.createdAt || "").localeCompare(String(a.createdAt || ""));
    });
  }
  function _saveDailyLogEntry(entry) {
    if (!entry || !entry.id) return;
    var cur = _getDailyLogEntries().filter(function(x) { return x && String(x.id) !== String(entry.id); });
    _writeJson(DAILY_LOG_KEY, [entry].concat(cur).slice(0, 300));
    try {
      window.dispatchEvent(new CustomEvent("bistro_daily_log_updated", { detail: { entry: entry } }));
    } catch {}
  }

  window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__ = {
    getPendingLocal: function() {
      return _getLocalHolds().filter(function(h) { return h && h.status === "pending"; });
    },
    getDailyLogEntries: _getDailyLogEntries,
    holdSale: async function(params) {
      var p = params || {};
      var sale = p.sale || {};
      var shift = p.shift || {};
      var saleId = String(sale.id || ("sale-held-" + Date.now() + "-" + Math.random().toString(36).slice(2, 6)));
      var shiftId = String(sale.shiftId || sale.shift_id || shift.id || "");
      var holdId = "hold-" + saleId;
      var nowIso = new Date().toISOString();
      var localDate = sale.date || (window.__BISTRO_LOCAL_DATE_STR__ ? window.__BISTRO_LOCAL_DATE_STR__() : nowIso.slice(0, 10));
      var localTime = sale.time || (window.__BISTRO_LOCAL_TIME_24__ ? window.__BISTRO_LOCAL_TIME_24__() : "12:00");
      var tenantId = sale.tenant_id || p.tenantId || "biz-main";

      // Immediately strip from local sales caches & sync queues so NO operation proceeds
      _removeSaleFromLocalStores(saleId);

      var existing = _getLocalHolds();
      var prev = existing.find(function(h) { return h && (h.holdId === holdId || h.saleId === saleId); });
      if (prev && prev.status === "pending") {
        return prev;
      }
      if (prev && (prev.status === "cancelled" || prev.status === "approved")) {
        return prev;
      }

      var hold = {
        holdId: holdId,
        saleId: saleId,
        saleNumber: sale.saleNumber || sale.sale_number || ("TK-" + saleId.slice(-5).toUpperCase()),
        shiftId: shiftId,
        shiftType: shift.shiftType || sale.shiftName || "Turno",
        branchId: sale.branchId || sale.branch_id || shift.branchId || "branch-main",
        branchName: sale.branchName || shift.branchName || "Sucursal Principal",
        cashierName: sale.employeeName || sale.cashierName || shift.cashierName || "Dependiente",
        closedByName: shift.closedByName || "Administrador",
        closedAt: shift.closedAt || null,
        totalAmount: Number(sale.totalAmount ?? sale.amountCUP ?? 0),
        paymentMethod: sale.paymentMethod || "Efectivo",
        itemsSummary: sale.itemsSummary || (Array.isArray(sale.itemsList) ? sale.itemsList.map(function(it) { return (it.quantity || 1) + "x " + (it.name || "Producto"); }).join(" + ") : ""),
        itemsCount: Number(sale.itemsCount || (Array.isArray(sale.itemsList) ? sale.itemsList.reduce(function(acc, it) { return acc + Number(it.quantity || 1); }, 0) : 0)),
        date: localDate,
        time: localTime,
        createdAt: nowIso,
        reason: p.reason || "closed_shift_detected",
        source: p.source || "sync",
        status: "pending",
        sale: Object.assign({}, sale, { id: saleId, shiftId: shiftId, shift_id: shiftId }),
        deductions: Array.isArray(p.deductions) ? p.deductions : []
      };

      _saveLocalHolds([hold].concat(existing.filter(function(h) { return h && h.holdId !== holdId; })));

      // Publish to Supabase accounting_audit_log so Admins on ANY device are notified
      var client = _getClient(p.client);
      if (window.__BISTRO_AUDIT_LOG__ && typeof window.__BISTRO_AUDIT_LOG__.record === "function") {
        try {
          await window.__BISTRO_AUDIT_LOG__.record({
            id: "aud-" + holdId,
            tenant_id: tenantId,
            event_type: "CLOSED_SHIFT_SALE_HOLD",
            actor_name: hold.cashierName,
            period_ym: String(localDate).slice(0, 7),
            branch_id: hold.branchId,
            entity_id: saleId,
            summary: "Venta detenida (" + hold.saleNumber + ") por $" + hold.totalAmount.toFixed(2) + " — Turno " + shiftId + " cerrado por " + hold.closedByName,
            metadata: { hold: hold, holdId: holdId, saleId: saleId, shiftId: shiftId },
            created_at: nowIso
          }, client, tenantId);
        } catch (e) {
          console.warn("[ClosedShiftHold] Error publicando retención en Supabase:", e?.message || e);
        }
      }

      try {
        var curUser = _readJson("bistro_user", null);
        if (_isAdmin(curUser)) _playAdminAlertChime();
      } catch {}

      return hold;
    },

    fetchPendingHolds: async function(client, tenantId) {
      var c = _getClient(client);
      var tid = String(tenantId || "biz-main");
      var localHolds = _getLocalHolds();
      var holdsMap = new Map();
      var resolvedMap = new Map();

      localHolds.forEach(function(h) {
        if (!h || !h.holdId) return;
        if (h.status === "cancelled" || h.status === "approved") {
          resolvedMap.set(h.holdId, h.status);
          if (h.saleId) resolvedMap.set(h.saleId, h.status);
        } else {
          holdsMap.set(h.holdId, h);
        }
      });

      if (window.__BISTRO_AUDIT_LOG__ && typeof window.__BISTRO_AUDIT_LOG__.fetchRecent === "function") {
        try {
          var res = await window.__BISTRO_AUDIT_LOG__.fetchRecent(c, tid, 250);
          var rows = Array.isArray(res?.rows) ? res.rows : [];
          rows.forEach(function(ev) {
            if (!ev) return;
            var md = ev.metadata || {};
            var hid = String(md.holdId || (md.saleId ? "hold-" + md.saleId : (ev.entity_id ? "hold-" + ev.entity_id : "")));
            var sid = String(md.saleId || ev.entity_id || "");
            if (ev.event_type === "CLOSED_SHIFT_SALE_CANCELLED" || ev.event_type === "CLOSED_SHIFT_SALE_APPROVED") {
              var st = ev.event_type === "CLOSED_SHIFT_SALE_CANCELLED" ? "cancelled" : "approved";
              if (hid) resolvedMap.set(hid, st);
              if (sid) resolvedMap.set(sid, st);
              _saveDailyLogEntry({
                id: String(ev.id),
                event_type: ev.event_type,
                holdId: hid,
                saleId: sid,
                saleNumber: md.saleNumber || "",
                shiftId: md.shiftId || "",
                shiftType: md.shiftType || "Turno",
                branchId: ev.branch_id || md.branchId || "branch-main",
                branchName: md.branchName || "Sucursal Principal",
                cashierName: md.cashierName || "Dependiente",
                adminName: ev.actor_name || md.adminName || "Administrador",
                closedByName: md.closedByName || "Administrador",
                totalAmount: Number(md.totalAmount || 0),
                paymentMethod: md.paymentMethod || "Efectivo",
                itemsSummary: md.itemsSummary || "",
                itemsCount: Number(md.itemsCount || 0),
                summary: ev.summary || "",
                date: md.date || String(ev.created_at || "").slice(0, 10),
                time: md.time || (window.__BISTRO_LOCAL_TIME_24__ ? window.__BISTRO_LOCAL_TIME_24__(ev.created_at) : "--:--"),
                createdAt: ev.created_at || new Date().toISOString()
              });
            } else if (ev.event_type === "CLOSED_SHIFT_SALE_HOLD") {
              var hObj = md.hold || null;
              if (hObj && hObj.holdId) {
                holdsMap.set(hObj.holdId, Object.assign({}, hObj, { status: "pending" }));
              }
            }
          });
        } catch (e) {
          console.warn("[ClosedShiftHold] Error leyendo retenciones desde Supabase:", e?.message || e);
        }
      }

      var merged = [];
      holdsMap.forEach(function(h) {
        var rSt = resolvedMap.get(h.holdId) || resolvedMap.get(h.saleId);
        if (rSt) {
          merged.push(Object.assign({}, h, { status: rSt }));
        } else {
          merged.push(Object.assign({}, h, { status: "pending" }));
        }
      });
      // Keep resolved entries from localHolds too so they stay suppressed
      localHolds.forEach(function(h) {
        if (h && h.holdId && !holdsMap.has(h.holdId)) merged.push(h);
      });

      merged.sort(function(a, b) { return String(b.createdAt || "").localeCompare(String(a.createdAt || "")); });
      _writeJson(HOLDS_KEY, merged.slice(0, 150));
      return merged.filter(function(h) { return h && h.status === "pending"; });
    },

    resolveCancel: async function(hold, adminUser, client) {
      if (!hold || !hold.saleId) return { ok: false, error: "Retención inválida" };
      if (!_isAdmin(adminUser)) return { ok: false, error: "Solo un administrador puede ejecutar esta decisión" };

      var c = _getClient(client);
      var adminName = adminUser?.name || adminUser?.full_name || "Administrador";
      var nowIso = new Date().toISOString();
      var localDate = window.__BISTRO_LOCAL_DATE_STR__ ? window.__BISTRO_LOCAL_DATE_STR__() : nowIso.slice(0, 10);
      var localTime = window.__BISTRO_LOCAL_TIME_24__ ? window.__BISTRO_LOCAL_TIME_24__() : "12:00";
      var tenantId = hold.sale?.tenant_id || "biz-main";

      // ZERO operations performed with this sale:
      // 1) Completely delete from all local caches, sync queues & React state
      _removeSaleFromLocalStores(hold.saleId);

      // 2) Record immutable audit & Libro Diario entry
      var auditId = "aud-cancel-" + hold.saleId + "-" + Date.now();
      var summaryTxt = "Venta cancelada y eliminada sin operaciones (" + hold.saleNumber + ", $" + Number(hold.totalAmount || 0).toFixed(2) + ") por llegar al turno cerrado " + hold.shiftId + ". Decisión de Admin: " + adminName + ".";
      var logEntry = {
        id: auditId,
        event_type: "CLOSED_SHIFT_SALE_CANCELLED",
        holdId: hold.holdId,
        saleId: hold.saleId,
        saleNumber: hold.saleNumber,
        shiftId: hold.shiftId,
        shiftType: hold.shiftType,
        branchId: hold.branchId,
        branchName: hold.branchName,
        cashierName: hold.cashierName,
        adminName: adminName,
        closedByName: hold.closedByName,
        totalAmount: Number(hold.totalAmount || 0),
        paymentMethod: hold.paymentMethod || "Efectivo",
        itemsSummary: hold.itemsSummary || "",
        itemsCount: Number(hold.itemsCount || 0),
        summary: summaryTxt,
        date: localDate,
        time: localTime,
        createdAt: nowIso
      };
      _saveDailyLogEntry(logEntry);

      if (window.__BISTRO_AUDIT_LOG__ && typeof window.__BISTRO_AUDIT_LOG__.record === "function") {
        try {
          await window.__BISTRO_AUDIT_LOG__.record({
            id: auditId,
            tenant_id: tenantId,
            event_type: "CLOSED_SHIFT_SALE_CANCELLED",
            actor_name: adminName,
            period_ym: String(localDate).slice(0, 7),
            branch_id: hold.branchId || "branch-main",
            entity_id: hold.saleId,
            summary: summaryTxt,
            metadata: logEntry,
            created_at: nowIso
          }, c, tenantId);
        } catch (e) {
          console.warn("[ClosedShiftHold] Error registrando cancelación en Libro Diario:", e?.message || e);
        }
      }

      // 3) Mark hold resolved locally
      var all = _getLocalHolds().map(function(h) {
        return h && (h.holdId === hold.holdId || h.saleId === hold.saleId)
          ? Object.assign({}, h, { status: "cancelled", resolvedBy: adminName, resolvedAt: nowIso })
          : h;
      });
      if (!all.some(function(h) { return h && h.holdId === hold.holdId; })) {
        all.unshift(Object.assign({}, hold, { status: "cancelled", resolvedBy: adminName, resolvedAt: nowIso }));
      }
      _saveLocalHolds(all);
      return { ok: true, action: "cancelled", logEntry: logEntry };
    },

    resolveProcess: async function(hold, adminUser, client) {
      if (!hold || !hold.sale) return { ok: false, error: "Retención inválida" };
      if (!_isAdmin(adminUser)) return { ok: false, error: "Solo un administrador puede ejecutar esta decisión" };

      var c = _getClient(client);
      var adminName = adminUser?.name || adminUser?.full_name || "Administrador";
      var nowIso = new Date().toISOString();
      var localDate = window.__BISTRO_LOCAL_DATE_STR__ ? window.__BISTRO_LOCAL_DATE_STR__() : nowIso.slice(0, 10);
      var localTime = window.__BISTRO_LOCAL_TIME_24__ ? window.__BISTRO_LOCAL_TIME_24__() : "12:00";
      var tenantId = hold.sale?.tenant_id || "biz-main";

      var approvedSale = Object.assign({}, hold.sale, {
        id: hold.saleId,
        shiftId: hold.shiftId,
        shift_id: hold.shiftId,
        _adminApprovedClosedShift: true,
        adminApprovedBy: adminName,
        adminApprovedAt: nowIso,
        pendiente_envio: false,
        notes: (hold.sale.notes ? hold.sale.notes + " | " : "") + "[AUTORIZADA EN TURNO CERRADO por " + adminName + "]"
      });

      // 1) Upsert authorized sale into Supabase public.sales linked to hold.shiftId
      if (c && (typeof navigator === "undefined" || navigator.onLine !== false)) {
        var uAct = typeof window.__BISTRO_RESOLVE_ACTIVE_USER__ === "function" ? window.__BISTRO_RESOLVE_ACTIVE_USER__() : {};
        var uid = typeof window.__BISTRO_UUID_OR_NULL__ === "function" ? window.__BISTRO_UUID_OR_NULL__(approvedSale.user_id || approvedSale.userId || approvedSale.employeeId || uAct.supabaseUid) : null;
        var row = {
          id: approvedSale.id,
          tenant_id: tenantId,
          sale_number: approvedSale.saleNumber || hold.saleNumber,
          date: approvedSale.date || localDate,
          time: approvedSale.time || localTime,
          branch_id: approvedSale.branchId || hold.branchId || "branch-main",
          shift_id: hold.shiftId || null,
          user_id: uid,
          employee_name: approvedSale.employeeName || hold.cashierName || "Usuario",
          employee_id: approvedSale.employeeId || uid || uAct.id || "usr-admin",
          product_type: approvedSale.productType || "General",
          destination: approvedSale.destination || "Mesa",
          items_summary: approvedSale.itemsSummary || hold.itemsSummary || "",
          items_count: Number(approvedSale.itemsCount || hold.itemsCount || 0),
          subtotal: Number(approvedSale.subtotal ?? approvedSale.totalAmount ?? hold.totalAmount ?? 0),
          tax_amount: Number(approvedSale.taxAmount || 0),
          tip_amount: Number(approvedSale.tipAmount || 0),
          total_amount: Number(approvedSale.totalAmount ?? hold.totalAmount ?? 0),
          currency_code: approvedSale.currencyCode || "CUP",
          payment_method: approvedSale.paymentMethod || hold.paymentMethod || "Efectivo",
          status: approvedSale.status || "completed",
          is_cancelled: false,
          data: approvedSale,
          updated_at: nowIso
        };
        var upRes = typeof window.__BISTRO_UPSERT_SALE_SAFE__ === "function"
          ? await window.__BISTRO_UPSERT_SALE_SAFE__(c, row, { onConflict: "id" })
          : await c.from("sales").upsert(row, { onConflict: "id" });
        if (upRes && upRes.error && typeof window.__BISTRO_GET_SB_ANON__ === "function") {
          var anonC = window.__BISTRO_GET_SB_ANON__();
          upRes = typeof window.__BISTRO_UPSERT_SALE_SAFE__ === "function"
            ? await window.__BISTRO_UPSERT_SALE_SAFE__(anonC, row, { onConflict: "id" })
            : await anonC.from("sales").upsert(row, { onConflict: "id" });
        }
        if (upRes && upRes.error) {
          return { ok: false, error: "Error guardando venta autorizada en Supabase: " + (upRes.error.message || upRes.error) };
        }
        // Reconcile cloud stock if applicable
        if (typeof window.__BISTRO_RECONCILE_SALE_WITH_CLOUD__ === "function" && ((Array.isArray(hold.deductions) && hold.deductions.length > 0) || (Array.isArray(approvedSale.itemsList) && approvedSale.itemsList.length > 0))) {
          try {
            await window.__BISTRO_RECONCILE_SALE_WITH_CLOUD__(c, approvedSale, row.branch_id, tenantId, hold.deductions || []);
          } catch (re) {
            console.warn("[ClosedShiftHold] Aviso reconciliación stock al autorizar venta:", re?.message || re);
          }
        }
      }

      // 2) Restore sale into local caches & React state
      ["bistro_detailed_sales", "cache_sales"].forEach(function(k) {
        try {
          var arr = _readJson(k, []);
          if (Array.isArray(arr)) {
            var next = [approvedSale].concat(arr.filter(function(x) { return x && String(x.id) !== String(approvedSale.id); }));
            _writeJson(k, next);
          }
        } catch {}
      });
      try {
        window.dispatchEvent(new CustomEvent("bistro_restore_approved_sale", { detail: { sale: approvedSale } }));
      } catch {}

      // 3) Record immutable audit & Libro Diario entry
      var auditId = "aud-approve-" + hold.saleId + "-" + Date.now();
      var summaryTxt = "Venta autorizada y procesada en turno cerrado (" + hold.saleNumber + ", $" + Number(hold.totalAmount || 0).toFixed(2) + ") vinculada al turno " + hold.shiftId + ". Autorizó Admin: " + adminName + ".";
      var logEntry = {
        id: auditId,
        event_type: "CLOSED_SHIFT_SALE_APPROVED",
        holdId: hold.holdId,
        saleId: hold.saleId,
        saleNumber: hold.saleNumber,
        shiftId: hold.shiftId,
        shiftType: hold.shiftType,
        branchId: hold.branchId,
        branchName: hold.branchName,
        cashierName: hold.cashierName,
        adminName: adminName,
        closedByName: hold.closedByName,
        totalAmount: Number(hold.totalAmount || 0),
        paymentMethod: hold.paymentMethod || "Efectivo",
        itemsSummary: hold.itemsSummary || "",
        itemsCount: Number(hold.itemsCount || 0),
        summary: summaryTxt,
        date: localDate,
        time: localTime,
        createdAt: nowIso
      };
      _saveDailyLogEntry(logEntry);

      if (window.__BISTRO_AUDIT_LOG__ && typeof window.__BISTRO_AUDIT_LOG__.record === "function") {
        try {
          await window.__BISTRO_AUDIT_LOG__.record({
            id: auditId,
            tenant_id: tenantId,
            event_type: "CLOSED_SHIFT_SALE_APPROVED",
            actor_name: adminName,
            period_ym: String(localDate).slice(0, 7),
            branch_id: hold.branchId || "branch-main",
            entity_id: hold.saleId,
            summary: summaryTxt,
            metadata: logEntry,
            created_at: nowIso
          }, c, tenantId);
        } catch (e) {
          console.warn("[ClosedShiftHold] Error registrando autorización en Libro Diario:", e?.message || e);
        }
      }

      // 4) Mark hold resolved
      var all = _getLocalHolds().map(function(h) {
        return h && (h.holdId === hold.holdId || h.saleId === hold.saleId)
          ? Object.assign({}, h, { status: "approved", resolvedBy: adminName, resolvedAt: nowIso })
          : h;
      });
      if (!all.some(function(h) { return h && h.holdId === hold.holdId; })) {
        all.unshift(Object.assign({}, hold, { status: "approved", resolvedBy: adminName, resolvedAt: nowIso }));
      }
      _saveLocalHolds(all);
      return { ok: true, action: "approved", sale: approvedSale, logEntry: logEntry };
    }
  };
})();
"""

code = replace_exact(
    code,
    ANCHOR_AUDIT,
    CLOSED_SHIFT_ENGINE_JS + ANCHOR_AUDIT,
    "inject_closed_shift_engine"
)

# ---------------------------------------------------------------------------
# 2. Va._upsertWorkShiftRow: ensure schema-safe fallback so every shift ID
#    opened ALWAYS saves cleanly to Supabase public.work_shifts
# ---------------------------------------------------------------------------
OLD_WS_UPSERT = 'let{error:k}=await u.from("work_shifts").upsert(N,{onConflict:"id"}).abortSignal(E.signal);if(clearTimeout(g),k){if(String(k.message||"").toLowerCase().includes("fetch")||String(k.message||"").toLowerCase().includes("abort")||String(k.message||"").toLowerCase().includes("network")){window.__BISTRO_CLOUD_PROBE__&&window.__BISTRO_CLOUD_PROBE__.markUnreachable("shift_upsert_net"),o(f);return}if(console.warn("[SupabaseService] work_shifts ext upsert fallback:",k.code,k.message),(await u.from("work_shifts").upsert({...y,opened_by:null},{onConflict:"id"})).error){'
NEW_WS_UPSERT = 'let{error:k}=window.__BISTRO_SCHEMA_SAFE_UPSERT__?await window.__BISTRO_SCHEMA_SAFE_UPSERT__(u,"work_shifts",N,{onConflict:"id"}):await u.from("work_shifts").upsert(N,{onConflict:"id"}).abortSignal(E.signal);if(clearTimeout(g),k){if(String(k.message||"").toLowerCase().includes("fetch")||String(k.message||"").toLowerCase().includes("abort")||String(k.message||"").toLowerCase().includes("network")){window.__BISTRO_CLOUD_PROBE__&&window.__BISTRO_CLOUD_PROBE__.markUnreachable("shift_upsert_net"),o(f);return}if(console.warn("[SupabaseService] work_shifts ext upsert fallback:",k.code,k.message),(window.__BISTRO_SCHEMA_SAFE_UPSERT__?await window.__BISTRO_SCHEMA_SAFE_UPSERT__(u,"work_shifts",{...y,opened_by:null},{onConflict:"id"}):await u.from("work_shifts").upsert({...y,opened_by:null},{onConflict:"id"})).error){'

code = replace_exact(code, OLD_WS_UPSERT, NEW_WS_UPSERT, "work_shifts_schema_safe_upsert")

# ---------------------------------------------------------------------------
# 3. App.tsx Nn (onCloseShift): stamp closedByRole & closedByAdmin + update guard cache
# ---------------------------------------------------------------------------
OLD_CLOSE_SHIFT = 'const _base={...$e||{id:Ve},...mt,id:Ve,status:"closed",closedAt:mt.closedAt||new Date().toISOString(),closedBy:qe||mt.closedBy||et,closedByName:mt.closedByName||le.name};'
NEW_CLOSE_SHIFT = 'const _isAdmClose=window.__BISTRO_IS_ADMIN_USER__?window.__BISTRO_IS_ADMIN_USER__(le):String(le?.role||"").toLowerCase()==="admin";const _base={...$e||{id:Ve},...mt,id:Ve,status:"closed",closedAt:mt.closedAt||new Date().toISOString(),closedBy:qe||mt.closedBy||et,closedByName:mt.closedByName||le.name,closedByRole:le?.role||(_isAdmClose?"admin":"staff"),closedByAdmin:!!_isAdmClose};'

code = replace_exact(code, OLD_CLOSE_SHIFT, NEW_CLOSE_SHIFT, "close_shift_stamp_admin")

OLD_MARK_CLOSED = 'typeof window<"u"&&window.__BISTRO_MARK_SHIFT_CLOSED__&&window.__BISTRO_MARK_SHIFT_CLOSED__(Rt);'
NEW_MARK_CLOSED = 'typeof window<"u"&&window.__BISTRO_MARK_SHIFT_CLOSED__&&window.__BISTRO_MARK_SHIFT_CLOSED__(Rt);typeof window<"u"&&window.__BISTRO_MARK_SHIFT_CLOSED_GUARD_CACHE__&&window.__BISTRO_MARK_SHIFT_CLOSED_GUARD_CACHE__(Rt);'

code = replace_exact(code, OLD_MARK_CLOSED, NEW_MARK_CLOSED, "close_shift_update_guard_cache")

# ---------------------------------------------------------------------------
# 4. Path A: Va.createSale(t) — check Supabase work_shifts BEFORE upserting into sales
# ---------------------------------------------------------------------------
OLD_CREATE_SALE_ANCHOR = 'if(Nr())try{const o=wr(),l=window.__BISTRO_RESOLVE_ACTIVE_USER__(),c=window.__BISTRO_UUID_OR_NULL__(n.user_id||n.userId||n.employeeId||l.supabaseUid),u={id:n.id,tenant_id:this.tenantId,sale_number:n.saleNumber,'
NEW_CREATE_SALE_GUARD = (
    'if(Nr())try{const o=wr();'
    'if(a&&!n._adminApprovedClosedShift&&!n.isCancelled&&n.status!=="cancelled"&&n.status!=="anulada"&&!String(n.id||"").startsWith("sale-cancel-")&&typeof window<"u"&&window.__BISTRO_CHECK_SHIFT_CLOSED_IN_CLOUD__){'
    'const _csChk=await window.__BISTRO_CHECK_SHIFT_CLOSED_IN_CLOUD__(o,a,n.id);'
    'if(_csChk&&_csChk.closed&&!_csChk.alreadyInCloudSales){'
    'window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__&&await window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.holdSale({sale:n,shift:_csChk.shift,reason:"closed_shift_on_create_sale",source:"Va.createSale",client:o,tenantId:this.tenantId});'
    'return{...n,_heldClosedShift:!0,pendiente_envio:!1};'
    '}}'
    'const l=window.__BISTRO_RESOLVE_ACTIVE_USER__(),c=window.__BISTRO_UUID_OR_NULL__(n.user_id||n.userId||n.employeeId||l.supabaseUid),u={id:n.id,tenant_id:this.tenantId,sale_number:n.saleNumber,'
)

code = replace_exact(code, OLD_CREATE_SALE_ANCHOR, NEW_CREATE_SALE_GUARD, "create_sale_closed_shift_guard")

# ---------------------------------------------------------------------------
# 5. Path B: Bv (syncUnifiedPendingSales) — stop BEFORE upsert & stock deduction
# ---------------------------------------------------------------------------
OLD_BV_ANCHOR = 'for(const o of a){const l=o.sale||{},c=window.__BISTRO_RESOLVE_ACTIVE_USER__(),u=window.__BISTRO_UUID_OR_NULL__(l.user_id||l.userId||l.employeeId||c.supabaseUid),m=l.shiftId||l.shift_id||o.shiftId||null,b={'
NEW_BV_GUARD = (
    'for(const o of a){const l=o.sale||{},c=window.__BISTRO_RESOLVE_ACTIVE_USER__(),u=window.__BISTRO_UUID_OR_NULL__(l.user_id||l.userId||l.employeeId||c.supabaseUid),m=l.shiftId||l.shift_id||o.shiftId||null;'
    'if(m&&!l._adminApprovedClosedShift&&!l.isCancelled&&l.status!=="cancelled"&&l.status!=="anulada"&&!String(o.id||"").startsWith("sale-cancel-")&&typeof window<"u"&&window.__BISTRO_CHECK_SHIFT_CLOSED_IN_CLOUD__){'
    'const _csBv=await window.__BISTRO_CHECK_SHIFT_CLOSED_IN_CLOUD__(t,m,o.id);'
    'if(_csBv&&_csBv.closed&&!_csBv.alreadyInCloudSales){'
    'window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__&&await window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.holdSale({sale:{...l,id:o.id,shiftId:m,shift_id:m,branchId:o.branchId||l.branchId||l.branch_id||"branch-1792458194300-3i4l",saleNumber:o.saleNumber||l.saleNumber||l.sale_number||o.id,totalAmount:Number(o.totalAmount??l.totalAmount??l.amountCUP??0),paymentMethod:o.paymentMethod||l.paymentMethod||"Efectivo"},deductions:o.deductions||[],shift:_csBv.shift,reason:"closed_shift_on_unified_sync",source:"Bv",client:t,tenantId:o.tenantId||l.tenant_id||"biz-main"});'
    's.add(o.id),r(o.id);continue;'
    '}}'
    'const b={'
)

code = replace_exact(code, OLD_BV_ANCHOR, NEW_BV_GUARD, "bv_closed_shift_guard")

# ---------------------------------------------------------------------------
# 6. Path C: __BISTRO_OFFLINE_SYNC__.flushQueue() — add shift_id to O & guard BEFORE upsert
# ---------------------------------------------------------------------------
OLD_OFFLINE_SALE = 'var O=(()=>{var ft=window.__BISTRO_RESOLVE_ACTIVE_USER__(),at=window.__BISTRO_UUID_OR_NULL__(M.user_id||M.userId||M.employeeId||ft.supabaseUid);return{id:H,tenant_id:T.payload.tenantId||M.tenant_id||"biz-main",branch_id:T.payload.branchId||M.branchId||M.branch_id||"branch-1792458194300-3i4l",sale_number:M.saleNumber||M.sale_number,date:M.date||window.__BISTRO_LOCAL_DATE_STR__(),time:M.time||"12:00",user_id:at,employee_id:M.employeeId||at||ft.id||"usr-admin",employee_name:M.employeeName||ft.name||"Usuario",product_type:M.productType||"General",destination:M.destination||"Mesa",items_summary:M.itemsSummary||"",items_count:Number(M.itemsCount||0),subtotal:M.subtotal||M.totalAmount||0,tax_amount:M.taxAmount||0,tip_amount:M.tipAmount||0,total_amount:M.totalAmount||M.amountCUP||0,currency_code:M.currencyCode||"CUP",payment_method:M.paymentMethod||"Efectivo",status:M.status||"completed",is_cancelled:!!(M.isCancelled||M.status==="cancelled"),data:M}})(),P=await N.from("sales").upsert(O,{onConflict:"id"});if(P.error)throw P.error;'
NEW_OFFLINE_SALE = (
    'var _osShId=M.shiftId||M.shift_id||T.payload.shiftId||null;'
    'var _osBlocked=!1;'
    'if(_osShId&&!M._adminApprovedClosedShift&&!M.isCancelled&&M.status!=="cancelled"&&M.status!=="anulada"&&!String(H||"").startsWith("sale-cancel-")&&typeof window<"u"&&window.__BISTRO_CHECK_SHIFT_CLOSED_IN_CLOUD__){'
    'var _csOs=await window.__BISTRO_CHECK_SHIFT_CLOSED_IN_CLOUD__(N,_osShId,H);'
    'if(_csOs&&_csOs.closed&&!_csOs.alreadyInCloudSales){'
    'window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__&&await window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.holdSale({sale:Object.assign({},M,{id:H,shiftId:_osShId,shift_id:_osShId}),deductions:T.payload.deductions||[],shift:_csOs.shift,reason:"closed_shift_on_offline_flush",source:"OfflineSync",client:N,tenantId:T.payload.tenantId||M.tenant_id||"biz-main"});'
    '_osBlocked=!0;L=!0;'
    '}}'
    'if(!_osBlocked){'
    'var O=(()=>{var ft=window.__BISTRO_RESOLVE_ACTIVE_USER__(),at=window.__BISTRO_UUID_OR_NULL__(M.user_id||M.userId||M.employeeId||ft.supabaseUid);return{id:H,tenant_id:T.payload.tenantId||M.tenant_id||"biz-main",branch_id:T.payload.branchId||M.branchId||M.branch_id||"branch-1792458194300-3i4l",shift_id:_osShId,sale_number:M.saleNumber||M.sale_number,date:M.date||window.__BISTRO_LOCAL_DATE_STR__(),time:M.time||"12:00",user_id:at,employee_id:M.employeeId||at||ft.id||"usr-admin",employee_name:M.employeeName||ft.name||"Usuario",product_type:M.productType||"General",destination:M.destination||"Mesa",items_summary:M.itemsSummary||"",items_count:Number(M.itemsCount||0),subtotal:M.subtotal||M.totalAmount||0,tax_amount:M.taxAmount||0,tip_amount:M.tipAmount||0,total_amount:M.totalAmount||M.amountCUP||0,currency_code:M.currencyCode||"CUP",payment_method:M.paymentMethod||"Efectivo",status:M.status||"completed",is_cancelled:!!(M.isCancelled||M.status==="cancelled"),data:M}})(),P=window.__BISTRO_UPSERT_SALE_SAFE__?await window.__BISTRO_UPSERT_SALE_SAFE__(N,O,{onConflict:"id"}):await N.from("sales").upsert(O,{onConflict:"id"});if(P.error)throw P.error;'
)

# Need to close the `if(!_osBlocked){ ... }` right after `L=!0` of the SALE branch!
# Let's inspect exact tail of the SALE branch in __BISTRO_OFFLINE_SYNC__ first dynamically
sale_branch_pos = code.find(OLD_OFFLINE_SALE)
if sale_branch_pos == -1:
    raise RuntimeError("[offline_sync_sale] Anchor not found")
tail_slice = code[sale_branch_pos:sale_branch_pos + 6500]
end_marker = '}else if(T.action==="SHIFT_START"||T.action==="SHIFT_END")'
end_rel = tail_slice.find(end_marker)
if end_rel == -1:
    raise RuntimeError("[offline_sync_sale] Could not find SHIFT_START||SHIFT_END branch boundary")

# Replace OLD_OFFLINE_SALE and insert closing `}` for `if(!_osBlocked){` right before `L=!0}}` -> `L=!0}}}else if(...)`
old_full_offline_sale_block = tail_slice[:end_rel]
if not old_full_offline_sale_block.endswith("L=!0}"):
    raise RuntimeError(f"[offline_sync_sale] Unexpected end syntax: {old_full_offline_sale_block[-40:]!r}")
new_full_offline_sale_block = old_full_offline_sale_block.replace(OLD_OFFLINE_SALE, NEW_OFFLINE_SALE, 1)
new_full_offline_sale_block = new_full_offline_sale_block[:-1] + "}}"

code = replace_exact(code, old_full_offline_sale_block + end_marker, new_full_offline_sale_block + end_marker, "offline_sync_closed_shift_guard")

# ---------------------------------------------------------------------------
# 7. Path D: PosView live checkout (cr) when shift_closed_remotely is detected:
#    Create a Closed-Shift Sale Hold for the Admin to decide (ZERO stock deducted!)
# ---------------------------------------------------------------------------
OLD_POS_XA_FAIL = 'if(!xa.ok){xn.current=!1,Jr(!1),Rt(!1),sr(xa);return}'
NEW_POS_XA_FAIL = (
    'if(!xa.ok){'
    'const _closedIssue=Array.isArray(xa.shiftIssues)&&xa.shiftIssues.find(si=>si&&si.kind==="shift_closed_remotely");'
    'if(_closedIssue&&typeof window<"u"&&window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__){'
    'try{'
    'const _hId=rt?.saleId||("sale-held-"+Date.now()+"-"+Math.random().toString(36).slice(2,7));'
    'const _hSum=Ka.map(nr=>`${nr.quantity}x ${nr.name}`).join(" + ");'
    'const _hSale={id:_hId,saleNumber:rt?.tabNumber||`TK-${new Date().getFullYear()}-${Math.floor(1e3+Math.random()*9e3)}`,date:window.__BISTRO_LOCAL_DATE_STR__(),time:window.__BISTRO_LOCAL_TIME_24__(),userId:D.id,employeeName:D.name||"Dependiente",employeeId:D.id||"usr-staff",destination:Te?"Para Llevar":Xa,tableName:da,tableNumber:da,itemsSummary:_hSum,itemsCount:Ka.reduce((a1,b1)=>a1+Number(b1.quantity||1),0),itemsList:[...Ka],subtotal:Pa,taxAmount:G?$r:0,tipAmount:An,totalAmount:Vn,paymentMethod:It,branchId:z,branchName:pe?.name||"Sucursal Principal",shiftId:ft?.id||_closedIssue.shiftId,shift_id:ft?.id||_closedIssue.shiftId,shiftName:ft?.shiftType||_closedIssue.shiftType||"Turno",createdAt:new Date().toISOString(),timestamp:Date.now(),currencyCode:"CUP",amountCUP:Vn,status:"completed",paymentStatus:"paid",isPaid:!0};'
    'window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.holdSale({sale:_hSale,shift:{id:_closedIssue.shiftId||ft?.id,status:"closed",closedByName:_closedIssue.closedBy||"Administrador",closedAt:_closedIssue.closedAt||null,branchId:z,branchName:_closedIssue.branchName||pe?.name||"Sucursal Principal",shiftType:_closedIssue.shiftType||ft?.shiftType||"Turno",cashierName:_closedIssue.cashierName||D.name||"Dependiente"},reason:"closed_shift_on_pos_checkout",source:"PosView",client:typeof wr=="function"?wr():null});'
    '$e("⛔ Operación detenida: este turno ya fue cerrado por un administrador. Se notificó al administrador para decidir si cancelar o procesar la venta.","warning");'
    '}catch(_he){console.warn("[PosView] holdSale notice:",_he)}'
    '}'
    'xn.current=!1,Jr(!1),Rt(!1),sr(xa);return}'
)

code = replace_exact(code, OLD_POS_XA_FAIL, NEW_POS_XA_FAIL, "posview_closed_shift_hold")

# ---------------------------------------------------------------------------
# 8. App.tsx: Wire state listeners (bistro_remove_local_sale & bistro_restore_approved_sale)
#    AND render Admin Closed-Shift Notification Banner + Decision Modal right above Reconciliación Offline
# ---------------------------------------------------------------------------
OLD_APP_BANNER_ANCHOR = '(()=>{const Ve=(xe||[]).filter(mt=>mt&&!mt.read);return Ve.length===0?null:e.jsxDEV("div",{className:"mb-4 bg-rose-950/80 border border-rose-500/60 text-rose-100 px-4 py-3 rounded-xl text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-lg backdrop-blur",'

# Define the self-contained Admin Closed-Shift Alert & Decision Modal React component cleanly once
ADMIN_UI_COMPONENT_JS = r"""
const __BistroClosedShiftAdminPanel__ = ({ currentUser, branches = [], currency, onRemoveSale, onApproveSale }) => {
  const [holds, setHolds] = S.useState(() => window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__ ? window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.getPendingLocal() : []);
  const [openModal, setOpenModal] = S.useState(false);
  const [busyId, setBusyId] = S.useState(null);
  const [feedback, setFeedback] = S.useState(null);
  const prevCountRef = S.useRef(holds.length);

  const isAdmin = window.__BISTRO_IS_ADMIN_USER__
    ? window.__BISTRO_IS_ADMIN_USER__(currentUser)
    : (String(currentUser?.role || "").toLowerCase() === "admin" || String(currentUser?.roleTitle || "").toLowerCase().includes("admin"));

  S.useEffect(() => {
    const syncLocal = () => {
      if (!window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__) return;
      const list = window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.getPendingLocal();
      setHolds(list);
    };
    const pullCloud = async () => {
      if (!window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__) return;
      try {
        const client = typeof wr === "function" ? wr() : (window.__BISTRO_SUPABASE_CLIENT__ || null);
        const list = await window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.fetchPendingHolds(client, "biz-main");
        setHolds(list);
      } catch {}
    };
    pullCloud();
    const onUpd = () => { syncLocal(); };
    const onFocus = () => { pullCloud(); };
    window.addEventListener("bistro_closed_shift_holds_updated", onUpd);
    window.addEventListener("focus", onFocus);
    const timer = setInterval(pullCloud, 12000);
    return () => {
      window.removeEventListener("bistro_closed_shift_holds_updated", onUpd);
      window.removeEventListener("focus", onFocus);
      clearInterval(timer);
    };
  }, [currentUser?.id, isAdmin]);

  S.useEffect(() => {
    if (isAdmin && holds.length > prevCountRef.current && holds.length > 0) {
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (AC) {
          const ctx = new AC();
          const now = ctx.currentTime;
          [740, 987, 740].forEach((f, i) => {
            const o = ctx.createOscillator(), g = ctx.createGain();
            o.type = "triangle";
            o.frequency.setValueAtTime(f, now + i * 0.15);
            g.gain.setValueAtTime(0.14, now + i * 0.15);
            g.gain.exponentialRampToValueAtTime(0.001, now + i * 0.15 + 0.13);
            o.connect(g); g.connect(ctx.destination);
            o.start(now + i * 0.15); o.stop(now + i * 0.15 + 0.14);
          });
          setTimeout(() => { try { ctx.close(); } catch {} }, 800);
        }
      } catch {}
    }
    prevCountRef.current = holds.length;
  }, [holds.length, isAdmin]);

  S.useEffect(() => {
    const onRem = ev => {
      const sid = ev?.detail?.saleId;
      if (sid && typeof onRemoveSale === "function") onRemoveSale(sid);
    };
    const onApp = ev => {
      const sl = ev?.detail?.sale;
      if (sl && typeof onApproveSale === "function") onApproveSale(sl);
    };
    window.addEventListener("bistro_remove_local_sale", onRem);
    window.addEventListener("bistro_restore_approved_sale", onApp);
    return () => {
      window.removeEventListener("bistro_remove_local_sale", onRem);
      window.removeEventListener("bistro_restore_approved_sale", onApp);
    };
  }, [onRemoveSale, onApproveSale]);

  const fmtAmt = val => {
    try { return typeof kt === "function" ? kt(Number(val || 0), currency) : ("$" + Number(val || 0).toFixed(2)); }
    catch { return "$" + Number(val || 0).toFixed(2); }
  };

  const handleDecision = async (hold, mode) => {
    if (!isAdmin || busyId) return;
    setBusyId(hold.holdId);
    setFeedback(null);
    try {
      const client = typeof wr === "function" ? wr() : (window.__BISTRO_SUPABASE_CLIENT__ || null);
      const res = mode === "cancel"
        ? await window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.resolveCancel(hold, currentUser, client)
        : await window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.resolveProcess(hold, currentUser, client);
      if (res && res.ok) {
        if (mode === "cancel" && typeof onRemoveSale === "function") onRemoveSale(hold.saleId);
        if (mode === "process" && res.sale && typeof onApproveSale === "function") onApproveSale(res.sale);
        const nextList = window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.getPendingLocal();
        setHolds(nextList);
        setFeedback({
          type: mode === "cancel" ? "cancelled" : "approved",
          text: mode === "cancel"
            ? ("Venta " + hold.saleNumber + " cancelada y eliminada sin operaciones. Registrada en el Libro Diario.")
            : ("Venta " + hold.saleNumber + " autorizada y sincronizada al turno " + hold.shiftId + ". Registrada en el Libro Diario.")
        });
        if (nextList.length === 0) setTimeout(() => { setOpenModal(false); setFeedback(null); }, 1800);
      } else {
        setFeedback({ type: "error", text: res?.error || "No se pudo completar la operación." });
      }
    } catch (err) {
      setFeedback({ type: "error", text: err?.message || "Error inesperado al resolver la venta." });
    } finally {
      setBusyId(null);
    }
  };

  if (!holds || holds.length === 0) return null;

  return e.jsxDEV(S.Fragment, {
    children: [
      e.jsxDEV("div", {
        style: {
          marginBottom: "16px",
          background: isAdmin ? "linear-gradient(135deg, rgba(127,29,29,0.96), rgba(153,27,27,0.92))" : "linear-gradient(135deg, rgba(120,53,15,0.95), rgba(146,64,14,0.9))",
          border: isAdmin ? "2px solid #ef4444" : "2px solid #f59e0b",
          color: "#fff",
          padding: "14px 16px",
          borderRadius: "14px",
          boxShadow: isAdmin ? "0 8px 28px rgba(239,68,68,0.35)" : "0 6px 20px rgba(245,158,11,0.25)",
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "12px"
        },
        children: [
          e.jsxDEV("div", {
            style: { flex: "1 1 260px" },
            children: [
              e.jsxDEV("div", {
                style: { fontWeight: 800, fontSize: "13px", display: "flex", alignItems: "center", gap: "8px" },
                children: [
                  e.jsxDEV("span", { style: { width: "10px", height: "10px", borderRadius: "9999px", background: isAdmin ? "#fca5a5" : "#fde68a", display: "inline-block" } }, void 0, !1, {}, this),
                  isAdmin
                    ? ("🛑 " + holds.length + " Venta(s) Detenida(s) en Turno Cerrado — Requiere Decisión de Administrador")
                    : ("⏳ " + holds.length + " Venta(s) Detenida(s) — Turno cerrado por Administrador")
                ]
              }, void 0, !0, {}, this),
              e.jsxDEV("p", {
                style: { fontSize: "11px", opacity: 0.92, marginTop: "4px", marginBottom: 0 },
                children: isAdmin
                  ? ("Última: " + holds[0].saleNumber + " (" + fmtAmt(holds[0].totalAmount) + ") en turno cerrado " + holds[0].shiftId + " • " + holds[0].cashierName + ". Decide si cancelar y eliminar sin operaciones o procesar aún.")
                  : "La operación fue detenida en Supabase porque el turno ya estaba cerrado por un administrador. Un administrador debe decidir si cancelarla o procesarla."
              }, void 0, !1, {}, this)
            ]
          }, void 0, !0, {}, this),
          isAdmin && e.jsxDEV("button", {
            type: "button",
            onClick: () => setOpenModal(true),
            style: {
              padding: "9px 16px",
              borderRadius: "10px",
              background: "#ffffff",
              color: "#991b1b",
              fontWeight: 800,
              fontSize: "12px",
              border: "none",
              cursor: "pointer",
              boxShadow: "0 2px 10px rgba(0,0,0,0.2)"
            },
            children: "Revisar y Decidir (" + holds.length + ")"
          }, void 0, !1, {}, this)
        ]
      }, void 0, !0, {}, this),

      isAdmin && openModal && e.jsxDEV("div", {
        style: {
          position: "fixed",
          inset: 0,
          zIndex: 9999,
          background: "rgba(2,6,23,0.82)",
          backdropFilter: "blur(6px)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: "16px"
        },
        children: e.jsxDEV("div", {
          style: {
            width: "100%",
            maxWidth: "680px",
            maxHeight: "88vh",
            overflowY: "auto",
            background: "#0f172a",
            border: "2px solid #ef4444",
            borderRadius: "20px",
            padding: "20px",
            color: "#f8fafc",
            boxShadow: "0 24px 60px rgba(0,0,0,0.6)"
          },
          children: [
            e.jsxDEV("div", {
              style: { display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "12px", marginBottom: "16px", borderBottom: "1px solid rgba(148,163,184,0.2)", paddingBottom: "12px" },
              children: [
                e.jsxDEV("div", {
                  children: [
                    e.jsxDEV("h3", { style: { margin: 0, fontSize: "17px", fontWeight: 900, color: "#fecaca" }, children: "🛑 Ventas Detenidas en Turno Cerrado" }, void 0, !1, {}, this),
                    e.jsxDEV("p", { style: { margin: "4px 0 0", fontSize: "12px", color: "#94a3b8" }, children: "Estas ventas llegaron con un ID de turno que ya había sido cerrado por un administrador. La sincronización fue detenida antes de afectar caja o stock." }, void 0, !1, {}, this)
                  ]
                }, void 0, !0, {}, this),
                e.jsxDEV("button", {
                  type: "button",
                  onClick: () => setOpenModal(false),
                  style: { background: "#1e293b", color: "#cbd5e1", border: "1px solid #334155", borderRadius: "10px", padding: "6px 12px", fontWeight: 700, fontSize: "12px", cursor: "pointer" },
                  children: "Cerrar"
                }, void 0, !1, {}, this)
              ]
            }, void 0, !0, {}, this),

            feedback && e.jsxDEV("div", {
              style: {
                marginBottom: "14px",
                padding: "10px 14px",
                borderRadius: "12px",
                fontSize: "12px",
                fontWeight: 700,
                background: feedback.type === "error" ? "rgba(185,28,28,0.25)" : feedback.type === "cancelled" ? "rgba(217,119,6,0.22)" : "rgba(16,185,129,0.22)",
                border: "1px solid " + (feedback.type === "error" ? "#ef4444" : feedback.type === "cancelled" ? "#f59e0b" : "#10b981"),
                color: feedback.type === "error" ? "#fecaca" : feedback.type === "cancelled" ? "#fde68a" : "#a7f3d0"
              },
              children: feedback.text
            }, void 0, !1, {}, this),

            e.jsxDEV("div", {
              style: { display: "flex", flexDirection: "column", gap: "14px" },
              children: holds.map(h => {
                const brName = (Array.isArray(branches) ? branches.find(b => b && b.id === h.branchId)?.name : null) || h.branchName || "Sucursal Principal";
                const isBusy = busyId === h.holdId;
                return e.jsxDEV("div", {
                  key: h.holdId,
                  style: {
                    background: "#1e293b",
                    border: "1px solid rgba(239,68,68,0.45)",
                    borderRadius: "14px",
                    padding: "14px"
                  },
                  children: [
                    e.jsxDEV("div", {
                      style: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "10px", flexWrap: "wrap" },
                      children: [
                        e.jsxDEV("div", {
                          children: [
                            e.jsxDEV("div", { style: { fontWeight: 900, fontSize: "14px", color: "#fff" }, children: h.saleNumber + " • " + brName }, void 0, !1, {}, this),
                            e.jsxDEV("div", { style: { fontSize: "11px", color: "#94a3b8", marginTop: "2px" }, children: "Dependiente: " + h.cashierName + " • Pago: " + h.paymentMethod + " • " + h.date + " " + h.time }, void 0, !1, {}, this),
                            e.jsxDEV("div", { style: { fontSize: "11px", color: "#fca5a5", marginTop: "3px", fontWeight: 700 }, children: "Turno cerrado ID: " + h.shiftId + " (" + h.shiftType + ") • Cerrado por: " + h.closedByName }, void 0, !1, {}, this)
                          ]
                        }, void 0, !0, {}, this),
                        e.jsxDEV("div", {
                          style: { fontWeight: 900, fontSize: "18px", color: "#fbbf24" },
                          children: fmtAmt(h.totalAmount)
                        }, void 0, !1, {}, this)
                      ]
                    }, void 0, !0, {}, this),
                    h.itemsSummary && e.jsxDEV("div", {
                      style: { marginTop: "10px", padding: "8px 10px", borderRadius: "10px", background: "rgba(15,23,42,0.7)", fontSize: "11px", color: "#cbd5e1" },
                      children: "Productos: " + h.itemsSummary
                    }, void 0, !1, {}, this),
                    e.jsxDEV("div", {
                      style: { display: "flex", flexWrap: "wrap", gap: "10px", marginTop: "12px" },
                      children: [
                        e.jsxDEV("button", {
                          type: "button",
                          disabled: !!busyId,
                          onClick: () => handleDecision(h, "cancel"),
                          style: {
                            flex: "1 1 200px",
                            padding: "10px 14px",
                            borderRadius: "10px",
                            border: "1px solid #ef4444",
                            background: isBusy ? "#7f1d1d" : "#dc2626",
                            color: "#fff",
                            fontWeight: 800,
                            fontSize: "12px",
                            cursor: busyId ? "not-allowed" : "pointer",
                            opacity: busyId && !isBusy ? 0.6 : 1
                          },
                          children: isBusy ? "Procesando..." : "🗑️ Cancelar y Eliminar (Sin operaciones → Libro Diario)"
                        }, void 0, !1, {}, this),
                        e.jsxDEV("button", {
                          type: "button",
                          disabled: !!busyId,
                          onClick: () => handleDecision(h, "process"),
                          style: {
                            flex: "1 1 200px",
                            padding: "10px 14px",
                            borderRadius: "10px",
                            border: "1px solid #10b981",
                            background: isBusy ? "#065f46" : "#059669",
                            color: "#fff",
                            fontWeight: 800,
                            fontSize: "12px",
                            cursor: busyId ? "not-allowed" : "pointer",
                            opacity: busyId && !isBusy ? 0.6 : 1
                          },
                          children: isBusy ? "Procesando..." : "✅ Procesar Venta Aún (Vincular al turno)"
                        }, void 0, !1, {}, this)
                      ]
                    }, void 0, !0, {}, this)
                  ]
                }, h.holdId, !0, {}, this);
              })
            }, void 0, !1, {}, this)
          ]
        }, void 0, !0, {}, this)
      }, void 0, !1, {}, this)
    ]
  }, void 0, !0, {}, this);
};
"""

# Mount __BistroClosedShiftAdminPanel__ definition right before App component (`function App` or `const App` — let's inject right before `const zQ=` or right before `const Ske=`? Better: inject right before `const zQ=({workShifts:` where `S`, `e`, `kt`, `wr` are already in scope!)
ZQ_ANCHOR = 'const zQ=({workShifts:t=[],sales:a=[],expenses:r=[],'
code = replace_exact(code, ZQ_ANCHOR, ADMIN_UI_COMPONENT_JS + "\n" + ZQ_ANCHOR, "define_admin_panel_component")

# Mount inside App.tsx right before the Reconciliación Offline banner
NEW_APP_BANNER_PREFIX = (
    'e.jsxDEV(__BistroClosedShiftAdminPanel__,{'
    'currentUser:l,branches:N,currency:q,'
    'onRemoveSale:sid=>{bt(prev=>{const next=(prev||[]).filter(x=>x&&String(x.id)!==String(sid));try{const raw=JSON.stringify(next);localStorage.setItem("bistro_detailed_sales",raw),localStorage.setItem("cache_sales",raw),typeof Zn<"u"&&Zn.guardarCache("sales",next)}catch{}return next})},'
    'onApproveSale:sl=>{sl&&sl.id&&bt(prev=>{const idx=(prev||[]).findIndex(x=>x&&String(x.id)===String(sl.id));const next=idx>=0?prev.map((x,i)=>i===idx?sl:x):[sl,...(prev||[])];try{const raw=JSON.stringify(next);localStorage.setItem("bistro_detailed_sales",raw),localStorage.setItem("cache_sales",raw),typeof Zn<"u"&&Zn.guardarCache("sales",next)}catch{}return next})}'
    '},void 0,!1,{},this),'
)
code = replace_exact(code, OLD_APP_BANNER_ANCHOR, NEW_APP_BANNER_PREFIX + OLD_APP_BANNER_ANCHOR, "mount_admin_panel_in_app")

# ---------------------------------------------------------------------------
# 9. OperationsDailyLogView (Libro Diario): load & display Closed-Shift Admin
#    decisions (cancelled without ops / approved) inside Tt & qt badge
# ---------------------------------------------------------------------------
OLD_ODLV_STATE = 'const[g,k]=S.useState(()=>{try{return JSON.parse(localStorage.getItem("bistro_profiles_cache")||localStorage.getItem("bistro_users_list")||"[]")}catch{return[]}}),[C,D]=S.useState(()=>{try{const We=Zn.obtenerCache("stock_movements");return Array.isArray(We)?We:[]}catch{return[]}}),[$,I]=S.useState(()=>{try{const We=localStorage.getItem("bistro_ipv_sheets");return We?JSON.parse(We):[]}catch{return[]}});'
NEW_ODLV_STATE = (
    OLD_ODLV_STATE +
    'const[_csLogEntries,_setCsLogEntries]=S.useState(()=>{try{return window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__?window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.getDailyLogEntries():[]}catch{return[]}});'
    'S.useEffect(()=>{const _upd=()=>{try{window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__&&_setCsLogEntries(window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.getDailyLogEntries())}catch{}};window.addEventListener("bistro_daily_log_updated",_upd);window.addEventListener("bistro_audit_log_updated",_upd);if(window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__&&typeof wr=="function"){window.__BISTRO_CLOSED_SHIFT_HOLD_MANAGER__.fetchPendingHolds(wr(),"biz-main").then(_upd).catch(()=>{})}return()=>{window.removeEventListener("bistro_daily_log_updated",_upd);window.removeEventListener("bistro_audit_log_updated",_upd)}},[]);'
)
code = replace_exact(code, OLD_ODLV_STATE, NEW_ODLV_STATE, "odlv_closed_shift_log_state")

# Push _csLogEntries into We right before We.sort(...) in Tt = S.useMemo
OLD_ODLV_SORT = 'status:"Registrado",isCancelled:!1,rawObject:ae})}),We.sort((ae,ve)=>{'
NEW_ODLV_SORT = (
    'status:"Registrado",isCancelled:!1,rawObject:ae})}),'
    '(_csLogEntries||[]).forEach(ae=>{if(!ae)return;const _isCan=ae.event_type==="CLOSED_SHIFT_SALE_CANCELLED";const ve=it(ae,ae.date?nt(ae.date):"",{preferFields:["createdAt"]});const ke=u.find(ht=>ht.id===ae.branchId)?.name||ae.branchName||"Sucursal Principal";We.push({id:`op-cs-${ae.id}`,type:"closed_shift_sale",sortMs:ve.ms,timestamp:ve.timestamp,date:ve.date,time:ve.time,referenceNumber:ae.saleNumber||`TUR-CER-${String(ae.saleId||ae.id||"").slice(-4).toUpperCase()}`,branchId:ae.branchId,branchName:ke,shiftId:ae.shiftId||void 0,shiftName:`Turno Cerrado (${ae.shiftType||"Turno"} · ${ae.shiftId||"N/A"})`,userId:ae.adminName||"admin",userName:L(ae.adminName||"Administrador"),title:_isCan?`Venta Cancelada en Turno Cerrado (Sin Operaciones) • ${ae.saleNumber||""}`:`Venta Autorizada en Turno Cerrado • ${ae.saleNumber||""}`,description:ae.summary||(`Dependiente: ${ae.cashierName||"N/A"} • Turno cerrado por: ${ae.closedByName||"Admin"} • Productos: ${ae.itemsSummary||"N/A"}`),categoryOrReason:_isCan?"Eliminada sin operaciones (Turno cerrado)":"Autorizada por Admin (Turno cerrado)",monetaryAmount:Number(ae.totalAmount||0),monetaryType:_isCan?"neutral":"inflow",paymentMethod:ae.paymentMethod||"Efectivo",itemsSummary:ae.itemsSummary||"",itemsCount:Number(ae.itemsCount||0),status:_isCan?"Cancelada / Eliminada (Sin ops.)":"Autorizada por Admin",isCancelled:_isCan,rawObject:ae})}),'
    'We.sort((ae,ve)=>{'
)
code = replace_exact(code, OLD_ODLV_SORT, NEW_ODLV_SORT, "odlv_push_closed_shift_entries")

# Add _csLogEntries to Tt useMemo dependency array
OLD_ODLV_DEPS = '},[t,a,r,n,s,o,l,c,$,C,u,v,T]),ta=S.useMemo('
NEW_ODLV_DEPS = '},[t,a,r,n,s,o,l,c,$,C,u,v,T,_csLogEntries]),ta=S.useMemo('
code = replace_exact(code, OLD_ODLV_DEPS, NEW_ODLV_DEPS, "odlv_tt_deps")

# Add badge style for closed_shift_sale in qt switch
OLD_ODLV_SWITCH_DEF = 'case"waste_breakage":return{label:"Rotura / Merma",color:"bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300 border-rose-300 dark:border-rose-800",icon:e.jsxDEV(ls,{className:"w-3.5 h-3.5 text-rose-600 dark:text-rose-400"},void 0,!1,{fileName:"/app/applet/src/components/OperationsDailyLogView.tsx",lineNumber:679,columnNumber:17},void 0)};default:'
NEW_ODLV_SWITCH_DEF = (
    'case"waste_breakage":return{label:"Rotura / Merma",color:"bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300 border-rose-300 dark:border-rose-800",icon:e.jsxDEV(ls,{className:"w-3.5 h-3.5 text-rose-600 dark:text-rose-400"},void 0,!1,{fileName:"/app/applet/src/components/OperationsDailyLogView.tsx",lineNumber:679,columnNumber:17},void 0)};'
    'case"closed_shift_sale":return{label:"Turno Cerrado (Admin)",color:"bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300 border-rose-400 dark:border-rose-700",icon:e.jsxDEV(ls,{className:"w-3.5 h-3.5 text-rose-600 dark:text-rose-400"},void 0,!1,{},void 0)};'
    'default:'
)
code = replace_exact(code, OLD_ODLV_SWITCH_DEF, NEW_ODLV_SWITCH_DEF, "odlv_closed_shift_badge")

with open(TARGET, "w", encoding="utf-8") as f:
    f.write(code)

print(f"SUCCESS: Patched {TARGET} ({orig_len} -> {len(code)} bytes, +{len(code)-orig_len} bytes)")
