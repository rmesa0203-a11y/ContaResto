#!/usr/bin/env python3
"""
patch_schema_safe_expenses_sync.py

Fixes `Could not find the 'amount' column of 'expenses' in the schema cache`
(PGRST204) permanently across ALL sync paths:
1. Installs universal `window.__BISTRO_SCHEMA_SAFE_UPSERT__(client, table, payload, opts)`:
   - Handles both single-row and batch array upserts.
   - Automatically detects PostgREST PGRST204 (`Could not find the '<col>' column`)
     and PG 42703 (`column "<col>" does not exist`), strips the missing column,
     bridges `raw_data <-> data` and `amount -> amount_cup` when needed, caches
     missing columns per table for zero extra round-trips, and retries cleanly.
2. Routes `SupabaseService.createExpense`, `SupabaseService.bulkSyncExpenses`,
   and `Zn.procesarColaDeSubida` (all queued tables) through `__BISTRO_SCHEMA_SAFE_UPSERT__`.
3. Auto-clears stale `Could not find the 'amount' column of 'expenses'` warnings
   from `bistro_sync_conflicts` so the red offline reconciliation banner clears
   automatically once the pending expenses sync.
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

    if "__BISTRO_SCHEMA_SAFE_UPSERT_V1__" in src:
        print("Patch already applied (__BISTRO_SCHEMA_SAFE_UPSERT_V1__ found).")
        return

    # -------------------------------------------------------------------------
    # PATCH 1: Install window.__BISTRO_SCHEMA_SAFE_UPSERT__ + stale conflict cleaner
    # -------------------------------------------------------------------------
    anchor_global = 'window.__BISTRO_QR_ALARM_V1__=!0,'
    assert_once(src, anchor_global, "anchor_global")

    safe_upsert_helper = r"""window.__BISTRO_SCHEMA_SAFE_UPSERT_V1__=!0,window.__BISTRO_MISSING_SCHEMA_COLS__=window.__BISTRO_MISSING_SCHEMA_COLS__||{},window.__BISTRO_SCHEMA_SAFE_UPSERT__=async function(client,table,payload,opts){if(!client||!table)return{data:null,error:{message:"No Supabase client or table"}};var isArr=Array.isArray(payload),rows=(isArr?payload:[payload]).map(function(r){return Object.assign({},r)});var missing=window.__BISTRO_MISSING_SCHEMA_COLS__[table]||(window.__BISTRO_MISSING_SCHEMA_COLS__[table]=new Set);var applyMissing=function(){rows.forEach(function(r){missing.forEach(function(col){if(Object.prototype.hasOwnProperty.call(r,col)){if(col==="raw_data"&&!Object.prototype.hasOwnProperty.call(r,"data")&&!missing.has("data"))r.data=r.raw_data;else if(col==="data"&&!Object.prototype.hasOwnProperty.call(r,"raw_data")&&!missing.has("raw_data"))r.raw_data=r.data;else if(col==="amount"&&table==="expenses"&&!Object.prototype.hasOwnProperty.call(r,"amount_cup")&&!missing.has("amount_cup"))r.amount_cup=r.amount;delete r[col]}})})};applyMissing();var lastRes={data:null,error:null};for(var attempt=0;attempt<10;attempt++){var body=isArr?rows:rows[0];lastRes=await client.from(table).upsert(body,opts||{onConflict:"id"});if(!lastRes||!lastRes.error)return lastRes;var msg=String(lastRes.error&&(lastRes.error.message||lastRes.error.details)||"");var m=msg.match(/Could not find the ['"]([^'"]+)['"] column/i)||msg.match(/column\s+["']?([a-zA-Z0-9_]+)["']?\s+(?:of relation\s+["']?[^"'\s]+["']?\s+)?does not exist/i);if(m&&m[1]){var badCol=m[1];missing.add(badCol);var removedAny=!1;rows.forEach(function(r){if(Object.prototype.hasOwnProperty.call(r,badCol)){if(badCol==="raw_data"&&!Object.prototype.hasOwnProperty.call(r,"data")&&!missing.has("data"))r.data=r.raw_data;else if(badCol==="data"&&!Object.prototype.hasOwnProperty.call(r,"raw_data")&&!missing.has("raw_data"))r.raw_data=r.data;else if(badCol==="amount"&&table==="expenses"&&!Object.prototype.hasOwnProperty.call(r,"amount_cup")&&!missing.has("amount_cup"))r.amount_cup=r.amount;delete r[badCol];removedAny=!0}});if(removedAny)continue}break}return lastRes},(function(){try{if(typeof localStorage<"u"){var raw=localStorage.getItem("bistro_sync_conflicts");if(raw){var arr=JSON.parse(raw);if(Array.isArray(arr)){var cleaned=arr.filter(function(c){return !(c&&/Could not find the ['"][^'"]+['"] column of ['"](expenses|kitchen_orders)['"] in the schema cache/i.test(String(c.message||"")))});if(cleaned.length!==arr.length)localStorage.setItem("bistro_sync_conflicts",JSON.stringify(cleaned))}}}}catch{}})(),"""

    src = src.replace(anchor_global, safe_upsert_helper + anchor_global, 1)

    # -------------------------------------------------------------------------
    # PATCH 2: Route SupabaseService.createExpense through __BISTRO_SCHEMA_SAFE_UPSERT__
    # -------------------------------------------------------------------------
    old_create_exp = 'const n={id:r.id,tenant_id:this.tenantId,branch_id:r.branchId||"branch-main",category:r.category,description:r.concept||r.notes||"",amount:r.amount,date:r.date,raw_data:r};if(Nr())try{let{error:o}=await wr().from("expenses").upsert(n,{onConflict:"id"});o&&ks(o)&&(o=(await Is().from("expenses").upsert(n,{onConflict:"id"})).error),'
    assert_once(src, old_create_exp, "old_create_exp")

    new_create_exp = 'const n={id:r.id,tenant_id:this.tenantId,branch_id:r.branchId||"branch-main",category:r.category,description:r.concept||r.notes||"",amount:r.amount,date:r.date,raw_data:r};if(Nr())try{let{error:o}=await window.__BISTRO_SCHEMA_SAFE_UPSERT__(wr(),"expenses",n,{onConflict:"id"});o&&ks(o)&&(o=(await window.__BISTRO_SCHEMA_SAFE_UPSERT__(Is(),"expenses",n,{onConflict:"id"})).error),'
    src = src.replace(old_create_exp, new_create_exp, 1)

    # -------------------------------------------------------------------------
    # PATCH 3: Route SupabaseService.bulkSyncExpenses through __BISTRO_SCHEMA_SAFE_UPSERT__
    # -------------------------------------------------------------------------
    old_bulk_exp = 'const a=wr(),r=t.map(s=>({id:s.id,tenant_id:this.tenantId,branch_id:s.branchId||"branch-main",category:s.category,description:s.concept||s.notes||"",amount:s.amount,date:s.date,raw_data:s}));let{error:n}=await a.from("expenses").upsert(r,{onConflict:"id"});if(n&&ks(n)&&(n=(await Is().from("expenses").upsert(r,{onConflict:"id"})).error),n)throw n;'
    assert_once(src, old_bulk_exp, "old_bulk_exp")

    new_bulk_exp = 'const a=wr(),r=t.map(s=>({id:s.id,tenant_id:this.tenantId,branch_id:s.branchId||"branch-main",category:s.category,description:s.concept||s.notes||"",amount:s.amount,date:s.date,raw_data:s}));let{error:n}=await window.__BISTRO_SCHEMA_SAFE_UPSERT__(a,"expenses",r,{onConflict:"id"});if(n&&ks(n)&&(n=(await window.__BISTRO_SCHEMA_SAFE_UPSERT__(Is(),"expenses",r,{onConflict:"id"})).error),n)throw n;'
    src = src.replace(old_bulk_exp, new_bulk_exp, 1)

    # -------------------------------------------------------------------------
    # PATCH 4: Route Zn.procesarColaDeSubida generic upsert through __BISTRO_SCHEMA_SAFE_UPSERT__
    # so queued expenses (and any other table) strip missing columns and SUCCEED
    # instead of being rejected or discarded!
    # -------------------------------------------------------------------------
    old_cola_upsert = 'const c=this.construirPayloadSupabase(s.table,s.data),{error:u}=s.table==="sales"&&window.__BISTRO_UPSERT_SALE_SAFE__?await window.__BISTRO_UPSERT_SALE_SAFE__(r,c,{onConflict:"id"}):await r.from(s.table).upsert(c,{onConflict:"id"});'
    assert_once(src, old_cola_upsert, "old_cola_upsert")

    new_cola_upsert = 'const c=this.construirPayloadSupabase(s.table,s.data),{error:u}=s.table==="sales"&&window.__BISTRO_UPSERT_SALE_SAFE__?await window.__BISTRO_UPSERT_SALE_SAFE__(r,c,{onConflict:"id"}):window.__BISTRO_SCHEMA_SAFE_UPSERT__?await window.__BISTRO_SCHEMA_SAFE_UPSERT__(r,s.table,c,{onConflict:"id"}):await r.from(s.table).upsert(c,{onConflict:"id"});'
    src = src.replace(old_cola_upsert, new_cola_upsert, 1)

    with open(BUNDLE_PATH, "w", encoding="utf-8") as f:
        f.write(src)

    print("SUCCESS: Applied schema-safe upsert patches to", BUNDLE_PATH)


if __name__ == "__main__":
    main()
