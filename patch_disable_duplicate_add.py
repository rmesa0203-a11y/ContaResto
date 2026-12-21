#!/usr/bin/env python3
"""
Disable 'Agregar' button & duplicate selection when the selected item is already added:
  1. RecipeCostingView.tsx (Escandallos):
     - Helper _isIngAdded(item) matching by cleanId or normalized name against `at`.
     - Guard Cr(item, qty) so already-added articles cannot be duplicated.
     - Disable the '+ Agregar' button in each search result row when already added
       (shows disabled '✓ Agregado' state; re-enables automatically if removed from the recipe).
  2. DynamicPurchaseModal.tsx (Menú de Compras):
     - Helpers _normPurchName(s) and _isPurchLineDup(lineId, invId, name) + _hasDupPurchLine.
     - Guard We (Agregar Ítem), bt (link item), and Lt (save purchase) against duplicate items.
     - Disable 'Agregar Ítem' button and 'Guardar Compra' button when a selected/typed item
       is already present in another line of the purchase.
     - Disable already-added item options in both current-branch and other-branch search
       dropdowns with a clear 'Ya agregado' badge + inline warning if typed manually.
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

# ===========================================================================
# PART 1: RecipeCostingView.tsx (Escandallos)
# ===========================================================================

# 1a. Add _isIngAdded helper + guard Cr so already-added item cannot be added again
old_cr = (
    'Cr=(Ie,oa)=>{if(Ae&&(Ie.rawId===Ae||Ie.id===Ae||Ie.recipeId===Ae)){B("Validación antibucle: una receta no puede incluirse a sí misma.");return}'
    'const Ia=Ie.isElaboration?1:Ie.unit==="g"||Ie.unit==="ml"?15:1,me=oa!==void 0&&Number(oa)>0?Number(oa):Ia,_t=Ie.rawId||Ie.id,Bt=at.findIndex(Qa=>Qa.ingredientId===_t);'
    'if(Bt>=0){const Qa=[...at],tr=Qa[Bt],nn=Number(tr.quantity||0),Fe=Number(tr.unitCost||0),Le=+(nn+me).toFixed(5);Qa[Bt]={...tr,quantity:Le,effectiveCost:+(Le*Fe).toFixed(4)},Vt(Qa),B(`Actualizada cantidad de "${Ie.name}" a ${ee(Le,tr.inputUnit)}`);return}'
)
new_cr = (
    '_isIngAdded=Ie=>{if(!Ie)return!1;const oa=window.__BISTRO_ELAB_ENGINE__,Ia=x=>oa?oa.cleanId(x):String(x||"").replace(/^(inv_|ing_)/,"").trim(),me=x=>oa?oa.normName(x):String(x||"").toLowerCase().trim(),_t=Ia(Ie.rawId||Ie.id),Bt=me(Ie.name);return at.some(Qa=>Qa&&(Ia(Qa.ingredientId)===_t||Bt&&me(Qa.ingredientName)===Bt))},'
    'Cr=(Ie,oa)=>{if(Ae&&(Ie.rawId===Ae||Ie.id===Ae||Ie.recipeId===Ae)){B("Validación antibucle: una receta no puede incluirse a sí misma.");return}'
    'if(_isIngAdded(Ie)){B(`"${Ie.name}" ya está agregado al escandallo. Modifica su cantidad en la tabla inferior.`);return}'
    'const Ia=Ie.isElaboration?1:Ie.unit==="g"||Ie.unit==="ml"?15:1,me=oa!==void 0&&Number(oa)>0?Number(oa):Ia,_t=Ie.rawId||Ie.id;'
)
src = replace_exact(src, old_cr, new_cr, "1a. Escandallos _isIngAdded helper & Cr guard")

# 1b. Disable '+ Agregar' button in Escandallos catalog picker table when item is already added
old_recipe_add_btn = (
    'e.jsxDEV("td",{className:"p-2.5 text-center",children:e.jsxDEV("button",{type:"button",onClick:()=>Cr(Ie,Ya),className:"px-2.5 py-1 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold text-[11px] inline-flex items-center gap-1 transition shadow-xs",children:[e.jsxDEV(to,{className:"w-3 h-3"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1840,columnNumber:35},void 0)," Agregar"]},void 0,!0,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1835,columnNumber:33},void 0)},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1834,columnNumber:31},void 0)'
)
new_recipe_add_btn = (
    'e.jsxDEV("td",{className:"p-2.5 text-center",children:(()=>{const _added=_isIngAdded(Ie);return e.jsxDEV("button",{type:"button",disabled:_added,onClick:()=>{_added||Cr(Ie,Ya)},title:_added?"Este artículo ya está agregado al escandallo":"Agregar artículo al escandallo",className:_added?"px-2.5 py-1 bg-slate-200 dark:bg-slate-700 text-slate-500 dark:text-slate-400 rounded-lg font-bold text-[11px] inline-flex items-center gap-1 cursor-not-allowed opacity-60":"px-2.5 py-1 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold text-[11px] inline-flex items-center gap-1 transition shadow-xs",children:_added?[e.jsxDEV(ni,{className:"w-3 h-3"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1840,columnNumber:35},void 0)," Agregado"]:[e.jsxDEV(to,{className:"w-3 h-3"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1840,columnNumber:35},void 0)," Agregar"]},void 0,!0,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1835,columnNumber:33},void 0)})()},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1834,columnNumber:31},void 0)'
)
src = replace_exact(src, old_recipe_add_btn, new_recipe_add_btn, "1b. Escandallos disable Agregar button when already added")

# ===========================================================================
# PART 2: DynamicPurchaseModal.tsx (Menú de Compras)
# ===========================================================================

# 2a. Add duplicate-detection helpers & guards in We (add line) and bt (link item)
old_dpm_we_bt = (
    'We=()=>{wt([...Dt,{id:`line-${Date.now()}-${Dt.length}`,name:"",itemType:Q==="activo_fijo"?"activo_fijo":Q==="utiles_suministros"?"util_suministro":"ingrediente",quantity:1,unit:Q==="activo_fijo"?"unidades":"kg",unitCost:0,totalCost:0,updateMethod:"promedio_ponderado",assetLifespanMonths:Q==="activo_fijo"?36:void 0}])},'
    'nt=ht=>{Dt.length<=1||wt(Dt.filter(Oe=>Oe.id!==ht))},'
    'it=(ht,Oe,Xe)=>{wt(Dt.map(ze=>{if(ze.id!==ht)return ze;const Ct={...ze,[Oe]:Xe};if(Oe==="quantity"||Oe==="unitCost"){const ot=Oe==="quantity"?Number(Xe)||0:Number(ze.quantity)||0,va=Oe==="unitCost"?Number(Xe)||0:Number(ze.unitCost)||0;Ct.totalCost=+(ot*va).toFixed(2)}return Ct}))},'
    'bt=(ht,Oe)=>{if(!Oe){wt(Dt.map(ot=>ot.id!==ht?ot:{...ot,matchedInventoryId:void 0}));return}const Xe=D.find(ot=>ot.id===Oe),'
)
new_dpm_we_bt = (
    '_normPurchName=x=>String(x||"").normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").toLowerCase().trim(),'
    '_isPurchDup=(lineId,invId,rawName)=>{const nm=_normPurchName(rawName),iid=invId?String(invId):"";return Dt.some(o=>{if(!o||o.id===lineId)return!1;if(iid&&o.matchedInventoryId&&String(o.matchedInventoryId)===iid)return!0;const onm=_normPurchName(o.name);return!!(nm&&onm&&onm===nm)})},'
    '_hasDupPurchLine=Dt.some(o=>o&&_isPurchDup(o.id,o.matchedInventoryId,o.name)),'
    'We=()=>{if(_hasDupPurchLine)return;wt([...Dt,{id:`line-${Date.now()}-${Dt.length}`,name:"",itemType:Q==="activo_fijo"?"activo_fijo":Q==="utiles_suministros"?"util_suministro":"ingrediente",quantity:1,unit:Q==="activo_fijo"?"unidades":"kg",unitCost:0,totalCost:0,updateMethod:"promedio_ponderado",assetLifespanMonths:Q==="activo_fijo"?36:void 0}])},'
    'nt=ht=>{Dt.length<=1||wt(Dt.filter(Oe=>Oe.id!==ht))},'
    'it=(ht,Oe,Xe)=>{wt(Dt.map(ze=>{if(ze.id!==ht)return ze;const Ct={...ze,[Oe]:Xe};if(Oe==="quantity"||Oe==="unitCost"){const ot=Oe==="quantity"?Number(Xe)||0:Number(ze.quantity)||0,va=Oe==="unitCost"?Number(Xe)||0:Number(ze.unitCost)||0;Ct.totalCost=+(ot*va).toFixed(2)}return Ct}))},'
    'bt=(ht,Oe)=>{if(!Oe){wt(Dt.map(ot=>ot.id!==ht?ot:{...ot,matchedInventoryId:void 0}));return}const Xe=D.find(ot=>ot.id===Oe);if(Xe&&_isPurchDup(ht,Xe.id,Xe.name))return;const '
)
# Careful: after `const Xe=D.find(ot=>ot.id===Oe),` the original code had `ze=...` in the same `const`!
# Replacing `,` with `;if(...)return;const ` keeps `const ze=...` 100% syntactically valid!
src = replace_exact(src, old_dpm_we_bt, new_dpm_we_bt, "2a. Compras duplicate helpers & We/bt guards")

# 2b. Guard Lt (submit purchase) against duplicate lines
old_dpm_lt = 'if(Dt.length===0||!Dt.some(Oe=>Oe.name.trim().length>0)){alert("Por favor ingrese al menos un ítem o producto en la compra.");return}'
new_dpm_lt = (
    'if(Dt.length===0||!Dt.some(Oe=>Oe.name.trim().length>0)){alert("Por favor ingrese al menos un ítem o producto en la compra.");return}'
    'if(_hasDupPurchLine){alert("Hay un artículo repetido en la compra. Selecciona otro artículo o elimina la línea duplicada.");return}'
)
src = replace_exact(src, old_dpm_lt, new_dpm_lt, "2b. Compras Lt duplicate submit guard")

# 2c. Disable 'Agregar Ítem' button when selected/typed item is already added in another line
old_dpm_add_btn = (
    'e.jsxDEV("button",{type:"button",onClick:We,className:"px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white flex items-center gap-1 transition",children:[e.jsxDEV(to,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:481,columnNumber:17},void 0),"Agregar Ítem"]},void 0,!0,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:476,columnNumber:15},void 0)'
)
new_dpm_add_btn = (
    'e.jsxDEV("button",{type:"button",disabled:_hasDupPurchLine,onClick:We,title:_hasDupPurchLine?"El artículo seleccionado ya está agregado en la compra":"Agregar un nuevo ítem a la compra",className:_hasDupPurchLine?"px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-200 dark:bg-slate-700 text-slate-500 dark:text-slate-400 flex items-center gap-1 cursor-not-allowed opacity-60":"px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-white flex items-center gap-1 transition",children:[e.jsxDEV(to,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:481,columnNumber:17},void 0),"Agregar Ítem"]},void 0,!0,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:476,columnNumber:15},void 0)'
)
src = replace_exact(src, old_dpm_add_btn, new_dpm_add_btn, "2c. Compras disable Agregar Ítem button on duplicate")

# 2d. Disable already-added item options in current-branch dropdown (`Ge`)
old_dpm_opt_ge = (
    'Ge.length>0?Ge.slice(0,10).map(ya=>e.jsxDEV("button",{type:"button","data-purchase-branch-option":ya.id,onClick:()=>bt(ht.id,ya.id),className:"w-full text-left px-2 py-1 rounded hover:bg-emerald-50 dark:hover:bg-emerald-900/40 flex items-center justify-between gap-1 transition-colors cursor-pointer",children:[e.jsxDEV("span",{className:"font-bold truncate text-slate-800 dark:text-slate-100",children:[ya.name,ya.sku?" ("+ya.sku+")":""]},void 0,!0),e.jsxDEV("span",{className:"text-emerald-700 dark:text-emerald-300 font-mono text-[9px] shrink-0",children:[ot(ya)," ",va(ya)," • ",kt(ya.branchCosts?.[Pe]??ya.costPerUnit??ya.cost_per_unit??ya.costCUP??0,s)]},void 0,!0)]},ya.id,!0))'
)
new_dpm_opt_ge = (
    'Ge.length>0?Ge.slice(0,10).map(ya=>{const _dup=_isPurchDup(ht.id,ya.id,ya.name);return e.jsxDEV("button",{type:"button",disabled:_dup,"data-purchase-branch-option":ya.id,title:_dup?"Este artículo ya está agregado en otra línea de la compra":void 0,onClick:()=>{_dup||bt(ht.id,ya.id)},className:_dup?"w-full text-left px-2 py-1 rounded bg-slate-100 dark:bg-slate-800 flex items-center justify-between gap-1 cursor-not-allowed opacity-50":"w-full text-left px-2 py-1 rounded hover:bg-emerald-50 dark:hover:bg-emerald-900/40 flex items-center justify-between gap-1 transition-colors cursor-pointer",children:[e.jsxDEV("span",{className:"font-bold truncate text-slate-800 dark:text-slate-100",children:[ya.name,ya.sku?" ("+ya.sku+")":""]},void 0,!0),_dup?e.jsxDEV("span",{className:"px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300 font-bold text-[9px] shrink-0",children:"Ya agregado"},void 0,!1):e.jsxDEV("span",{className:"text-emerald-700 dark:text-emerald-300 font-mono text-[9px] shrink-0",children:[ot(ya)," ",va(ya)," • ",kt(ya.branchCosts?.[Pe]??ya.costPerUnit??ya.cost_per_unit??ya.costCUP??0,s)]},void 0,!0)]},ya.id,!0)})'
)
src = replace_exact(src, old_dpm_opt_ge, new_dpm_opt_ge, "2d. Compras disable already-added options in branch dropdown")

# 2e. Disable already-added item options in other-branches dropdown (`ma`)
old_dpm_opt_ma = (
    'Ha&&ma.slice(0,8).map(ya=>e.jsxDEV("button",{type:"button","data-purchase-other-option":ya.id,onClick:()=>bt(ht.id,ya.id),className:"w-full text-left px-2 py-1 rounded hover:bg-blue-50 dark:hover:bg-blue-950/40 flex items-center justify-between gap-1 transition-colors cursor-pointer opacity-90",children:[e.jsxDEV("span",{className:"font-semibold truncate text-slate-700 dark:text-slate-200",children:[ya.name,ya.sku?" ("+ya.sku+")":""]},void 0,!0),e.jsxDEV("span",{className:"text-slate-500 dark:text-slate-400 font-mono text-[9px] shrink-0",children:["0 ",va(ya)," aquí • ",kt(ya.branchCosts?.[Pe]??ya.costPerUnit??ya.cost_per_unit??ya.costCUP??0,s)]},void 0,!0)]},ya.id,!0))'
)
new_dpm_opt_ma = (
    'Ha&&ma.slice(0,8).map(ya=>{const _dup=_isPurchDup(ht.id,ya.id,ya.name);return e.jsxDEV("button",{type:"button",disabled:_dup,"data-purchase-other-option":ya.id,title:_dup?"Este artículo ya está agregado en otra línea de la compra":void 0,onClick:()=>{_dup||bt(ht.id,ya.id)},className:_dup?"w-full text-left px-2 py-1 rounded bg-slate-100 dark:bg-slate-800 flex items-center justify-between gap-1 cursor-not-allowed opacity-50":"w-full text-left px-2 py-1 rounded hover:bg-blue-50 dark:hover:bg-blue-950/40 flex items-center justify-between gap-1 transition-colors cursor-pointer opacity-90",children:[e.jsxDEV("span",{className:"font-semibold truncate text-slate-700 dark:text-slate-200",children:[ya.name,ya.sku?" ("+ya.sku+")":""]},void 0,!0),_dup?e.jsxDEV("span",{className:"px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300 font-bold text-[9px] shrink-0",children:"Ya agregado"},void 0,!1):e.jsxDEV("span",{className:"text-slate-500 dark:text-slate-400 font-mono text-[9px] shrink-0",children:["0 ",va(ya)," aquí • ",kt(ya.branchCosts?.[Pe]??ya.costPerUnit??ya.cost_per_unit??ya.costCUP??0,s)]},void 0,!0)]},ya.id,!0)})'
)
src = replace_exact(src, old_dpm_opt_ma, new_dpm_opt_ma, "2e. Compras disable already-added options in other-branches dropdown")

# 2f. Inline duplicate warning under row when user manually types an already-added article name
old_dpm_row_end = (
    'e.jsxDEV("div",{className:"space-y-1",children:[(Ge.length>0||ma.length>0)&&e.jsxDEV("div",{"data-purchase-branch-dropdown":"true",'
)
new_dpm_row_end = (
    'e.jsxDEV("div",{className:"space-y-1",children:[_isPurchDup(ht.id,ht.matchedInventoryId,ht.name)&&e.jsxDEV("div",{className:"px-2 py-1 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-300 dark:border-rose-700 text-rose-700 dark:text-rose-300 text-[10px] font-bold",children:"Este artículo ya está agregado en otra línea de la compra."},void 0,!1),(Ge.length>0||ma.length>0)&&e.jsxDEV("div",{"data-purchase-branch-dropdown":"true",'
)
src = replace_exact(src, old_dpm_row_end, new_dpm_row_end, "2f. Compras inline duplicate warning badge")

# 2g. Disable submit button when a duplicate article is present
old_dpm_submit = (
    'e.jsxDEV("button",{type:"submit",disabled:v,className:"px-6 py-2.5 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-white transition shadow-sm flex items-center gap-1.5",children:[e.jsxDEV(wn,{className:"w-4 h-4"},void 0,!1,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:796,columnNumber:15},void 0),v?"Guardando Compra...":"Guardar Compra & Actualizar Costos"]},void 0,!0,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:792,columnNumber:13},void 0)'
)
new_dpm_submit = (
    'e.jsxDEV("button",{type:"submit",disabled:v||_hasDupPurchLine,title:_hasDupPurchLine?"Elimina o cambia el artículo duplicado antes de guardar":void 0,className:"px-6 py-2.5 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-white transition shadow-sm flex items-center gap-1.5",children:[e.jsxDEV(wn,{className:"w-4 h-4"},void 0,!1,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:796,columnNumber:15},void 0),v?"Guardando Compra...":"Guardar Compra & Actualizar Costos"]},void 0,!0,{fileName:"/app/applet/src/components/DynamicPurchaseModal.tsx",lineNumber:792,columnNumber:13},void 0)'
)
src = replace_exact(src, old_dpm_submit, new_dpm_submit, "2g. Compras disable submit button on duplicate")

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print(f"DONE! Bundle updated: {orig_len} -> {len(src)} chars ({len(src)-orig_len:+d})")
