#!/usr/bin/env python3
"""
Fixes the exact root cause behind the $5,204.58 <-> $65,867.11 oscillation & wrong Stock cost:
  1. `__BISTRO_RESOLVE_BASE_UNIT_COST__`:
     - Was checking `cf <= 1.0001`, which wrongly included `cf = 0.066667` (1/15, tragos->unidades)
       as a "factor-1 branch" and returned `65867.1055` as the base cost!
     - Fixed to `Math.abs(cf - 1) <= 0.0001` (strictly factor-1 branches).
  2. `__BISTRO_CORRECT_BRANCH_COST__` & `__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__`:
     - Previously only checked `k > 1.0001` (bottle->tragos) and completely ignored `k < 0.9999`
       (tragos->unidades, like `k = 0.066667`).
     - Now handles BOTH `k > 1.0001` AND `0 < k < 0.9999`:
       * For `k < 0.9999` (`invK = 1/k`):
         - Detects over-multiplied costs (e.g. `$65,867.11` = bottle cost multiplied by 15 twice,
           far above `exp = base.cost / k = $5,204.58` and above selling price `$6,500`) and heals
           to sane `branchLastCosts[bk]` (`$5,204.583`) or `base.cost / k` (`$5,204.58`) or `c * k`.
         - Detects unconverted small-unit costs left in a big-unit branch (`c ~= base.cost`) and
           heals to `c / k`.
  3. `__BISTRO_CALC_VALUATION__` & `BranchesTransfersView.wt`:
     - Updated `_cf > 1.0001` checks to `_cf > 0 && Math.abs(_cf - 1) > 0.0001` so `< 1` branches
       also pass through `_fixC` and `globScaled`.
  4. `InventoryView` Edit Save (`$t`):
     - Prevents re-multiplying an already big-unit branch cost when changing factor to `< 1`
       (`_rat > 1.0001` while `_curBrC * _rat > _brSp * 1.5 && _curBrC <= _brSp * 1.15`).
  5. `App.tsx`:
     - Sanitizes initial `We` state from localStorage via `__BISTRO_SANITIZE_INV_LIST__`.
     - Sanitizes + shields + equality-checks `Zn.hidratarEstadoInicial`, `Zn.onTableUpdated`,
       and `No.onEvent("inventory_update")` so no background sync path can ever flip or flash
       an un-normalized inventory item.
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


# 1. Fix __BISTRO_RESOLVE_BASE_UNIT_COST__ (strictly Math.abs(cf - 1) <= 0.0001, NOT cf <= 1.0001!)
old_base_cf = 'var cf=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,bk);if(cf<=1.0001){'
new_base_cf = 'var cf=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,bk);if(Math.abs(cf-1)<=0.0001){'
src = replace_exact(src, old_base_cf, new_base_cf, "1. __BISTRO_RESOLVE_BASE_UNIT_COST__ strictly factor 1")

# 2. Upgrade __BISTRO_CORRECT_BRANCH_COST__ to handle BOTH k > 1.0001 AND 0 < k < 0.9999
old_correct = (
    'window.__BISTRO_CORRECT_BRANCH_COST__=function(val,p,f){'
    'var c=Number(val);if(!Number.isFinite(c)||c<=0)return 0;'
    'if(!p||typeof p!="object"||!f||f==="all")return c;'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,f);'
    'if(k>1.0001&&window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c,p,f,k)){return+(c/k).toFixed(4)}'
    'return c}'
)
new_correct = (
    'window.__BISTRO_CORRECT_BRANCH_COST__=function(val,p,f){'
    'var c=Number(val);if(!Number.isFinite(c)||c<=0)return 0;'
    'if(!p||typeof p!="object"||!f||f==="all")return c;'
    'var y=String(f);'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,y);'
    'if(k>1.0001&&window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c,p,y,k)){return+(c/k).toFixed(4)}'
    'if(k>0&&k<0.9999){'
    'var invK=1/k;'
    'var base=window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p);'
    'var exp=base.cost>0?base.cost/k:0;'
    'var sp=Number((p.branchPrices&&p.branchPrices[y])??(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].retailPriceCUP)??0);'
    'var overByExp=exp>0&&c>=exp*Math.max(1.8,invK*.35);'
    'var overBySp=Number.isFinite(sp)&&sp>0&&c>sp*2.2&&(exp>0?c>=exp*1.8:c*k<=sp*1.15);'
    'if(overByExp||overBySp){'
    'var blc=Number(p.branchLastCosts&&p.branchLastCosts[y]);'
    'if(Number.isFinite(blc)&&blc>0&&(exp<=0||(blc>=exp*.45&&blc<=exp*1.65))&&(!(sp>0)||blc<=sp*1.15))return+blc.toFixed(4);'
    'var lpc=Number(p.lastPurchaseCost??p.lastCost??0);'
    'if(Number.isFinite(lpc)&&lpc>0&&(exp<=0||(lpc>=exp*.45&&lpc<=exp*1.65))&&(!(sp>0)||lpc<=sp*1.15))return+lpc.toFixed(4);'
    'if(exp>0&&base.fromFactor1Branch)return+exp.toFixed(4);'
    'return+(c*k).toFixed(4)'
    '}'
    'if(base.fromFactor1Branch&&exp>0&&c<=exp/Math.max(1.8,invK*.35)&&Math.abs(c-base.cost)/base.cost<0.25){'
    'return+(c/k).toFixed(4)'
    '}'
    '}'
    'return c}'
)
src = replace_exact(src, old_correct, new_correct, "2. __BISTRO_CORRECT_BRANCH_COST__ bidirectional (k>1 and k<1)")

# 3. Upgrade __BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__ to heal BOTH k > 1.0001 AND 0 < k < 0.9999
old_norm_loop = (
    'Object.keys(bSet).forEach(function(bk){'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,bk);'
    'if(!(k>1.0001))return;'
    'var brChanged=!1;'
    'if(nextCosts&&nextCosts[bk]!==void 0){var c1=Number(nextCosts[bk]);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c1,p,bk,k)){nextCosts[bk]=+(c1/k).toFixed(4);brChanged=!0}}'
    'if(nextWCosts&&nextWCosts[bk]!==void 0){var c2=Number(nextWCosts[bk]);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c2,p,bk,k)){nextWCosts[bk]=+(c2/k).toFixed(4);brChanged=!0}}'
    'if(nextLCosts&&nextLCosts[bk]!==void 0){var c3=Number(nextLCosts[bk]);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c3,p,bk,k)){nextLCosts[bk]=+(c3/k).toFixed(4);brChanged=!0}}'
    'if(nextBFifo&&Array.isArray(nextBFifo[bk])){var bMod=!1;var nb=nextBFifo[bk].map(function(b){if(!b||typeof b!="object")return b;var bc=Number(b.unitCostCUP??b.costPerUnit??0);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(bc,p,bk,k)){bMod=!0;var nc=+(bc/k).toFixed(4);var bu=Number(b.unitCostUSD||0);return Object.assign({},b,{unitCostCUP:nc,costPerUnit:nc,unitCostUSD:bu>0?+(bu/k).toFixed(4):b.unitCostUSD})}return b});if(bMod){nextBFifo[bk]=nb;brChanged=!0}}'
    'if(nextFifo){for(var fi=0;fi<nextFifo.length;fi++){var fb=nextFifo[fi];if(fb&&typeof fb=="object"&&String(fb.branchId||"")===bk){var fbc=Number(fb.unitCostCUP??fb.costPerUnit??0);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(fbc,p,bk,k)){var nfc=+(fbc/k).toFixed(4);var fbu=Number(fb.unitCostUSD||0);nextFifo[fi]=Object.assign({},fb,{unitCostCUP:nfc,costPerUnit:nfc,unitCostUSD:fbu>0?+(fbu/k).toFixed(4):fb.unitCostUSD});brChanged=!0}}}}'
    'if(brChanged){nextApplied[bk]=k;changed=!0}})'
)
new_norm_loop = (
    'Object.keys(bSet).forEach(function(bk){'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,bk);'
    'if(!(k>0&&Math.abs(k-1)>0.0001))return;'
    'var brChanged=!1;'
    'if(nextCosts&&nextCosts[bk]!==void 0){var c1=Number(nextCosts[bk]);if(Number.isFinite(c1)&&c1>0){var f1=window.__BISTRO_CORRECT_BRANCH_COST__(c1,p,bk);if(f1>0&&Math.abs(f1-c1)>0.001){nextCosts[bk]=f1;brChanged=!0}}}'
    'if(nextWCosts&&nextWCosts[bk]!==void 0){var c2=Number(nextWCosts[bk]);if(Number.isFinite(c2)&&c2>0){var f2=window.__BISTRO_CORRECT_BRANCH_COST__(c2,p,bk);if(f2>0&&Math.abs(f2-c2)>0.001){nextWCosts[bk]=f2;brChanged=!0}}}'
    'if(nextLCosts&&nextLCosts[bk]!==void 0){var c3=Number(nextLCosts[bk]);if(Number.isFinite(c3)&&c3>0){var f3=window.__BISTRO_CORRECT_BRANCH_COST__(c3,p,bk);if(f3>0&&Math.abs(f3-c3)>0.001){nextLCosts[bk]=f3;brChanged=!0}}}'
    'if(nextBFifo&&Array.isArray(nextBFifo[bk])){var bMod=!1;var nb=nextBFifo[bk].map(function(b){if(!b||typeof b!="object")return b;var bc=Number(b.unitCostCUP??b.costPerUnit??0);if(Number.isFinite(bc)&&bc>0){var nc=window.__BISTRO_CORRECT_BRANCH_COST__(bc,p,bk);if(nc>0&&Math.abs(nc-bc)>0.001){bMod=!0;var ratio=nc/bc,bu=Number(b.unitCostUSD||0);return Object.assign({},b,{unitCostCUP:nc,costPerUnit:nc,unitCostUSD:bu>0?+(bu*ratio).toFixed(4):b.unitCostUSD})}}return b});if(bMod){nextBFifo[bk]=nb;brChanged=!0}}'
    'if(nextFifo){for(var fi=0;fi<nextFifo.length;fi++){var fb=nextFifo[fi];if(fb&&typeof fb=="object"&&String(fb.branchId||"")===bk){var fbc=Number(fb.unitCostCUP??fb.costPerUnit??0);if(Number.isFinite(fbc)&&fbc>0){var nfc=window.__BISTRO_CORRECT_BRANCH_COST__(fbc,p,bk);if(nfc>0&&Math.abs(nfc-fbc)>0.001){var fratio=nfc/fbc,fbu=Number(fb.unitCostUSD||0);nextFifo[fi]=Object.assign({},fb,{unitCostCUP:nfc,costPerUnit:nfc,unitCostUSD:fbu>0?+(fbu*fratio).toFixed(4):fb.unitCostUSD});brChanged=!0}}}}}'
    'if(brChanged){nextApplied[bk]=k;changed=!0}})'
)
src = replace_exact(src, old_norm_loop, new_norm_loop, "3. __BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__ bidirectional healing")

# 4. Update __BISTRO_CALC_VALUATION__ so _fixC, globBase, globScaled apply for BOTH _cf > 1 and _cf < 1
old_cv_fixc = 'var _fixC=function(v){var x=_n(v);if(x<=0)return 0;return !isAll&&_cf>1.0001&&window.__BISTRO_CORRECT_BRANCH_COST__?window.__BISTRO_CORRECT_BRANCH_COST__(x,p,f):x};'
new_cv_fixc = 'var _fixC=function(v){var x=_n(v);if(x<=0)return 0;return !isAll&&_cf>0&&Math.abs(_cf-1)>0.0001&&window.__BISTRO_CORRECT_BRANCH_COST__?window.__BISTRO_CORRECT_BRANCH_COST__(x,p,f):x};'
src = replace_exact(src, old_cv_fixc, new_cv_fixc, "4a. __BISTRO_CALC_VALUATION__ _fixC bidirectional")

old_cv_gbase = 'var globBase=!isAll&&_cf>1.0001&&window.__BISTRO_RESOLVE_BASE_UNIT_COST__?window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p).cost:0;'
new_cv_gbase = 'var globBase=!isAll&&_cf>0&&Math.abs(_cf-1)>0.0001&&window.__BISTRO_RESOLVE_BASE_UNIT_COST__?window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p).cost:0;'
src = replace_exact(src, old_cv_gbase, new_cv_gbase, "4b. __BISTRO_CALC_VALUATION__ globBase bidirectional")

old_cv_gscaled = 'var globScaled=!isAll&&_cf>1.0001?(globBase>0?_r4(globBase/_cf):(globCost>0?_fixC(globCost):0)):globCost;'
new_cv_gscaled = 'var globScaled=!isAll&&_cf>0&&Math.abs(_cf-1)>0.0001?(globBase>0?_r4(globBase/_cf):(globCost>0?_fixC(globCost):0)):globCost;'
src = replace_exact(src, old_cv_gscaled, new_cv_gscaled, "4c. __BISTRO_CALC_VALUATION__ globScaled bidirectional")

# 5. Update BranchesTransfersView wt fallback for bidirectional _cf != 1
old_wt_fb = (
    'const ya=_pos(Ge.costPerUnit,Ge.cost_per_unit,Ge.cost_cup,Ge.costCUP,Ge.weightedCostCUP,Ge.fifoCostCUP,Ge.lastPurchaseCost,Ge.lastCost);'
    'if(ya>0)return _cf>1.0001?+(ya/_cf).toFixed(4):ya;'
    'const ua=_pos(Ge.costUSD,Ge.cost_usd);'
    'if(ua>0){const _usdCup=ua*(Number(C?.usdRateCUP)||970);return _cf>1.0001?+(_usdCup/_cf).toFixed(4):+_usdCup.toFixed(4)}'
)
new_wt_fb = (
    'const ya=_pos(Ge.costPerUnit,Ge.cost_per_unit,Ge.cost_cup,Ge.costCUP,Ge.weightedCostCUP,Ge.fifoCostCUP,Ge.lastPurchaseCost,Ge.lastCost);'
    'if(ya>0)return _cf>0&&Math.abs(_cf-1)>0.0001?+(ya/_cf).toFixed(4):ya;'
    'const ua=_pos(Ge.costUSD,Ge.cost_usd);'
    'if(ua>0){const _usdCup=ua*(Number(C?.usdRateCUP)||970);return _cf>0&&Math.abs(_cf-1)>0.0001?+(_usdCup/_cf).toFixed(4):+_usdCup.toFixed(4)}'
)
src = replace_exact(src, old_wt_fb, new_wt_fb, "5. IAe wt fallback bidirectional")

# 6. Guard InventoryView Edit Save ($t) against over-multiplying an already big-unit cost when _rat > 1.0001
old_inv_fchanged = (
    'if(_fChanged){'
    'const _rat=_oldF/Mn;_convRatios[Mr.id]=_rat;_appliedConvMap[Mr.id]=Mn;'
    'const _curBrC=Number(ba[Mr.id]??(_baseCostOrig>0?_baseCostOrig/_oldF:He));'
    'if(Mr.id===Me){if(Math.abs(He-_origHeForMe)<0.01||Math.abs(He-_rawPrevBrCostMe)<0.01){_effHe=+(He*_rat).toFixed(4)}ba[Mr.id]=_effHe}'
    'else if(Number.isFinite(_curBrC)&&_curBrC>0){ba[Mr.id]=+(_curBrC*_rat).toFixed(4)}'
    '}'
)
new_inv_fchanged = (
    'if(_fChanged){'
    'const _rat=_oldF/Mn;'
    'const _brSp=Number(le.branchPrices?.[Mr.id]??Ta[Mr.id]??0);'
    'const _curBrC=Number(ba[Mr.id]??(_baseCostOrig>0?_baseCostOrig/_oldF:He));'
    'const _skipScaleUp=_rat>1.0001&&_brSp>0&&_curBrC>0&&_curBrC*_rat>_brSp*1.5&&_curBrC<=_brSp*1.15;'
    'const _effRat=_skipScaleUp?1:_rat;'
    '_convRatios[Mr.id]=_effRat;_appliedConvMap[Mr.id]=Mn;'
    'if(Mr.id===Me){if(!_skipScaleUp&&(Math.abs(He-_origHeForMe)<0.01||Math.abs(He-_rawPrevBrCostMe)<0.01)){_effHe=+(He*_effRat).toFixed(4)}ba[Mr.id]=_effHe}'
    'else if(Number.isFinite(_curBrC)&&_curBrC>0){ba[Mr.id]=+(_curBrC*_effRat).toFixed(4)}'
    '}'
)
src = replace_exact(src, old_inv_fchanged, new_inv_fchanged, "6. Guard InventoryView Edit Save against over-multiplying already-scaled branch cost")

# 7. App.tsx: Sanitize initial We state on cold boot, and sanitize+shield+equality-check Zn & No updates
old_app_init_we = '[We,nt]=S.useState(()=>ov("inventory","bistro_inventory",YT))'
new_app_init_we = '[We,nt]=S.useState(()=>{const _raw=ov("inventory","bistro_inventory",YT);return typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function"?window.__BISTRO_SANITIZE_INV_LIST__(_raw):_raw})'
src = replace_exact(src, old_app_init_we, new_app_init_we, "7a. Sanitize initial We inventory state on cold boot")

old_app_no_inv = 'case"inventory_update":Array.isArray(mt.payload)&&nt(mt.payload);break;'
new_app_no_inv = 'case"inventory_update":Array.isArray(mt.payload)&&nt(prev=>{let _nx=typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function"?window.__BISTRO_SANITIZE_INV_LIST__(mt.payload):mt.payload;if(typeof window<"u"&&typeof window.__BISTRO_APPLY_INV_WRITE_SHIELD__=="function")_nx=window.__BISTRO_APPLY_INV_WRITE_SHIELD__(_nx);try{if(Array.isArray(prev)&&prev.length===_nx.length&&JSON.stringify(prev)===JSON.stringify(_nx))return prev}catch{}return _nx});break;'
src = replace_exact(src, old_app_no_inv, new_app_no_inv, "7b. Sanitize + shield TerminalSync inventory_update")

old_app_zn_hyd = 'Array.isArray(Rt.inventory)&&Rt.inventory.length>0&&nt(ga=>_mg("inventory",Rt.inventory,ga))'
new_app_zn_hyd = 'Array.isArray(Rt.inventory)&&Rt.inventory.length>0&&nt(ga=>{let _nx=_mg("inventory",Rt.inventory,ga);if(typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function")_nx=window.__BISTRO_SANITIZE_INV_LIST__(_nx);if(typeof window<"u"&&typeof window.__BISTRO_APPLY_INV_WRITE_SHIELD__=="function")_nx=window.__BISTRO_APPLY_INV_WRITE_SHIELD__(_nx);try{if(Array.isArray(ga)&&ga.length===_nx.length&&JSON.stringify(ga)===JSON.stringify(_nx))return ga}catch{}return _nx})'
src = replace_exact(src, old_app_zn_hyd, new_app_zn_hyd, "7c. Sanitize + shield Zn.hidratarEstadoInicial inventory")

old_app_zn_upd = 'Rt==="inventory"?nt(sr=>_mg("inventory",ga,sr)):'
new_app_zn_upd = 'Rt==="inventory"?nt(sr=>{let _nx=_mg("inventory",ga,sr);if(typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function")_nx=window.__BISTRO_SANITIZE_INV_LIST__(_nx);if(typeof window<"u"&&typeof window.__BISTRO_APPLY_INV_WRITE_SHIELD__=="function")_nx=window.__BISTRO_APPLY_INV_WRITE_SHIELD__(_nx);try{if(Array.isArray(sr)&&sr.length===_nx.length&&JSON.stringify(sr)===JSON.stringify(_nx))return sr}catch{}return _nx}):'
src = replace_exact(src, old_app_zn_upd, new_app_zn_upd, "7d. Sanitize + shield Zn.onTableUpdated inventory")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
