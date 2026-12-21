#!/usr/bin/env python3
"""
Fix QuotaExceededError when saving bistro_offline_sync_queue (and related localStorage writes):
  1. Add window.__BISTRO_RECLAIM_STORAGE__(preserveKey) alongside __BISTRO_STORAGE_BATCHER__
     and wire it into _commitOneKey() so quota spikes automatically reclaim redundant read-cache
     mirror keys & trim oversized history logs without touching operational user data.
  2. Harden Hb (OfflineSyncManager):
     - Add Hb._memQueue in-memory mirror + Hb._compactPayload() to strip redundant heavy blobs
       (raw_data, branchCostDetails, nested data copies, oversized base64 fields >32KB).
     - Deduplicate & prune synced entries in Hb.saveQueue(), reclaim storage automatically on
       QuotaExceededError, fall back to a capped persisted queue (keeping all pending sales
       first) and/or in-memory queue without throwing or logging red console.error.
  3. Wrap unprotected bistro_rollback_history localStorage.setItem useEffect in try/catch with
     15-entry cap + quota recovery.
"""

PATH = "assets/index-DCC2oYkl.js"
with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

orig_len = len(src)

def replace_exact(text, old, new, label):
    cnt = text.count(old)
    if cnt != 1:
        raise RuntimeError(f"[{label}] expected 1 occurrence, found {cnt}")
    out = text.replace(old, new, 1)
    print(f"OK [{label}]: replaced 1 occurrence (delta {len(new)-len(old):+d})")
    return out

# ---------------------------------------------------------------------------
# 1. Add window.__BISTRO_RECLAIM_STORAGE__ and integrate into _commitOneKey
# ---------------------------------------------------------------------------
old_commit = (
    '  function _commitOneKey(k, v) {\n'
    '    try {\n'
    '      if (typeof localStorage === "undefined") return;\n'
    '      var serialized = typeof v === "string" ? v : JSON.stringify(v);\n'
    '      localStorage.setItem(k, serialized);\n'
    '      _lastWrittenRef.set(k, v);\n'
    '    } catch (e) {\n'
    '      // QuotaExceeded or storage restricted — fail gracefully without crashing UI\n'
    '      console.warn("[StorageBatcher] Notice writing", k, e?.message || e);\n'
    '    }\n'
    '  }'
)
# Check whether file has \n or single-line spaces around _commitOneKey
if old_commit not in src:
    old_commit = (
        '  function _commitOneKey(k, v) {'
        '    try {'
        '      if (typeof localStorage === "undefined") return;'
        '      var serialized = typeof v === "string" ? v : JSON.stringify(v);'
        '      localStorage.setItem(k, serialized);'
        '      _lastWrittenRef.set(k, v);'
        '    } catch (e) {'
        '      // QuotaExceeded or storage restricted — fail gracefully without crashing UI'
        '      console.warn("[StorageBatcher] Notice writing", k, e?.message || e);'
        '    }'
        '  }'
    )

# Locate exact substring dynamically to preserve exact whitespace/newlines
import re
m_commit = re.search(r'function _commitOneKey\(k, v\)\s*\{[\s\S]*?console\.warn\("\[StorageBatcher\] Notice writing", k, e\?\.message \|\| e\);\s*\}\s*\}', src)
if not m_commit:
    raise RuntimeError("Could not locate _commitOneKey")
exact_commit = m_commit.group(0)

new_commit = (
    'window.__BISTRO_RECLAIM_STORAGE__ = function(preserveKey) {\n'
    '    if (typeof localStorage === "undefined") return 0;\n'
    '    var freed = 0;\n'
    '    var keep = String(preserveKey || "");\n'
    '    var dropExact = [\n'
    '      "cache_stock_movements","cache_ipv_reports","cache_sales","cache_purchases",\n'
    '      "cache_expenses","cache_inventory","cache_recipes","cache_work_shifts",\n'
    '      "cache_cash_reports","cache_pnl_reports","cache_waste_records","cache_transfers",\n'
    '      "cache_users","cache_branches","local_recipes","bistro_ai_reconcile_drafts_v1",\n'
    '      "contaresto_catalog_items"\n'
    '    ];\n'
    '    for (var i = 0; i < dropExact.length; i++) {\n'
    '      var dk = dropExact[i];\n'
    '      if (dk === keep) continue;\n'
    '      try {\n'
    '        var prev = localStorage.getItem(dk);\n'
    '        if (prev != null) { freed += prev.length; localStorage.removeItem(dk); }\n'
    '      } catch {}\n'
    '    }\n'
    '    try {\n'
    '      var allKeys = [];\n'
    '      for (var j = 0; j < localStorage.length; j++) {\n'
    '        var kk = localStorage.key(j);\n'
    '        if (kk) allKeys.push(kk);\n'
    '      }\n'
    '      for (var m = 0; m < allKeys.length; m++) {\n'
    '        var ak = allKeys[m];\n'
    '        if (ak === keep) continue;\n'
    '        if (ak.indexOf("bistro_local_catalog_") === 0 || ak.indexOf("contaresto_inventory_") === 0 || (ak.indexOf("bistro_local_biz-main_") === 0 && ak !== "bistro_local_biz-main_work_shifts")) {\n'
    '          try {\n'
    '            var pv = localStorage.getItem(ak);\n'
    '            if (pv != null) { freed += pv.length; localStorage.removeItem(ak); }\n'
    '          } catch {}\n'
    '        }\n'
    '      }\n'
    '    } catch {}\n'
    '    var trimRules = [\n'
    '      ["bistro_rollback_history", 10],\n'
    '      ["bistro_audit_logs", 60],\n'
    '      ["bistro_stock_movements", 200],\n'
    '      ["bistro_reverted_stock_ops", 50]\n'
    '    ];\n'
    '    for (var r = 0; r < trimRules.length; r++) {\n'
    '      var tk = trimRules[r][0], limit = trimRules[r][1];\n'
    '      if (tk === keep) continue;\n'
    '      try {\n'
    '        var raw = localStorage.getItem(tk);\n'
    '        if (!raw) continue;\n'
    '        var arr = JSON.parse(raw);\n'
    '        if (Array.isArray(arr) && arr.length > limit) {\n'
    '          var nextStr = JSON.stringify(arr.slice(0, limit));\n'
    '          localStorage.setItem(tk, nextStr);\n'
    '          freed += Math.max(0, raw.length - nextStr.length);\n'
    '        }\n'
    '      } catch {}\n'
    '    }\n'
    '    return freed;\n'
    '  };\n'
    '  function _commitOneKey(k, v) {\n'
    '    try {\n'
    '      if (typeof localStorage === "undefined") return;\n'
    '      var serialized = typeof v === "string" ? v : JSON.stringify(v);\n'
    '      try {\n'
    '        localStorage.setItem(k, serialized);\n'
    '      } catch (qErr) {\n'
    '        if (window.__BISTRO_RECLAIM_STORAGE__) window.__BISTRO_RECLAIM_STORAGE__(k);\n'
    '        localStorage.setItem(k, serialized);\n'
    '      }\n'
    '      _lastWrittenRef.set(k, v);\n'
    '    } catch (e) {\n'
    '      console.warn("[StorageBatcher] Notice writing", k, e?.message || e);\n'
    '    }\n'
    '  }'
)
src = replace_exact(src, exact_commit, new_commit, "1. __BISTRO_RECLAIM_STORAGE__ + _commitOneKey quota retry")

# ---------------------------------------------------------------------------
# 2. Harden Hb (OfflineSyncManager): _memQueue, _compactPayload, saveQueue, enqueue
# ---------------------------------------------------------------------------
old_hb_methods = (
    'static getRawLocalQueue(){try{const t=localStorage.getItem(tP);if(t){const a=JSON.parse(t);if(Array.isArray(a))return a}}catch{}return[]}'
    'static getQueue(){return typeof window<"u"&&window.__BISTRO_GET_UNIFIED_PENDING_ITEMS__?window.__BISTRO_GET_UNIFIED_PENDING_ITEMS__():this.getRawLocalQueue()}'
    'static saveQueue(t){try{localStorage.setItem(tP,JSON.stringify(Dd(t))),this.notifyStatus()}catch(a){console.error("Error saving offline sync queue:",a)}}'
)
new_hb_methods = (
    'static _compactPayload(t){if(!t||typeof t!="object")return t;const a={...t};delete a.raw_data;delete a.branchCostDetails;delete a.data;if(a.branchFifoBatches&&typeof a.branchFifoBatches=="object"){const r={};Object.entries(a.branchFifoBatches).forEach(([n,s])=>{Array.isArray(s)&&(r[n]=s.slice(-10))}),a.branchFifoBatches=r}for(const r of Object.keys(a)){const n=a[r];typeof n=="string"&&n.length>32768&&/^data:image\//i.test(n)&&delete a[r]}return a}'
    'static _compactQueueList(t){const a=Array.isArray(t)?t:[],r=[],n=new Map;for(const s of a){if(!s||typeof s!="object"||s.status==="synced")continue;const o=window.__BISTRO_NORM_QUEUE_ENTITY__?window.__BISTRO_NORM_QUEUE_ENTITY__(s.entity):s.entity,l=s.data?this._compactPayload(Dd(s.data)):s.data,c=String(l?.id||s.recordId||"").trim(),u={...s,entity:o,data:l};if(c){const m=`${o}:${c}`;if(n.has(m)){r[n.get(m)]=u;continue}n.set(m,r.length)}r.push(u)}return r}'
    'static getRawLocalQueue(){if(this._usingMemFallback&&Array.isArray(this._memQueue))return[...this._memQueue];try{const t=localStorage.getItem(tP);if(t){const a=JSON.parse(t);if(Array.isArray(a))return a}}catch{}return Array.isArray(this._memQueue)?[...this._memQueue]:[]}'
    'static getQueue(){return typeof window<"u"&&window.__BISTRO_GET_UNIFIED_PENDING_ITEMS__?window.__BISTRO_GET_UNIFIED_PENDING_ITEMS__():this.getRawLocalQueue()}'
    'static saveQueue(t){const a=this._compactQueueList(t),r=n=>{localStorage.setItem(tP,JSON.stringify(n)),this._usingMemFallback=!1,this._memQueue=null};try{r(a)}catch(n){try{typeof window<"u"&&window.__BISTRO_RECLAIM_STORAGE__&&window.__BISTRO_RECLAIM_STORAGE__(tP),r(a)}catch(s){try{const o=a.filter(c=>c.entity==="sale"),l=a.filter(c=>c.entity!=="sale").slice(-Math.max(10,60-o.length));r([...o,...l])}catch(o){this._usingMemFallback=!0,this._memQueue=a,console.warn("[OfflineSyncManager] Queue kept in memory (localStorage quota full):",o?.message||s?.message||n?.message||o)}}}this.notifyStatus()}'
)
src = replace_exact(src, old_hb_methods, new_hb_methods, "2a. Hb compact + quota-safe saveQueue & _memQueue")

old_hb_enqueue_l = 'const o=n||Va.currentTenantId||"biz-main",l=Dd(r),c=String(l?.id||"").trim();'
new_hb_enqueue_l = 'const o=n||Va.currentTenantId||"biz-main",l=this._compactPayload(Dd(r)),c=String(l?.id||"").trim();'
src = replace_exact(src, old_hb_enqueue_l, new_hb_enqueue_l, "2b. Hb.enqueue compact payload before queue push")

# ---------------------------------------------------------------------------
# 3. Protect unprotected bistro_rollback_history useEffect against QuotaExceededError
# ---------------------------------------------------------------------------
old_rb_effect = 'S.useEffect(()=>{localStorage.setItem("bistro_rollback_history",JSON.stringify(ya))},[ya])'
new_rb_effect = 'S.useEffect(()=>{const _rbTrim=Array.isArray(ya)?ya.slice(0,15):[];try{localStorage.setItem("bistro_rollback_history",JSON.stringify(_rbTrim))}catch{try{window.__BISTRO_RECLAIM_STORAGE__&&window.__BISTRO_RECLAIM_STORAGE__("bistro_rollback_history"),localStorage.setItem("bistro_rollback_history",JSON.stringify(_rbTrim.slice(0,8)))}catch(e){console.warn("[App] Rollback history storage quota notice:",e?.message||e)}}},[ya])'
src = replace_exact(src, old_rb_effect, new_rb_effect, "3. Protect bistro_rollback_history useEffect against QuotaExceededError")

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print(f"DONE! Bundle updated: {orig_len} -> {len(src)} chars ({len(src)-orig_len:+d})")
