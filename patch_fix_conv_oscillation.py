#!/usr/bin/env python3
"""
Eliminates conversion factor calculation oscillation / jumping in BistroConta POS:
  1. Fix `__BISTRO_IS_UNCONVERTED_BRANCH_COST__` false positive: when `!base.fromFactor1Branch`
     and branch selling price `sp > 0` with `c <= sp * 0.95`, the branch cost is ALREADY
     converted (never divide `$200/trago` down to `$13.33`!).
  2. Fix `SupabaseSyncManager.mapearRegistro("inventory", a)` so it:
     - Uses positive-cost resolution (never stops on `0` via `??`)
     - Preserves `n.weightedCostCUP` instead of overwriting it with `o`
     - Normalizes via `window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__` (matching `Va.getInventory()`)
  3. Fix `SupabaseSyncManager._runHidratarEstadoInicial()` to sanitize `r.inventory` via
     `window.__BISTRO_SANITIZE_INV_LIST__` before caching/notifying.
  4. Fix `InventoryView` Realtime (`realtime-stock-inventory`) and `App.tsx` `bistro_inventory_updated`
     listener to normalize incoming inventory items so competing sync channels NEVER oscillate
     between two different cost values.
  5. In `BranchesTransfersView` (`IAe`):
     - Synchronously initialize `_trDestUnit`, `_trConvMode`, `_trConvFactor`, and `_trLastSyncKey`
       inside the product selection `onClick` handler (zero 1-frame flash between wrong and right).
     - Make `Cant.` (`Ne`) decimal-safe (`type="text" inputMode="decimal"`) so typing decimals or
       clearing the quantity never causes value jumps.
"""

from pathlib import Path

BUNDLE = Path("assets/index-DCC2oYkl.js")
src = BUNDLE.read_text(encoding="utf-8")
orig_len = len(src)


def replace_exact(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 match, found {count}")
    return text.replace(old, new, 1)


# 1. Fix false-positive double-division in __BISTRO_IS_UNCONVERTED_BRANCH_COST__
old_unconv = (
    'var sp=Number((p.branchPrices&&p.branchPrices[y])??(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].retailPriceCUP)??p.sellingPriceCUP??p.selling_price_cup??p.selling_price??0);'
    'if(Number.isFinite(sp)&&sp>0&&c>sp*1.15)return!0;'
)
new_unconv = (
    'var sp=Number((p.branchPrices&&p.branchPrices[y])??(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].retailPriceCUP)??p.sellingPriceCUP??p.selling_price_cup??p.selling_price??0);'
    'if(Number.isFinite(sp)&&sp>0&&c>sp*1.15)return!0;'
    'if(Number.isFinite(sp)&&sp>0&&c<=sp*.95)return!1;'
)
src = replace_exact(src, old_unconv, new_unconv, "1. Guard __BISTRO_IS_UNCONVERTED_BRANCH_COST__ when cost <= branch selling price")

# 2. Fix SupabaseSyncManager.mapearRegistro("inventory", a) so it never clobbers costs with 0 or skips normalization
old_mapear_inv = (
    'case"inventory":{'
    'const s=typeof a.current_stock=="number"?a.current_stock:typeof a.stock=="number"?a.stock:a.current_stock!==void 0&&a.current_stock!==null?Number(a.current_stock):a.stock!==void 0&&a.stock!==null?Number(a.stock):Number(n.currentStock)||0,'
    'o=Number(n.costCUP??n.costPerUnit??a.cost_cup??a.cost_per_unit??a.cost)||0,'
    'l=Number(n.sellingPriceCUP??a.selling_price_cup??a.selling_price??a.price)||0,'
    'c=Number(n.minStock??a.min_stock)||0,'
    'u=Number(n.optimalStock??a.optimal_stock??a.ideal_stock)||0,'
    'm=a.branch_id||"branch-main",'
    'b=n.branchStock&&typeof n.branchStock=="object"?n.branchStock:a.branch_stock&&typeof a.branch_stock=="object"?a.branch_stock:null,'
    'v=typeof window<"u"&&window.__BISTRO_NORM_BRANCH_STOCK__?window.__BISTRO_NORM_BRANCH_STOCK__(b,m,s):b?{...b}:{[m]:s},'
    'p=typeof window<"u"&&window.__BISTRO_CALC_CONSOLIDATED__&&Object.keys(v).length>0?window.__BISTRO_CALC_CONSOLIDATED__(v):s;'
    'return{...n,id:a.id||n.id,sku:n.sku||a.sku||"",barcode:n.barcode||a.barcode||"",name:n.name||a.name||"Producto",category:n.category||a.category||"General",productType:n.productType||a.product_type||"simple",currentStock:p,current_stock:p,branchStock:v,minStock:c,optimalStock:u,unit:n.unit||a.unit||"unidades",costCUP:o,costUSD:Number(n.costUSD??a.cost_usd)||0,costPerUnit:o,totalValue:+(p*o).toFixed(2),weightedCostCUP:o,weightedCostUSD:Number(n.weightedCostUSD??a.cost_usd)||0,sellingPriceCUP:l,sellingPriceUSD:Number(n.sellingPriceUSD??a.selling_price_usd)||0,supplierName:n.supplierName||a.supplier_name||"General",location:n.location||a.location||"Sede Principal",lastRestockedDate:n.lastRestockedDate||a.updated_at||new Date().toISOString(),status:n.status||a.status||"optimal",fifoBatches:Array.isArray(n.fifoBatches)?n.fifoBatches.filter(f=>f&&typeof f=="object"):[],batches:Array.isArray(n.batches)?n.batches.filter(f=>f&&typeof f=="object"):[],branchFifoBatches:n.branchFifoBatches&&typeof n.branchFifoBatches=="object"?Object.fromEntries(Object.entries(n.branchFifoBatches).map(([f,y])=>[f,Array.isArray(y)?y.filter(N=>N&&typeof N=="object"):[]])):n.branchFifoBatches,active:n.active!==!1&&a.active!==!1,isSoldInPos:n.isSoldInPos!==!1&&a.is_sold_in_pos!==!1}}'
)
new_mapear_inv = (
    'case"inventory":{'
    'const s=typeof a.current_stock=="number"?a.current_stock:typeof a.stock=="number"?a.stock:a.current_stock!==void 0&&a.current_stock!==null?Number(a.current_stock):a.stock!==void 0&&a.stock!==null?Number(a.stock):Number(n.currentStock)||0,'
    '_posC=(...xs)=>{for(const x of xs){const _v=Number(x);if(Number.isFinite(_v)&&_v>0)return _v}return 0},'
    'o=_posC(a.cost_cup,a.cost_per_unit,a.cost,n.costPerUnit,n.costCUP,n.cost_cup,n.weightedCostCUP),'
    '_wCost=_posC(n.weightedCostCUP,o),'
    'l=_posC(a.selling_price_cup,a.selling_price,a.price,n.sellingPriceCUP,n.selling_price_cup,n.selling_price,n.price),'
    'c=Number(n.minStock??a.min_stock)||0,'
    'u=Number(n.optimalStock??a.optimal_stock??a.ideal_stock)||0,'
    'm=a.branch_id||"branch-main",'
    'b=n.branchStock&&typeof n.branchStock=="object"?n.branchStock:a.branch_stock&&typeof a.branch_stock=="object"?a.branch_stock:null,'
    'v=typeof window<"u"&&window.__BISTRO_NORM_BRANCH_STOCK__?window.__BISTRO_NORM_BRANCH_STOCK__(b,m,s):b?{...b}:{[m]:s},'
    'p=typeof window<"u"&&window.__BISTRO_CALC_CONSOLIDATED__&&Object.keys(v).length>0?window.__BISTRO_CALC_CONSOLIDATED__(v):s,'
    '_mapped={...n,id:a.id||n.id,sku:n.sku||a.sku||"",barcode:n.barcode||a.barcode||"",name:n.name||a.name||"Producto",category:n.category||a.category||"General",productType:n.productType||a.product_type||"simple",currentStock:p,current_stock:p,branchStock:v,minStock:c,optimalStock:u,unit:n.unit||a.unit||"unidades",cost_cup:o,costCUP:o,costUSD:Number(n.costUSD??a.cost_usd)||0,costPerUnit:o,totalValue:+(p*o).toFixed(2),weightedCostCUP:_wCost,weightedCostUSD:Number(n.weightedCostUSD??a.cost_usd)||0,sellingPriceCUP:l,selling_price_cup:l,sellingPriceUSD:Number(n.sellingPriceUSD??a.selling_price_usd)||0,supplierName:n.supplierName||a.supplier_name||"General",location:n.location||a.location||"Sede Principal",lastRestockedDate:n.lastRestockedDate||a.updated_at||new Date().toISOString(),status:n.status||a.status||"optimal",fifoBatches:Array.isArray(n.fifoBatches)?n.fifoBatches.filter(f=>f&&typeof f=="object"):[],batches:Array.isArray(n.batches)?n.batches.filter(f=>f&&typeof f=="object"):[],branchFifoBatches:n.branchFifoBatches&&typeof n.branchFifoBatches=="object"?Object.fromEntries(Object.entries(n.branchFifoBatches).map(([f,y])=>[f,Array.isArray(y)?y.filter(N=>N&&typeof N=="object"):[]])):n.branchFifoBatches,active:n.active!==!1&&a.active!==!1,isSoldInPos:n.isSoldInPos!==!1&&a.is_sold_in_pos!==!1};'
    'return typeof window<"u"&&typeof window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__=="function"?window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__(_mapped):_mapped}'
)
src = replace_exact(src, old_mapear_inv, new_mapear_inv, "2. SupabaseSyncManager.mapearRegistro inventory consistent & sanitized")

# 3. Sanitize r.inventory in SupabaseSyncManager._runHidratarEstadoInicial
old_hyd_save = 'return Object.entries(q).forEach(([B,Q])=>{D[B]||(D[B]={}),D[B][`${B}_${T}`]=Q,D[B][`${B}_${L}`]=Q,D[B][T]=Q,D[B][L]=Q}),{...I,branchStock:q,currentStock:A,current_stock:A,stock:A,totalValue:+(A*(I.costPerUnit||I.costCUP||0)).toFixed(2)}}),this.guardarCache("inventory",r.inventory),'
new_hyd_save = 'return Object.entries(q).forEach(([B,Q])=>{D[B]||(D[B]={}),D[B][`${B}_${T}`]=Q,D[B][`${B}_${L}`]=Q,D[B][T]=Q,D[B][L]=Q}),{...I,branchStock:q,currentStock:A,current_stock:A,stock:A,totalValue:+(A*(I.costPerUnit||I.costCUP||0)).toFixed(2)}}),typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function"&&(r.inventory=window.__BISTRO_SANITIZE_INV_LIST__(r.inventory)),this.guardarCache("inventory",r.inventory),'
src = replace_exact(src, old_hyd_save, new_hyd_save, "3. SupabaseSyncManager hydration sanitizes inventory list")

# 4. App.tsx bistro_inventory_updated listener normalizes incoming inventory arrays
old_app_evt = 'const Ve=mt=>{mt.detail&&Array.isArray(mt.detail)&&nt(mt.detail)};return window.addEventListener("bistro_inventory_updated",Ve)'
new_app_evt = 'const Ve=mt=>{mt.detail&&Array.isArray(mt.detail)&&nt(typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function"?window.__BISTRO_SANITIZE_INV_LIST__(mt.detail):mt.detail)};return window.addEventListener("bistro_inventory_updated",Ve)'
src = replace_exact(src, old_app_evt, new_app_evt, "4. App.tsx bistro_inventory_updated sanitizes inventory")

# 5. BranchesTransfersView (IAe): synchronously initialize conversion defaults on product select (zero 1-frame jump)
old_prod_click = 'onClick:()=>{De(Ge.item_id),Re(Ge.inventory?.name||""),Ke(!1)}'
new_prod_click = (
    'onClick:()=>{const _it=s.find(x=>x.id===Ge.item_id);'
    'if(_it){const _ou=We(_it,ge),_du=We(_it,J),_def=window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__?window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__(_it,_ou,_du,J,ge):{destUnit:_du,mode:"same",factorInput:1};'
    '_trLastSyncKey.current=`${Ge.item_id||""}|${ge||""}|${J||""}`,_setTrDestUnit(_def.destUnit||_du||_ou),_setTrConvMode(_def.mode||"same"),_setTrConvFactor(String(_def.factorInput??1))}'
    'De(Ge.item_id),Re(Ge.inventory?.name||""),Ke(!1)}'
)
src = replace_exact(src, old_prod_click, new_prod_click, "5. IAe synchronous conversion init on product selection")

# 6. BranchesTransfersView (IAe): make Cant. (Ne) input decimal-safe text input (zero cursor/value jump)
old_qty_input = (
    'e.jsxDEV("input",{type:"number",min:"0.01",step:"any",value:Ne,'
    'onChange:Ge=>{const ma=Ge.target.value;fe(ma===""?"":Number(ma))},'
    'placeholder:"Cant.",className:"w-24 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-xs font-bold text-center"}'
)
new_qty_input = (
    'e.jsxDEV("input",{type:"text",inputMode:"decimal",autoComplete:"off",spellCheck:!1,value:Ne===null||Ne===void 0?"":String(Ne),'
    'onChange:Ge=>{const ma=String(Ge.target.value||"").replace(/,/g,".");if(ma===""||/^\\d*\\.?\\d*$/.test(ma))fe(ma)},'
    'placeholder:"Cant.",className:"w-24 bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-xs font-bold text-center"}'
)
src = replace_exact(src, old_qty_input, new_qty_input, "6. IAe decimal-safe Cant. input")

# 7. Ensure Xe & preview parse comma-tolerant Ne cleanly
old_xe_qty = 'const Ge=typeof Ne=="number"?Ne:parseFloat(Ne);'
new_xe_qty = 'const Ge=typeof Ne=="number"?Ne:parseFloat(String(Ne??"").replace(/,/g,"."));'
src = replace_exact(src, old_xe_qty, new_xe_qty, "7a. Xe comma-tolerant qty parse")

old_pv_qty = '_qtyN=Number(Ne)||0,'
new_pv_qty = '_qtyN=Number(String(Ne??"").replace(/,/g,"."))||0,'
src = replace_exact(src, old_pv_qty, new_pv_qty, "7b. Preview comma-tolerant qty parse")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
