#!/usr/bin/env python3
"""
Eliminates floating-point reciprocal noise (e.g. 1 / 0.066667 = 14.9999 -> 15) in default
conversion factor values and displays across Transfers and Stock:
  1. Adds `window.__BISTRO_CLEAN_CONV_FACTOR__(v)` that cleanly snaps values within reciprocal
     rounding tolerance of an integer >= 1 (e.g. 14.999925 -> 15, 21.99978 -> 22, 12.000048 -> 12,
     3.000003 -> 3) or half-step (e.g. 12.49998 -> 12.5), while preserving genuine decimals.
  2. Applies `__BISTRO_CLEAN_CONV_FACTOR__` in:
     - `window.__BISTRO_GET_ITEM_UNIT_FACTOR__` (H / M exact reciprocal snapping)
     - `window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__` (default `factorInput` & `anyF`)
     - `window.__BISTRO_CALC_TRANSFER_CONV__` (`factorInput` & `destQty` exactness)
     - `BranchesTransfersView` (`IAe`) `Ct` fallback reciprocal parsing
     - `InventoryView` (Ficha Stock) inverse ratio display (`1 unidades = 15 tragos`)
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


# 1. Inject __BISTRO_CLEAN_CONV_FACTOR__ right before __BISTRO_CALC_TRANSFER_CONV__
clean_helper = (
    'window.__BISTRO_CLEAN_CONV_FACTOR__=function(v){'
    'var n=Number(v);if(!Number.isFinite(n)||n<=0)return 1;'
    'var ri=Math.round(n);'
    'if(ri>=1&&Math.abs(n-ri)<=Math.max(0.005,ri*0.0005))return ri;'
    'var rh=Math.round(n*2)/2;'
    'if(rh>=0.5&&Math.abs(n-rh)<=0.0005)return rh;'
    'return Math.round((n+Number.EPSILON)*10000)/10000;'
    '};'
)

anchor_calc = 'window.__BISTRO_CALC_TRANSFER_CONV__=function('
src = replace_exact(src, anchor_calc, clean_helper + anchor_calc, "1. Inject __BISTRO_CLEAN_CONV_FACTOR__")

# 2. Clean factorInput in __BISTRO_CALC_TRANSFER_CONV__
old_calc_n = 'var q=Number(origQty)||0,c=Number(origCost)||0,n=Number(factorVal);if(!Number.isFinite(n)||n<=0)n=1;'
new_calc_n = 'var q=Number(origQty)||0,c=Number(origCost)||0,n=Number(factorVal);if(!Number.isFinite(n)||n<=0)n=1;if(window.__BISTRO_CLEAN_CONV_FACTOR__)n=window.__BISTRO_CLEAN_CONV_FACTOR__(n);'
src = replace_exact(src, old_calc_n, new_calc_n, "2. Clean factorVal in __BISTRO_CALC_TRANSFER_CONV__")

# 3. Clean factorInput & conversionFactor in __BISTRO_GET_TRANSFER_CONV_DEFAULTS__
old_def_gt = (
    'if(Number.isFinite(raw)&&raw>1.0001)return{destUnit:du,mode:"divide",factorInput:Math.round((raw+Number.EPSILON)*10000)/10000,conversionFactor:Math.round((raw+Number.EPSILON)*1000000)/1000000};'
    'if(Number.isFinite(raw)&&raw>0&&raw<0.9999){var inv=Math.round(((1/raw)+Number.EPSILON)*10000)/10000;return{destUnit:du,mode:"multiply",factorInput:inv,conversionFactor:Math.round((raw+Number.EPSILON)*1000000)/1000000};}'
)
new_def_gt = (
    'var _cl=function(x){return window.__BISTRO_CLEAN_CONV_FACTOR__?window.__BISTRO_CLEAN_CONV_FACTOR__(x):Math.round((x+Number.EPSILON)*10000)/10000};'
    'if(Number.isFinite(raw)&&raw>1.0001){var _f1=_cl(raw);return{destUnit:du,mode:"divide",factorInput:_f1,conversionFactor:_f1};}'
    'if(Number.isFinite(raw)&&raw>0&&raw<0.9999){var inv=_cl(1/raw);return{destUnit:du,mode:"multiply",factorInput:inv,conversionFactor:Math.round(((1/inv)+Number.EPSILON)*1000000)/1000000};}'
)
src = replace_exact(src, old_def_gt, new_def_gt, "3a. Clean default factorInput in __BISTRO_GET_TRANSFER_CONV_DEFAULTS__")

old_def_anyf = (
    'var anyF=1;if(item&&item.branchUnitConversions&&typeof item.branchUnitConversions=="object"){'
    'Object.keys(item.branchUnitConversions).forEach(function(k){var v=Number(item.branchUnitConversions[k]||1);if(Number.isFinite(v)&&v>anyF)anyF=v});}'
)
new_def_anyf = (
    'var anyF=1;if(item&&item.branchUnitConversions&&typeof item.branchUnitConversions=="object"){'
    'Object.keys(item.branchUnitConversions).forEach(function(k){var v=Number(item.branchUnitConversions[k]||1);if(Number.isFinite(v)&&v>0){var eff=v>1.0001?_cl(v):(v<0.9999?_cl(1/v):1);if(eff>anyF)anyF=eff}});}'
)
src = replace_exact(src, old_def_anyf, new_def_anyf, "3b. Clean anyF (including <1 reciprocals) in __BISTRO_GET_TRANSFER_CONV_DEFAULTS__")

# 4. Clean H / M inside __BISTRO_GET_ITEM_UNIT_FACTOR__
old_unit_fac = 'if(M&&H&&M>0&&H>0)return H/M'
new_unit_fac = (
    'if(M&&H&&M>0&&H>0){'
    'var _r=H/M;'
    'if(typeof window<"u"&&typeof window.__BISTRO_CLEAN_CONV_FACTOR__=="function"){'
    'if(_r>1.0001)return window.__BISTRO_CLEAN_CONV_FACTOR__(_r);'
    'if(_r<0.9999){var _ri=window.__BISTRO_CLEAN_CONV_FACTOR__(1/_r);return _ri>0?1/_ri:_r}'
    '}return _r}'
)
src = replace_exact(src, old_unit_fac, new_unit_fac, "4. Snap H/M reciprocal cleanly in __BISTRO_GET_ITEM_UNIT_FACTOR__")

# 5. Clean fallback reciprocal parsing in BranchesTransfersView Ct (2 places: _vrFacIn and _kFacIn)
old_vr_fac = '+(1/Number(vr.conversionFactor)).toFixed(4)'
new_vr_fac = '(window.__BISTRO_CLEAN_CONV_FACTOR__?window.__BISTRO_CLEAN_CONV_FACTOR__(1/Number(vr.conversionFactor)):+(1/Number(vr.conversionFactor)).toFixed(4))'
src = replace_exact(src, old_vr_fac, new_vr_fac, "5a. Clean _vrFacIn reciprocal in IAe Ct")

old_k_fac = '+(1/Number(Kr.conversionFactor)).toFixed(4)'
new_k_fac = '(window.__BISTRO_CLEAN_CONV_FACTOR__?window.__BISTRO_CLEAN_CONV_FACTOR__(1/Number(Kr.conversionFactor)):+(1/Number(Kr.conversionFactor)).toFixed(4))'
src = replace_exact(src, old_k_fac, new_k_fac, "5b. Clean _kFacIn reciprocal in IAe Ct")

# 6. Clean InventoryView Ficha Stock inverse display ("1 unidades = 15 tragos" instead of "14.9999")
old_inv_disp = 'children:["1 ",ra," = ",+(1/fr).toFixed(4)," ",le.unit||"u"]'
new_inv_disp = 'children:["1 ",ra," = ",(1/fr>=1&&window.__BISTRO_CLEAN_CONV_FACTOR__?window.__BISTRO_CLEAN_CONV_FACTOR__(1/fr):+(1/fr).toFixed(4))," ",le.unit||"u"]'
src = replace_exact(src, old_inv_disp, new_inv_disp, "6. Clean InventoryView Ficha Stock inverse display")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
