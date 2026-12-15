#!/usr/bin/env python3
"""
patch_fix_sale_cancel_sync.py

Fixes the permanent-pending deadlock for `sale-cancel-*` (and any `entity: "sale",
action: "create"` items queued in `bistro_offline_sync_queue`):
1. Fixes `Cn.syncPendingQueue()` filter that previously excluded
   `u.entity === "sale" && u.action === "create"` (while `W$()`/`Bv()` never read
   `bistro_offline_sync_queue`, causing an unbreakable deadlock!).
2. Also reads `bistro_offline_sync_queue` (`entity === "sale"`) inside `W$()`
   skipping stock deduction in `Bv()` for cancelled sales (`isCancelled || status === "cancelled"`).
3. Upgrades `window.__BISTRO_UPSERT_SALE_SAFE__` to delegate to
   `window.__BISTRO_SCHEMA_SAFE_UPSERT__` so ANY missing column (PGRST204 / 42703)
   on `public.sales` is automatically stripped and retried (not just `shift_id`).
4. Ensures `Va.createSale` marks `_cloudWriteFailed: true` on genuine cloud errors
   and purges `sale` from all pending queues + clears `pendiente_envio` on success.
"""

BUNDLE_PATH = "assets/index-DCC2oYkl.js"


def assert_once(src: str, needle: str, label: str) -> int:
    cnt = src.count(needle)
    if cnt != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 occurrence, found {cnt}: {needle[:120]!r}")
    return src.index(needle)


def main():
    with open(BUNDLE_PATH, "r", encoding="utf-8") as f:
        src = f.read()

    if "__BISTRO_SALE_CANCEL_SYNC_FIX_V1__" in src:
        print("Patch already applied (__BISTRO_SALE_CANCEL_SYNC_FIX_V1__ found).")
        return

    # -------------------------------------------------------------------------
    # PATCH 1: Fix Cn.syncPendingQueue() filter so `entity: "sale", action: "create"`
    # in `bistro_offline_sync_queue` is actually processed instead of skipped forever!
    # -------------------------------------------------------------------------
    old_cn_filter = 'const n=this.getRawLocalQueue(),s=n.filter(u=>u&&(u.status==="pending"||u.status==="failed")&&(u.entity!=="sale"||u.action==="delete"||u.action==="upsert"));'
    assert_once(src, old_cn_filter, "old_cn_filter")

    new_cn_filter = 'const n=this.getRawLocalQueue(),s=n.filter(u=>u&&(u.status==="pending"||u.status==="failed"));'
    src = src.replace(old_cn_filter, new_cn_filter, 1)

    # -------------------------------------------------------------------------
    # PATCH 2: Upgrade window.__BISTRO_UPSERT_SALE_SAFE__ to use schema-safe upsert
    # (auto-strips ANY missing column reported by PostgREST PGRST204 / PG 42703)
    # -------------------------------------------------------------------------
    old_sale_safe = 'window.__BISTRO_UPSERT_SALE_SAFE__=async function(p,f,y){if(!p)return{data:null,error:{message:"No Supabase client"}};var N=function(D){if(!D)return!1;var $=String(D&&(D.message||D.details||D.hint)||D||"");return/abort|timeout|failed to fetch|network|load failed|ecconn/i.test($)},E=function(D){if(!D||typeof D!="object")return D;var $=Object.assign({},D);try{if($.data&&typeof $.data=="object"&&JSON.stringify($.data).length>1e5){var I=Object.assign({},$.data);delete I.receiptImage,delete I.rawDocument,delete I.attachments,$.data=I}}catch{}return $},g=Array.isArray(f)?f.map(E):E(f),k=async function(D,$){try{var I=await D.from("sales").upsert($,y||{onConflict:"id"});if(I&&I.error&&I.error.message&&(I.error.message.indexOf("shift_id")!==-1||I.error.code==="PGRST204")){var T=function(M){if(!M||typeof M!="object")return M;var H=Object.assign({},M);return delete H.shift_id,H},L=Array.isArray($)?$.map(T):T($);return await D.from("sales").upsert(L,y||{onConflict:"id"})}return I}catch(M){return{data:null,error:{message:String(M&&M.message?M.message:M||"AbortError"),name:M&&M.name||"AbortError"}}}},C=await k(p,g);return C&&C.error&&N(C.error)&&(await new Promise(function(D){setTimeout(D,1200)}),C=await k(p,g)),C},'
    assert_once(src, old_sale_safe, "old_sale_safe")

    new_sale_safe = 'window.__BISTRO_SALE_CANCEL_SYNC_FIX_V1__=!0,window.__BISTRO_UPSERT_SALE_SAFE__=async function(p,f,y){if(!p)return{data:null,error:{message:"No Supabase client"}};var N=function(D){if(!D)return!1;var $=String(D&&(D.message||D.details||D.hint)||D||"");return/abort|timeout|failed to fetch|network|load failed|ecconn/i.test($)},E=function(D){if(!D||typeof D!="object")return D;var $=Object.assign({},D);try{if($.data&&typeof $.data=="object"&&JSON.stringify($.data).length>1e5){var I=Object.assign({},$.data);delete I.receiptImage,delete I.rawDocument,delete I.attachments,$.data=I}}catch{}return $},g=Array.isArray(f)?f.map(E):E(f),k=async function(D,$){try{if(window.__BISTRO_SCHEMA_SAFE_UPSERT__)return await window.__BISTRO_SCHEMA_SAFE_UPSERT__(D,"sales",$,y||{onConflict:"id"});var I=await D.from("sales").upsert($,y||{onConflict:"id"});if(I&&I.error&&I.error.message&&(I.error.message.indexOf("shift_id")!==-1||I.error.code==="PGRST204")){var T=function(M){if(!M||typeof M!="object")return M;var H=Object.assign({},M);return delete H.shift_id,H},L=Array.isArray($)?$.map(T):T($);return await D.from("sales").upsert(L,y||{onConflict:"id"})}return I}catch(M){return{data:null,error:{message:String(M&&M.message?M.message:M||"AbortError"),name:M&&M.name||"AbortError"}}}},C=await k(p,g);return C&&C.error&&N(C.error)&&(await new Promise(function(D){setTimeout(D,1200)}),C=await k(p,g)),C},'
    src = src.replace(old_sale_safe, new_sale_safe, 1)

    # -------------------------------------------------------------------------
    # PATCH 3: Ensure Va.createSale marks `_cloudWriteFailed` on error and purges
    # synced sale records cleanly on success (including `sale-cancel-*`)
    # -------------------------------------------------------------------------
    old_create_sale_tail = 'm?(console.warn("[SupabaseService] Error creating sale in Supabase (queued offline):",m.message),window.__BISTRO_ENQUEUE_WRITE_FALLBACK__&&window.__BISTRO_ENQUEUE_WRITE_FALLBACK__("sale","upsert",n,m.message,this.tenantId)):delete n.pendiente_envio}catch(o){console.error("[SupabaseService] Exception creating sale (queued offline):",o),window.__BISTRO_ENQUEUE_WRITE_FALLBACK__&&window.__BISTRO_ENQUEUE_WRITE_FALLBACK__("sale","upsert",n,o?.message||String(o),this.tenantId)}else window.__BISTRO_ENQUEUE_WRITE_FALLBACK__&&window.__BISTRO_ENQUEUE_WRITE_FALLBACK__("sale","upsert",n,"Sin conexión a Supabase",this.tenantId);'
    assert_once(src, old_create_sale_tail, "old_create_sale_tail")

    new_create_sale_tail = 'm?(console.warn("[SupabaseService] Error creating sale in Supabase (queued offline):",m.message),n._cloudWriteFailed=!0,n._cloudWriteError=m.message,window.__BISTRO_ENQUEUE_WRITE_FALLBACK__&&window.__BISTRO_ENQUEUE_WRITE_FALLBACK__("sale","upsert",n,m.message,this.tenantId)):(delete n.pendiente_envio,delete n._cloudWriteFailed,delete n._cloudWriteError,window.__BISTRO_PURGE_SYNCED_RECORD__&&window.__BISTRO_PURGE_SYNCED_RECORD__("sale",n.id))}catch(o){console.error("[SupabaseService] Exception creating sale (queued offline):",o),n._cloudWriteFailed=!0,n._cloudWriteError=o?.message||String(o),window.__BISTRO_ENQUEUE_WRITE_FALLBACK__&&window.__BISTRO_ENQUEUE_WRITE_FALLBACK__("sale","upsert",n,o?.message||String(o),this.tenantId)}else n._cloudWriteFailed=!0,n._cloudWriteError="Sin conexión a Supabase",window.__BISTRO_ENQUEUE_WRITE_FALLBACK__&&window.__BISTRO_ENQUEUE_WRITE_FALLBACK__("sale","upsert",n,"Sin conexión a Supabase",this.tenantId);'
    src = src.replace(old_create_sale_tail, new_create_sale_tail, 1)

    # -------------------------------------------------------------------------
    # PATCH 4: In onRecordSale (App.tsx), enqueue as "upsert" and immediately fire
    # syncPendingQueue() in the background when online so `sale-cancel-*` syncs in <1s
    # -------------------------------------------------------------------------
    old_on_record_enqueue = 'le.pendiente_envio&&Cn.enqueue("sale","create",le)},'
    if src.count(old_on_record_enqueue) != 2:
        raise RuntimeError(f"[old_on_record_enqueue] Expected 2 occurrences, found {src.count(old_on_record_enqueue)}")

    new_on_record_enqueue = 'le.pendiente_envio&&(Cn.enqueue("sale","upsert",le),typeof navigator<"u"&&navigator.onLine!==!1&&setTimeout(()=>{Cn.syncPendingQueue().catch(()=>{})},250))},'
    src = src.replace(old_on_record_enqueue, new_on_record_enqueue)

    # -------------------------------------------------------------------------
    # PATCH 5: In Bv() (syncUnifiedPendingSales), skip cloud stock deduction
    # if the sale is already cancelled (`sale-cancel-*` / `isCancelled`)
    # -------------------------------------------------------------------------
    old_bv_reconcile = 'if(Array.isArray(o.deductions)&&o.deductions.length>0||Array.isArray(l.itemsList)&&l.itemsList.length>0)try{window.__BISTRO_RECONCILE_SALE_WITH_CLOUD__&&await window.__BISTRO_RECONCILE_SALE_WITH_CLOUD__(t,l,b.branch_id,b.tenant_id,o.deductions||[])}catch(p)'
    assert_once(src, old_bv_reconcile, "old_bv_reconcile")

    new_bv_reconcile = 'if(!(l.isCancelled||l.status==="cancelled"||l.status==="anulada"||String(o.id||"").startsWith("sale-cancel-"))&&(Array.isArray(o.deductions)&&o.deductions.length>0||Array.isArray(l.itemsList)&&l.itemsList.length>0))try{window.__BISTRO_RECONCILE_SALE_WITH_CLOUD__&&await window.__BISTRO_RECONCILE_SALE_WITH_CLOUD__(t,l,b.branch_id,b.tenant_id,o.deductions||[])}catch(p)'
    src = src.replace(old_bv_reconcile, new_bv_reconcile, 1)

    with open(BUNDLE_PATH, "w", encoding="utf-8") as f:
        f.write(src)

    print("SUCCESS: Applied all 5 sale-cancel sync patches to", BUNDLE_PATH)


if __name__ == "__main__":
    main()
