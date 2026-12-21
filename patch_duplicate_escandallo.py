#!/usr/bin/env python3
"""
Add Copy / Duplicate Escandallo de Elaboración workflow to RecipeCostingView.tsx
in assets/index-DCC2oYkl.js:
  1. Unique copy-name generator + duplicate-source state (_dupFrom).
  2. Extend Ma(recipe, isDuplicate) to deep-clone all recipe fields, ingredients,
     branch prices, visible branches, and indirect costs with J(null) so saving
     creates a brand-new independent escandallo + inventory elaboration item.
  3. Duplicate-name collision guard in Vr (save handler) when creating a new/copied recipe.
  4. Copy icon button on every Escandallo card (next to Edit & Delete).
  5. Quick "Copiar desde un escandallo existente" dropdown inside the Nuevo Escandallo modal
     + clear Duplicar title/subtitle when duplicating.
  6. "Copiar como Nuevo" button inside the Edit Escandallo modal footer so users can fork
     an open escandallo into a new one without overwriting the original.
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
# 1. Add _dupFrom state and _makeUniqueCopyName helper in RecipeCostingView (Dke)
# ---------------------------------------------------------------------------
old_state = '[Ae,J]=S.useState(null),[pe,xe]=S.useState("")'
new_state = '[Ae,J]=S.useState(null),[_dupFrom,_setDupFrom]=S.useState(null),[pe,xe]=S.useState("")'
src = replace_exact(src, old_state, new_state, "1a. _dupFrom state")

old_after_ya = '[ua,Ua]=S.useState("all"),[Ya,Ja]=S.useState(1);S.useEffect(()=>{if(!he)return;const Ie=window.__BISTRO_ELAB_'
new_after_ya = (
    '[ua,Ua]=S.useState("all"),[Ya,Ja]=S.useState(1);'
    'const _makeUniqueCopyName=Ie=>{const oa=window.__BISTRO_ELAB_ENGINE__,Ia=x=>oa?oa.normName(x):String(x||"").toLowerCase().trim(),me=String(Ie||"Escandallo").replace(/\\s*\\(Copia(?:\\s+\\d+)?\\)\\s*$/i,"").trim()||"Escandallo",_t=new Set([...(t||[]).filter(x=>x&&x.active!==!1).map(x=>Ia(x.name)),...(r||[]).filter(x=>x&&x.active!==!1).map(x=>Ia(x.name))]);let Bt=`${me} (Copia)`,$a=2;for(;_t.has(Ia(Bt));)Bt=`${me} (Copia ${$a++})`;return Bt};'
    'S.useEffect(()=>{if(!he)return;const Ie=window.__BISTRO_ELAB_'
)
src = replace_exact(src, old_after_ya, new_after_ya, "1b. _makeUniqueCopyName helper")

# ---------------------------------------------------------------------------
# 2. Extend Ma(Ie, _isDup) to support duplicating an escandallo cleanly
# ---------------------------------------------------------------------------
old_ma_start = (
    'Ma=Ie=>{const oa=window.__BISTRO_ELAB_ENGINE__;if(ma(""),ya("all"),Ua("all"),Ie){'
    'const Ia=Array.isArray(Ie.visibleBranches)?Ie.visibleBranches:Array.isArray(Ie.visible_branches)?Ie.visible_branches:null,'
    'me=oa&&oa.getRecipeBelongingBranch?oa.getRecipeBelongingBranch(Ie,q!=="all"?q:P[0]?.id||"all"):q!=="all"?q:P[0]?.id||"all";'
    'se(me),J(Ie.id),xe(Ie.name),'
)
new_ma_start = (
    'Ma=(Ie,_isDup=!1)=>{const oa=window.__BISTRO_ELAB_ENGINE__;if(ma(""),ya("all"),Ua("all"),Ie){'
    'const Ia=Array.isArray(Ie.visibleBranches)?[...Ie.visibleBranches]:Array.isArray(Ie.visible_branches)?[...Ie.visible_branches]:null,'
    'me=oa&&oa.getRecipeBelongingBranch?oa.getRecipeBelongingBranch(Ie,q!=="all"?q:P[0]?.id||"all"):q!=="all"?q:P[0]?.id||"all";'
    'se(me),_isDup?(J(null),_setDupFrom(Ie.name||""),xe(_makeUniqueCopyName(Ie.name))):(J(Ie.id),_setDupFrom(null),xe(Ie.name)),'
)
src = replace_exact(src, old_ma_start, new_ma_start, "2a. Ma duplicate signature & state")

old_ma_indirect = (
    'it(Ie.indirectCosts?JSON.parse(JSON.stringify(Ie.indirectCosts)):[]);'
)
new_ma_indirect = (
    'it(Ie.indirectCosts?JSON.parse(JSON.stringify(Ie.indirectCosts)).map((tr,nn)=>_isDup&&tr&&tr.id?{...tr,id:`${tr.id}_copy_${Date.now()}_${nn}`}:tr):[]);'
)
src = replace_exact(src, old_ma_indirect, new_ma_indirect, "2b. Ma deep-clone indirectCosts IDs")

old_ma_row_id = 'return{id:"row_"+nn+"_"+Date.now(),ingredientId:ea?.rawId||Le,'
new_ma_row_id = 'return{id:"row_"+nn+"_"+Date.now()+"_"+Math.random().toString(36).slice(2,6),ingredientId:ea?.rawId||Le,'
src = replace_exact(src, old_ma_row_id, new_ma_row_id, "2c. Ma unique ingredient row IDs")

old_ma_else = 'Vt(Qa)}else{const Ia=q!=="all"?q:P[0]?.id||"all";se(Ia),Z({}),J(null),'
new_ma_else = 'Vt(Qa),_isDup&&B(`Escandallo "${Ie.name}" copiado. Cambia el nombre o ajusta ingredientes y guarda.`)}else{const Ia=q!=="all"?q:P[0]?.id||"all";se(Ia),Z({}),J(null),_setDupFrom(null),'
src = replace_exact(src, old_ma_else, new_ma_else, "2d. Ma duplicate toast & reset _dupFrom")

# ---------------------------------------------------------------------------
# 3. Duplicate-name collision guard in Vr + reset _dupFrom on save
# ---------------------------------------------------------------------------
old_vr_check = (
    'if(!pe.trim()){B("Por favor introduce el nombre del escandallo / elaboración");return}'
    'if(at.length===0&&st===0){B("Debes agregar al menos un ingrediente o sub-elaboración al escandallo");return}'
)
new_vr_check = (
    'if(!pe.trim()){B("Por favor introduce el nombre del escandallo / elaboración");return}'
    'const _vrEng=window.__BISTRO_ELAB_ENGINE__,_vrNorm=x=>_vrEng?_vrEng.normName(x):String(x||"").toLowerCase().trim();'
    'if(!Ae&&(t||[]).some(la=>la&&la.active!==!1&&_vrNorm(la.name)===_vrNorm(pe))){B(`Ya existe un escandallo con el nombre "${pe.trim()}". Cambia el nombre para guardar la copia.`);return}'
    'if(at.length===0&&st===0){B("Debes agregar al menos un ingrediente o sub-elaboración al escandallo");return}'
)
src = replace_exact(src, old_vr_check, new_vr_check, "3a. Vr duplicate name guard")

old_vr_close = '}catch{}we(!1);const Da=Sa.dirtyParents.length>0?'
new_vr_close = '}catch{}we(!1),_setDupFrom(null);const Da=Sa.dirtyParents.length>0?'
src = replace_exact(src, old_vr_close, new_vr_close, "3b. Vr clear _dupFrom on save")

# ---------------------------------------------------------------------------
# 4. Entry Point A: Copy / Duplicate button on every Escandallo Card
# ---------------------------------------------------------------------------
old_card_actions = (
    'e.jsxDEV("div",{className:"flex items-center space-x-1",children:['
    'e.jsxDEV("button",{onClick:()=>Ma(Ie),className:"p-1.5 text-slate-400 hover:text-emerald-600 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition",title:"Editar escandallo",children:'
)
new_card_actions = (
    'e.jsxDEV("div",{className:"flex items-center space-x-1",children:['
    'e.jsxDEV("button",{type:"button",onClick:Le=>{Le.stopPropagation(),Ma(Ie,!0)},className:"p-1.5 text-slate-400 hover:text-indigo-600 dark:hover:text-indigo-400 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition",title:"Copiar / duplicar escandallo",children:e.jsxDEV(bd,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1254,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1253,columnNumber:27},void 0),'
    'e.jsxDEV("button",{onClick:()=>Ma(Ie),className:"p-1.5 text-slate-400 hover:text-emerald-600 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition",title:"Editar escandallo",children:'
)
src = replace_exact(src, old_card_actions, new_card_actions, "4. Card duplicate button")

# ---------------------------------------------------------------------------
# 5. Entry Point B: Modal Header title/subtitle + Quick-Clone Selector in Nuevo Escandallo
# ---------------------------------------------------------------------------
old_modal_header = (
    'e.jsxDEV("h2",{className:"text-base font-bold text-slate-900 dark:text-slate-100",children:Ae?"Editar Escandallo de Elaboración":"Nuevo Escandallo de Elaboración"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1540,columnNumber:19},void 0),'
    'e.jsxDEV("p",{className:"text-xs text-slate-500",children:"Selecciona productos de inventario e insumos, define gramajes con hasta 5 decimales y fija tu margen."},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1543,columnNumber:19},void 0)'
)
new_modal_header = (
    'e.jsxDEV("h2",{className:"text-base font-bold text-slate-900 dark:text-slate-100",children:Ae?"Editar Escandallo de Elaboración":_dupFrom?"Duplicar Escandallo de Elaboración":"Nuevo Escandallo de Elaboración"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1540,columnNumber:19},void 0),'
    'e.jsxDEV("p",{className:"text-xs text-slate-500",children:_dupFrom?`Copia basada en "${_dupFrom}". Cambia el nombre y ajusta ingredientes, cantidades o precios.`:"Selecciona productos de inventario e insumos, define gramajes con hasta 5 decimales y fija tu margen."},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1543,columnNumber:19},void 0)'
)
src = replace_exact(src, old_modal_header, new_modal_header, "5a. Modal header duplicate title & subtitle")

old_section1_title = (
    'e.jsxDEV("span",{className:"text-[11px] font-bold text-slate-400 uppercase tracking-wider block",children:"1. Información del Plato / Elaboración & Rendimiento"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1560,columnNumber:17},void 0),'
)
new_section1_title = (
    'e.jsxDEV("span",{className:"text-[11px] font-bold text-slate-400 uppercase tracking-wider block",children:"1. Información del Plato / Elaboración & Rendimiento"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:1560,columnNumber:17},void 0),'
    '!Ae&&(t||[]).some(Ie=>Ie&&Ie.active!==!1)&&e.jsxDEV("div",{className:"p-3 rounded-xl bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800 flex flex-col sm:flex-row sm:items-center gap-2",children:['
    'e.jsxDEV("div",{className:"flex items-center gap-2 text-indigo-700 dark:text-indigo-300 font-bold text-xs shrink-0",children:[e.jsxDEV(bd,{className:"w-4 h-4"},void 0,!1,{},void 0),e.jsxDEV("span",{children:"Copiar desde escandallo existente:"},void 0,!1,{},void 0)]},void 0,!0,{},void 0),'
    'e.jsxDEV("select",{value:"",onChange:Ie=>{const oa=Ie.target.value;if(!oa)return;const Ia=(t||[]).find(me=>me&&String(me.id)===oa);Ia&&Ma(Ia,!0)},className:"flex-1 px-3 py-2 rounded-xl bg-white dark:bg-slate-900 border border-indigo-200 dark:border-indigo-800 text-slate-900 dark:text-slate-100 text-xs font-medium focus:outline-none focus:border-emerald-500",children:['
    'e.jsxDEV("option",{value:"",children:_dupFrom?`Copiado desde "${_dupFrom}" — elegir otro escandallo...`:"— Opcional: seleccionar un escandallo para duplicar —"},void 0,!1,{},void 0),'
    '[...(t||[])].filter(Ie=>Ie&&Ie.active!==!1).sort((Ie,oa)=>String(Ie.name||"").localeCompare(String(oa.name||""))).map(Ie=>e.jsxDEV("option",{value:String(Ie.id),children:`${Ie.name} (${Ie.category||"Elaboraciones"} · ${(Ie.ingredients||[]).length} ing.)`},String(Ie.id),!1,{},void 0))'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
)
src = replace_exact(src, old_section1_title, new_section1_title, "5b. Quick-clone selector in Nuevo Escandallo modal")

# ---------------------------------------------------------------------------
# 6. Entry Point C: "Copiar como Nuevo" button inside Edit Modal Footer
# ---------------------------------------------------------------------------
old_modal_footer = (
    'e.jsxDEV("div",{className:"flex items-center justify-end gap-3 pt-3 border-t border-slate-200 dark:border-slate-800 shrink-0",children:['
    'e.jsxDEV("button",{type:"button",onClick:()=>we(!1),className:"px-5 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-semibold hover:bg-slate-200 dark:hover:bg-slate-700 transition",children:"Cancelar"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:2366,columnNumber:17},void 0),'
    'e.jsxDEV("button",{type:"submit",disabled:$,className:"px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold shadow-md transition",children:$?"Guardando...":Ae?"Guardar Cambios del Escandallo":"Crear Escandallo"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:2373,columnNumber:17},void 0)'
    ']},void 0,!0,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:2365,columnNumber:15},void 0)'
)
new_modal_footer = (
    'e.jsxDEV("div",{className:"flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-200 dark:border-slate-800 shrink-0",children:['
    'Ae?e.jsxDEV("button",{type:"button",disabled:$,onClick:()=>{const _origName=String(pe||"Escandallo").trim()||"Escandallo";J(null),_setDupFrom(_origName),xe(_makeUniqueCopyName(_origName)),B(`Duplicando desde "${_origName}". Ajusta el nombre o ingredientes y pulsa "Crear Escandallo".`)},className:"flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800 text-indigo-700 dark:text-indigo-300 font-bold hover:bg-indigo-100 dark:hover:bg-indigo-900/50 transition",title:"Crear un nuevo escandallo a partir de este sin modificar el original",children:[e.jsxDEV(bd,{className:"w-4 h-4"},void 0,!1,{},void 0),e.jsxDEV("span",{children:"Copiar como Nuevo"},void 0,!1,{},void 0)]},void 0,!0,{},void 0):e.jsxDEV("div",{},void 0,!1,{},void 0),'
    'e.jsxDEV("div",{className:"flex items-center gap-3",children:['
    'e.jsxDEV("button",{type:"button",onClick:()=>{we(!1),_setDupFrom(null)},className:"px-5 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-semibold hover:bg-slate-200 dark:hover:bg-slate-700 transition",children:"Cancelar"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:2366,columnNumber:17},void 0),'
    'e.jsxDEV("button",{type:"submit",disabled:$,className:"px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold shadow-md transition",children:$?"Guardando...":Ae?"Guardar Cambios del Escandallo":"Crear Escandallo"},void 0,!1,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:2373,columnNumber:17},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{fileName:"/app/applet/src/components/RecipeCostingView.tsx",lineNumber:2365,columnNumber:15},void 0)'
)
src = replace_exact(src, old_modal_footer, new_modal_footer, "6. Modal footer Copiar como Nuevo button")

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print(f"DONE! Bundle updated: {orig_len} -> {len(src)} chars ({len(src)-orig_len:+d})")
