#!/usr/bin/env python3
"""
Surgical patch for BistroConta POS (`assets/index-DCC2oYkl.js`):
Adds interactive Unit of Measure & Conversion Factor controls to the Stock Transfer
flow (`BranchesTransfersView` / `IAe`):
  - Always defaults to the product's currently assigned unit & conversion factor.
  - Supports BOTH directions with exact non-drifting math:
      * Subdivide (`divide`, 1 origin = N dest):  destQty = qty * N,  destCost = origCost / N
        (e.g., 1 botella @ $3000 -> 15 tragos @ $200)
      * Consolidate (`multiply`, N origin = 1 dest): destQty = qty / N, destCost = origCost * N
        (e.g., 15 tragos @ $200 -> 1 botella @ $3000)
  - Persists updated branchUnits, branchUnitConversions, warehousePrices, branchCosts,
    branchWeightedCosts, branchLastCosts, and rescaled branchFifoBatches to inventory & Supabase.
  - Syncs `window.__BISTRO_BUILD_PRODUCT_SUBLEDGER__` to read exact `destCostUnitCUP` on reverse transfers.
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

# ---------------------------------------------------------------------------
# 1. Global Bidirectional Transfer Conversion & Cost Helper
# ---------------------------------------------------------------------------
HELPER_CODE = (
    'window.__BISTRO_CALC_TRANSFER_CONV__=function(origQty,origCost,mode,factorVal){'
    'var q=Number(origQty)||0,c=Number(origCost)||0,n=Number(factorVal);'
    'if(!Number.isFinite(n)||n<=0)n=1;'
    'var r2=function(v){return Math.round((Number(v)+Number.EPSILON)*100)/100};'
    'var r4=function(v){return Math.round((Number(v)+Number.EPSILON)*10000)/10000};'
    'var r6=function(v){return Math.round((Number(v)+Number.EPSILON)*1000000)/1000000};'
    'if(mode==="same"||Math.abs(n-1)<1e-6){'
    'return{mode:"same",factorInput:1,conversionFactor:1,destQty:r4(q),destUnitCost:r4(c),totalCost:r2(q*c)};}'
    'if(mode==="multiply"){'
    'return{mode:"multiply",factorInput:r4(n),conversionFactor:r6(1/n),destQty:r4(q/n),destUnitCost:r4(c*n),totalCost:r2(q*c)};}'
    'return{mode:"divide",factorInput:r4(n),conversionFactor:r6(n),destQty:r4(q*n),destUnitCost:r4(c/n),totalCost:r2(q*c)};},'
    'window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__=function(item,origUnit,destUnit,destBranchId,origBranchId){'
    'var cu=function(u){return window.__BISTRO_CANON_UNIT_SIMPLE__?window.__BISTRO_CANON_UNIT_SIMPLE__(u):String(u||"").toLowerCase().trim()};'
    'var ou=String(origUnit||"unidades").trim(),du=String(destUnit||ou).trim();'
    'if(cu(ou)===cu(du))return{destUnit:du,mode:"same",factorInput:1,conversionFactor:1};'
    'var raw=window.__BISTRO_GET_ITEM_UNIT_FACTOR__?Number(window.__BISTRO_GET_ITEM_UNIT_FACTOR__(ou,du,item,destBranchId,origBranchId)):1;'
    'if(Number.isFinite(raw)&&raw>1.0001)return{destUnit:du,mode:"divide",factorInput:Math.round((raw+Number.EPSILON)*10000)/10000,conversionFactor:Math.round((raw+Number.EPSILON)*1000000)/1000000};'
    'if(Number.isFinite(raw)&&raw>0&&raw<0.9999){var inv=Math.round(((1/raw)+Number.EPSILON)*10000)/10000;return{destUnit:du,mode:"multiply",factorInput:inv,conversionFactor:Math.round((raw+Number.EPSILON)*1000000)/1000000};}'
    'var bigRx=/unidad|botella|caja|paquete|bolsa|^kg$|^l$|litro|garraf|bidon|fardo|bulto|pack/i;'
    'var smallRx=/trago|porci|gramo|^g$|^ml$|onza|^oz$|cigarro|suelto|vaso|copa|taza|shot/i;'
    'var origF=item&&origBranchId&&window.__BISTRO_GET_BRANCH_CONV_FACTOR__?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(item,origBranchId):1;'
    'var destF=item&&destBranchId&&window.__BISTRO_GET_BRANCH_CONV_FACTOR__?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(item,destBranchId):1;'
    'var anyF=1;'
    'if(item&&item.branchUnitConversions&&typeof item.branchUnitConversions=="object"){Object.keys(item.branchUnitConversions).forEach(function(k){var v=Number(item.branchUnitConversions[k]||1);if(Number.isFinite(v)&&v>anyF)anyF=v});}'
    'if(bigRx.test(ou)&&smallRx.test(du)){var fn=destF>1.0001?destF:(anyF>1.0001?anyF:1);return{destUnit:du,mode:"divide",factorInput:fn,conversionFactor:fn};}'
    'if(smallRx.test(ou)&&bigRx.test(du)){var fn2=origF>1.0001?origF:(anyF>1.0001?anyF:1);return{destUnit:du,mode:"multiply",factorInput:fn2,conversionFactor:fn2>0?Math.round(((1/fn2)+Number.EPSILON)*1000000)/1000000:1};}'
    'return{destUnit:du,mode:"divide",factorInput:1,conversionFactor:1};},'
)

anchor_helper = 'window.__BISTRO_CANON_UNIT_SIMPLE__=function(u){'
src = replace_exact(src, anchor_helper, HELPER_CODE + anchor_helper, "1. Inject global transfer conversion helpers")

# ---------------------------------------------------------------------------
# 2. Add state hooks for transfer destUnit, convMode, convFactorInput in IAe
# ---------------------------------------------------------------------------
old_iae_state = '[G,De]=S.useState(""),[Ne,fe]=S.useState(1),[Ee,Re]=S.useState(""),[Me,Ke]=S.useState(!1),'
new_iae_state = (
    '[G,De]=S.useState(""),[Ne,fe]=S.useState(1),[Ee,Re]=S.useState(""),[Me,Ke]=S.useState(!1),'
    '[_trDestUnit,_setTrDestUnit]=S.useState(""),[_trConvMode,_setTrConvMode]=S.useState("same"),[_trConvFactor,_setTrConvFactor]=S.useState(1),'
)
src = replace_exact(src, old_iae_state, new_iae_state, "2. IAe state hooks for destUnit/convMode/convFactor")

# Sync defaults automatically whenever selected product (G), origin (ge), or destination (J) changes
old_bt_def = 'bt=S.useMemo(()=>G&&nt.find(Ge=>Ge.item_id===G)||null,[G,nt]),'
new_bt_def = (
    'bt=S.useMemo(()=>G&&nt.find(Ge=>Ge.item_id===G)||null,[G,nt]),'
    '_trSyncDefaults=S.useEffect(()=>{if(!G){_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor(1);return}const _it=s.find(x=>x.id===G);if(!_it)return;const _ou=We(_it,ge),_du=We(_it,J);const _def=window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__?window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__(_it,_ou,_du,J,ge):{destUnit:_du,mode:"same",factorInput:1};_setTrDestUnit(_def.destUnit||_du||_ou),_setTrConvMode(_def.mode||"same"),_setTrConvFactor(_def.factorInput||1)},[G,ge,J,s]),'
)
src = replace_exact(src, old_bt_def, new_bt_def, "3. IAe auto-sync default unit & conversion on product/branch change")

# ---------------------------------------------------------------------------
# 3. Update Xe (Add Item to Transfer Cart) to store exact chosen destUnit, convMode, convFactorInput, destCostUnitCUP
# ---------------------------------------------------------------------------
old_xe = (
    'Xe=()=>{if(!G){alert("Selecciona un producto o insumo para agregar a la carga.");return}'
    'const Ge=typeof Ne=="number"?Ne:parseFloat(Ne);if(!Ge||isNaN(Ge)||Ge<=0){alert("Ingresa una cantidad válida mayor a 0");return}'
    'const ma=s.find(Ya=>Ya.id===G);if(!ma){alert("El producto seleccionado no es válido.");return}'
    'const Ha=We(ma,ge),ya=We(ma,J),ua=window.__BISTRO_GET_ITEM_UNIT_FACTOR__?window.__BISTRO_GET_ITEM_UNIT_FACTOR__(Ha,ya,ma,J,ge):1,Ua=Te.findIndex(Ya=>Ya.itemId===G);'
    'if(Ua>=0){const Ya=[...Te],Ja=Ya[Ua].quantity+Ge;Ya[Ua].quantity=Ja,Ya[Ua].unit=Ha,Ya[Ua].destUnit=ya,Ya[Ua].conversionFactor=ua,Ya[Ua].destQuantity=+(Ja*ua).toFixed(4),Ya[Ua].totalCostCUP=Ja*Ya[Ua].costUnitCUP,ie(Ya)}'
    'else{const Ya=wt(ma,ge),Ja=ma.costUSD||(Number(C?.usdRateCUP)>0?Ya/Number(C.usdRateCUP):0),Ea={itemId:ma.id,itemName:ma.name,sku:ma.sku,quantity:Ge,unit:Ha,destQuantity:+(Ge*ua).toFixed(4),destUnit:ya,conversionFactor:ua,costUnitCUP:Ya,costUnitUSD:Ja,totalCostCUP:Ya*Ge};ie([...Te,Ea])}'
    'De(""),Re(""),fe(1),Ke(!1)},'
)

new_xe = (
    'Xe=()=>{if(!G){alert("Selecciona un producto o insumo para agregar a la carga.");return}'
    'const Ge=typeof Ne=="number"?Ne:parseFloat(Ne);if(!Ge||isNaN(Ge)||Ge<=0){alert("Ingresa una cantidad válida mayor a 0");return}'
    'const ma=s.find(Ya=>Ya.id===G);if(!ma){alert("El producto seleccionado no es válido.");return}'
    'const Ha=We(ma,ge),ya=(_trDestUnit&&String(_trDestUnit).trim())||We(ma,J)||Ha;'
    'const _cu=u=>window.__BISTRO_CANON_UNIT_SIMPLE__?window.__BISTRO_CANON_UNIT_SIMPLE__(u):String(u||"").toLowerCase().trim();'
    'const _isSame=_cu(Ha)===_cu(ya);'
    'const _facIn=Number(_trConvFactor);'
    'if(!_isSame&&(!Number.isFinite(_facIn)||_facIn<=0)){alert("Ingresa un factor de conversión válido mayor a 0");return}'
    'const _mode=_isSame?"same":(_trConvMode==="multiply"?"multiply":"divide");'
    'const _origCost=wt(ma,ge);'
    'const _calc=window.__BISTRO_CALC_TRANSFER_CONV__?window.__BISTRO_CALC_TRANSFER_CONV__(Ge,_origCost,_mode,_isSame?1:_facIn):{mode:_mode,factorInput:1,conversionFactor:1,destQty:Ge,destUnitCost:_origCost,totalCost:+(Ge*_origCost).toFixed(2)};'
    'const Ua=Te.findIndex(Ya=>Ya.itemId===G);'
    'if(Ua>=0){const Ya=[...Te],Ja=+(Ya[Ua].quantity+Ge).toFixed(4),_calc2=window.__BISTRO_CALC_TRANSFER_CONV__?window.__BISTRO_CALC_TRANSFER_CONV__(Ja,_origCost,_calc.mode,_calc.factorInput):_calc;'
    'Ya[Ua]={...Ya[Ua],quantity:Ja,unit:Ha,originUnit:Ha,destUnit:ya,convMode:_calc2.mode,convFactorInput:_calc2.factorInput,conversionFactor:_calc2.conversionFactor,destQuantity:_calc2.destQty,costUnitCUP:_origCost,destCostUnitCUP:_calc2.destUnitCost,totalCostCUP:_calc2.totalCost};ie(Ya)}'
    'else{const Ja=Number(C?.usdRateCUP)>0?+(_origCost/Number(C.usdRateCUP)).toFixed(4):(ma.costUSD||0);'
    'const Ea={itemId:ma.id,itemName:ma.name,sku:ma.sku,quantity:Ge,unit:Ha,originUnit:Ha,destQuantity:_calc.destQty,destUnit:ya,convMode:_calc.mode,convFactorInput:_calc.factorInput,conversionFactor:_calc.conversionFactor,costUnitCUP:_origCost,destCostUnitCUP:_calc.destUnitCost,costUnitUSD:Ja,totalCostCUP:_calc.totalCost};ie([...Te,Ea])}'
    'De(""),Re(""),fe(1),_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor(1),Ke(!1)},'
)
src = replace_exact(src, old_xe, new_xe, "4. Update Xe add-to-cart with bidirectional conversion")

# ---------------------------------------------------------------------------
# 4. Update Ct (Transfer Execution) to respect cart item's chosen destUnit,
#    convMode, convFactorInput, destQuantity, destCostUnitCUP AND persist
#    updated branchUnits/branchUnitConversions/warehousePrices/rescaled FIFO!
# ---------------------------------------------------------------------------
old_ct_rpc_calc = (
    'for(const vr of Te){'
    'const cn=s.find(aa=>aa.id===vr.itemId),lt=We(cn,ge),Ra=We(cn,J),pa=window.__BISTRO_GET_ITEM_UNIT_FACTOR__?window.__BISTRO_GET_ITEM_UNIT_FACTOR__(lt,Ra,cn,J,ge):1,st=Number(vr.quantity||0),rt=+(st*pa).toFixed(4);'
)
new_ct_rpc_calc = (
    'for(const vr of Te){'
    'const cn=s.find(aa=>aa.id===vr.itemId),lt=vr.unit||We(cn,ge),Ra=vr.destUnit||We(cn,J),'
    '_vrMode=vr.convMode||(Number(vr.conversionFactor||1)<0.9999?"multiply":Number(vr.conversionFactor||1)>1.0001?"divide":"same"),'
    '_vrFacIn=Number(vr.convFactorInput||(Number(vr.conversionFactor||1)<0.9999&&Number(vr.conversionFactor||1)>0?+(1/Number(vr.conversionFactor)).toFixed(4):Number(vr.conversionFactor||1)))||1,'
    'st=Number(vr.quantity||0),'
    '_vrCalc=window.__BISTRO_CALC_TRANSFER_CONV__?window.__BISTRO_CALC_TRANSFER_CONV__(st,Number(vr.costUnitCUP||0),_vrMode,_vrFacIn):{conversionFactor:1,destQty:st},'
    'pa=_vrCalc.conversionFactor,rt=vr.destQuantity!=null&&Number(vr.destQuantity)>0?+Number(vr.destQuantity).toFixed(4):_vrCalc.destQty;'
)
src = replace_exact(src, old_ct_rpc_calc, new_ct_rpc_calc, "5a. Ct RPC branch_inventory delta uses chosen conversion")

old_ct_ja = (
    'const Ja=Te.map(Kr=>{const vr=s.find(pa=>pa.id===Kr.itemId),cn=We(vr,ge),lt=We(vr,J),Ra=window.__BISTRO_GET_ITEM_UNIT_FACTOR__?window.__BISTRO_GET_ITEM_UNIT_FACTOR__(cn,lt,vr,J,ge):1;return{...Kr,unit:cn,destUnit:lt,conversionFactor:Ra,destQuantity:+(Number(Kr.quantity||0)*Ra).toFixed(4)}}),'
)
new_ct_ja = (
    'const Ja=Te.map(Kr=>{'
    'const vr=s.find(pa=>pa.id===Kr.itemId),cn=Kr.unit||We(vr,ge),lt=Kr.destUnit||We(vr,J),'
    '_kMode=Kr.convMode||(Number(Kr.conversionFactor||1)<0.9999?"multiply":Number(Kr.conversionFactor||1)>1.0001?"divide":"same"),'
    '_kFacIn=Number(Kr.convFactorInput||(Number(Kr.conversionFactor||1)<0.9999&&Number(Kr.conversionFactor||1)>0?+(1/Number(Kr.conversionFactor)).toFixed(4):Number(Kr.conversionFactor||1)))||1,'
    '_kOrigCost=Number(Kr.costUnitCUP??wt(vr,ge)),'
    '_kCalc=window.__BISTRO_CALC_TRANSFER_CONV__?window.__BISTRO_CALC_TRANSFER_CONV__(Number(Kr.quantity||0),_kOrigCost,_kMode,_kFacIn):{mode:_kMode,factorInput:_kFacIn,conversionFactor:1,destQty:Number(Kr.quantity||0),destUnitCost:_kOrigCost,totalCost:+(Number(Kr.quantity||0)*_kOrigCost).toFixed(2)};'
    'return{...Kr,unit:cn,originUnit:cn,destUnit:lt,convMode:_kCalc.mode,convFactorInput:_kCalc.factorInput,conversionFactor:_kCalc.conversionFactor,destQuantity:_kCalc.destQty,costUnitCUP:_kOrigCost,destCostUnitCUP:_kCalc.destUnitCost,totalCostCUP:_kCalc.totalCost}}),'
)
src = replace_exact(src, old_ct_ja, new_ct_ja, "5b. Ct Ja preserves chosen unit, direction, factor & destCostUnitCUP")

old_ct_nn = (
    'const lt=Number(cn.quantity||0),Ra=Number(cn.conversionFactor||1)||1,pa=+(lt*Ra).toFixed(4),st=Number(cn.costUnitCUP??wt(vr,ge)),rt=Ra>0?+(st/Ra).toFixed(4):st,aa=Dt(vr,ge),Ka=Math.max(0,+(aa-lt).toFixed(4)),Xa=Dt(vr,J),da=+(Xa+pa).toFixed(4),jr=(typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(vr,J):0)||Number(vr.branchCosts?.[J]??(Ra>0?Number(vr.costPerUnit??vr.costCUP??st)/Ra:rt));'
    'let Sr="dual";try{const xr=localStorage.getItem("bistro_inventory_valuation_method")||localStorage.getItem("inventory_valuation_method");if(xr)Sr=xr;else{const Vr=localStorage.getItem("bistro_settings");if(Vr){const Aa=JSON.parse(Vr);Aa.inventoryValuation&&(Sr=Aa.inventoryValuation)}}}catch{}'
    'const Gr=Xa+pa>0?+((Xa*jr+pa*rt)/(Xa+pa)).toFixed(4):rt,'
    'Sn=(Array.isArray(vr.branchFifoBatches?.[J])?[...vr.branchFifoBatches[J]]:Array.isArray(vr.fifoBatches)?vr.fifoBatches.filter(xr=>xr&&String(xr.branchId||"")===String(J)):[]).filter(xr=>xr&&typeof xr=="object").map(xr=>{const _xc=Number(xr.unitCostCUP??xr.costPerUnit??0);const _fx=typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"&&_xc>0?window.__BISTRO_CORRECT_BRANCH_COST__(_xc,vr,J):_xc;return _fx!==_xc?{...xr,unitCostCUP:_fx,costPerUnit:_fx}:xr}),'
)

new_ct_nn = (
    'const lt=Number(cn.quantity||0),Ra=Number(cn.conversionFactor||1)||1,'
    'pa=cn.destQuantity!=null&&Number(cn.destQuantity)>0?+Number(cn.destQuantity).toFixed(4):+(lt*Ra).toFixed(4),'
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
)
src = replace_exact(src, old_ct_nn, new_ct_nn, "5c. Ct Nn exact dest cost + rescale existing dest batches on unit change")

old_ct_ret = (
    'const sr=localStorage.getItem("selected_branch_id")||"branch-1792458194300-3i4l",_destCf=typeof window.__BISTRO_GET_BRANCH_CONV_FACTOR__=="function"?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(vr,J):1,lr=J===sr&&_destCf<=1.0001,ar=J==="branch-main"&&_destCf<=1.0001,'
    '_nextWCosts=Object.assign({},vr.branchWeightedCosts||{},{[J]:Gr}),_nextLCosts=Object.assign({},vr.branchLastCosts||{},{[J]:rt});'
    'return{...vr,branchStock:qe,branchCosts:et,branchWeightedCosts:_nextWCosts,branchLastCosts:_nextLCosts,branchPrices:Rt,branchFifoBatches:ga,currentStock:Object.values(qe).reduce((xr,Vr)=>xr+(Number(Vr)||0),0),costPerUnit:lr||ar?tt:vr.costPerUnit??tt,cost_cup:lr||ar?tt:vr.cost_cup??tt,costCUP:lr||ar?tt:vr.costCUP??tt'
)

new_ct_ret = (
    'const sr=localStorage.getItem("selected_branch_id")||"branch-1792458194300-3i4l",_destCf=_newDestConv,lr=J===sr&&_destCf<=1.0001,ar=J==="branch-main"&&_destCf<=1.0001,'
    '_nextWCosts=Object.assign({},vr.branchWeightedCosts||{},{[J]:Gr}),_nextLCosts=Object.assign({},vr.branchLastCosts||{},{[J]:rt}),'
    '_nextBrUnits=Object.assign({},vr.branchUnits||vr.branch_units||{},{[J]:_chosenDestUnit}),'
    '_nextBrConvs=Object.assign({},vr.branchUnitConversions||vr.branch_unit_conversions||{},{[J]:_newDestConv}),'
    '_nextApplied=Object.assign({},vr._branchCostConvApplied||{},{[J]:_newDestConv}),'
    '_nextWhPrices=Object.assign({},vr.warehousePrices||{},{[J]:{...(vr.warehousePrices&&vr.warehousePrices[J]||{}),unit:_chosenDestUnit,unitConversion:_newDestConv}});'
    'return{...vr,branchStock:qe,branchUnits:_nextBrUnits,branchUnitConversions:_nextBrConvs,_branchCostConvApplied:_nextApplied,warehousePrices:_nextWhPrices,branchCosts:et,branchWeightedCosts:_nextWCosts,branchLastCosts:_nextLCosts,branchPrices:Rt,branchFifoBatches:ga,currentStock:Object.values(qe).reduce((xr,Vr)=>xr+(Number(Vr)||0),0),costPerUnit:lr||ar?tt:vr.costPerUnit??tt,cost_cup:lr||ar?tt:vr.cost_cup??tt,costCUP:lr||ar?tt:vr.costCUP??tt'
)
# Check exact prefix (,sr= vs const sr=)
if old_ct_ret not in src:
    old_ct_ret = old_ct_ret.replace("const sr=", ",sr=", 1)
    new_ct_ret = new_ct_ret.replace("const sr=", ",sr=", 1)
src = replace_exact(src, old_ct_ret, new_ct_ret, "5d. Ct persist updated dest branchUnits, branchUnitConversions & warehousePrices")

# ---------------------------------------------------------------------------
# 5. Upgrade Transfer Modal UI: Show interactive Unit & Conversion Factor
#    panel with live bidirectional cost preview whenever a product is selected,
#    and show accurate per-item unit/cost in the Cart Table (Te.map)
# ---------------------------------------------------------------------------
old_bt_panel = (
    'bt&&e.jsxDEV("div",{className:"p-2.5 bg-blue-50/90 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-800 rounded-lg flex items-center justify-between text-xs animate-in fade-in",children:[e.jsxDEV("div",{className:"flex items-center gap-2 overflow-hidden",children:[e.jsxDEV(wn,{className:"w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0"},void 0,!1,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1457,columnNumber:21},void 0),e.jsxDEV("div",{className:"truncate",children:[e.jsxDEV("span",{className:"font-bold text-slate-800 dark:text-slate-100",children:bt.inventory?.name},void 0,!1,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1459,columnNumber:23},void 0),bt.inventory?.sku&&e.jsxDEV("span",{className:"ml-1.5 font-mono text-[10px] text-slate-400",children:["(",bt.inventory.sku,")"]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1463,columnNumber:25},void 0),e.jsxDEV("span",{className:"ml-2 font-bold text-blue-600 dark:text-blue-400",children:["• Disp: ",+bt.current_stock.toFixed(2)," ",bt.inventory?.unit||"unidades",bt.inventory?.destUnit&&bt.inventory?.destUnit!==bt.inventory?.unit?" → "+ +((Number(Ne)||0)*(bt.inventory?.convFactor||1)).toFixed(4)+" "+bt.inventory.destUnit+" en destino (×"+(bt.inventory?.convFactor||1)+")":""]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1467,columnNumber:23},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1458,columnNumber:21},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1456,columnNumber:19},void 0),e.jsxDEV("button",{type:"button",onClick:()=>{De(""),Re(""),fe(1)},className:"shrink-0 px-2.5 py-1 text-[11px] font-bold text-rose-600 hover:text-rose-700 dark:text-rose-400 hover:bg-rose-100 dark:hover:bg-rose-950/50 rounded-md border border-rose-200 dark:border-rose-800 transition flex items-center gap-1",title:"Eliminar selección activa",children:[e.jsxDEV(On,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1482,columnNumber:21},void 0),e.jsxDEV("span",{children:"Deseleccionar"},void 0,!1,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1483,columnNumber:21},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1472,columnNumber:19},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1455,columnNumber:17},void 0)'
)

new_bt_panel = (
    'bt&&(()=>{const _selIt=s.find(x=>x.id===bt.item_id),_ou=bt.inventory?.unit||"unidades",_du=(_trDestUnit&&String(_trDestUnit).trim())||bt.inventory?.destUnit||_ou,_cu=x=>window.__BISTRO_CANON_UNIT_SIMPLE__?window.__BISTRO_CANON_UNIT_SIMPLE__(x):String(x||"").toLowerCase().trim(),_isSame=_cu(_ou)===_cu(_du),_mode=_isSame?"same":(_trConvMode==="multiply"?"multiply":"divide"),_qtyN=Number(Ne)||0,_origC=Number(bt.inventory?.costCUP||0),_facN=Number(_trConvFactor)>0?Number(_trConvFactor):1,_pv=window.__BISTRO_CALC_TRANSFER_CONV__?window.__BISTRO_CALC_TRANSFER_CONV__(_qtyN,_origC,_mode,_isSame?1:_facN):{destQty:_qtyN,destUnitCost:_origC,totalCost:+(_qtyN*_origC).toFixed(2)},_unitOpts=window.__BISTRO_GET_UNIT_OPTIONS__?window.__BISTRO_GET_UNIT_OPTIONS__(_du,null):[{value:_du,label:_du}];'
    'return e.jsxDEV("div",{className:"p-3 bg-blue-50/90 dark:bg-slate-800/80 border border-blue-200 dark:border-slate-700 rounded-xl space-y-2.5 text-xs animate-in fade-in",children:['
    'e.jsxDEV("div",{className:"flex items-center justify-between gap-2",children:['
    'e.jsxDEV("div",{className:"flex items-center gap-2 min-w-0",children:['
    'e.jsxDEV(wn,{className:"w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0"},void 0,!1,{},void 0),'
    'e.jsxDEV("div",{className:"min-w-0 truncate",children:['
    'e.jsxDEV("span",{className:"font-bold text-slate-800 dark:text-slate-100",children:bt.inventory?.name},void 0,!1,{},void 0),'
    'e.jsxDEV("span",{className:"ml-2 font-mono tabular-nums font-semibold text-blue-700 dark:text-blue-400",children:["Disp: ",+bt.current_stock.toFixed(2)," ",_ou," · C/U $",window.__BISTRO_FMT_NUM__(_origC,2)]},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
    'e.jsxDEV("button",{type:"button",onClick:()=>{De(""),Re(""),fe(1),_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor(1)},className:"shrink-0 px-2.5 py-1 text-[11px] font-bold text-rose-600 hover:text-rose-700 dark:text-rose-400 hover:bg-rose-100 dark:hover:bg-rose-950/50 rounded-md border border-rose-200 dark:border-rose-800 transition flex items-center gap-1 cursor-pointer",title:"Eliminar selección activa",children:[e.jsxDEV(On,{className:"w-3.5 h-3.5"},void 0,!1,{},void 0),e.jsxDEV("span",{children:"Quitar"},void 0,!1,{},void 0)]},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
    # Unit & Conversion Factor Controls
    'e.jsxDEV("div",{className:"grid grid-cols-1 sm:grid-cols-12 gap-2 pt-2 border-t border-blue-200/70 dark:border-slate-700/80 items-end",children:['
    'e.jsxDEV("div",{className:"sm:col-span-4",children:['
    'e.jsxDEV("label",{className:"block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1",children:"Unidad en destino"},void 0,!1,{},void 0),'
    'e.jsxDEV("select",{value:_du,onChange:ev=>{const nu=ev.target.value;_setTrDestUnit(nu);const df=window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__?window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__(_selIt,_ou,nu,J,ge):{mode:"same",factorInput:1};_setTrConvMode(df.mode||"same");_setTrConvFactor(df.factorInput||1)},className:"w-full min-h-[38px] px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer",children:_unitOpts.map(opt=>e.jsxDEV("option",{value:opt.value,children:opt.label},opt.value,!1,{},void 0))},void 0,!1,{},void 0)'
    ']},void 0,!0,{},void 0),'
    '!_isSame&&e.jsxDEV("div",{className:"sm:col-span-5",children:['
    'e.jsxDEV("label",{className:"block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1",children:"Conversión de unidad y costo"},void 0,!1,{},void 0),'
    'e.jsxDEV("div",{className:"grid grid-cols-2 gap-1 p-0.5 bg-slate-200/80 dark:bg-slate-900 rounded-lg",children:['
    'e.jsxDEV("button",{type:"button",onClick:()=>_setTrConvMode("divide"),className:"px-2 py-1.5 text-[11px] font-semibold rounded-md transition whitespace-nowrap truncate cursor-pointer"+(_mode==="divide"?" bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm":" text-slate-600 dark:text-slate-400"),title:"1 "+_ou+" equivale a N "+_du+" (divide el costo entre N)",children:"1 "+_ou+" = N "+_du},void 0,!1,{},void 0),'
    'e.jsxDEV("button",{type:"button",onClick:()=>_setTrConvMode("multiply"),className:"px-2 py-1.5 text-[11px] font-semibold rounded-md transition whitespace-nowrap truncate cursor-pointer"+(_mode==="multiply"?" bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm":" text-slate-600 dark:text-slate-400"),title:"N "+_ou+" equivalen a 1 "+_du+" (multiplica el costo por N)",children:"N "+_ou+" = 1 "+_du},void 0,!1,{},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
    '!_isSame&&e.jsxDEV("div",{className:"sm:col-span-3",children:['
    'e.jsxDEV("label",{className:"block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1",children:"Factor (N)"},void 0,!1,{},void 0),'
    'e.jsxDEV("input",{type:"number",min:"0.0001",step:"any",value:_trConvFactor,onFocus:ev=>ev.target.select(),onChange:ev=>{const v=ev.target.value;_setTrConvFactor(v===""?"":Number(v))},placeholder:"Ej: 15",className:"w-full min-h-[38px] px-2.5 py-1.5 text-xs font-mono font-bold text-center rounded-lg border border-blue-300 dark:border-blue-700 bg-white dark:bg-slate-900 text-blue-700 dark:text-blue-300 focus:outline-none focus:ring-2 focus:ring-blue-500"},void 0,!1,{},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
    # Live Destination Qty & Adjusted Cost Summary
    'e.jsxDEV("div",{className:"flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-blue-200/60 dark:border-slate-700/70 font-mono tabular-nums text-[11px]",children:['
    'e.jsxDEV("span",{className:"text-slate-700 dark:text-slate-300",children:["Destino recibe: ",e.jsxDEV("strong",{className:"text-emerald-700 dark:text-emerald-400",children:[_pv.destQty," ",_du]},void 0,!0,{},void 0),!_isSame?(_mode==="divide"?" (÷ "+_facN+" al costo)":" (× "+_facN+" al costo)"):""]},void 0,!0,{},void 0),'
    'e.jsxDEV("span",{className:"font-bold text-slate-900 dark:text-white",children:["Costo destino: $",window.__BISTRO_FMT_NUM__(_pv.destUnitCost,2)," / ",_du," · Total $",window.__BISTRO_FMT_NUM__(_pv.totalCost,2)]},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0)})()'
)
src = replace_exact(src, old_bt_panel, new_bt_panel, "6a. Transfer Modal interactive unit/factor & cost preview panel")

# Update Cart Table (Te.map) so it displays the item's exact chosen destUnit, destQuantity & destCostUnitCUP!
old_te_qty_cell = (
    'e.jsxDEV("td",{className:"p-2.5 font-semibold text-blue-600",children:[e.jsxDEV("span",{children:[Ge.quantity," ",Ge.unit]},void 0,!0,{},void 0),(()=>{const ma=s.find(ua=>ua.id===Ge.itemId),Ha=We(ma,J),ya=window.__BISTRO_GET_ITEM_UNIT_FACTOR__?window.__BISTRO_GET_ITEM_UNIT_FACTOR__(Ge.unit,Ha,ma,J,ge):Ge.conversionFactor||1;return Ha&&Ha!==Ge.unit?e.jsxDEV("span",{className:"block text-[10px] font-mono text-emerald-600 dark:text-emerald-400",children:["→ ",+(Number(Ge.quantity||0)*ya).toFixed(4)," ",Ha," (×",ya,")"]},void 0,!0,{},void 0):null})()]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1521,columnNumber:27},void 0),'
    'e.jsxDEV("td",{className:"p-2.5 font-mono",children:["$",window.__BISTRO_FMT_NUM__(Ge.costUnitCUP,2)]},void 0,!0,{fileName:"/app/applet/src/components/BranchesTransfersView.tsx",lineNumber:1522,columnNumber:27},void 0),'
)

new_te_qty_cell = (
    'e.jsxDEV("td",{className:"p-2.5 font-semibold text-blue-600 dark:text-blue-400",children:[e.jsxDEV("span",{className:"font-mono tabular-nums",children:[Ge.quantity," ",Ge.unit]},void 0,!0,{},void 0),(()=>{const Ha=Ge.destUnit||Ge.unit,dq=Ge.destQuantity!=null?Ge.destQuantity:Ge.quantity,md=Ge.convMode||(Number(Ge.conversionFactor||1)<0.9999?"multiply":Number(Ge.conversionFactor||1)>1.0001?"divide":"same"),fi=Ge.convFactorInput||Ge.conversionFactor||1;return Ha&&Ha!==Ge.unit?e.jsxDEV("span",{className:"block text-[10px] font-mono tabular-nums text-emerald-600 dark:text-emerald-400",children:["→ ",dq," ",Ha," (",md==="multiply"?"÷":"×",fi,")"]},void 0,!0,{},void 0):null})()]},void 0,!0,{},void 0),'
    'e.jsxDEV("td",{className:"p-2.5 font-mono tabular-nums",children:[e.jsxDEV("span",{children:["$",window.__BISTRO_FMT_NUM__(Ge.costUnitCUP,2)]},void 0,!0,{},void 0),Ge.destCostUnitCUP!=null&&Ge.destUnit&&Ge.destUnit!==Ge.unit&&e.jsxDEV("span",{className:"block text-[10px] text-emerald-600 dark:text-emerald-400",children:["Dest: $",window.__BISTRO_FMT_NUM__(Ge.destCostUnitCUP,2),"/",Ge.destUnit]},void 0,!0,{},void 0)]},void 0,!0,{},void 0),'
)
src = replace_exact(src, old_te_qty_cell, new_te_qty_cell, "6b. Transfer Cart Table displays chosen dest unit & adjusted dest cost")

# ---------------------------------------------------------------------------
# 6. Upgrade Submayor por Producto transfer extractor to honor destCostUnitCUP
#    on BOTH divide (botella->tragos) AND multiply (tragos->botella) transfers
# ---------------------------------------------------------------------------
old_sub_tr_dest = (
    'var rawDestUC=conv>1?r4(origUC/conv):origUC;'
)
new_sub_tr_dest = (
    'var rawDestUC=Number(it.destCostUnitCUP)>0?r4(Number(it.destCostUnitCUP)):(conv>0&&Math.abs(conv-1)>1e-6?r4(origUC/conv):origUC);'
)
src = replace_exact(src, old_sub_tr_dest, new_sub_tr_dest, "7. Submayor uses exact destCostUnitCUP for bidirectional transfers")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
