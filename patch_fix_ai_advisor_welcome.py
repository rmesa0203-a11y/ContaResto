#!/usr/bin/env python3
"""
Surgical patch for BistroConta / ContaResto POS bundle (assets/index-DCC2oYkl.js):
Fixes AI Advisor ('Asesor IA' / y6e) welcome message not updating with real sales & P&L data:
  1. Adds __BISTRO_EXTRACT_YYYY_MM__, __BISTRO_IS_SALE_CANCELLED__, and __BISTRO_PICK_ACTIVE_PNL__
     so Xv & Ea always normalize dates (YYYY-MM-DD, DD/MM/YYYY, ISO, timestamps) and pick the active
     month with real sales instead of getting hijacked by empty/future/malformed month keys.
  2. Updates Ea in App.tsx to use __BISTRO_PICK_ACTIVE_PNL__(Ja) inside S.useMemo.
  3. Allows App.tsx route-change cloud sync to refresh live sales/expenses/inventory when opening
     'ai-advisor' (5s debounce while online, zero delay offline, preserving pending offline items).
  4. Makes y6e's 'welcome' message reactive via S.useMemo + S.useEffect so it immediately updates
     whenever currentPnL, sales, expenses, inventory, or currency change (after cloud sync, POS
     sales, Reconciler sales, cancellations, or currency switches) without disturbing chat history.
  5. Replaces hardcoded '29.5%' Food Cost quick prompt in y6e with live y.foodCostPct.
"""
import sys
from pathlib import Path

BUNDLE = Path("/app/applet/assets/index-DCC2oYkl.js")
code = BUNDLE.read_text(encoding="utf-8")
orig_len = len(code)

def replace_exact(src: str, old: str, new: str, label: str) -> str:
    count = src.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 match, found {count}")
    return src.replace(old, new, 1)

# ---------------------------------------------------------------------------
# 1. Global date/month normalization & active P&L picker + Xv normalization
# ---------------------------------------------------------------------------
helpers_code = (
    'if(typeof window<"u"&&!window.__BISTRO_EXTRACT_YYYY_MM__){'
    'window.__BISTRO_EXTRACT_YYYY_MM__=function(_v,_fb){'
    'const _ok=_s=>typeof _s=="string"&&/^\\d{4}-(0[1-9]|1[0-2])$/.test(_s);'
    'const _safeFb=_ok(_fb)?_fb:"";'
    'if(_v==null||_v==="")return _safeFb;'
    'if(_v instanceof Date&&!isNaN(_v.getTime())){'
    'return _v.getFullYear()+"-"+String(_v.getMonth()+1).padStart(2,"0");'
    '}'
    'if(typeof _v=="number"&&Number.isFinite(_v)&&_v>1e11){'
    'const _d=new Date(_v);'
    'if(!isNaN(_d.getTime()))return _d.getFullYear()+"-"+String(_d.getMonth()+1).padStart(2,"0");'
    '}'
    'const _str=String(_v).trim();'
    'if(!_str)return _safeFb;'
    'let _m=_str.match(/^(\\d{4})[-/](\\d{1,2})(?:[-/]\\d{1,2}|$|T|\\s)/);'
    'if(_m){'
    'const _yr=Number(_m[1]),_mo=Number(_m[2]);'
    'if(_yr>=2000&&_yr<=2100&&_mo>=1&&_mo<=12)return _yr+"-"+String(_mo).padStart(2,"0");'
    '}'
    '_m=_str.match(/^(\\d{1,2})[-/](\\d{1,2})[-/](\\d{4})(?:$|T|\\s)/);'
    'if(_m){'
    'const _yr=Number(_m[3]),_mo=Number(_m[2]);'
    'if(_yr>=2000&&_yr<=2100&&_mo>=1&&_mo<=12)return _yr+"-"+String(_mo).padStart(2,"0");'
    '}'
    'const _parsed=Date.parse(_str);'
    'if(Number.isFinite(_parsed)){'
    'const _d=new Date(_parsed);'
    'const _yr=_d.getFullYear(),_mo=_d.getMonth()+1;'
    'if(_yr>=2000&&_yr<=2100&&_mo>=1&&_mo<=12)return _yr+"-"+String(_mo).padStart(2,"0");'
    '}'
    'return _safeFb;'
    '};'
    'window.__BISTRO_IS_SALE_CANCELLED__=function(_s){'
    'if(!_s||typeof _s!="object")return!0;'
    'if(_s.isCancelled===!0||_s.is_cancelled===!0)return!0;'
    'const _st=String(_s.status||"").toLowerCase().trim();'
    'return _st==="cancelled"||_st==="anulada"||_st==="canceled"||_st==="void"||_st==="voided";'
    '};'
    'window.__BISTRO_PICK_ACTIVE_PNL__=function(_list,_curOverride){'
    'if(!Array.isArray(_list)||_list.length===0)return null;'
    'const _valid=_list.filter(_r=>_r&&typeof _r.month=="string"&&/^\\d{4}-(0[1-9]|1[0-2])$/.test(_r.month))'
    '.sort((_a,_b)=>_a.month.localeCompare(_b.month));'
    'if(_valid.length===0)return _list[_list.length-1]||_list[0]||null;'
    'const _cur=(typeof _curOverride=="string"&&/^\\d{4}-(0[1-9]|1[0-2])$/.test(_curOverride))'
    '?_curOverride'
    ':(typeof window.__BISTRO_LOCAL_DATE_STR__=="function"?window.__BISTRO_LOCAL_DATE_STR__().slice(0,7):new Date().toISOString().slice(0,7));'
    'const _hasRev=_r=>Number(_r?.totalRevenue||0)>0;'
    'const _hasAny=_r=>_hasRev(_r)||Number(_r?.totalCOGS||0)>0||Number(_r?.totalLaborCost||0)>0||Number(_r?.totalOpex||0)>0||Number(_r?.totalWasteCost||0)>0;'
    'const _curEntry=_valid.find(_r=>_r.month===_cur)||null;'
    'if(_curEntry&&_hasRev(_curEntry))return _curEntry;'
    'for(let _i=_valid.length-1;_i>=0;_i--){if(_hasRev(_valid[_i]))return _valid[_i];}'
    'if(_curEntry&&_hasAny(_curEntry))return _curEntry;'
    'for(let _i=_valid.length-1;_i>=0;_i--){if(_hasAny(_valid[_i]))return _valid[_i];}'
    'return _curEntry||_valid[_valid.length-1]||_valid[0];'
    '};'
    '}'
)

old_xv_head = (
    'function Xv(t=[],a=[],r=[],n=[],s=[],o=[],l=[],c=[]){'
    'const u=window.__BISTRO_LOCAL_DATE_STR__().slice(0,7),m=new Set([u]);'
    '(t||[]).forEach(f=>{f&&f.month&&m.add(String(f.month).slice(0,7))}),'
    '(a||[]).forEach(f=>{f&&!f.isCancelled&&f.status!=="cancelled"&&f.status!=="anulada"&&f.date&&m.add(String(f.date).slice(0,7))}),'
    '(r||[]).forEach(f=>{f&&!f.isCancelled&&f.date&&m.add(String(f.date).slice(0,7))}),'
    '(c||[]).forEach(f=>{f&&!f.isCancelled&&f.date&&m.add(String(f.date).slice(0,7))});'
    'const b=f=>String(f||"").toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").trim(),'
    'v=f=>String(f||"").replace(/^(rec_|inv_|ing_)+/,"").trim();'
    'return Array.from(m).filter(Boolean).sort().map(f=>{'
    'const y=(t||[]).find(Dt=>Dt&&Dt.month===f)||null,'
    'N=(a||[]).filter(Dt=>Dt&&!Dt.isCancelled&&Dt.status!=="cancelled"&&Dt.status!=="anulada"&&(Dt.date?String(Dt.date).slice(0,7):u)===f),'
    'E=(r||[]).filter(Dt=>Dt&&!Dt.isCancelled&&!(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(Dt))&&(Dt.date?String(Dt.date).slice(0,7):u)===f);'
)

new_xv_head = (
    helpers_code +
    'function Xv(t=[],a=[],r=[],n=[],s=[],o=[],l=[],c=[]){'
    'const _exYM=(_val,_fb)=>window.__BISTRO_EXTRACT_YYYY_MM__?window.__BISTRO_EXTRACT_YYYY_MM__(_val,_fb):(_val?String(_val).slice(0,7):_fb),'
    '_isCan=_s=>window.__BISTRO_IS_SALE_CANCELLED__?window.__BISTRO_IS_SALE_CANCELLED__(_s):(!_s||_s.isCancelled||_s.status==="cancelled"||_s.status==="anulada"),'
    'u=_exYM(window.__BISTRO_LOCAL_DATE_STR__(),new Date().toISOString().slice(0,7)),'
    'm=new Set([u]);'
    '(t||[]).forEach(f=>{const _ym=f&&_exYM(f.month,"");_ym&&m.add(_ym)}),'
    '(a||[]).forEach(f=>{if(!f||_isCan(f))return;const _ym=_exYM(f.date||f.createdAt||f.created_at||f.timestamp,"");_ym&&m.add(_ym)}),'
    '(r||[]).forEach(f=>{if(!f||f.isCancelled)return;const _ym=_exYM(f.date||f.createdAt||f.created_at,"");_ym&&m.add(_ym)}),'
    '(c||[]).forEach(f=>{if(!f||f.isCancelled)return;const _ym=_exYM(f.date||f.createdAt||f.created_at,"");_ym&&m.add(_ym)});'
    'const b=f=>String(f||"").toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").trim(),'
    'v=f=>String(f||"").replace(/^(rec_|inv_|ing_)+/,"").trim();'
    'return Array.from(m).filter(_ym=>/^\\d{4}-(0[1-9]|1[0-2])$/.test(_ym)).sort().map(f=>{'
    'const y=(t||[]).find(Dt=>Dt&&_exYM(Dt.month,"")===f)||null,'
    'N=(a||[]).filter(Dt=>Dt&&!_isCan(Dt)&&_exYM(Dt.date||Dt.createdAt||Dt.created_at||Dt.timestamp,u)===f),'
    'E=(r||[]).filter(Dt=>Dt&&!Dt.isCancelled&&!(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(Dt))&&_exYM(Dt.date||Dt.createdAt||Dt.created_at,u)===f);'
)
code = replace_exact(code, old_xv_head, new_xv_head, "Xv head normalization")

# 1b. Normalize payroll & waste date checks inside Xv
old_xv_pay = 'if(String(nt.date||nt.paymentDate||"").slice(0,7)===f){const bt=Number(nt.netAmount??nt.amount??nt.totalPaid??0);'
new_xv_pay = 'if(_exYM(nt.date||nt.paymentDate||"","")===f){const bt=Number(nt.netAmount??nt.amount??nt.totalPaid??0);'
code = replace_exact(code, old_xv_pay, new_xv_pay, "Xv payroll date")

old_xv_waste = 'const ie=(c||[]).filter(Dt=>Dt&&!Dt.isCancelled&&(Dt.date?String(Dt.date).slice(0,7):u)===f),G=ie.reduce((Dt,wt)=>Dt+window.__BISTRO_WASTE_ROW_COST__(wt),0)'
new_xv_waste = 'const ie=(c||[]).filter(Dt=>Dt&&!Dt.isCancelled&&_exYM(Dt.date||Dt.createdAt||Dt.created_at,u)===f),G=ie.reduce((Dt,wt)=>Dt+window.__BISTRO_WASTE_ROW_COST__(wt),0)'
code = replace_exact(code, old_xv_waste, new_xv_waste, "Xv waste date")

# ---------------------------------------------------------------------------
# 2. App.tsx Ea active P&L selector (memoized)
# ---------------------------------------------------------------------------
old_ea = 'Ja=S.useMemo(()=>Xv(ta,it,_allMergedExpenses,C,Oe,We,Vt,ze),[ta,it,_allMergedExpenses,C,Oe,We,Vt,ze]),Ea=Wi(Ja&&Ja.length>0?Ja[Ja.length-1]||Ja[0]:null),'
new_ea = (
    'Ja=S.useMemo(()=>Xv(ta,it,_allMergedExpenses,C,Oe,We,Vt,ze),[ta,it,_allMergedExpenses,C,Oe,We,Vt,ze]),'
    'Ea=S.useMemo(()=>Wi(window.__BISTRO_PICK_ACTIVE_PNL__?window.__BISTRO_PICK_ACTIVE_PNL__(Ja):(Ja&&Ja.length>0?Ja[Ja.length-1]||Ja[0]:null)),[Ja]),'
)
code = replace_exact(code, old_ea, new_ea, "App.tsx Ea selector")

# ---------------------------------------------------------------------------
# 3. App.tsx [r, l] cloud refresh cooldown for ai-advisor (5s vs 60s)
# ---------------------------------------------------------------------------
old_pull = 'if(!Nr()||!l||!_online||_now-_last<6e4)return;window.__BISTRO_LAST_VIEW_PULL__=_now;'
new_pull = 'if(!Nr()||!l||!_online||_now-_last<(r==="ai-advisor"?5e3:6e4))return;window.__BISTRO_LAST_VIEW_PULL__=_now;'
code = replace_exact(code, old_pull, new_pull, "App.tsx ai-advisor cloud refresh cooldown")

# ---------------------------------------------------------------------------
# 4. y6e reactive welcome message synced with live currentPnL + currency
# ---------------------------------------------------------------------------
old_welcome = (
    'const y=Wi(t),[N,E]=S.useState([{id:"welcome",sender:"ai",text:`### ☕ ¡Hola! Soy tu Asesor Financiero & Auditor Gastronómico con IA.\n\n'
    'He analizado en tiempo real las finanzas de tu cafetería/restaurante para el mes de **${y.month}**:\n'
    '- **Food Cost Actual:** \\`${Fn(y.foodCostPct,1)}\\` (Target del sector: 28% - 32%)\n'
    '- **Costo Laboral:** \\`${Fn(y.laborCostPct,1)}\\`\n'
    '- **Prime Cost:** \\`${Fn(y.primeCostPct,1)}\\` (Benchmark seguro: < 60%)\n'
    '- **Ventas Totales:** \\`${kt(y.totalRevenue,r)}\\`\n'
    '- **Utilidad Neta:** \\`${kt(y.netProfit,r)}\\` (\\`${Fn(y.netMarginPct,1)}\\`)\n\n'
    '📎 **Lector de Documentos & Conciliación POS:** Carga tu **CSV exportado desde Excel** o un **PDF de resumen de ventas**. '
    'La app comparará automáticamente **nombres y precios unitarios contra el stock de la sucursal elegida**, '
    'te mostrará sugerencias con sus precios reales y te permitirá corregir cualquier diferencia antes de registrar la venta POS.`,'
    'timestamp:new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}]),'
)

new_welcome = (
    'const y=S.useMemo(()=>Wi(t),[t]),'
    '_liveWelcomeText=S.useMemo(()=>`### ☕ ¡Hola! Soy tu Asesor Financiero & Auditor Gastronómico con IA.\n\n'
    'He analizado en tiempo real las finanzas de tu cafetería/restaurante para el mes de **${y.month}**:\n'
    '- **Food Cost Actual:** \\`${Fn(y.foodCostPct,1)}\\` (Target del sector: 28% - 32%)\n'
    '- **Costo Laboral:** \\`${Fn(y.laborCostPct,1)}\\`\n'
    '- **Prime Cost:** \\`${Fn(y.primeCostPct,1)}\\` (Benchmark seguro: < 60%)\n'
    '- **Ventas Totales:** \\`${kt(y.totalRevenue,r)}\\`\n'
    '- **Utilidad Neta:** \\`${kt(y.netProfit,r)}\\` (\\`${Fn(y.netMarginPct,1)}\\`)\n\n'
    '📎 **Lector de Documentos & Conciliación POS:** Carga tu **CSV exportado desde Excel** o un **PDF de resumen de ventas**. '
    'La app comparará automáticamente **nombres y precios unitarios contra el stock de la sucursal elegida**, '
    'te mostrará sugerencias con sus precios reales y te permitirá corregir cualquier diferencia antes de registrar la venta POS.`,'
    '[y.month,y.foodCostPct,y.laborCostPct,y.primeCostPct,y.totalRevenue,y.netProfit,y.netMarginPct,r?.code,r?.symbol,r?.position]),'
    '[N,E]=S.useState(()=>[{id:"welcome",sender:"ai",text:_liveWelcomeText,'
    'timestamp:new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}]),'
    '_syncWelcomeRef=(S.useEffect(()=>{E(_prev=>{if(!Array.isArray(_prev)||_prev.length===0)return[{id:"welcome",sender:"ai",text:_liveWelcomeText,timestamp:new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}];const _wIdx=_prev.findIndex(_msg=>_msg&&_msg.id==="welcome");if(_wIdx===-1||_prev[_wIdx].text===_liveWelcomeText)return _prev;const _next=[..._prev];_next[_wIdx]={..._prev[_wIdx],text:_liveWelcomeText,timestamp:new Date().toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})};return _next})},[_liveWelcomeText]),null),'
)
code = replace_exact(code, old_welcome, new_welcome, "y6e reactive welcome message")

# ---------------------------------------------------------------------------
# 5. Replace hardcoded 29.5% quick prompt in y6e with live Food Cost %
# ---------------------------------------------------------------------------
old_prompt = '{title:"Plan para Reducir Food Cost",prompt:"Mi Food Cost está en 29.5%. Dame un plan paso a paso con porciones, mermas de café y negociación de leche para llevarlo al 26%."}'
new_prompt = '{title:"Plan para Reducir Food Cost",prompt:y.foodCostPct>0?`Mi Food Cost actual está en ${Fn(y.foodCostPct,1)} (mes ${y.month}). Dame un plan paso a paso con porciones, mermas y negociación de insumos para optimizarlo y acercarlo al rango objetivo (28% - 32%).`:"Analiza mi Food Cost actual y dame un plan paso a paso con porciones, mermas y negociación de insumos para mantenerlo en el rango objetivo (28% - 32%)."}'
code = replace_exact(code, old_prompt, new_prompt, "y6e live Food Cost quick prompt")

BUNDLE.write_text(code, encoding="utf-8")
print(f"PATCH_OK: {orig_len} -> {len(code)} bytes (+{len(code) - orig_len})")
