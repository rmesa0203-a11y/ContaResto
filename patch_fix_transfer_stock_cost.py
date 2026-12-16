#!/usr/bin/env python3
"""
Critical fix for BistroConta POS (`assets/index-DCC2oYkl.js`):
Align Stock Transfer cost resolution 100% with Stock (`InventoryView` / `__BISTRO_CALC_VALUATION__`):
  1. Expand `__BISTRO_CALC_VALUATION__` global fallback to include `cost_per_unit`,
     `fifoCostCUP`, `lastPurchaseCost`, `lastCost`, and `warehousePrices[f].costCUP`.
  2. Upgrade `__BISTRO_RESOLVE_BRANCH_UNIT_COST__` to query `__BISTRO_CALC_VALUATION__`
     first (honoring active FIFO batches, branch unit conversions, and configured
     valuation method: weighted / fifo / last) and NEVER short-circuit on `0` with `??`.
  3. Upgrade `BranchesTransfersView` (`IAe`):
     - `wt(Ge, ma)` resolves the exact Stock cost via `__BISTRO_CALC_VALUATION__(Ge, ma, Dt(Ge, ma))`
       with active valuation method, falling back safely without `0 ?? ...` traps.
     - `Ct` uses exact `wt(vr, ge)` / `wt(vr, J)` (never `0 ?? ...`), adds `branchId: J`
       on new transfer FIFO lot `_n`, zeros ghost leftover `quantityRemaining` on `Sn`
       when destination stock `Xa <= 0`, keeps `fifoBatches` synced with `branchFifoBatches`,
       never locks origin `branchCosts[ge]` to `0`, and recomputes `totalValue`.
  4. Ensure `App.tsx` `IAe` `onUpdateInventory` syncs cost/unit/conversion updates to Supabase.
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


# 1. Expand __BISTRO_CALC_VALUATION__ global cost fallback so snake_case / warehousePrices costs are never missed
old_val_glob = 'var globCost=_n(p&&(p.costPerUnit||p.cost_cup||p.costCUP||p.weightedCostCUP));'
new_val_glob = (
    'var globCost=_n(p&&(p.costPerUnit||p.cost_per_unit||p.cost_cup||p.costCUP||p.weightedCostCUP||p.fifoCostCUP||p.lastPurchaseCost||p.lastCost||(!isAll&&p.warehousePrices&&p.warehousePrices[f]&&(p.warehousePrices[f].costCUP||p.warehousePrices[f].costPerUnit))));'
)
src = replace_exact(src, old_val_glob, new_val_glob, "1. __BISTRO_CALC_VALUATION__ expanded global cost fallback")

# 2. Upgrade __BISTRO_RESOLVE_BRANCH_UNIT_COST__ to consult __BISTRO_CALC_VALUATION__ first & avoid `0 ??` bug
old_resolve = (
    'window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=function(p,f){'
    'if(!p||typeof p!="object")return 0;'
    'var y=f&&f!=="all"?String(f):"";'
    'if(y){'
    'var N=Number(p.branchCosts&&p.branchCosts[y]);if(Number.isFinite(N)&&N>0)return window.__BISTRO_CORRECT_BRANCH_COST__(N,p,y);'
    'var E=Number(p.branchWeightedCosts&&p.branchWeightedCosts[y]);if(Number.isFinite(E)&&E>0)return window.__BISTRO_CORRECT_BRANCH_COST__(E,p,y);'
    'var g=Number(p.branchLastCosts&&p.branchLastCosts[y]);if(Number.isFinite(g)&&g>0)return window.__BISTRO_CORRECT_BRANCH_COST__(g,p,y);'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,y),C=window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p).cost||Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??0)||0;'
    'if(Number.isFinite(k)&&k>1&&C>0)return+(C/k).toFixed(4)}'
    'return Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??0)||0},'
)

new_resolve = (
    'window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=function(p,f){'
    'if(!p||typeof p!="object")return 0;'
    'var _pos=function(){for(var i=0;i<arguments.length;i++){var v=Number(arguments[i]);if(Number.isFinite(v)&&v>0)return v}return 0};'
    'var _vm="weighted";try{var _ls=localStorage.getItem("bistro_inventory_valuation_method")||localStorage.getItem("inventory_valuation_method");if(_ls)_vm=_ls;else{var _st=localStorage.getItem("bistro_settings");if(_st){var _sp=JSON.parse(_st);if(_sp&&_sp.inventoryValuation)_vm=_sp.inventoryValuation}}}catch{}'
    'var y=f&&f!=="all"?String(f):"";'
    'if(typeof window.__BISTRO_CALC_VALUATION__=="function"){'
    'var _v=window.__BISTRO_CALC_VALUATION__(p,y||"all");'
    'if(_v){var _vc=_vm==="fifo"?_pos(_v.fifoUnitCost,_v.weightedUnitCost,_v.lastUnitCost):_vm==="last"?_pos(_v.lastUnitCost,_v.weightedUnitCost,_v.fifoUnitCost):_pos(_v.weightedUnitCost,_v.fifoUnitCost,_v.lastUnitCost);if(_vc>0)return _vc}}'
    'if(y){'
    'var N=_pos(p.branchWeightedCosts&&p.branchWeightedCosts[y],p.branchCosts&&p.branchCosts[y],p.branchLastCosts&&p.branchLastCosts[y],p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].costCUP,p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].costPerUnit);'
    'if(N>0)return window.__BISTRO_CORRECT_BRANCH_COST__(N,p,y);'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,y),C=_pos(window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p).cost,p.costPerUnit,p.cost_per_unit,p.costCUP,p.cost_cup,p.weightedCostCUP,p.fifoCostCUP,p.lastPurchaseCost,p.lastCost);'
    'if(Number.isFinite(k)&&k>1&&C>0)return+(C/k).toFixed(4);if(C>0)return C}'
    'return _pos(p.costPerUnit,p.cost_per_unit,p.costCUP,p.cost_cup,p.weightedCostCUP,p.fifoCostCUP,p.lastPurchaseCost,p.lastCost)},'
)
src = replace_exact(src, old_resolve, new_resolve, "2. __BISTRO_RESOLVE_BRANCH_UNIT_COST__ synced with Stock valuation")

# 3. Upgrade IAe wt(Ge, ma) to match InventoryView (Stock) bit-for-bit
old_wt = (
    'wt=(Ge,ma)=>{if(!Ge)return 0;'
    'const Ha=window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(Ge,ma):0;'
    'if(Number.isFinite(Ha)&&Ha>0)return Ha;'
    'const ya=Number(Ge.costPerUnit??Ge.cost_cup??Ge.costCUP??0);'
    'if(Number.isFinite(ya)&&ya>0)return ya;'
    'const ua=Number(Ge.costUSD??Ge.cost_usd??0);'
    'return Number.isFinite(ua)&&ua>0?ua*(Number(C?.usdRateCUP)||970):Number.isFinite(ya)?ya:0},'
)
new_wt = (
    'wt=(Ge,ma)=>{if(!Ge)return 0;'
    'const _pos=(...xs)=>{for(const x of xs){const n=Number(x);if(Number.isFinite(n)&&n>0)return n}return 0};'
    'let _vm="weighted";try{const _ls=localStorage.getItem("bistro_inventory_valuation_method")||localStorage.getItem("inventory_valuation_method");if(_ls)_vm=_ls;else{const _st=localStorage.getItem("bistro_settings");if(_st){const _sp=JSON.parse(_st);if(_sp&&_sp.inventoryValuation)_vm=_sp.inventoryValuation}}}catch{}'
    'if(typeof window.__BISTRO_CALC_VALUATION__=="function"){'
    'const _q=ma&&ma!=="all"?Dt(Ge,ma):void 0;'
    'const _val=window.__BISTRO_CALC_VALUATION__(Ge,ma||"all",_q);'
    'if(_val){const _c=_vm==="fifo"?_pos(_val.fifoUnitCost,_val.weightedUnitCost,_val.lastUnitCost):_vm==="last"?_pos(_val.lastUnitCost,_val.weightedUnitCost,_val.fifoUnitCost):_pos(_val.weightedUnitCost,_val.fifoUnitCost,_val.lastUnitCost);if(_c>0)return _c}}'
    'const Ha=window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(Ge,ma):0;'
    'if(Number.isFinite(Ha)&&Ha>0)return Ha;'
    'const _cf=ma&&ma!=="all"&&window.__BISTRO_GET_BRANCH_CONV_FACTOR__?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(Ge,ma):1;'
    'const ya=_pos(Ge.costPerUnit,Ge.cost_per_unit,Ge.cost_cup,Ge.costCUP,Ge.weightedCostCUP,Ge.fifoCostCUP,Ge.lastPurchaseCost,Ge.lastCost);'
    'if(ya>0)return _cf>1.0001?+(ya/_cf).toFixed(4):ya;'
    'const ua=_pos(Ge.costUSD,Ge.cost_usd);'
    'if(ua>0){const _usdCup=ua*(Number(C?.usdRateCUP)||970);return _cf>1.0001?+(_usdCup/_cf).toFixed(4):+_usdCup.toFixed(4)}'
    'return 0},'
)
src = replace_exact(src, old_wt, new_wt, "3. IAe wt(Ge, ma) matches Stock __BISTRO_CALC_VALUATION__")

# 4. Fix Ct transfer execution:
#    - Never allow 0 to block wt(vr, ge) via `??`
#    - Resolve destination existing cost `_rawJr` with `wt(vr, J)` (exact Stock valuation)
#    - Zero ghost batches on destination if `Xa <= 0.0001`, add `branchId: J` on `_n`
#    - Keep `fifoBatches` synced with `branchFifoBatches`
#    - Never lock origin `branchCosts[ge]` to 0
#    - Recompute `totalValue` cleanly
old_ct_korig = '_kOrigCost=Number(Kr.costUnitCUP??wt(vr,ge)),'
new_ct_korig = '_kOrigCost=Number(Kr.costUnitCUP)>0?Number(Kr.costUnitCUP):wt(vr,ge),'
src = replace_exact(src, old_ct_korig, new_ct_korig, "4a. Ct Ja positive origin cost resolution")

old_ct_nn_block = (
    'st=Number(cn.costUnitCUP??wt(vr,ge)),'
    'rt=cn.destCostUnitCUP!=null&&Number(cn.destCostUnitCUP)>0?+Number(cn.destCostUnitCUP).toFixed(4):(Ra>0?+(st/Ra).toFixed(4):st),'
    '_chosenDestUnit=cn.destUnit||We(vr,J)||vr.unit||"unidades",'
    '_cuFn=u=>window.__BISTRO_CANON_UNIT_SIMPLE__?window.__BISTRO_CANON_UNIT_SIMPLE__(u):String(u||"").toLowerCase().trim(),'
    '_prevDestConv=typeof window.__BISTRO_GET_BRANCH_CONV_FACTOR__=="function"?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(vr,J):1,'
    '_origBranchConv=typeof window.__BISTRO_GET_BRANCH_CONV_FACTOR__=="function"?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(vr,ge):1,'
    '_newDestConv=_cuFn(_chosenDestUnit)===_cuFn(vr.unit||"unidades")?1:+(Math.max(0.0001,_origBranchConv*Ra)).toFixed(6),'
    '_destConvChanged=Math.abs(_newDestConv-_prevDestConv)>1e-4||_cuFn(_chosenDestUnit)!==_cuFn(We(vr,J)||""),'
    '_destRescaleRatio=_destConvChanged&&_newDestConv>0?(_prevDestConv/_newDestConv):1,'
    'aa=Dt(vr,ge),Ka=Math.max(0,+(aa-lt).toFixed(4)),Xa=Dt(vr,J),da=+(Xa+pa).toFixed(4),'
    '_rawJr=(typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(vr,J):0)||Number(vr.branchCosts?.[J]??rt),'
    'jr=_destConvChanged&&_rawJr>0?+(_rawJr*_destRescaleRatio).toFixed(4):_rawJr;'
    'let Sr="dual";try{const xr=localStorage.getItem("bistro_inventory_valuation_method")||localStorage.getItem("inventory_valuation_method");if(xr)Sr=xr;else{const Vr=localStorage.getItem("bistro_settings");if(Vr){const Aa=JSON.parse(Vr);Aa.inventoryValuation&&(Sr=Aa.inventoryValuation)}}}catch{}'
    'const Gr=Xa+pa>0?+((Xa*jr+pa*rt)/(Xa+pa)).toFixed(4):rt,'
    'Sn=(Array.isArray(vr.branchFifoBatches?.[J])?[...vr.branchFifoBatches[J]]:Array.isArray(vr.fifoBatches)?vr.fifoBatches.filter(xr=>xr&&String(xr.branchId||"")===String(J)):[]).filter(xr=>xr&&typeof xr=="object").map(xr=>{const _xc=Number(xr.unitCostCUP??xr.costPerUnit??0);let _fx=typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"&&_xc>0?window.__BISTRO_CORRECT_BRANCH_COST__(_xc,vr,J):_xc;if(_destConvChanged&&_fx>0)_fx=+(_fx*_destRescaleRatio).toFixed(4);return _fx!==_xc?{...xr,unitCostCUP:_fx,costPerUnit:_fx}:xr}),'
    '_n={id:`lote-tr-${Date.now()}-${Math.random().toString(36).slice(2,6)}`,date:ua,entryTimestamp:Date.now(),originalQuantity:pa,quantityRemaining:pa,quantity:pa,unitCostCUP:rt,costPerUnit:rt,transferRef:ya,originBranchId:ge,destinationBranchId:J};Sn.push(_n);'
)

new_ct_nn_block = (
    'st=Number(cn.costUnitCUP)>0?Number(cn.costUnitCUP):wt(vr,ge),'
    'rt=cn.destCostUnitCUP!=null&&Number(cn.destCostUnitCUP)>0?+Number(cn.destCostUnitCUP).toFixed(4):(Ra>0?+(st/Ra).toFixed(4):st),'
    '_chosenDestUnit=cn.destUnit||We(vr,J)||vr.unit||"unidades",'
    '_cuFn=u=>window.__BISTRO_CANON_UNIT_SIMPLE__?window.__BISTRO_CANON_UNIT_SIMPLE__(u):String(u||"").toLowerCase().trim(),'
    '_prevDestConv=typeof window.__BISTRO_GET_BRANCH_CONV_FACTOR__=="function"?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(vr,J):1,'
    '_origBranchConv=typeof window.__BISTRO_GET_BRANCH_CONV_FACTOR__=="function"?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(vr,ge):1,'
    '_newDestConv=_cuFn(_chosenDestUnit)===_cuFn(vr.unit||"unidades")?1:+(Math.max(0.0001,_origBranchConv*Ra)).toFixed(6),'
    '_destConvChanged=Math.abs(_newDestConv-_prevDestConv)>1e-4||_cuFn(_chosenDestUnit)!==_cuFn(We(vr,J)||""),'
    '_destRescaleRatio=_destConvChanged&&_newDestConv>0?(_prevDestConv/_newDestConv):1,'
    'aa=Dt(vr,ge),Ka=Math.max(0,+(aa-lt).toFixed(4)),Xa=Dt(vr,J),da=+(Xa+pa).toFixed(4),'
    '_rawJr=wt(vr,J)||Number(vr.branchCosts?.[J])||rt,'
    'jr=_destConvChanged&&_rawJr>0?+(_rawJr*_destRescaleRatio).toFixed(4):_rawJr;'
    'let Sr="dual";try{const xr=localStorage.getItem("bistro_inventory_valuation_method")||localStorage.getItem("inventory_valuation_method");if(xr)Sr=xr;else{const Vr=localStorage.getItem("bistro_settings");if(Vr){const Aa=JSON.parse(Vr);Aa.inventoryValuation&&(Sr=Aa.inventoryValuation)}}}catch{}'
    'const Gr=Xa+pa>0?+((Xa*jr+pa*rt)/(Xa+pa)).toFixed(4):rt,'
    'Sn=(Array.isArray(vr.branchFifoBatches?.[J])?[...vr.branchFifoBatches[J]]:Array.isArray(vr.fifoBatches)?vr.fifoBatches.filter(xr=>xr&&String(xr.branchId||"")===String(J)):[]).filter(xr=>xr&&typeof xr=="object").map(xr=>{const _xc=Number(xr.unitCostCUP??xr.costPerUnit??0);let _fx=typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"&&_xc>0?window.__BISTRO_CORRECT_BRANCH_COST__(_xc,vr,J):_xc;if(_destConvChanged&&_fx>0)_fx=+(_fx*_destRescaleRatio).toFixed(4);const _base=Object.assign({},xr,{branchId:J,unitCostCUP:_fx,costPerUnit:_fx});return Xa<=0.0001?Object.assign(_base,{quantityRemaining:0,quantity:0}):_base}),'
    '_n={id:`lote-tr-${Date.now()}-${Math.random().toString(36).slice(2,6)}`,branchId:J,date:ua,entryTimestamp:Date.now(),originalQuantity:pa,quantityRemaining:pa,quantity:pa,unitCostCUP:rt,costPerUnit:rt,transferRef:ya,originBranchId:ge,destinationBranchId:J};Sn.push(_n);'
)
src = replace_exact(src, old_ct_nn_block, new_ct_nn_block, "4b. Ct exact Stock valuation, ghost-batch guard & branchId on transfer lot")

old_ct_ret_block = (
    'et=Object.assign({},vr.branchCosts||{},{[ge]:Number(vr.branchCosts?.[ge]??st),[J]:tt}),'
    'Rt=Object.assign({},vr.branchPrices||{});Rt[J]===void 0&&(Rt[J]=Number(vr.branchPrices?.[ge]??vr.selling_price??vr.sellingPriceCUP??vr.price??0));'
    'const ga=Object.assign({},vr.branchFifoBatches||{},{[ge]:Ve,[J]:Sn}),'
    'sr=localStorage.getItem("selected_branch_id")||"branch-1792458194300-3i4l",_destCf=_newDestConv,lr=J===sr&&_destCf<=1.0001,ar=J==="branch-main"&&_destCf<=1.0001,'
    '_nextWCosts=Object.assign({},vr.branchWeightedCosts||{},{[J]:Gr}),_nextLCosts=Object.assign({},vr.branchLastCosts||{},{[J]:rt}),'
    '_nextBrUnits=Object.assign({},vr.branchUnits||vr.branch_units||{},{[J]:_chosenDestUnit}),'
    '_nextBrConvs=Object.assign({},vr.branchUnitConversions||vr.branch_unit_conversions||{},{[J]:_newDestConv}),'
    '_nextApplied=Object.assign({},vr._branchCostConvApplied||{},{[J]:_newDestConv}),'
    '_nextWhPrices=Object.assign({},vr.warehousePrices||{},{[J]:{...(vr.warehousePrices&&vr.warehousePrices[J]||{}),unit:_chosenDestUnit,unitConversion:_newDestConv}});'
    'return{...vr,branchStock:qe,branchUnits:_nextBrUnits,branchUnitConversions:_nextBrConvs,_branchCostConvApplied:_nextApplied,warehousePrices:_nextWhPrices,branchCosts:et,branchWeightedCosts:_nextWCosts,branchLastCosts:_nextLCosts,branchPrices:Rt,branchFifoBatches:ga,currentStock:Object.values(qe).reduce((xr,Vr)=>xr+(Number(Vr)||0),0),costPerUnit:lr||ar?tt:vr.costPerUnit??tt,cost_cup:lr||ar?tt:vr.cost_cup??tt,costCUP:lr||ar?tt:vr.costCUP??tt,weightedCostCUP:lr||ar?Gr:vr.weightedCostCUP??Gr,fifoCostCUP:lr||ar?le:vr.fifoCostCUP??le,lastTransferCost:rt}'
)

new_ct_ret_block = (
    '_origValidCost=Number(vr.branchCosts?.[ge])>0?Number(vr.branchCosts[ge]):st,'
    'et=Object.assign({},vr.branchCosts||{},{[ge]:_origValidCost,[J]:tt}),'
    'Rt=Object.assign({},vr.branchPrices||{});Rt[J]===void 0&&(Rt[J]=Number(vr.branchPrices?.[ge]??vr.selling_price??vr.sellingPriceCUP??vr.price??0));'
    'const _VeTagged=Ve.map(xr=>xr&&typeof xr=="object"?Object.assign({},xr,{branchId:ge}):xr),'
    '_otherGlobalFifo=(Array.isArray(vr.fifoBatches)?vr.fifoBatches:[]).filter(xr=>xr&&typeof xr=="object"&&xr.branchId&&String(xr.branchId)!==String(ge)&&String(xr.branchId)!==String(J)),'
    '_nextGlobalFifo=[..._otherGlobalFifo,..._VeTagged,...Sn],'
    'ga=Object.assign({},vr.branchFifoBatches||{},{[ge]:_VeTagged,[J]:Sn}),'
    'sr=localStorage.getItem("selected_branch_id")||"branch-1792458194300-3i4l",_destCf=_newDestConv,lr=J===sr&&_destCf<=1.0001,ar=J==="branch-main"&&_destCf<=1.0001,'
    '_nextWCosts=Object.assign({},vr.branchWeightedCosts||{},{[J]:Gr}),_nextLCosts=Object.assign({},vr.branchLastCosts||{},{[J]:rt}),'
    '_nextBrUnits=Object.assign({},vr.branchUnits||vr.branch_units||{},{[J]:_chosenDestUnit}),'
    '_nextBrConvs=Object.assign({},vr.branchUnitConversions||vr.branch_unit_conversions||{},{[J]:_newDestConv}),'
    '_nextApplied=Object.assign({},vr._branchCostConvApplied||{},{[J]:_newDestConv}),'
    '_nextWhPrices=Object.assign({},vr.warehousePrices||{},{[J]:{...(vr.warehousePrices&&vr.warehousePrices[J]||{}),unit:_chosenDestUnit,unitConversion:_newDestConv}}),'
    '_nextItem={...vr,branchStock:qe,branchUnits:_nextBrUnits,branchUnitConversions:_nextBrConvs,_branchCostConvApplied:_nextApplied,warehousePrices:_nextWhPrices,branchCosts:et,branchWeightedCosts:_nextWCosts,branchLastCosts:_nextLCosts,branchPrices:Rt,branchFifoBatches:ga,fifoBatches:_nextGlobalFifo,currentStock:Object.values(qe).reduce((xr,Vr)=>xr+(Number(Vr)||0),0),costPerUnit:lr||ar?tt:(Number(vr.costPerUnit)>0?vr.costPerUnit:tt),cost_cup:lr||ar?tt:(Number(vr.cost_cup)>0?vr.cost_cup:tt),costCUP:lr||ar?tt:(Number(vr.costCUP)>0?vr.costCUP:tt),weightedCostCUP:lr||ar?Gr:(Number(vr.weightedCostCUP)>0?vr.weightedCostCUP:Gr),fifoCostCUP:lr||ar?le:(Number(vr.fifoCostCUP)>0?vr.fifoCostCUP:le),lastTransferCost:rt};'
    'return typeof window.__BISTRO_CALC_ITEM_VALUATION__=="function"?{..._nextItem,totalValue:window.__BISTRO_CALC_ITEM_VALUATION__(_nextItem,"all")}:_nextItem'
)
src = replace_exact(src, old_ct_ret_block, new_ct_ret_block, "4c. Ct sync fifoBatches, preserve positive origin cost & recompute totalValue")

# 5. App.tsx IAe onUpdateInventory: sync cost/unit/conversion changes to Supabase too
old_app_sync = (
    'const mt=Ve.filter($e=>{const le=We.find(tt=>tt.id===$e.id);return!le||le.currentStock!==$e.currentStock||JSON.stringify(le.branchStock)!==JSON.stringify($e.branchStock)});'
    'mt.length>0&&Va.bulkSyncInventory(mt).catch($e=>console.warn("Supabase transfer inventory sync:",$e))'
)
new_app_sync = (
    'const mt=Ve.filter($e=>{const le=We.find(tt=>tt.id===$e.id);return!le||le.currentStock!==$e.currentStock||JSON.stringify(le.branchStock)!==JSON.stringify($e.branchStock)||JSON.stringify(le.branchCosts||{})!==JSON.stringify($e.branchCosts||{})||JSON.stringify(le.branchUnits||{})!==JSON.stringify($e.branchUnits||{})||JSON.stringify(le.branchUnitConversions||{})!==JSON.stringify($e.branchUnitConversions||{})});'
    'mt.length>0&&Va.bulkSyncInventory(mt).catch($e=>console.warn("Supabase transfer inventory sync:",$e))'
)
src = replace_exact(src, old_app_sync, new_app_sync, "5. App.tsx transfer syncs updated costs/units/conversions to Supabase")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
