#!/usr/bin/env python3
"""
Fix conversion factor selection jumping in:
1. BranchesTransfersView (IAe):
   - Remove `s` (inventory) from `_trSyncDefaults` useEffect deps so background
     sync / Realtime updates never wipe out the user's selected unit, direction,
     or conversion factor. Guard with `_trLastSyncKey` ref (`G|ge|J`).
   - Store `_trConvFactor` as a string and use `type="text" inputMode="decimal"`
     without `onFocus: ev.target.select()` or `Number(v)` coercion on every keystroke.
   - Normalize `<select>` `value` against `_unitOpts` so it never jumps to option 0.
   - Remove `animate-in fade-in` on the conversion panel & stop propagation on controls.
2. InventoryView:
   - Fix branch unit conversion factor input the same way (text + inputMode="decimal",
     no `onFocus: select()`, raw decimal string while editing).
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


# 1. IAe state hooks: store _trConvFactor as string + add _trInvRef and _trLastSyncKey
old_state = (
    '[_trDestUnit,_setTrDestUnit]=S.useState(""),'
    '[_trConvMode,_setTrConvMode]=S.useState("same"),'
    '[_trConvFactor,_setTrConvFactor]=S.useState(1),'
)
new_state = (
    '[_trDestUnit,_setTrDestUnit]=S.useState(""),'
    '[_trConvMode,_setTrConvMode]=S.useState("same"),'
    '[_trConvFactor,_setTrConvFactor]=S.useState("1"),'
    '_trInvRef=S.useRef(s),_trLastSyncKey=S.useRef(""),'
)
src = replace_exact(src, old_state, new_state, "1. IAe conversion state & refs")

# 2. IAe _trSyncDefaults: NEVER depend on `s`; only sync when G|ge|J actually changes
old_sync = (
    '_trSyncDefaults=S.useEffect(()=>{if(!G){_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor(1);return}'
    'const _it=s.find(x=>x.id===G);if(!_it)return;const _ou=We(_it,ge),_du=We(_it,J);'
    'const _def=window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__?window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__(_it,_ou,_du,J,ge):{destUnit:_du,mode:"same",factorInput:1};'
    '_setTrDestUnit(_def.destUnit||_du||_ou),_setTrConvMode(_def.mode||"same"),_setTrConvFactor(_def.factorInput||1)},[G,ge,J,s]),'
)
new_sync = (
    '_trSyncDefaults=(_trInvRef.current=s,S.useEffect(()=>{'
    'const _sk=`${G||""}|${ge||""}|${J||""}`;'
    'if(!G){_trLastSyncKey.current="",_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor("1");return}'
    'if(_trLastSyncKey.current===_sk)return;'
    'const _invList=Array.isArray(_trInvRef.current)?_trInvRef.current:[];'
    'const _it=_invList.find(x=>x.id===G);if(!_it)return;'
    '_trLastSyncKey.current=_sk;'
    'const _ou=We(_it,ge),_du=We(_it,J);'
    'const _def=window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__?window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__(_it,_ou,_du,J,ge):{destUnit:_du,mode:"same",factorInput:1};'
    '_setTrDestUnit(_def.destUnit||_du||_ou),_setTrConvMode(_def.mode||"same"),_setTrConvFactor(String(_def.factorInput??1))'
    '},[G,ge,J])),'
)
src = replace_exact(src, old_sync, new_sync, "2. IAe _trSyncDefaults decoupled from inventory `s`")

# 3. IAe Xe: parse string _trConvFactor cleanly & reset ref + string state on add
old_xe_parse = 'const _facIn=Number(_trConvFactor);'
new_xe_parse = 'const _facIn=Number(String(_trConvFactor??"").replace(/,/g,"."));'
src = replace_exact(src, old_xe_parse, new_xe_parse, "3a. Xe decimal-safe factor parsing")

old_xe_reset = 'De(""),Re(""),fe(1),_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor(1),Ke(!1)},'
new_xe_reset = 'De(""),Re(""),fe(1),_trLastSyncKey.current="",_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor("1"),Ke(!1)},'
src = replace_exact(src, old_xe_reset, new_xe_reset, "3b. Xe reset conversion ref & string state")

# 4. IAe Transfer Modal conversion panel: stable select value, no animate-in, decimal text input, no onFocus select
old_panel = (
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
)

new_panel = (
    'bt&&(()=>{const _selIt=s.find(x=>x.id===bt.item_id),_ou=bt.inventory?.unit||"unidades",_duRaw=(_trDestUnit&&String(_trDestUnit).trim())||bt.inventory?.destUnit||_ou,_cu=x=>window.__BISTRO_CANON_UNIT_SIMPLE__?window.__BISTRO_CANON_UNIT_SIMPLE__(x):String(x||"").toLowerCase().trim(),_unitOpts=window.__BISTRO_GET_UNIT_OPTIONS__?window.__BISTRO_GET_UNIT_OPTIONS__(_duRaw,null):[{value:_duRaw,label:_duRaw}],_matchedOpt=_unitOpts.find(o=>o.value===_duRaw)||_unitOpts.find(o=>_cu(o.value)===_cu(_duRaw)),_du=_matchedOpt?_matchedOpt.value:_duRaw,_isSame=_cu(_ou)===_cu(_du),_mode=_isSame?"same":(_trConvMode==="multiply"?"multiply":"divide"),_qtyN=Number(Ne)||0,_origC=Number(bt.inventory?.costCUP||0),_facParsed=Number(String(_trConvFactor??"").replace(/,/g,".")),_facN=Number.isFinite(_facParsed)&&_facParsed>0?_facParsed:1,_pv=window.__BISTRO_CALC_TRANSFER_CONV__?window.__BISTRO_CALC_TRANSFER_CONV__(_qtyN,_origC,_mode,_isSame?1:_facN):{destQty:_qtyN,destUnitCost:_origC,totalCost:+(_qtyN*_origC).toFixed(2)};'
    'return e.jsxDEV("div",{className:"p-3 bg-blue-50/90 dark:bg-slate-800/80 border border-blue-200 dark:border-slate-700 rounded-xl space-y-2.5 text-xs",children:['
    'e.jsxDEV("div",{className:"flex items-center justify-between gap-2",children:['
    'e.jsxDEV("div",{className:"flex items-center gap-2 min-w-0",children:['
    'e.jsxDEV(wn,{className:"w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0"},void 0,!1,{},void 0),'
    'e.jsxDEV("div",{className:"min-w-0 truncate",children:['
    'e.jsxDEV("span",{className:"font-bold text-slate-800 dark:text-slate-100",children:bt.inventory?.name},void 0,!1,{},void 0),'
    'e.jsxDEV("span",{className:"ml-2 font-mono tabular-nums font-semibold text-blue-700 dark:text-blue-400",children:["Disp: ",+bt.current_stock.toFixed(2)," ",_ou," · C/U $",window.__BISTRO_FMT_NUM__(_origC,2)]},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
    'e.jsxDEV("button",{type:"button",onClick:()=>{De(""),Re(""),fe(1),_trLastSyncKey.current="",_setTrDestUnit(""),_setTrConvMode("same"),_setTrConvFactor("1")},className:"shrink-0 px-2.5 py-1 text-[11px] font-bold text-rose-600 hover:text-rose-700 dark:text-rose-400 hover:bg-rose-100 dark:hover:bg-rose-950/50 rounded-md border border-rose-200 dark:border-rose-800 transition flex items-center gap-1 cursor-pointer",title:"Eliminar selección activa",children:[e.jsxDEV(On,{className:"w-3.5 h-3.5"},void 0,!1,{},void 0),e.jsxDEV("span",{children:"Quitar"},void 0,!1,{},void 0)]},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
    'e.jsxDEV("div",{className:"grid grid-cols-1 sm:grid-cols-12 gap-2 pt-2 border-t border-blue-200/70 dark:border-slate-700/80 items-end",children:['
    'e.jsxDEV("div",{className:"sm:col-span-4",children:['
    'e.jsxDEV("label",{className:"block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1",children:"Unidad en destino"},void 0,!1,{},void 0),'
    'e.jsxDEV("select",{value:_du,onChange:ev=>{ev.stopPropagation();const nu=ev.target.value;_setTrDestUnit(nu);const df=window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__?window.__BISTRO_GET_TRANSFER_CONV_DEFAULTS__(_selIt,_ou,nu,J,ge):{mode:"same",factorInput:1};_setTrConvMode(df.mode||"same");_setTrConvFactor(String(df.factorInput??1))},className:"w-full min-h-[38px] px-2.5 py-1.5 text-xs font-semibold rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer",children:_unitOpts.map(opt=>e.jsxDEV("option",{value:opt.value,children:opt.label},opt.value,!1,{},void 0))},void 0,!1,{},void 0)'
    ']},void 0,!0,{},void 0),'
    '!_isSame&&e.jsxDEV("div",{className:"sm:col-span-5",children:['
    'e.jsxDEV("label",{className:"block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1",children:"Conversión de unidad y costo"},void 0,!1,{},void 0),'
    'e.jsxDEV("div",{className:"grid grid-cols-2 gap-1 p-0.5 bg-slate-200/80 dark:bg-slate-900 rounded-lg",children:['
    'e.jsxDEV("button",{type:"button",onClick:ev=>{ev.preventDefault();ev.stopPropagation();_setTrConvMode("divide")},className:"px-2 py-1.5 text-[11px] font-semibold rounded-md transition whitespace-nowrap truncate cursor-pointer"+(_mode==="divide"?" bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm":" text-slate-600 dark:text-slate-400"),title:"1 "+_ou+" equivale a N "+_du+" (divide el costo entre N)",children:"1 "+_ou+" = N "+_du},void 0,!1,{},void 0),'
    'e.jsxDEV("button",{type:"button",onClick:ev=>{ev.preventDefault();ev.stopPropagation();_setTrConvMode("multiply")},className:"px-2 py-1.5 text-[11px] font-semibold rounded-md transition whitespace-nowrap truncate cursor-pointer"+(_mode==="multiply"?" bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm":" text-slate-600 dark:text-slate-400"),title:"N "+_ou+" equivalen a 1 "+_du+" (multiplica el costo por N)",children:"N "+_ou+" = 1 "+_du},void 0,!1,{},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
    '!_isSame&&e.jsxDEV("div",{className:"sm:col-span-3",children:['
    'e.jsxDEV("label",{className:"block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1",children:"Factor (N)"},void 0,!1,{},void 0),'
    'e.jsxDEV("input",{type:"text",inputMode:"decimal",autoComplete:"off",spellCheck:!1,value:_trConvFactor===null||_trConvFactor===void 0?"":String(_trConvFactor),onChange:ev=>{ev.stopPropagation();const v=String(ev.target.value||"").replace(/,/g,".");if(v===""||/^\\d*\\.?\\d*$/.test(v))_setTrConvFactor(v)},placeholder:"Ej: 15",className:"w-full min-h-[38px] px-2.5 py-1.5 text-xs font-mono font-bold text-center rounded-lg border border-blue-300 dark:border-blue-700 bg-white dark:bg-slate-900 text-blue-700 dark:text-blue-300 focus:outline-none focus:ring-2 focus:ring-blue-500"},void 0,!1,{},void 0)'
    ']},void 0,!0,{},void 0)'
    ']},void 0,!0,{},void 0),'
)
src = replace_exact(src, old_panel, new_panel, "4. IAe stable select, toggle buttons & decimal text factor input")

# 5. InventoryView: fix branch unit conversion factor input the exact same way
old_inv_input = (
    'e.jsxDEV("input",{type:"number",step:"any",min:"0.0001",value:Na,'
    'onChange:Ie=>{const oa=Ie.target.value;tt(Ia=>({...Ia,branchUnitConversions:{...Ia.branchUnitConversions||{},[Se.id]:oa===""?"":Number(oa)}}))},'
    'onFocus:Ie=>Ie.target.select(),'
    'className:"w-20 px-2 py-1 bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 rounded-md font-mono font-bold text-xs text-center text-indigo-700 dark:text-indigo-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"},void 0,!1,{},void 0)'
)
new_inv_input = (
    'e.jsxDEV("input",{type:"text",inputMode:"decimal",autoComplete:"off",spellCheck:!1,value:Na===null||Na===void 0?"":String(Na),'
    'onChange:Ie=>{const oa=String(Ie.target.value||"").replace(/,/g,".");if(oa===""||/^\\d*\\.?\\d*$/.test(oa))tt(Ia=>({...Ia,branchUnitConversions:{...Ia.branchUnitConversions||{},[Se.id]:oa}}))},'
    'className:"w-20 px-2 py-1 bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 rounded-md font-mono font-bold text-xs text-center text-indigo-700 dark:text-indigo-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"},void 0,!1,{},void 0)'
)
src = replace_exact(src, old_inv_input, new_inv_input, "5. InventoryView decimal-safe branch conversion factor input")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
