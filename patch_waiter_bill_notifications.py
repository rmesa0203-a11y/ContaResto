#!/usr/bin/env python3
"""
Implements real-time 'Pedir la cuenta' (waiter_shift_notifications + kitchen_orders backup)
detection, audio/haptic/background alerts, active-shift waiter filtering,
persistent alert banner with 'Ir a cobrar' & 'Atendida', 'Pidió la cuenta' table card badge,
auto-paid cleanup on checkout, and resilient 15s fallback polling + channel cleanup.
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
# 1. Core Engine: window.__BISTRO_WAITER_BILL_NOTIFS__
#    Inject right before ,window.__BISTRO_CSV_CELL__=function(p){
# ---------------------------------------------------------------------------
ANCHOR_ENGINE = ',window.__BISTRO_CSV_CELL__=function(p){'

WAITER_BILL_ENGINE_JS = r""",(function(){
  if (typeof window === "undefined") return;
  if (window.__BISTRO_WAITER_BILL_NOTIFS_INSTALLED__) return;
  window.__BISTRO_WAITER_BILL_NOTIFS_INSTALLED__ = true;

  var TENANT_ID = "biz-main";
  var _alertedKeys = new Set();
  var _pendingList = [];      // status === 'pending' (shown in banner/toast)
  var _activeTableMap = new Map(); // status === 'pending' | 'acknowledged' (shown on table cards)
  var _listeners = new Set();

  function _normStr(v) {
    return String(v || "").trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  }
  function _normTable(v) {
    var s = _normStr(v);
    if (!s) return "";
    // Normalize "Mesa 4", "mesa-4", "mesa #4", "4" -> "4" (keep full text if non-numeric e.g. "barra 1")
    var m = s.match(/^(?:mesa|table|tbl)[\s#\-_]*(\d+[a-z]?)$/i);
    if (m) return "mesa:" + m[1];
    if (/^\d+[a-z]?$/i.test(s)) return "mesa:" + s;
    return s.replace(/\s+/g, " ");
  }
  function _tableVariants(v) {
    var raw = String(v || "").trim();
    if (!raw) return [];
    var out = new Set([raw]);
    var m = raw.match(/^(?:mesa|table|tbl)[\s#\-_]*(\d+[a-z]?)$/i);
    if (m) {
      out.add(m[1]);
      out.add("Mesa " + m[1]);
      out.add("mesa " + m[1]);
      out.add("MESA " + m[1]);
    } else if (/^\d+[a-z]?$/i.test(raw)) {
      out.add("Mesa " + raw);
      out.add("mesa " + raw);
    }
    return Array.from(out);
  }
  function _getClient(explicitClient) {
    if (explicitClient) return explicitClient;
    if (window.__BISTRO_SUPABASE_CLIENT__) return window.__BISTRO_SUPABASE_CLIENT__;
    return null;
  }
  function _emitChange() {
    var snap = _pendingList.slice();
    _listeners.forEach(function(fn) { try { fn(snap); } catch {} });
    try {
      window.dispatchEvent(new CustomEvent("bistro_waiter_bill_notifs_updated", {
        detail: { pendingCount: snap.length, items: snap }
      }));
    } catch {}
  }

  function _normalizeRow(row) {
    if (!row || typeof row !== "object") return null;
    var id = String(row.id || "").trim();
    if (!id) return null;
    return {
      id: id,
      tenant_id: String(row.tenant_id || TENANT_ID),
      branch_id: String(row.branch_id || row.branchId || ""),
      branch_name: String(row.branch_name || row.branchName || ""),
      table_number: String(row.table_number || row.tableNumber || "Mesa"),
      tab_id: row.tab_id || row.tabId || null,
      tab_number: row.tab_number || row.tabNumber || null,
      customer_name: String(row.customer_name || row.customerName || "").trim(),
      shift_id: row.shift_id || row.shiftId || null,
      waiter_id: row.waiter_id || row.waiterId || null,
      waiter_name: String(row.waiter_name || row.waiterName || "").trim(),
      notification_type: String(row.notification_type || "bill_requested"),
      total_amount: Number(row.total_amount ?? row.totalAmount ?? 0) || 0,
      message: String(row.message || "").trim(),
      status: String(row.status || "pending").toLowerCase(),
      acknowledged_by: row.acknowledged_by || null,
      acknowledged_at: row.acknowledged_at || null,
      created_at: row.created_at || row.updated_at || new Date().toISOString(),
      updated_at: row.updated_at || row.created_at || new Date().toISOString(),
      _source: row._source || "waiter_shift_notifications"
    };
  }

  function _fromKitchenOrderBackup(koRow) {
    if (!koRow || typeof koRow !== "object") return null;
    var raw = koRow.raw_data || koRow.data || {};
    if (typeof raw === "string") { try { raw = JSON.parse(raw); } catch { raw = {}; } }
    if (!raw || typeof raw !== "object") raw = {};
    var isPaid = Boolean(koRow.is_paid || raw.isPaid || raw.paymentStatus === "paid" || raw.payment_status === "paid" || String(koRow.status || raw.status || "").toLowerCase() === "cancelada");
    if (isPaid) return null;
    var isBill = Boolean(raw.billRequested || raw.bill_requested || raw.lastAction?.type === "bill_requested");
    if (!isBill) return null;
    var br = String(koRow.branch_id || raw.branchId || raw.branch_id || "");
    var tbl = String(raw.lastAction?.tableNumber || raw.tableNumber || koRow.table_number || "Mesa");
    var tid = raw.tabId || raw.tab_id || raw.qrSessionId || koRow.id || null;
    var total = Number(raw.billRequestedTotal ?? raw.totalAmount ?? koRow.total_amount ?? 0) || 0;
    var at = raw.billRequestedAt || raw.lastAction?.at || koRow.updated_at || new Date().toISOString();
    return _normalizeRow({
      id: "ko-bill-" + String(koRow.id || (br + "-" + _normTable(tbl))),
      tenant_id: String(koRow.tenant_id || raw.tenant_id || TENANT_ID),
      branch_id: br,
      branch_name: String(raw.branchName || ""),
      table_number: tbl,
      tab_id: tid,
      tab_number: raw.tabNumber || raw.orderNumber || koRow.order_number || null,
      customer_name: String(raw.customerName || raw.customer_name || ""),
      shift_id: raw.shiftId || raw.shift_id || null,
      waiter_id: raw.waiterId || raw.waiter_id || null,
      waiter_name: String(raw.waiterName || ""),
      notification_type: "bill_requested",
      total_amount: total,
      message: "Cliente solicitó la cuenta desde Carta Menú QR",
      status: "pending",
      created_at: at,
      updated_at: at,
      _source: "kitchen_orders_backup"
    });
  }

  function _shouldShowForContext(notif, ctx) {
    if (!notif) return false;
    if (notif.notification_type && notif.notification_type !== "bill_requested") return false;
    if (notif.tenant_id && notif.tenant_id !== TENANT_ID) return false;
    var branchId = ctx && ctx.activeBranchId ? String(ctx.activeBranchId) : "";
    if (branchId && branchId !== "all" && notif.branch_id && String(notif.branch_id) !== branchId) {
      return false;
    }
    var activeShift = ctx && ctx.activeShift ? ctx.activeShift : null;
    var user = ctx && ctx.currentUser ? ctx.currentUser : null;

    // If neither shift_id nor waiter_id specified, always show to active shift waiter/cashier of branch
    if (!notif.shift_id && !notif.waiter_id) return true;

    // Priority match by shift_id
    if (notif.shift_id && activeShift && String(notif.shift_id) === String(activeShift.id)) {
      return true;
    }

    // Match by waiter_id or waiter_name against active user or active shift cashier
    var userIds = [user?.id, user?.supabaseUid, activeShift?.cashierId, activeShift?.userId, activeShift?.openedBy]
      .filter(Boolean).map(String);
    if (notif.waiter_id && userIds.includes(String(notif.waiter_id))) {
      return true;
    }
    var userNames = [user?.name, user?.full_name, activeShift?.cashierName, activeShift?.openedByName]
      .filter(Boolean).map(_normStr);
    if (notif.waiter_name && userNames.includes(_normStr(notif.waiter_name))) {
      return true;
    }

    // Fallback: if current user is the branch's active shift cashier/manager or admin, still show if no other shift matches
    var isAdmin = window.__BISTRO_IS_ADMIN_USER__
      ? window.__BISTRO_IS_ADMIN_USER__(user)
      : (String(user?.role || "").toLowerCase() === "admin" || String(user?.roleTitle || "").toLowerCase().includes("admin"));
    if (isAdmin) return true;

    // If the active shift is owned by currentUser and shift_id wasn't matched (e.g. QR sent stale shift_id), allow if waiter_id is null
    if (!notif.waiter_id && activeShift && user) {
      var uIdsOnly = [user.id, user.supabaseUid].filter(Boolean).map(String);
      if (uIdsOnly.includes(String(activeShift.cashierId || "")) || uIdsOnly.includes(String(activeShift.userId || "")) || uIdsOnly.includes(String(activeShift.openedBy || "")) || _normStr(activeShift.cashierName) === _normStr(user.name)) {
        return true;
      }
    }

    return false;
  }

  function _playBillRequestSound() {
    try {
      var AC = typeof window !== "undefined" && (window.AudioContext || window.webkitAudioContext);
      if (!AC) return false;
      var ctx = window.__BISTRO_AUDIO_CTX__ || new AC();
      window.__BISTRO_AUDIO_CTX__ = ctx;
      if (ctx.state === "suspended") ctx.resume().catch(function(){});
      var t0 = ctx.currentTime + 0.02;
      // Distinct crisp restaurant service-bell double chime (E6 -> B5 -> E6 -> G#6)
      var tones = [
        { f: 1318.51, d: 0.00, len: 0.22, g: 0.28 },
        { f: 987.77,  d: 0.14, len: 0.20, g: 0.22 },
        { f: 1318.51, d: 0.34, len: 0.24, g: 0.28 },
        { f: 1661.22, d: 0.50, len: 0.38, g: 0.30 }
      ];
      tones.forEach(function(n) {
        var osc = ctx.createOscillator();
        var gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(n.f, t0 + n.d);
        gain.gain.setValueAtTime(0.001, t0 + n.d);
        gain.gain.linearRampToValueAtTime(n.g, t0 + n.d + 0.015);
        gain.gain.exponentialRampToValueAtTime(0.001, t0 + n.d + n.len);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(t0 + n.d);
        osc.stop(t0 + n.d + n.len + 0.02);
      });
      return true;
    } catch { return false; }
  }

  function _triggerHapticAndBackgroundNotif(notif) {
    // 1. Haptic / Vibration (Capacitor Haptics plugin + Web Vibration API)
    try {
      if (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.Haptics) {
        var H = window.Capacitor.Plugins.Haptics;
        if (typeof H.vibrate === "function") H.vibrate({ duration: 400 }).catch(function(){});
        else if (typeof H.notification === "function") H.notification({ type: "WARNING" }).catch(function(){});
      }
    } catch {}
    try {
      if (typeof navigator !== "undefined" && typeof navigator.vibrate === "function") {
        navigator.vibrate([220, 90, 220, 90, 320]);
      }
    } catch {}

    // 2. Local notification when app is in background (or Capacitor LocalNotifications)
    var title = "🧾 " + (notif.table_number || "Mesa") + " pidió la cuenta";
    var body = (notif.customer_name ? (notif.customer_name + " • ") : "") + "Total est.: " + Number(notif.total_amount || 0).toFixed(2) + " CUP";
    try {
      if (window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.LocalNotifications) {
        var LN = window.Capacitor.Plugins.LocalNotifications;
        var nid = Math.abs(String(notif.id).split("").reduce(function(a, c) { return ((a << 5) - a + c.charCodeAt(0)) | 0; }, 0)) % 2147483000 || Math.floor(Math.random() * 99999);
        LN.schedule({
          notifications: [{
            id: nid,
            title: title,
            body: body,
            schedule: { at: new Date(Date.now() + 150) },
            extra: { notifId: notif.id, tableNumber: notif.table_number, branchId: notif.branch_id, tabId: notif.tab_id }
          }]
        }).catch(function(){});
      }
    } catch {}
    try {
      if (typeof document !== "undefined" && document.hidden && typeof Notification !== "undefined" && Notification.permission === "granted") {
        new Notification(title, { body: body, tag: "bistro-bill-" + notif.id, requireInteraction: true });
      }
    } catch {}
  }

  function _dedupeKey(notif) {
    return String(notif.id || "") + "|" + String(notif.branch_id || "") + "|" + _normTable(notif.table_number);
  }

  function _triggerAlertOnce(notif) {
    if (!notif) return;
    var idKey = "id:" + String(notif.id);
    var tblKey = "tbl:" + String(notif.branch_id || "") + ":" + _normTable(notif.table_number);
    if (_alertedKeys.has(idKey)) return;
    // Prevent kitchen_orders backup from double-alerting a table already alerted by waiter_shift_notifications
    if (notif._source === "kitchen_orders_backup" && _alertedKeys.has(tblKey)) return;
    _alertedKeys.add(idKey);
    _alertedKeys.add(tblKey);
    _playBillRequestSound();
    _triggerHapticAndBackgroundNotif(notif);
  }

  function _rebuildLists(rawMap, ctx, alertNew) {
    var byTablePrimary = new Set();
    rawMap.forEach(function(n) {
      if (n && n._source !== "kitchen_orders_backup" && (n.status === "pending" || n.status === "acknowledged")) {
        byTablePrimary.add(String(n.branch_id || "") + "|" + _normTable(n.table_number));
      }
    });

    var nextPending = [];
    var nextActiveTable = new Map();

    rawMap.forEach(function(n) {
      if (!n) return;
      if (n.status === "paid" || n.status === "cancelled" || n.status === "closed") return;
      var tSig = String(n.branch_id || "") + "|" + _normTable(n.table_number);
      // Drop kitchen_orders backup duplicate if primary waiter_shift_notifications row exists for same table
      if (n._source === "kitchen_orders_backup" && byTablePrimary.has(tSig)) return;
      if (!_shouldShowForContext(n, ctx)) return;

      nextActiveTable.set(tSig, n);
      if (n.tab_id) nextActiveTable.set("tab:" + String(n.tab_id), n);

      if (n.status === "pending") {
        nextPending.push(n);
        if (alertNew) _triggerAlertOnce(n);
      }
    });

    nextPending.sort(function(a, b) {
      return String(b.created_at || "").localeCompare(String(a.created_at || ""));
    });

    _pendingList = nextPending;
    _activeTableMap = nextActiveTable;
    _emitChange();
    return nextPending;
  }

  var _storeMap = new Map(); // id -> normalized notification

  window.__BISTRO_WAITER_BILL_NOTIFS__ = {
    normTable: _normTable,
    getPending: function() { return _pendingList.slice(); },
    hasActiveForTab: function(branchId, tab) {
      if (!tab) return false;
      var br = String(branchId || tab.branchId || "");
      if (tab.qrSessionId && _activeTableMap.has("tab:" + String(tab.qrSessionId))) return true;
      if (tab.id && _activeTableMap.has("tab:" + String(tab.id))) return true;
      var tSig = br + "|" + _normTable(tab.tableNumber || tab.table_number || "");
      if (_activeTableMap.has(tSig)) return true;
      return false;
    },
    getActiveForTab: function(branchId, tab) {
      if (!tab) return null;
      var br = String(branchId || tab.branchId || "");
      if (tab.qrSessionId && _activeTableMap.has("tab:" + String(tab.qrSessionId))) return _activeTableMap.get("tab:" + String(tab.qrSessionId));
      if (tab.id && _activeTableMap.has("tab:" + String(tab.id))) return _activeTableMap.get("tab:" + String(tab.id));
      var tSig = br + "|" + _normTable(tab.tableNumber || tab.table_number || "");
      return _activeTableMap.get(tSig) || null;
    },
    subscribeListeners: function(fn) {
      _listeners.add(fn);
      return function() { _listeners.delete(fn); };
    },
    _resetForTest: function() {
      _alertedKeys.clear();
      _storeMap.clear();
      _pendingList = [];
      _activeTableMap.clear();
    },

    fetchPending: async function(client, ctx, opts) {
      var c = _getClient(client);
      var branchId = ctx && ctx.activeBranchId ? String(ctx.activeBranchId) : "";
      if (!c || !branchId || branchId === "all") return _pendingList.slice();
      if (typeof navigator !== "undefined" && navigator.onLine === false) return _pendingList.slice();

      var alertNew = Boolean(opts && opts.alertNew);
      var freshPrimaryIds = new Set();

      // 1. Primary table: public.waiter_shift_notifications (pending + acknowledged for card badges)
      try {
        var q = c.from("waiter_shift_notifications")
          .select("*")
          .eq("tenant_id", TENANT_ID)
          .eq("branch_id", branchId)
          .in("status", ["pending", "acknowledged"])
          .order("created_at", { ascending: false })
          .limit(50);
        var res = await q;
        if (res && res.error && typeof window.__BISTRO_GET_SB_ANON__ === "function") {
          try {
            res = await window.__BISTRO_GET_SB_ANON__()
              .from("waiter_shift_notifications")
              .select("*")
              .eq("tenant_id", TENANT_ID)
              .eq("branch_id", branchId)
              .in("status", ["pending", "acknowledged"])
              .order("created_at", { ascending: false })
              .limit(50);
          } catch {}
        }
        if (res && !res.error && Array.isArray(res.data)) {
          // Prune stale primary rows for this branch that are no longer pending/acknowledged in DB
          Array.from(_storeMap.keys()).forEach(function(k) {
            var item = _storeMap.get(k);
            if (item && item._source === "waiter_shift_notifications" && String(item.branch_id) === branchId) {
              _storeMap.delete(k);
            }
          });
          res.data.forEach(function(r) {
            var norm = _normalizeRow(r);
            if (norm) {
              freshPrimaryIds.add(norm.id);
              _storeMap.set(norm.id, norm);
            }
          });
        }
      } catch (e) {
        console.warn("[WaiterBillNotifs] Notice fetching waiter_shift_notifications:", e?.message || e);
      }

      // 2. Backup table: public.kitchen_orders where raw_data.billRequested === true
      try {
        var kRes = await c.from("kitchen_orders")
          .select("id,tenant_id,branch_id,table_number,order_number,status,total_amount,raw_data,updated_at")
          .eq("branch_id", branchId)
          .order("updated_at", { ascending: false })
          .limit(40);
        if (kRes && kRes.error && typeof window.__BISTRO_GET_SB_ANON__ === "function") {
          try {
            kRes = await window.__BISTRO_GET_SB_ANON__()
              .from("kitchen_orders")
              .select("id,tenant_id,branch_id,table_number,order_number,status,total_amount,raw_data,updated_at")
              .eq("branch_id", branchId)
              .order("updated_at", { ascending: false })
              .limit(40);
          } catch {}
        }
        if (kRes && !kRes.error && Array.isArray(kRes.data)) {
          // Prune stale kitchen_orders backups for this branch
          Array.from(_storeMap.keys()).forEach(function(k) {
            var item = _storeMap.get(k);
            if (item && item._source === "kitchen_orders_backup" && String(item.branch_id) === branchId) {
              _storeMap.delete(k);
            }
          });
          kRes.data.forEach(function(ko) {
            var bk = _fromKitchenOrderBackup(ko);
            if (bk) {
              // Respect if already locally acknowledged during this session
              var prevAck = window.__BISTRO_ACKED_KO_BILLS__ && window.__BISTRO_ACKED_KO_BILLS__.has(bk.id);
              if (prevAck) bk.status = "acknowledged";
              _storeMap.set(bk.id, bk);
            }
          });
        }
      } catch {}

      return _rebuildLists(_storeMap, ctx, alertNew);
    },

    handleRealtimeEvent: function(sourceTable, eventType, newRow, ctx) {
      if (sourceTable === "waiter_shift_notifications") {
        var norm = _normalizeRow(newRow);
        if (!norm) return;
        if (norm.status === "paid" || norm.status === "cancelled" || norm.status === "closed") {
          _storeMap.delete(norm.id);
          // Clear table alert lock so a future customer at the same table can alert again!
          _alertedKeys.delete("tbl:" + String(norm.branch_id || "") + ":" + _normTable(norm.table_number));
        } else {
          _storeMap.set(norm.id, norm);
        }
        _rebuildLists(_storeMap, ctx, eventType === "INSERT" && norm.status === "pending");
      } else if (sourceTable === "kitchen_orders") {
        var bk = _fromKitchenOrderBackup(newRow);
        var koKey = "ko-bill-" + String(newRow?.id || "");
        if (!bk) {
          if (_storeMap.has(koKey)) {
            var old = _storeMap.get(koKey);
            _storeMap.delete(koKey);
            if (old) _alertedKeys.delete("tbl:" + String(old.branch_id || "") + ":" + _normTable(old.table_number));
            _rebuildLists(_storeMap, ctx, false);
          }
          return;
        }
        var wasPresent = _storeMap.has(bk.id);
        var prevAck = window.__BISTRO_ACKED_KO_BILLS__ && window.__BISTRO_ACKED_KO_BILLS__.has(bk.id);
        if (prevAck) bk.status = "acknowledged";
        _storeMap.set(bk.id, bk);
        _rebuildLists(_storeMap, ctx, !wasPresent && bk.status === "pending");
      }
    },

    startSession: function(client, ctx) {
      var c = _getClient(client);
      var branchId = ctx && ctx.activeBranchId ? String(ctx.activeBranchId) : "";
      if (!c || !branchId || branchId === "all") return function() {};

      // Initial load (alert pending items that haven't been alerted yet)
      this.fetchPending(c, ctx, { alertNew: true }).catch(function(){});

      // Request Web Notification permission gently when shift is active
      try {
        if (typeof Notification !== "undefined" && Notification.permission === "default" && !window.__BISTRO_NOTIF_PERM_ASKED__) {
          window.__BISTRO_NOTIF_PERM_ASKED__ = true;
        }
      } catch {}

      var channel = null;
      try {
        if (typeof c.channel === "function") {
          var chName = "bistro-waiter-bill-" + branchId + "-" + Date.now();
          channel = c.channel(chName)
            .on("postgres_changes", {
              event: "INSERT",
              schema: "public",
              table: "waiter_shift_notifications",
              filter: "branch_id=eq." + branchId
            }, function(payload) {
              if (payload && payload.new) {
                window.__BISTRO_WAITER_BILL_NOTIFS__.handleRealtimeEvent("waiter_shift_notifications", "INSERT", payload.new, ctx);
              }
            })
            .on("postgres_changes", {
              event: "UPDATE",
              schema: "public",
              table: "waiter_shift_notifications",
              filter: "branch_id=eq." + branchId
            }, function(payload) {
              if (payload && payload.new) {
                window.__BISTRO_WAITER_BILL_NOTIFS__.handleRealtimeEvent("waiter_shift_notifications", "UPDATE", payload.new, ctx);
              }
            })
            .on("postgres_changes", {
              event: "UPDATE",
              schema: "public",
              table: "kitchen_orders",
              filter: "branch_id=eq." + branchId
            }, function(payload) {
              if (payload && payload.new) {
                window.__BISTRO_WAITER_BILL_NOTIFS__.handleRealtimeEvent("kitchen_orders", "UPDATE", payload.new, ctx);
              }
            })
            .subscribe();
        }
      } catch (e) {
        console.warn("[WaiterBillNotifs] Realtime subscribe notice:", e?.message || e);
      }

      // 15-second resilient fallback polling while shift is open
      var pollTimer = setInterval(function() {
        window.__BISTRO_WAITER_BILL_NOTIFS__.fetchPending(c, ctx, { alertNew: true }).catch(function(){});
      }, 15000);

      var onFocus = function() {
        window.__BISTRO_WAITER_BILL_NOTIFS__.fetchPending(c, ctx, { alertNew: true }).catch(function(){});
      };
      window.addEventListener("focus", onFocus);

      return function cleanup() {
        clearInterval(pollTimer);
        window.removeEventListener("focus", onFocus);
        if (channel && c && typeof c.removeChannel === "function") {
          try { c.removeChannel(channel); } catch {}
        }
      };
    },

    acknowledge: async function(notif, waiterName, client, ctx) {
      if (!notif || !notif.id) return { ok: false };
      var nowIso = new Date().toISOString();
      var actor = String(waiterName || "Dependiente");

      // Optimistic local state update
      var existing = _storeMap.get(notif.id) || notif;
      var updated = Object.assign({}, existing, {
        status: "acknowledged",
        acknowledged_by: actor,
        acknowledged_at: nowIso,
        updated_at: nowIso
      });
      _storeMap.set(notif.id, updated);
      if (notif._source === "kitchen_orders_backup") {
        window.__BISTRO_ACKED_KO_BILLS__ = window.__BISTRO_ACKED_KO_BILLS__ || new Set();
        window.__BISTRO_ACKED_KO_BILLS__.add(notif.id);
      }
      _rebuildLists(_storeMap, ctx || { activeBranchId: notif.branch_id }, false);

      // Persist to Supabase public.waiter_shift_notifications (only for primary rows)
      var c = _getClient(client);
      if (c && notif._source !== "kitchen_orders_backup" && (typeof navigator === "undefined" || navigator.onLine !== false)) {
        try {
          var res = await c.from("waiter_shift_notifications")
            .update({
              status: "acknowledged",
              acknowledged_by: actor,
              acknowledged_at: nowIso,
              updated_at: nowIso
            })
            .eq("id", String(notif.id));
          if (res && res.error && typeof window.__BISTRO_GET_SB_ANON__ === "function") {
            await window.__BISTRO_GET_SB_ANON__()
              .from("waiter_shift_notifications")
              .update({
                status: "acknowledged",
                acknowledged_by: actor,
                acknowledged_at: nowIso,
                updated_at: nowIso
              })
              .eq("id", String(notif.id));
          }
        } catch (e) {
          console.warn("[WaiterBillNotifs] Notice updating acknowledged:", e?.message || e);
        }
      }
      return { ok: true, notif: updated };
    },

    markTablePaid: async function(params) {
      var p = params || {};
      var branchId = String(p.branchId || "");
      var tableNumber = String(p.tableNumber || "").trim();
      var tabId = p.tabId ? String(p.tabId) : null;
      var tabNumber = p.tabNumber ? String(p.tabNumber) : null;
      var normTbl = _normTable(tableNumber);
      var nowIso = new Date().toISOString();

      // 1. Immediately clear matching items in local memory & allow future alerts for same table
      Array.from(_storeMap.entries()).forEach(function(pair) {
        var k = pair[0], item = pair[1];
        if (!item) return;
        var sameBr = !branchId || !item.branch_id || String(item.branch_id) === branchId;
        var matchTab = Boolean(tabId && item.tab_id && String(item.tab_id) === tabId);
        var matchNum = Boolean(tabNumber && item.tab_number && String(item.tab_number) === tabNumber);
        var matchTbl = Boolean(normTbl && _normTable(item.table_number) === normTbl);
        if (sameBr && (matchTab || matchNum || matchTbl)) {
          _storeMap.delete(k);
          _alertedKeys.delete("id:" + String(item.id));
          _alertedKeys.delete("tbl:" + String(item.branch_id || "") + ":" + _normTable(item.table_number));
        }
      });
      _rebuildLists(_storeMap, { activeBranchId: branchId }, false);

      // 2. Update all pending/acknowledged rows in Supabase public.waiter_shift_notifications -> 'paid'
      var c = _getClient(p.client);
      if (!c || !branchId || (typeof navigator !== "undefined" && navigator.onLine === false)) return { ok: true };

      var patch = { status: "paid", updated_at: nowIso };
      var runUpdate = async function(sbClient) {
        var didAny = false;
        if (tabId) {
          var r1 = await sbClient.from("waiter_shift_notifications")
            .update(patch)
            .eq("tenant_id", TENANT_ID)
            .eq("branch_id", branchId)
            .eq("tab_id", tabId)
            .in("status", ["pending", "acknowledged"]);
          if (!r1 || !r1.error) didAny = true;
          else return r1.error;
        }
        var variants = _tableVariants(tableNumber);
        if (variants.length > 0) {
          var r2 = await sbClient.from("waiter_shift_notifications")
            .update(patch)
            .eq("tenant_id", TENANT_ID)
            .eq("branch_id", branchId)
            .in("table_number", variants)
            .in("status", ["pending", "acknowledged"]);
          if (!r2 || !r2.error) didAny = true;
          else return r2.error;
        }
        return didAny ? null : null;
      };

      try {
        var err = await runUpdate(c);
        if (err && typeof window.__BISTRO_GET_SB_ANON__ === "function") {
          await runUpdate(window.__BISTRO_GET_SB_ANON__());
        }
      } catch (e) {
        console.warn("[WaiterBillNotifs] Notice marking table paid:", e?.message || e);
      }
      return { ok: true };
    }
  };
})()"""

code = replace_exact(
    code,
    ANCHOR_ENGINE,
    WAITER_BILL_ENGINE_JS + ANCHOR_ENGINE,
    "inject_waiter_bill_notifs_engine"
)

# ---------------------------------------------------------------------------
# 2. Persistent Visual Alert UI Component: __BistroWaiterBillAlertUI__
#    Define right before const zQ=({workShifts:
# ---------------------------------------------------------------------------
ZQ_ANCHOR = 'const zQ=({workShifts:t=[],sales:a=[],expenses:r=[],'

WAITER_BILL_UI_JS = r"""
const __BistroWaiterBillAlertUI__ = ({ currentUser, workShifts = [], branches = [], settings = {}, currency, onNavigateToPos }) => {
  const [notifs, setNotifs] = S.useState(() => window.__BISTRO_WAITER_BILL_NOTIFS__ ? window.__BISTRO_WAITER_BILL_NOTIFS__.getPending() : []);
  const [busyId, setBusyId] = S.useState(null);

  // Resolve active branch and active open shift for this user/branch
  const { activeBranchId, activeShift } = S.useMemo(() => {
    const openShifts = (Array.isArray(workShifts) ? workShifts : []).filter(s => s && s.status === "open");
    const uIds = [currentUser?.id, currentUser?.supabaseUid].filter(Boolean).map(String);
    const uName = String(currentUser?.name || currentUser?.full_name || "").trim().toLowerCase();

    const userOpenShift = openShifts.find(s =>
      uIds.includes(String(s.cashierId || "")) ||
      uIds.includes(String(s.userId || "")) ||
      uIds.includes(String(s.openedBy || "")) ||
      (uName && String(s.cashierName || "").trim().toLowerCase() === uName)
    ) || null;

    let brId = "";
    try {
      const saved = localStorage.getItem("bistro_selected_branch_id") || localStorage.getItem("selected_branch_id") || localStorage.getItem("bistro_active_branch_id");
      if (saved && saved !== "all") brId = saved;
    } catch {}
    if (!brId && userOpenShift?.branchId) brId = String(userOpenShift.branchId);
    if (!brId && settings?.activeBranchId && settings.activeBranchId !== "all") brId = String(settings.activeBranchId);
    if (!brId && currentUser?.assignedBranchId && currentUser.assignedBranchId !== "all") brId = String(currentUser.assignedBranchId);
    if (!brId && Array.isArray(branches) && branches.length > 0) brId = String(branches[0].id || "");

    const branchOpenShift = (userOpenShift && String(userOpenShift.branchId) === brId)
      ? userOpenShift
      : (openShifts.find(s => String(s.branchId || "") === brId) || userOpenShift || null);

    return {
      activeBranchId: branchOpenShift?.branchId ? String(branchOpenShift.branchId) : brId,
      activeShift: branchOpenShift
    };
  }, [workShifts, branches, settings?.activeBranchId, currentUser?.id, currentUser?.supabaseUid, currentUser?.name, currentUser?.assignedBranchId]);

  // Subscribe to Supabase Realtime + 15s polling ONLY while an active shift is open
  S.useEffect(() => {
    if (!window.__BISTRO_WAITER_BILL_NOTIFS__) return;
    const unsubListeners = window.__BISTRO_WAITER_BILL_NOTIFS__.subscribeListeners(list => {
      setNotifs(Array.isArray(list) ? list : []);
    });
    if (!activeShift || !activeBranchId || activeBranchId === "all") {
      setNotifs([]);
      return () => { unsubListeners(); };
    }
    const client = typeof wr === "function" ? wr() : (window.__BISTRO_SUPABASE_CLIENT__ || null);
    const ctx = { activeBranchId, activeShift, currentUser };
    const stopSession = window.__BISTRO_WAITER_BILL_NOTIFS__.startSession(client, ctx);
    return () => {
      try { stopSession(); } catch {}
      try { unsubListeners(); } catch {}
    };
  }, [activeBranchId, activeShift?.id, activeShift?.status, currentUser?.id, currentUser?.name]);

  const fmtCup = val => {
    try { return typeof kt === "function" ? kt(Number(val || 0), currency) : (Number(val || 0).toFixed(2) + " CUP"); }
    catch { return Number(val || 0).toFixed(2) + " CUP"; }
  };

  const fmtHour = iso => {
    try {
      if (!iso) return "";
      const d = new Date(iso);
      if (isNaN(d.getTime())) return String(iso).slice(11, 16);
      return d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
    } catch { return ""; }
  };

  const handleAck = async notif => {
    if (!notif || busyId) return;
    setBusyId(notif.id);
    try {
      const client = typeof wr === "function" ? wr() : (window.__BISTRO_SUPABASE_CLIENT__ || null);
      const waiterName = currentUser?.name || activeShift?.cashierName || "Dependiente";
      await window.__BISTRO_WAITER_BILL_NOTIFS__.acknowledge(notif, waiterName, client, { activeBranchId, activeShift, currentUser });
    } finally {
      setBusyId(null);
    }
  };

  const handleGoToBill = async notif => {
    if (!notif || busyId) return;
    setBusyId(notif.id);
    try {
      const client = typeof wr === "function" ? wr() : (window.__BISTRO_SUPABASE_CLIENT__ || null);
      const waiterName = currentUser?.name || activeShift?.cashierName || "Dependiente";
      await window.__BISTRO_WAITER_BILL_NOTIFS__.acknowledge(notif, waiterName, client, { activeBranchId, activeShift, currentUser });
      const navPayload = {
        notifId: notif.id,
        branchId: notif.branch_id || activeBranchId,
        tableNumber: notif.table_number,
        tabId: notif.tab_id || null,
        tabNumber: notif.tab_number || null,
        customerName: notif.customer_name || "",
        ts: Date.now()
      };
      window.__BISTRO_PENDING_BILL_NAV__ = navPayload;
      if (typeof onNavigateToPos === "function") onNavigateToPos();
      setTimeout(() => {
        try { window.dispatchEvent(new CustomEvent("bistro_go_to_bill_table", { detail: navPayload })); } catch {}
      }, 60);
    } finally {
      setBusyId(null);
    }
  };

  if (!activeShift || !notifs || notifs.length === 0) return null;

  return e.jsxDEV("div", {
    style: {
      marginBottom: "16px",
      display: "flex",
      flexDirection: "column",
      gap: "10px"
    },
    children: notifs.map(notif => {
      const isBusy = busyId === notif.id;
      const reqTime = fmtHour(notif.created_at);
      return e.jsxDEV("div", {
        key: notif.id,
        style: {
          background: "linear-gradient(135deg, rgba(120,53,15,0.97), rgba(180,83,9,0.94))",
          border: "2px solid #fbbf24",
          borderRadius: "16px",
          padding: "14px 16px",
          color: "#ffffff",
          boxShadow: "0 10px 28px rgba(245,158,11,0.38)",
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "12px"
        },
        children: [
          e.jsxDEV("div", {
            style: { flex: "1 1 240px", minWidth: 0 },
            children: [
              e.jsxDEV("div", {
                style: { display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" },
                children: [
                  e.jsxDEV("span", {
                    style: {
                      background: "#fef3c7",
                      color: "#92400e",
                      fontWeight: 900,
                      fontSize: "11px",
                      padding: "2px 8px",
                      borderRadius: "8px",
                      letterSpacing: "0.04em",
                      textTransform: "uppercase"
                    },
                    children: "🧾 PIDIÓ LA CUENTA"
                  }, void 0, !1, {}, this),
                  e.jsxDEV("span", {
                    style: { fontWeight: 900, fontSize: "15px", color: "#fffbeb" },
                    children: notif.table_number || "Mesa"
                  }, void 0, !1, {}, this),
                  notif.customer_name && e.jsxDEV("span", {
                    style: { fontSize: "12px", fontWeight: 700, color: "#fde68a" },
                    children: "• " + notif.customer_name
                  }, void 0, !1, {}, this),
                  reqTime && e.jsxDEV("span", {
                    style: { fontSize: "11px", fontWeight: 700, color: "rgba(255,251,235,0.85)", background: "rgba(0,0,0,0.22)", padding: "2px 7px", borderRadius: "6px" },
                    children: "🕒 " + reqTime
                  }, void 0, !1, {}, this)
                ]
              }, void 0, !0, {}, this),
              e.jsxDEV("div", {
                style: { marginTop: "5px", fontSize: "12px", color: "#fef3c7", display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" },
                children: [
                  e.jsxDEV("span", {
                    style: { fontWeight: 900, fontSize: "14px", color: "#ffffff" },
                    children: "Total est.: " + fmtCup(notif.total_amount)
                  }, void 0, !1, {}, this),
                  notif.message && e.jsxDEV("span", {
                    style: { opacity: 0.9, fontSize: "11px" },
                    children: "· " + notif.message
                  }, void 0, !1, {}, this)
                ]
              }, void 0, !0, {}, this)
            ]
          }, void 0, !0, {}, this),
          e.jsxDEV("div", {
            style: { display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", shrink: 0 },
            children: [
              e.jsxDEV("button", {
                type: "button",
                disabled: !!busyId,
                onClick: () => handleGoToBill(notif),
                style: {
                  padding: "9px 15px",
                  borderRadius: "10px",
                  border: "none",
                  background: "#10b981",
                  color: "#ffffff",
                  fontWeight: 900,
                  fontSize: "12px",
                  cursor: busyId ? "not-allowed" : "pointer",
                  boxShadow: "0 4px 12px rgba(16,185,129,0.4)",
                  opacity: isBusy ? 0.7 : 1
                },
                children: isBusy ? "Abriendo..." : "💳 Ir a cobrar"
              }, void 0, !1, {}, this),
              e.jsxDEV("button", {
                type: "button",
                disabled: !!busyId,
                onClick: () => handleAck(notif),
                style: {
                  padding: "9px 14px",
                  borderRadius: "10px",
                  border: "1px solid rgba(254,243,199,0.55)",
                  background: "rgba(15,23,42,0.45)",
                  color: "#fffbeb",
                  fontWeight: 800,
                  fontSize: "12px",
                  cursor: busyId ? "not-allowed" : "pointer",
                  opacity: isBusy ? 0.7 : 1
                },
                children: "✓ Atendida"
              }, void 0, !1, {}, this)
            ]
          }, void 0, !0, {}, this)
        ]
      }, notif.id, !0, {}, this);
    })
  }, void 0, !1, {}, this);
};
"""

code = replace_exact(code, ZQ_ANCHOR, WAITER_BILL_UI_JS + "\n" + ZQ_ANCHOR, "define_waiter_bill_alert_ui")

# ---------------------------------------------------------------------------
# 3. Mount __BistroWaiterBillAlertUI__ inside App.tsx right before __BistroClosedShiftAdminPanel__
# ---------------------------------------------------------------------------
OLD_APP_MOUNT = 'e.jsxDEV(__BistroClosedShiftAdminPanel__,{'
NEW_APP_MOUNT = (
    'e.jsxDEV(__BistroWaiterBillAlertUI__,{'
    'currentUser:l,workShifts:Jt,branches:N,settings:f,currency:q,onNavigateToPos:()=>n("pos")'
    '},void 0,!1,{},this),'
    + OLD_APP_MOUNT
)
code = replace_exact(code, OLD_APP_MOUNT, NEW_APP_MOUNT, "mount_waiter_bill_alert_ui_in_app")

# ---------------------------------------------------------------------------
# 4. PosView: listen for 'bistro_go_to_bill_table' & 'bistro_waiter_bill_notifs_updated'
#    so 'Ir a cobrar' selects the exact table note immediately & badges stay live
# ---------------------------------------------------------------------------
OLD_POS_REF_SYNC = 'Ra=S.useRef(wt);S.useEffect(()=>()=>{vr.current&&clearTimeout(vr.current)},[]),S.useEffect(()=>{Ra.current=wt},[wt]),'
NEW_POS_REF_SYNC = (
    'Ra=S.useRef(wt);const[,_setBillTick]=S.useState(0);'
    'S.useEffect(()=>{const _onUpd=()=>_setBillTick(x=>x+1);'
    'const _tryOpenBillNav=nav=>{if(!nav)return;'
    'if(nav.branchId&&String(nav.branchId)!==String(z)&&he){try{te(String(nav.branchId))}catch{}}'
    'const tabs=Array.isArray(Ra.current)?Ra.current:[];'
    'const normT=v=>window.__BISTRO_WAITER_BILL_NOTIFS__?window.__BISTRO_WAITER_BILL_NOTIFS__.normTable(v):String(v||"").trim().toLowerCase();'
    'const targetNorm=normT(nav.tableNumber);'
    'const match=tabs.find(tb=>tb&&('
    '(nav.tabId&&(String(tb.id)===String(nav.tabId)||String(tb.qrSessionId||"")===String(nav.tabId)))||'
    '(nav.tabNumber&&String(tb.tabNumber||"")===String(nav.tabNumber))||'
    '(targetNorm&&normT(tb.tableNumber)===targetNorm)'
    '));'
    'if(match){it(match.id);if(window.__BISTRO_PENDING_BILL_NAV__&&window.__BISTRO_PENDING_BILL_NAV__.notifId===nav.notifId)window.__BISTRO_PENDING_BILL_NAV__=null;$e(`🧾 Mesa abierta para cobro: ${match.tableNumber}`,"info")}'
    '};'
    'const _onGo=ev=>_tryOpenBillNav(ev?.detail||window.__BISTRO_PENDING_BILL_NAV__);'
    'window.addEventListener("bistro_waiter_bill_notifs_updated",_onUpd);'
    'window.addEventListener("bistro_go_to_bill_table",_onGo);'
    'if(window.__BISTRO_PENDING_BILL_NAV__&&Date.now()-(window.__BISTRO_PENDING_BILL_NAV__.ts||0)<15000){_tryOpenBillNav(window.__BISTRO_PENDING_BILL_NAV__)}'
    'return()=>{window.removeEventListener("bistro_waiter_bill_notifs_updated",_onUpd);window.removeEventListener("bistro_go_to_bill_table",_onGo)}'
    '},[z,wt.length]);'
    'S.useEffect(()=>()=>{vr.current&&clearTimeout(vr.current)},[]),S.useEffect(()=>{Ra.current=wt},[wt]),'
)
code = replace_exact(code, OLD_POS_REF_SYNC, NEW_POS_REF_SYNC, "posview_bill_nav_and_live_badge_listener")

# ---------------------------------------------------------------------------
# 5. PosView Open Table Card: highlight & show vivid '🧾 PIDIÓ LA CUENTA' banner + badge
# ---------------------------------------------------------------------------
OLD_CARD_FLAGS = '_qrUnconfCnt=(de.items||[]).filter(Ar=>Ar&&Ar.qrUnconfirmed).length,_hasQrAlert=_qrUnconfCnt>0;'
NEW_CARD_FLAGS = '_qrUnconfCnt=(de.items||[]).filter(Ar=>Ar&&Ar.qrUnconfirmed).length,_hasQrAlert=_qrUnconfCnt>0,_hasBillReq=Boolean(de.billRequested||(window.__BISTRO_WAITER_BILL_NOTIFS__&&window.__BISTRO_WAITER_BILL_NOTIFS__.hasActiveForTab(z,de)));'
code = replace_exact(code, OLD_CARD_FLAGS, NEW_CARD_FLAGS, "posview_card_bill_flag")

OLD_CARD_ALERT_BANNER = 'children:[_hasQrAlert&&e.jsxDEV("div",{style:{backgroundColor:"#dc2626",color:"#ffffff"},'
NEW_CARD_ALERT_BANNER = (
    'children:[_hasBillReq&&e.jsxDEV("div",{style:{backgroundColor:"#f59e0b",color:"#0f172a",border:"1px solid #fbbf24"},className:"mb-2 px-2 py-1 rounded-lg text-[10px] font-black tracking-wide flex items-center justify-between shadow-xs animate-pulse",children:[e.jsxDEV("span",{className:"flex items-center gap-1",children:"🧾 PIDIÓ LA CUENTA"},void 0,!1,{},void 0),e.jsxDEV("span",{style:{backgroundColor:"rgba(15,23,42,0.16)"},className:"text-[9px] px-1.5 py-0.5 rounded font-extrabold",children:"COBRAR"},void 0,!1,{},void 0)]},void 0,!0,{},void 0),'
    + OLD_CARD_ALERT_BANNER[len('children:['):]
)
code = replace_exact(code, OLD_CARD_ALERT_BANNER, NEW_CARD_ALERT_BANNER, "posview_card_bill_banner")

OLD_CARD_CUENTA_PILL = 'de.billRequested&&e.jsxDEV("span",{className:"px-1.5 py-0.5 rounded bg-amber-500 text-white text-[9px] font-black tracking-wide uppercase shrink-0 animate-pulse",children:"CUENTA"}'
NEW_CARD_CUENTA_PILL = '_hasBillReq&&e.jsxDEV("span",{style:{backgroundColor:"#f59e0b",color:"#0f172a"},className:"px-1.5 py-0.5 rounded text-[9px] font-black tracking-wide uppercase shrink-0 animate-pulse",children:"PIDIÓ LA CUENTA"}'
code = replace_exact(code, OLD_CARD_CUENTA_PILL, NEW_CARD_CUENTA_PILL, "posview_card_bill_pill")

# ---------------------------------------------------------------------------
# 6. Auto-cleanup on table payment/checkout in PosView (runs on EVERY table checkout):
#    Mark all pending/acknowledged waiter_shift_notifications for this table -> 'paid'
# ---------------------------------------------------------------------------
OLD_CHECKOUT_SAVE = 'wasAtZero:Number(nr.prevBranchStock||0)<=0})),f(zn),y(Rn),'
NEW_CHECKOUT_SAVE = (
    'wasAtZero:Number(nr.prevBranchStock||0)<=0})),f(zn),y(Rn),'
    '(window.__BISTRO_WAITER_BILL_NOTIFS__&&window.__BISTRO_WAITER_BILL_NOTIFS__.markTablePaid({branchId:z,tableNumber:rt?.tableNumber||da,tabId:rt?.qrSessionId||rt?.id||null,tabNumber:rt?.tabNumber||null,waiterName:D?.name||"Dependiente",client:typeof wr=="function"?wr():null})),'
)
code = replace_exact(code, OLD_CHECKOUT_SAVE, NEW_CHECKOUT_SAVE, "posview_checkout_mark_bill_paid")

with open(TARGET, "w", encoding="utf-8") as f:
    f.write(code)

print(f"SUCCESS: Patched {TARGET} ({orig_len} -> {len(code)} bytes, +{len(code)-orig_len} bytes)")
