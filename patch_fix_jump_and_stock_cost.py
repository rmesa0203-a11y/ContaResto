#!/usr/bin/env python3
"""
Fixes remaining APK data jumping & Stock card ("ficha stock") wrong cost persistence:
  1. Adds a 20-second Inventory Item Write Shield (`__BISTRO_MARK_INV_ITEM_WRITTEN__`,
     `__BISTRO_IS_INV_ITEM_SHIELDED__`, `__BISTRO_APPLY_INV_WRITE_SHIELD__`) so stale
     Supabase polls/realtime echoes NEVER revert or jump freshly edited/transferred items.
  2. Fixes `Va.bulkSyncInventory(t)` so syncing a 1-item transfer subset MERGES into
     localStorage inventory cache instead of wiping the whole catalog down to 1 item.
  3. Fixes `App.tsx` `qe()` (15s poll + Android WebView keyboard/select `focus` trigger):
     - Throttles focus/visibility refresh (>=12s) and skips while an input/select/textarea is focused
     - Applies write shield + pending merge + deep equality check before calling `nt(...)`
       (zero unnecessary re-renders or data jumps while interacting).
  4. Fixes `InventoryView` `realtime-stock-inventory`:
     - Respects the write shield
     - Uses consistent positive-cost resolution + `__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__`
     - Never spreads raw `...ka.new` over `...me`.
  5. Fixes `InventoryView` Edit Product ("Ficha Stock") Save (`$t`):
     - When user explicitly edits `Costo Unitario` (in a branch OR in "all" mode), updates
       `branchCosts`, `branchWeightedCosts`, `branchLastCosts`, AND active `branchFifoBatches` /
       `fifoBatches` so Stock valuation immediately reflects the corrected cost.
     - Sends `cost_cup: _savedBaseCost` (NOT branch-fractional `He`) to Supabase so editing a
       fractional branch never corrupts the product's base cost in the cloud.
     - Stamps the saved item in the write shield before cloud update.
  6. Fixes `BranchesTransfersView` (`IAe`) transfer execution (`Ct`):
     - Heals any stale unconverted destination cost/batches when incoming converted transfer
       clearly shows the destination holds an unconverted bottle cost (`> rt * max(1.8, k*0.35)`).
     - Marks transferred items in the write shield and updates `cost_cup` cleanly in Supabase.
  7. Applies write shield inside `Va.getInventory()` and `Zn.iniciarSuscripcionRealtime()`.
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


# 1. Inject Inventory Item Write Shield helpers right before __BISTRO_SANITIZE_INV_LIST__
shield_helpers = (
    'window.__BISTRO_INV_WRITE_SHIELD__=window.__BISTRO_INV_WRITE_SHIELD__||new Map;'
    'window.__BISTRO_MARK_INV_ITEM_WRITTEN__=function(item,ttlMs){'
    'try{'
    'if(!item||typeof item!="object"||!item.id)return;'
    'var ms=Number(ttlMs)>0?Number(ttlMs):20000;'
    'var norm=typeof window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__=="function"?window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__(item):item;'
    'var id=String(norm.id);'
    'var cl=id.replace(/^(inv_|ing_)/,"").trim();'
    'var rec={item:norm,exp:Date.now()+ms};'
    'window.__BISTRO_INV_WRITE_SHIELD__.set(id,rec);'
    'if(cl&&cl!==id)window.__BISTRO_INV_WRITE_SHIELD__.set(cl,rec);'
    '}catch{}'
    '};'
    'window.__BISTRO_IS_INV_ITEM_SHIELDED__=function(id){'
    'try{'
    'if(!id||!window.__BISTRO_INV_WRITE_SHIELD__)return!1;'
    'var k=String(id),cl=k.replace(/^(inv_|ing_)/,"").trim(),now=Date.now();'
    'var r=window.__BISTRO_INV_WRITE_SHIELD__.get(k)||window.__BISTRO_INV_WRITE_SHIELD__.get(cl);'
    'if(!r)return!1;'
    'if(r.exp<now){window.__BISTRO_INV_WRITE_SHIELD__.delete(k);if(cl)window.__BISTRO_INV_WRITE_SHIELD__.delete(cl);return!1}'
    'return!0;'
    '}catch{return!1}'
    '};'
    'window.__BISTRO_APPLY_INV_WRITE_SHIELD__=function(list){'
    'if(!Array.isArray(list))return list;'
    'try{'
    'if(!window.__BISTRO_INV_WRITE_SHIELD__||window.__BISTRO_INV_WRITE_SHIELD__.size===0)return list;'
    'var now=Date.now();'
    'window.__BISTRO_INV_WRITE_SHIELD__.forEach(function(v,k){if(!v||v.exp<now)window.__BISTRO_INV_WRITE_SHIELD__.delete(k)});'
    'if(window.__BISTRO_INV_WRITE_SHIELD__.size===0)return list;'
    'return list.map(function(it){'
    'if(!it||!it.id)return it;'
    'var k=String(it.id),cl=k.replace(/^(inv_|ing_)/,"").trim();'
    'var r=window.__BISTRO_INV_WRITE_SHIELD__.get(k)||window.__BISTRO_INV_WRITE_SHIELD__.get(cl);'
    'return r&&r.exp>=now&&r.item?r.item:it;'
    '});'
    '}catch{return list}'
    '};'
)

anchor_sanitize = 'window.__BISTRO_SANITIZE_INV_LIST__=function('
src = replace_exact(
    src,
    anchor_sanitize,
    shield_helpers + anchor_sanitize,
    "1. Inject Inventory Item Write Shield helpers"
)

# 2. Apply Write Shield inside Va.getInventory() right after __BISTRO_SANITIZE_INV_LIST__(y)
old_get_inv_san = 'if(typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function"){y=window.__BISTRO_SANITIZE_INV_LIST__(y)}'
new_get_inv_san = (
    'if(typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function"){y=window.__BISTRO_SANITIZE_INV_LIST__(y)}'
    'if(typeof window<"u"&&typeof window.__BISTRO_APPLY_INV_WRITE_SHIELD__=="function"){y=window.__BISTRO_APPLY_INV_WRITE_SHIELD__(y)}'
)
src = replace_exact(src, old_get_inv_san, new_get_inv_san, "2. Apply Write Shield in Va.getInventory")

# 3. Fix Va.bulkSyncInventory(t): merge into local cache instead of wiping catalog down to 1 item!
old_bulk_sync = (
    'bulkSyncInventory(t){if(!t||t.length===0)return 0;if(this.setLocalCache("inventory",t),!Nr())return t.length;'
)
new_bulk_sync = (
    'bulkSyncInventory(t){if(!t||t.length===0)return 0;'
    'try{'
    'if(typeof window<"u"&&typeof window.__BISTRO_MARK_INV_ITEM_WRITTEN__=="function"){t.forEach(x=>x&&window.__BISTRO_MARK_INV_ITEM_WRITTEN__(x,20000))}'
    'const _ex=this.getLocalCache("inventory");'
    'if(Array.isArray(_ex)&&_ex.length>t.length){'
    'const _byId=new Map(t.filter(x=>x&&x.id).map(x=>[String(x.id),x]));'
    'const _merged=_ex.map(x=>x&&x.id&&_byId.has(String(x.id))?_byId.get(String(x.id)):x);'
    't.forEach(x=>{if(x&&x.id&&!_ex.some(e=>e&&String(e.id)===String(x.id)))_merged.push(x)});'
    'this.setLocalCache("inventory",_merged)'
    '}else{this.setLocalCache("inventory",t)}'
    '}catch{this.setLocalCache("inventory",t)}'
    'if(!Nr())return t.length;'
)
src = replace_exact(src, old_bulk_sync, new_bulk_sync, "3. Fix Va.bulkSyncInventory cache merge + write shield")

# 4. Apply Write Shield inside SupabaseSyncManager Realtime (Zn.iniciarSuscripcionRealtime)
old_zn_rt_guard = 'if(n==="inventory"&&typeof window<"u"&&window.__BISTRO_HAS_PENDING_STOCK_OPS__&&window.__BISTRO_HAS_PENDING_STOCK_OPS__())return;'
new_zn_rt_guard = (
    'if(n==="inventory"&&typeof window<"u"&&((window.__BISTRO_HAS_PENDING_STOCK_OPS__&&window.__BISTRO_HAS_PENDING_STOCK_OPS__())||'
    '(window.__BISTRO_IS_INV_ITEM_SHIELDED__&&window.__BISTRO_IS_INV_ITEM_SHIELDED__(l.id))))return;'
)
src = replace_exact(src, old_zn_rt_guard, new_zn_rt_guard, "4. Apply Write Shield in SupabaseSyncManager Realtime")

# 5. Fix InventoryView realtime-stock-inventory (respect write shield, no raw ...ka.new clobber, normalize costs)
old_inv_rt = (
    'ka.eventType==="UPDATE"&&ka.new&&Ra(ja=>ja.map(Na=>{if(Na.id===ka.new.id){'
    'if(typeof window<"u"&&window.__BISTRO_HAS_PENDING_STOCK_OPS__&&window.__BISTRO_HAS_PENDING_STOCK_OPS__())return Na;'
    'const fr=Number(ka.new.current_stock!==void 0&&ka.new.current_stock!==null?ka.new.current_stock:ka.new.stock!==void 0&&ka.new.stock!==null?ka.new.stock:Na.currentStock),'
    'Ie=ka.new.data&&typeof ka.new.data=="object"&&ka.new.data.branchStock?ka.new.data.branchStock:null,'
    'oa=window.__BISTRO_NORM_BRANCH_STOCK__(Ie&&Object.keys(Ie).length>0?{...Na.branchStock||{},...Ie}:Na.branchStock,ka.new.branch_id||"branch-main",fr),'
    'Ia=Object.keys(oa).length>0?window.__BISTRO_CALC_CONSOLIDATED__(oa):fr,'
    'me=ka.new.data&&typeof ka.new.data=="object"?ka.new.data:{},'
    '_t=ka.new.selling_price_cup!==void 0&&ka.new.selling_price_cup!==null?Number(ka.new.selling_price_cup):Number(me.sellingPriceCUP??me.selling_price??Na.sellingPriceCUP??0),'
    'Bt=me.branchPrices||me.branch_prices||Na.branchPrices,'
    '$a=me.warehousePrices||Na.warehousePrices,'
    'sa=me.branchCosts||Na.branchCosts,'
    'Er=me.branchUnits||me.branch_units||Na.branchUnits,'
    'Qa=me.branchUnitConversions||me.branch_unit_conversions||Na.branchUnitConversions;'
    'return{...Na,...me,...ka.new,branchPrices:Bt,branch_prices:Bt,warehousePrices:$a,branchCosts:sa,branchUnits:Er,branchUnitConversions:Qa,sellingPriceCUP:_t,selling_price:_t,price:_t,selling_price_cup:_t>0?_t:null,currentStock:Ia,current_stock:Ia,branchStock:oa,totalValue:+(Ia*(Na.costPerUnit||Na.costCUP||Number(ka.new.cost_cup)||0)).toFixed(2)}}return Na}))'
)
new_inv_rt = (
    'ka.eventType==="UPDATE"&&ka.new&&Ra(ja=>ja.map(Na=>{if(Na.id===ka.new.id){'
    'if(typeof window<"u"&&((window.__BISTRO_HAS_PENDING_STOCK_OPS__&&window.__BISTRO_HAS_PENDING_STOCK_OPS__())||(window.__BISTRO_IS_INV_ITEM_SHIELDED__&&window.__BISTRO_IS_INV_ITEM_SHIELDED__(ka.new.id))))return Na;'
    'const fr=Number(ka.new.current_stock!==void 0&&ka.new.current_stock!==null?ka.new.current_stock:ka.new.stock!==void 0&&ka.new.stock!==null?ka.new.stock:Na.currentStock),'
    'Ie=ka.new.data&&typeof ka.new.data=="object"&&ka.new.data.branchStock?ka.new.data.branchStock:null,'
    'oa=window.__BISTRO_NORM_BRANCH_STOCK__(Ie&&Object.keys(Ie).length>0?{...Na.branchStock||{},...Ie}:Na.branchStock,ka.new.branch_id||"branch-main",fr),'
    'Ia=Object.keys(oa).length>0?window.__BISTRO_CALC_CONSOLIDATED__(oa):fr,'
    'me=ka.new.data&&typeof ka.new.data=="object"?ka.new.data:{},'
    '_posRt=(...xs)=>{for(const x of xs){const _v=Number(x);if(Number.isFinite(_v)&&_v>0)return _v}return 0},'
    '_cCup=_posRt(ka.new.cost_cup,me.costPerUnit,me.costCUP,me.cost_cup,Na.costPerUnit,Na.costCUP),'
    '_wCup=_posRt(me.weightedCostCUP,_cCup,Na.weightedCostCUP),'
    '_t=_posRt(ka.new.selling_price_cup,me.sellingPriceCUP,me.selling_price,Na.sellingPriceCUP),'
    'Bt=me.branchPrices||me.branch_prices||Na.branchPrices,'
    '$a=me.warehousePrices||Na.warehousePrices,'
    'sa=me.branchCosts||Na.branchCosts,'
    'Er=me.branchUnits||me.branch_units||Na.branchUnits,'
    'Qa=me.branchUnitConversions||me.branch_unit_conversions||Na.branchUnitConversions,'
    '_upd={...Na,...me,id:ka.new.id||Na.id,name:ka.new.name||me.name||Na.name,sku:ka.new.sku||me.sku||Na.sku,unit:ka.new.unit||me.unit||Na.unit,branchPrices:Bt,branch_prices:Bt,warehousePrices:$a,branchCosts:sa,branchWeightedCosts:me.branchWeightedCosts||Na.branchWeightedCosts,branchLastCosts:me.branchLastCosts||Na.branchLastCosts,branchFifoBatches:me.branchFifoBatches||Na.branchFifoBatches,fifoBatches:Array.isArray(me.fifoBatches)?me.fifoBatches:Na.fifoBatches,branchUnits:Er,branchUnitConversions:Qa,costPerUnit:_cCup,costCUP:_cCup,cost_cup:_cCup,weightedCostCUP:_wCup,sellingPriceCUP:_t,selling_price:_t,price:_t,selling_price_cup:_t>0?_t:null,currentStock:Ia,current_stock:Ia,branchStock:oa,totalValue:+(Ia*_cCup).toFixed(2)};'
    'return typeof window<"u"&&typeof window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__=="function"?window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__(_upd):_upd}return Na}))'
)
src = replace_exact(src, old_inv_rt, new_inv_rt, "5. Fix InventoryView realtime-stock-inventory")

# 6. Fix App.tsx qe() inventory overwrite + focus/visibilitychange throttle on Android WebView
old_app_qe_inv = 'Array.isArray(et.inventory)&&et.inventory.length>0&&(nt(et.inventory),window.__BISTRO_PERSIST_CONSOLIDATED__(et.inventory))'
new_app_qe_inv = (
    'Array.isArray(et.inventory)&&et.inventory.length>0&&nt(prev=>{'
    'let _nx=typeof window<"u"&&typeof window.__BISTRO_MERGE_PRESERVE_PENDING__=="function"?window.__BISTRO_MERGE_PRESERVE_PENDING__("inventory",et.inventory,prev):et.inventory;'
    'if(typeof window<"u"&&typeof window.__BISTRO_APPLY_INV_WRITE_SHIELD__=="function")_nx=window.__BISTRO_APPLY_INV_WRITE_SHIELD__(_nx);'
    'try{if(Array.isArray(prev)&&prev.length===_nx.length&&JSON.stringify(prev)===JSON.stringify(_nx))return prev}catch{}'
    'try{window.__BISTRO_PERSIST_CONSOLIDATED__&&window.__BISTRO_PERSIST_CONSOLIDATED__(_nx)}catch{}'
    'return _nx})'
)
src = replace_exact(src, old_app_qe_inv, new_app_qe_inv, "6a. App.tsx qe() shielded & equality-checked inventory update")

old_app_focus = (
    'const et=()=>{(document.visibilityState==="visible"||document.hasFocus())&&(qe(),Zn.procesarColaDeSubida())};'
    'window.addEventListener("focus",et),document.addEventListener("visibilitychange",et),'
    'tt=setInterval(()=>{navigator.onLine&&(document.visibilityState==="visible"||!document.hidden)&&qe()},15e3)'
)
new_app_focus = (
    'let _lastFocusSyncTs=0;'
    'const _isEditingField=()=>{try{const _ae=document.activeElement;if(!_ae)return!1;const _t=String(_ae.tagName||"").toUpperCase();return _t==="INPUT"||_t==="SELECT"||_t==="TEXTAREA"||!!_ae.isContentEditable}catch{return!1}};'
    'const et=()=>{if(_isEditingField())return;const _now=Date.now();if(_now-_lastFocusSyncTs<12000)return;if(document.visibilityState==="visible"||document.hasFocus()){_lastFocusSyncTs=_now,qe(),Zn.procesarColaDeSubida()}};'
    'window.addEventListener("focus",et),document.addEventListener("visibilitychange",et),'
    'tt=setInterval(()=>{if(!navigator.onLine||_isEditingField())return;(document.visibilityState==="visible"||!document.hidden)&&qe()},15e3)'
)
src = replace_exact(src, old_app_focus, new_app_focus, "6b. App.tsx throttle focus sync & skip while editing input/select")

# Also make App.tsx subscribeProducts equality-checked + shielded so it never causes redundant jumps
old_app_sub_prod = (
    'et=Va.subscribeProducts(La=>{if(Array.isArray(La)&&La.length>0){nt(gr=>{const zr=window.__BISTRO_MERGE_PRESERVE_PENDING__?window.__BISTRO_MERGE_PRESERVE_PENDING__("inventory",La,gr):La;try{localStorage.setItem("cache_inventory",JSON.stringify(zr)),localStorage.setItem("bistro_inventory",JSON.stringify(zr))}catch{}return zr})}})'
)
new_app_sub_prod = (
    'et=Va.subscribeProducts(La=>{if(Array.isArray(La)&&La.length>0){nt(gr=>{let zr=window.__BISTRO_MERGE_PRESERVE_PENDING__?window.__BISTRO_MERGE_PRESERVE_PENDING__("inventory",La,gr):La;if(typeof window<"u"&&typeof window.__BISTRO_APPLY_INV_WRITE_SHIELD__=="function")zr=window.__BISTRO_APPLY_INV_WRITE_SHIELD__(zr);try{if(Array.isArray(gr)&&gr.length===zr.length&&JSON.stringify(gr)===JSON.stringify(zr))return gr}catch{}try{localStorage.setItem("cache_inventory",JSON.stringify(zr)),localStorage.setItem("bistro_inventory",JSON.stringify(zr))}catch{}return zr})}})'
)
src = replace_exact(src, old_app_sub_prod, new_app_sub_prod, "6c. App.tsx subscribeProducts shielded & equality-checked")

# 7. Fix InventoryView Edit Product ("Ficha Stock") Save ($t):
#    7a: Update active FIFO batches & branchWeightedCosts when user explicitly edits Costo Unitario
#        (both in single-branch mode AND in "all" mode!)
old_inv_edit_else = (
    'else if(_effHe>0&&Me!=="all"){Da[_e]=+_effHe.toFixed(4),Ca.length<=1&&(Zt[_e]=+_effHe.toFixed(4));if(Ca.length===1&&_convRatios[_e]){la[_e]=Ca.map(Mr=>({...Mr,unitCostCUP:+_effHe.toFixed(4),costPerUnit:+_effHe.toFixed(4),unitCostUSD:+(_effHe/(Yt||970)).toFixed(4)}));Sa=window.__BISTRO_SORT_FIFO_ASC__?window.__BISTRO_SORT_FIFO_ASC__([...Xt,...la[_e]]):[...Xt,...la[_e]]}}else if(He>0&&Me==="all"&&!_convRatios[_e]&&Number(Qt[_e]||1)<=1.0001){Da[_e]=+He.toFixed(4),Ca.length<=1&&(Zt[_e]=+He.toFixed(4))}'
)
new_inv_edit_else = (
    'else if(_effHe>0&&Me!=="all"){'
    'const _manualCostEdit=Math.abs(_effHe-_origHeForMe)>=0.0001||Math.abs(_effHe-_rawPrevBrCostMe)>=0.0001||!!_convRatios[_e];'
    'ba[_e]=+_effHe.toFixed(4),Da[_e]=+_effHe.toFixed(4);'
    'if(_manualCostEdit||Ca.length<=1){'
    'Zt[_e]=+_effHe.toFixed(4);'
    '_appliedConvMap[_e]=Number(Qt[_e]||1);'
    'if(Ca.length>0){'
    'la[_e]=Ca.map(Mr=>({...Mr,branchId:Mr.branchId||_e,unitCostCUP:+_effHe.toFixed(4),costPerUnit:+_effHe.toFixed(4),unitCostUSD:+(_effHe/(Yt||970)).toFixed(4)}));'
    'Sa=window.__BISTRO_SORT_FIFO_ASC__?window.__BISTRO_SORT_FIFO_ASC__([...Xt,...la[_e]]):[...Xt,...la[_e]]'
    '}'
    '}'
    '}else if(He>0&&Me==="all"){'
    'const _allCostEdited=Math.abs(He-_origHeForMe)>=0.0001;'
    'if(_allCostEdited){'
    '(A&&A.length>0?A:c||[]).forEach(Mr=>{if(!Mr||!Mr.id)return;const _bid=String(Mr.id),_bf=Number(Qt[_bid]||1)||1,_bc=_bf>1.0001?+(He/_bf).toFixed(4):+He.toFixed(4);ba[_bid]=_bc,Zt[_bid]=_bc,Da[_bid]=_bc,_appliedConvMap[_bid]=_bf;if(Array.isArray(la[_bid])){la[_bid]=la[_bid].map(_b=>_b&&typeof _b=="object"?{..._b,branchId:_b.branchId||_bid,unitCostCUP:_bc,costPerUnit:_bc,unitCostUSD:+(_bc/(Yt||970)).toFixed(4)}:_b)}});'
    'Sa=Sa.map(_b=>{if(!_b||typeof _b!="object")return _b;const _bid=String(_b.branchId||"");const _bf=_bid?Number(Qt[_bid]||1)||1:1;const _bc=_bf>1.0001?+(He/_bf).toFixed(4):+He.toFixed(4);return{..._b,unitCostCUP:_bc,costPerUnit:_bc,unitCostUSD:+(_bc/(Yt||970)).toFixed(4)}});'
    '}else if(!_convRatios[_e]&&Number(Qt[_e]||1)<=1.0001){Da[_e]=+He.toFixed(4),Ca.length<=1&&(Zt[_e]=+He.toFixed(4))}'
    '}'
)
src = replace_exact(src, old_inv_edit_else, new_inv_edit_else, "7a. InventoryView Edit Save updates FIFO batches & branch costs on manual cost edit")

#    7b: Send _savedBaseCost (NOT branch-fractional He) to Supabase cost_cup, and mark write shield!
old_inv_edit_cloud = (
    'Qr=lt.map(Mr=>Mr.id===sa?mn:Mr);Ra(Qr),b(Qr);'
)
new_inv_edit_cloud = (
    'Qr=lt.map(Mr=>Mr.id===sa?mn:Mr);'
    'typeof window<"u"&&typeof window.__BISTRO_MARK_INV_ITEM_WRITTEN__=="function"&&window.__BISTRO_MARK_INV_ITEM_WRITTEN__(mn,20000);'
    'Ra(Qr),b(Qr);'
)
src = replace_exact(src, old_inv_edit_cloud, new_inv_edit_cloud, "7b. Mark InventoryView edited item in write shield")

old_inv_edit_fn = (
    'cost_cup:He,cost_usd:me,selling_price_cup:Fe>0?Fe:null,selling_price_usd:Le>0?Le:null,supplier_name:le.supplierName.trim()||null,location:le.location||null,status:oa,data:mn,updated_at:Br};'
    'let{error:Or}=await Mr.from("inventory").update(fn).eq("id",sa);'
    'if(Or&&ks(Or)&&(Mr=Is(),Or=(await Mr.from("inventory").update(fn).eq("id",sa)).error),Or){'
    'console.warn("[InventoryView] Full update notice, retrying base payload:",Or.message);'
    'const Mn={name:le.name.trim(),sku:Ia,current_stock:Number(vt),cost_cup:He,selling_price_cup:Fe>0?Fe:null,data:mn,updated_at:Br};'
)
new_inv_edit_fn = (
    'cost_cup:_savedBaseCost,cost_usd:+(_savedBaseCost/(Yt||970)).toFixed(4),selling_price_cup:Fe>0?Fe:null,selling_price_usd:Le>0?Le:null,supplier_name:le.supplierName.trim()||null,location:le.location||null,status:oa,data:mn,updated_at:Br};'
    'let{error:Or}=await Mr.from("inventory").update(fn).eq("id",sa);'
    'if(Or&&ks(Or)&&(Mr=Is(),Or=(await Mr.from("inventory").update(fn).eq("id",sa)).error),Or){'
    'console.warn("[InventoryView] Full update notice, retrying base payload:",Or.message);'
    'const Mn={name:le.name.trim(),sku:Ia,current_stock:Number(vt),cost_cup:_savedBaseCost,selling_price_cup:Fe>0?Fe:null,data:mn,updated_at:Br};'
)
src = replace_exact(src, old_inv_edit_fn, new_inv_edit_fn, "7c. Send _savedBaseCost to Supabase cost_cup in InventoryView Edit Save")

#    7d: Also mark write shield in InventoryView Adjust Stock (Qt)
old_adj_shield = 'const K=lt.map(_e=>{if(_e.id===ka){const Ze=_e.minStock||0;let Nt="optimal";return Ze>0&&(me<=Ze*.5?Nt="critical":me<=Ze&&(Nt="low")),{..._e,...Qt,status:Nt}}return _e});Ra(K),b(K);'
new_adj_shield = 'const K=lt.map(_e=>{if(_e.id===ka){const Ze=_e.minStock||0;let Nt="optimal";return Ze>0&&(me<=Ze*.5?Nt="critical":me<=Ze&&(Nt="low")),{..._e,...Qt,status:Nt}}return _e});try{const _adjSaved=K.find(_x=>_x&&_x.id===ka);_adjSaved&&typeof window<"u"&&typeof window.__BISTRO_MARK_INV_ITEM_WRITTEN__=="function"&&window.__BISTRO_MARK_INV_ITEM_WRITTEN__(_adjSaved,20000)}catch{}Ra(K),b(K);'
src = replace_exact(src, old_adj_shield, new_adj_shield, "7d. Mark InventoryView Adjust Stock item in write shield")

# 8. Fix BranchesTransfersView (IAe) transfer execution (Ct):
#    8a: Heal stale unconverted destination cost & batches even when _destConvChanged is false
old_tr_jr = (
    '_rawJr=wt(vr,J)||Number(vr.branchCosts?.[J])||rt,'
    'jr=_destConvChanged&&_rawJr>0?+(_rawJr*_destRescaleRatio).toFixed(4):_rawJr;'
)
new_tr_jr = (
    '_rawJr=wt(vr,J)||Number(vr.branchCosts?.[J])||rt,'
    'jr=_destConvChanged&&_rawJr>0?+(_rawJr*_destRescaleRatio).toFixed(4):(!_destConvChanged&&_newDestConv>1.0001&&rt>0&&_rawJr>rt*Math.max(1.8,_newDestConv*.35)?+(_rawJr/_newDestConv).toFixed(4):_rawJr);'
)
src = replace_exact(src, old_tr_jr, new_tr_jr, "8a. Heal unconverted destination cost jr during transfer")

old_tr_sn = (
    'let _fx=typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"&&_xc>0?window.__BISTRO_CORRECT_BRANCH_COST__(_xc,vr,J):_xc;'
    'if(_destConvChanged&&_fx>0)_fx=+(_fx*_destRescaleRatio).toFixed(4);'
)
new_tr_sn = (
    'let _fx=typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"&&_xc>0?window.__BISTRO_CORRECT_BRANCH_COST__(_xc,vr,J):_xc;'
    'if(_destConvChanged&&_fx>0)_fx=+(_fx*_destRescaleRatio).toFixed(4);'
    'else if(!_destConvChanged&&_newDestConv>1.0001&&rt>0&&_fx>rt*Math.max(1.8,_newDestConv*.35))_fx=+(_fx/_newDestConv).toFixed(4);'
)
src = replace_exact(src, old_tr_sn, new_tr_sn, "8b. Heal unconverted destination FIFO batches during transfer")

#    8c: Mark transferred items in write shield AND include cost_cup in Ct Supabase update
old_tr_cloud_upd = (
    'for(const rt of Te){const aa=Nn.find(Ka=>Ka.id===rt.itemId);if(aa){const Ka=Dd(aa);await Kr.from("inventory").update({current_stock:aa.currentStock,data:Ka,updated_at:vr}).eq("id",aa.id)}}'
)
new_tr_cloud_upd = (
    'for(const rt of Te){const aa=Nn.find(Ka=>Ka.id===rt.itemId);if(aa){typeof window<"u"&&typeof window.__BISTRO_MARK_INV_ITEM_WRITTEN__=="function"&&window.__BISTRO_MARK_INV_ITEM_WRITTEN__(aa,20000);const Ka=Dd(aa);await Kr.from("inventory").update({current_stock:aa.currentStock,cost_cup:Number(aa.cost_cup||aa.costCUP||aa.costPerUnit||0),data:Ka,updated_at:vr}).eq("id",aa.id)}}'
)
src = replace_exact(src, old_tr_cloud_upd, new_tr_cloud_upd, "8c. Mark transferred items in write shield & sync cost_cup")

#    8d: Also mark write shield synchronously right when Kr is constructed inside Nn (covers offline mode too!)
old_tr_persist = 'const vr=JSON.stringify(Kr);localStorage.setItem("contaresto_inventory_"+J,vr)'
new_tr_persist = 'try{if(typeof window<"u"&&typeof window.__BISTRO_MARK_INV_ITEM_WRITTEN__=="function"){Te.forEach(_ti=>{const _f=Kr.find(_x=>_x&&_x.id===_ti.itemId);_f&&window.__BISTRO_MARK_INV_ITEM_WRITTEN__(_f,20000)})}}catch{}const vr=JSON.stringify(Kr);localStorage.setItem("contaresto_inventory_"+J,vr)'
src = replace_exact(src, old_tr_persist, new_tr_persist, "8d. Mark transferred items in write shield immediately (offline + online)")

# 9. Guard InventoryView Edit Modal's base cost resolution so if _savedBaseCost is corrupted to fractional cost
#    when a factor-1 branch exists, __BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__ heals top-level costPerUnit/costCUP too
#    AND ensure __BISTRO_IS_UNCONVERTED_BRANCH_COST__ doesn't skip healing when _branchCostConvApplied was wrongly
#    stamped on an unconverted bottle cost whose value still equals base.cost (~1x) while sp > 0 && c > sp*1.15!
old_applied_check = (
    'var applied=p._branchCostConvApplied&&Number(p._branchCostConvApplied[y]);'
    'if(Number.isFinite(applied)&&Math.abs(applied-k)<1e-4)return!1;'
)
new_applied_check = (
    'var sp0=Number((p.branchPrices&&p.branchPrices[y])??(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].retailPriceCUP)??p.sellingPriceCUP??p.selling_price_cup??p.selling_price??0);'
    'if(Number.isFinite(sp0)&&sp0>0&&c>sp0*1.15&&c>=base.cost*.65&&c>exp*Math.max(1.8,k*.35))return!0;'
    'var applied=p._branchCostConvApplied&&Number(p._branchCostConvApplied[y]);'
    'if(Number.isFinite(applied)&&Math.abs(applied-k)<1e-4)return!1;'
)
src = replace_exact(src, old_applied_check, new_applied_check, "9. Heal unconverted cost exceeding selling price even if _branchCostConvApplied was stamped earlier")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
