#!/usr/bin/env python3
"""
Surgical fix for shift-closing petty cash expenses & extractions across ALL close paths:
  1. IpvSheetView.tsx:
     - Fix useEffect([bt, wt]) that WIPED Xe back to [] whenever modal opened/closed or workShifts polled!
     - Fix jr (add petty item) & Sr (delete petty item): default concept when empty, persist immediately to open shift & expenses, tombstone deletes.
     - Fix Aa (confirm IPV close): capture Xe + open shift petty + typed-but-unclicked (Ct, va) BEFORE closing modal; save pettyCashExpenses & totals onto Yr (IPV sheet), Qt (CashReport with BOTH pettyCashExpenses and pettyExpenses), AND k(en.id, ...) (onCloseShift); also upsert real expenses even if en is null.
  2. WorkShiftModal.tsx:
     - Fix Oe & Ct: auto-default concept if amount > 0 and concept empty; union-merge te + nt.pettyCashExpenses + localStorage before closing; compute & pass shiftRealExpensesTotal + shiftExtractionsTotal.
  3. App.tsx Nn (onCloseShift):
     - Resolve shift from Jt + fresh localStorage caches; union-merge mt.pettyCashExpenses with existing shift pettyCashExpenses; recalculate expectedCash/difference even when _linked.length === 0; persist synchronously to ALL 3 localStorage caches + Va.setLocalCache; add 1500ms timeout on Lv().
  4. __BISTRO_MARK_SHIFT_CLOSED__ & __BISTRO_MERGE_WORK_SHIFTS__ ($ overlay):
     - Union-merge pettyCashExpenses when marking/overlaying closed shifts so closed-shifts map can NEVER wipe pettyCashExpenses to [] or undefined.
  5. Display consistency:
     - Fix App.tsx Ja (pass ot=ipvSheets instead of Dt=ingredients) + pass merged shift expenses to SalesExpensesView (kAe) and FinancialReports (VAe).
     - Fix CashRegisterView _allExtractions to also include cashClosings ($ -> pettyCashExpenses / pettyExpenses) deduplicated with shifts (D).
"""
from pathlib import Path

BUNDLE_PATH = Path("/app/applet/assets/index-DCC2oYkl.js")
src = BUNDLE_PATH.read_text(encoding="utf-8")

def replace_exact(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 match, found {count}.\nAnchor prefix: {old[:150]!r}")
    print(f"OK: {label} (delta {len(new) - len(old):+d} chars)")
    return text.replace(old, new, 1)

# ---------------------------------------------------------------------------
# 1A. IpvSheetView.tsx: Fix useEffect([bt, wt]) that wiped Xe on modal toggle
#     or background workShifts polling!
# ---------------------------------------------------------------------------
old_ipv_eff = (
    'S.useEffect(()=>{bt?(Lt((bt.initialCash===void 0||bt.initialCash===null||bt.initialCash===""||isNaN(Number(bt.initialCash)))?0:Math.max(0,Number(bt.initialCash))),ze(bt.pettyCashExpenses||[])):(Lt(0),ze([]))},[bt,wt]);'
)
new_ipv_eff = (
    'const _ipvPettyShiftRef=S.useRef(null);'
    'S.useEffect(()=>{const _sid=bt?.id||null;if(_sid!==_ipvPettyShiftRef.current){_ipvPettyShiftRef.current=_sid;if(bt){Lt((bt.initialCash===void 0||bt.initialCash===null||bt.initialCash===""||isNaN(Number(bt.initialCash)))?0:Math.max(0,Number(bt.initialCash)));const _initL=window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(bt.id,bt.pettyCashExpenses,[]).pettyCashExpenses:(Array.isArray(bt.pettyCashExpenses)?bt.pettyCashExpenses:[]);ze(_initL)}else{Lt(0),ze([])}}else if(bt&&Array.isArray(bt.pettyCashExpenses)&&bt.pettyCashExpenses.length>0){ze(prev=>{const _m=window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(bt.id,bt.pettyCashExpenses,prev).pettyCashExpenses:bt.pettyCashExpenses;return JSON.stringify(_m)===JSON.stringify(prev)?prev:_m})}},[bt?.id,bt?.initialCash,bt?.pettyCashExpenses]);'
)
src = replace_exact(src, old_ipv_eff, new_ipv_eff, "1A. IpvSheetView useEffect stop wiping Xe on wt/polling")

# ---------------------------------------------------------------------------
# 1B. IpvSheetView.tsx: Fix jr (add petty) & Sr (remove petty) so they allow
#     empty concept (auto-default), persist immediately to open shift & expenses,
#     and mark tombstones on delete.
# ---------------------------------------------------------------------------
old_ipv_jr = (
    'jr=Ue=>{if(Ue.preventDefault(),!Ct.trim()||va<=0)return;const _isExt=Ge==="Extracción de Caja";const It={id:`pe-ipv-${Date.now()}`,concept:Ct.trim(),amount:Number(va),category:_isExt?"Extracción de Caja":"Gasto de caja",kind:_isExt?"extraction":"expense",isExtraction:_isExt,date:Z};ze(Be=>[...Be,It]),ot(""),Jt(0),Ne(_isExt?"Extracción de caja añadida al arqueo (no suma a Gastos).":"Gasto de caja añadido al arqueo.")},'
    'Sr=Ue=>{ze(It=>It.filter(Be=>Be.id!==Ue))},'
)
new_ipv_jr = (
    '_syncIpvPettyToShift=nextList=>{const _sh=ga||bt;if(!_sh||!_sh.id)return;try{'
    'const _tot=window.__BISTRO_CALC_PETTY_TOTALS__?window.__BISTRO_CALC_PETTY_TOTALS__(nextList):{pettyCashExpenses:nextList,pettyExpensesTotal:+nextList.reduce((a1,b1)=>a1+(Number(b1?.amount)||0),0).toFixed(2),shiftRealExpensesTotal:0,shiftExtractionsTotal:0};'
    'const _nowIso=new Date().toISOString();'
    'let _raw=[];try{const _ls=JSON.parse(localStorage.getItem("bistro_work_shifts")||"[]");if(Array.isArray(_ls))_raw=_ls}catch{}'
    'if((!Array.isArray(_raw)||!_raw.some(s1=>s1&&s1.id===_sh.id))&&Array.isArray(o)&&o.length>0){const _byId=new Map();_raw.forEach(s1=>s1&&s1.id&&_byId.set(s1.id,s1));o.forEach(s1=>s1&&s1.id&&!_byId.has(s1.id)&&_byId.set(s1.id,s1));_raw=Array.from(_byId.values())}'
    'const _base=_raw.find(s1=>s1&&s1.id===_sh.id)||_sh;'
    'const _updSh={..._base,..._tot,updatedAt:_nowIso};'
    'const _upd=_raw.some(s1=>s1&&s1.id===_sh.id)?_raw.map(s1=>s1&&s1.id===_sh.id?_updSh:s1):[_updSh,..._raw];'
    'window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__?window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__(_upd):localStorage.setItem("bistro_work_shifts",JSON.stringify(_upd));'
    'try{Va.setLocalCache&&Va.setLocalCache("work_shifts",_upd)}catch{}'
    'try{window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:_upd}))}catch{}'
    'try{Va.updateWorkShift&&Va.updateWorkShift(_updSh.id,_updSh).catch(()=>{}),Cn.enqueue("work_shift","upsert",_updSh)}catch{}'
    '}catch{}},'
    'jr=Ue=>{Ue.preventDefault();const _amt=window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2(Number(va)):+(Number(va)||0).toFixed(2);if(!Number.isFinite(_amt)||_amt<=0)return;'
    'const _isExt=Ge==="Extracción de Caja";'
    'const _conc=String(Ct||"").trim()||(_isExt?"Extracción de efectivo de caja":"Gasto de caja chica");'
    'const _sh=ga||bt;'
    'const _peId=`pe-ipv-${Date.now()}`;'
    'const _expCat=_isExt?"Extracción de Caja":(window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__?window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(_conc):"Otros Gastos Operativos");'
    'const _expId=_isExt?void 0:`exp-sh-${String(_sh?.id||"ipv")}-${_peId}`;'
    'const _nowIso=new Date().toISOString();'
    'const It={id:_peId,expenseId:_expId,concept:_conc,amount:_amt,category:_isExt?"Extracción de Caja":"Gasto de caja",expenseCategory:_expCat,kind:_isExt?"extraction":"expense",isExtraction:_isExt,date:Z,createdAt:_nowIso,registeredBy:T?.name||"Cajero",registeredById:T?.id||""};'
    'const _nx=[...(Array.isArray(Xe)?Xe:[]),It];ze(_nx);_syncIpvPettyToShift(_nx);'
    'if(!_isExt&&typeof window<"u"&&window.__BISTRO_UPSERT_SHIFT_EXPENSE__){window.__BISTRO_UPSERT_SHIFT_EXPENSE__({id:_expId,expenseNumber:"GT-"+String(_sh?.id||Date.now()).slice(-4).toUpperCase()+"-"+String(_nx.length),date:Z,time:window.__BISTRO_LOCAL_TIME_24__?window.__BISTRO_LOCAL_TIME_24__(_nowIso):"",createdAt:_nowIso,timestamp:Date.now(),branchId:et?.id||ee||"branch-main",branchName:et?.name||"Sucursal",shiftId:_sh?.id||"",shiftName:ge||"Turno",category:_expCat,payee:"Caja de Turno",concept:_conc,amount:_amt,amountCUP:_amt,paymentMethod:"Efectivo",registeredBy:T?.name||"Cajero",registeredById:T?.id||"",source:"ipv_petty_expense",isExtraction:!1,notes:"Gasto registrado en cierre IPV ("+(ge||"Turno")+")"})}'
    'ot(""),Jt(0),Ne(_isExt?"Extracción de caja añadida al arqueo (no suma a Gastos).":"Gasto de caja añadido al arqueo.")},'
    'Sr=Ue=>{const _sh=ga||bt;const _rem=(Array.isArray(Xe)?Xe:[]).find(Be=>Be&&Be.id===Ue);_sh?.id&&window.__BISTRO_MARK_PETTY_DELETED__&&window.__BISTRO_MARK_PETTY_DELETED__(_sh.id,Ue);const _nx=(Array.isArray(Xe)?Xe:[]).filter(Be=>Be&&Be.id!==Ue);ze(_nx);_syncIpvPettyToShift(_nx);if(_rem&&!_rem.isExtraction&&typeof window<"u"&&window.__BISTRO_DELETE_SHIFT_EXPENSE__){const _delId=_rem.expenseId||("exp-sh-"+String(_sh?.id||"ipv")+"-"+String(_rem.id));window.__BISTRO_DELETE_SHIFT_EXPENSE__(_delId)}},'
)
src = replace_exact(src, old_ipv_jr, new_ipv_jr, "1B. IpvSheetView jr/Sr immediate persist & default concept")

# ---------------------------------------------------------------------------
# 1C. IpvSheetView.tsx: Fix Aa (confirm IPV close) to capture ALL petty cash
#     items (Xe + open shift + pending Ct/va) BEFORE closing modal, persist on
#     Yr, Qt (both pettyCashExpenses & pettyExpenses), and k(en.id, ...)!
# ---------------------------------------------------------------------------
old_ipv_aa_yr = (
    'en=ga||bt||o&&o.find(K=>K.status==="open"&&(K.branchId===et.id||K.branchId===ee||!K.branchId&&(et.id==="branch-main"||et.id==="branch-1792458194300-3i4l")))||null,an=en?en.id:`shift-${et.id}-${Ue}`,'
)
new_ipv_aa_yr = (
    'en=ga||bt||o&&o.find(K=>K.status==="open"&&(K.branchId===et.id||K.branchId===ee||!K.branchId&&(et.id==="branch-main"||et.id==="branch-1792458194300-3i4l")))||null,an=en?en.id:`shift-${et.id}-${Ue}`,'
    '_ipvPendingEntry=(()=>{const _pa=window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2(Number(va)):+(Number(va)||0).toFixed(2);if(!Number.isFinite(_pa)||_pa<=0)return null;const _isEx=Ge==="Extracción de Caja",_cn=String(Ct||"").trim()||(_isEx?"Extracción de efectivo de caja":"Gasto de caja chica"),_pid="pe-ipv-"+Ue,_ec=_isEx?"Extracción de Caja":(window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__?window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(_cn):"Otros Gastos Operativos"),_eid=_isEx?void 0:"exp-sh-"+String(an)+"-"+_pid,_ni=new Date(Ue).toISOString();return{id:_pid,expenseId:_eid,concept:_cn,amount:_pa,category:_isEx?"Extracción de Caja":"Gasto de caja",expenseCategory:_ec,kind:_isEx?"extraction":"expense",isExtraction:_isEx,date:Z,createdAt:_ni,registeredBy:Be,registeredById:$t||T.id||""}})(),'
    '_ipvLocalShift=(()=>{try{const _all=JSON.parse(localStorage.getItem("bistro_work_shifts")||"[]");return Array.isArray(_all)?_all.find(x=>x&&x.id===an)||null:null}catch{return null}})(),'
    '_ipvRawPetty=[...(Array.isArray(Xe)?Xe:[]),...(_ipvPendingEntry?[_ipvPendingEntry]:[])],'
    '_ipvMergedPetty=window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(an,_ipvRawPetty,[...(Array.isArray(en?.pettyCashExpenses)?en.pettyCashExpenses:[]),...(Array.isArray(_ipvLocalShift?.pettyCashExpenses)?_ipvLocalShift.pettyCashExpenses:[])]):{pettyCashExpenses:_ipvRawPetty,pettyExpensesTotal:+_ipvRawPetty.reduce((a1,b1)=>a1+(Number(b1?.amount)||0),0).toFixed(2),shiftRealExpensesTotal:0,shiftExtractionsTotal:0},'
    '_finIpvPetty=_ipvMergedPetty.pettyCashExpenses,_finIpvPettyTot=_ipvMergedPetty.pettyExpensesTotal,_finIpvRealTot=_ipvMergedPetty.shiftRealExpensesTotal,_finIpvExtTot=_ipvMergedPetty.shiftExtractionsTotal,'
    '_finIpvExpCash=+(Number(ct||en?.initialCash||0)+$e-_finIpvPettyTot).toFixed(2),_finIpvDiff=+(Number(ve||0)-_finIpvExpCash).toFixed(2),_finIpvStatus=Math.abs(_finIpvDiff)<.01?"Cuadrado":_finIpvDiff>0?"Sobrante":"Faltante",'
)
src = replace_exact(src, old_ipv_aa_yr, new_ipv_aa_yr, "1C-1. IpvSheetView Aa build merged petty list before close")

old_ipv_yr_obj = 'transferDestBranchName:_r?.name||"Salida Externa",notes:ht?`${ht} | Arqueo: ${qe} (${tt>=0?"+":""}${tt} CUP)`:`Cierre e Imputación de IPV ${ge} en ${et.name} por ${Be}. Arqueo: ${qe}`,createdAt:new Date().toISOString(),closedAt:new Date().toISOString()};l(Yr);'
new_ipv_yr_obj = 'transferDestBranchName:_r?.name||"Salida Externa",pettyCashExpenses:_finIpvPetty,pettyExpensesTotal:_finIpvPettyTot,shiftRealExpensesTotal:_finIpvRealTot,shiftExtractionsTotal:_finIpvExtTot,notes:ht?`${ht} | Arqueo: ${_finIpvStatus} (${_finIpvDiff>=0?"+":""}${_finIpvDiff} CUP)`:`Cierre e Imputación de IPV ${ge} en ${et.name} por ${Be}. Arqueo: ${_finIpvStatus}`,createdAt:new Date().toISOString(),closedAt:new Date().toISOString()};l(Yr);'
src = replace_exact(src, old_ipv_yr_obj, new_ipv_yr_obj, "1C-2. IpvSheetView Yr include pettyCashExpenses & totals")

old_ipv_qt_close = (
    'pettyExpenses:Xe,totalPettyExpenses:mt,expectedCashInDrawer:le,actualCountedCash:Number(ve||0),difference:tt,status:qe,ipvSheetId:Yr.id,saleIds:Yt.map(K=>K.id),notes:ht||`Arqueo automático al imputar Hoja IPV ${za}`,createdAt:dt};'
    'C&&C(Qt),en&&k&&await k(en.id,{actualCountedCash:Number(ve||0),expectedCash:le,expectedCashInDrawer:le,difference:tt,closingStatus:qe,totalSalesAmount:Math.max(Gr,ae.total),totalGrossSales:Math.max(Gr,ae.total),cashSales:ae.cash,cardSales:ae.card,transferSales:ae.transfer,deliverySales:ae.delivery,pettyCashExpenses:Xe,pettyExpensesTotal:mt,notes:ht?`${ht} | Cierre IPV ${za}`:`Turno cerrado automáticamente al imputar Hoja IPV ${za}`,closedAt:dt,closedBy:$t||T.id||Be,closedByName:Be,ipvSheetId:Yr.id,cashClosingId:Qt.id});'
)
new_ipv_qt_close = (
    'pettyCashExpenses:_finIpvPetty,pettyExpenses:_finIpvPetty,totalPettyExpenses:_finIpvPettyTot,totalRealExpenses:_finIpvRealTot,totalExtractions:_finIpvExtTot,expectedCashInDrawer:_finIpvExpCash,actualCountedCash:Number(ve||0),difference:_finIpvDiff,status:_finIpvStatus,ipvSheetId:Yr.id,saleIds:Yt.map(K=>K.id),notes:ht||`Arqueo automático al imputar Hoja IPV ${za}`,createdAt:dt};'
    'C&&C(Qt);'
    'if(en&&k){await k(en.id,{actualCountedCash:Number(ve||0),expectedCash:_finIpvExpCash,expectedCashInDrawer:_finIpvExpCash,difference:_finIpvDiff,closingStatus:_finIpvStatus,totalSalesAmount:Math.max(Gr,ae.total),totalGrossSales:Math.max(Gr,ae.total),cashSales:ae.cash,cardSales:ae.card,transferSales:ae.transfer,deliverySales:ae.delivery,pettyCashExpenses:_finIpvPetty,pettyExpensesTotal:_finIpvPettyTot,shiftRealExpensesTotal:_finIpvRealTot,shiftExtractionsTotal:_finIpvExtTot,notes:ht?`${ht} | Cierre IPV ${za}`:`Turno cerrado automáticamente al imputar Hoja IPV ${za}`,closedAt:dt,closedBy:$t||T.id||Be,closedByName:Be,ipvSheetId:Yr.id,cashClosingId:Qt.id})}else if(typeof window<"u"&&window.__BISTRO_UPSERT_SHIFT_EXPENSE__){_finIpvPetty.filter(px=>px&&Number(px.amount)>0&&!(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px))).forEach((px,idx)=>{const _eid=px.expenseId||("exp-sh-"+String(an)+"-"+String(px.id||idx));window.__BISTRO_UPSERT_SHIFT_EXPENSE__({id:_eid,expenseNumber:"GT-"+String(an).slice(-4).toUpperCase()+"-"+(idx+1),date:px.date||Z,time:window.__BISTRO_LOCAL_TIME_24__?window.__BISTRO_LOCAL_TIME_24__(px.createdAt||dt):"",createdAt:px.createdAt||dt,timestamp:Date.now()+idx,branchId:et.id,branchName:et.name,shiftId:an,shiftName:ge,category:px.expenseCategory||window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(px.concept),payee:px.payee||"Caja de Turno",concept:String(px.concept||"Gasto de caja IPV").trim(),amount:+(Number(px.amount)||0).toFixed(2),amountCUP:+(Number(px.amount)||0).toFixed(2),paymentMethod:"Efectivo",registeredBy:px.registeredBy||Be,registeredById:px.registeredById||$t||T.id||"",source:"ipv_petty_expense",isExtraction:!1,notes:"Gasto registrado en cierre IPV ("+za+")"})})}ot(""),Jt(0),ze([]);'
)
src = replace_exact(src, old_ipv_qt_close, new_ipv_qt_close, "1C-3. IpvSheetView Qt & onCloseShift preserve all petty cash")

# ---------------------------------------------------------------------------
# 2. WorkShiftModal.tsx: Fix Oe & Ct (allow empty concept with auto-default,
#    union-merge te + nt + localStorage before closing, pass all petty totals)
# ---------------------------------------------------------------------------
old_ws_oe = (
    'Oe=ot=>{if(ot.preventDefault(),!z.trim()||ce<=0)return;'
    'const _isExt=Ae==="Extracción de Caja",_isSal=Ae==="Salarios & Nóminas",'
    '_expCat=_isExt?"Extracción de Caja":_isSal?"Salarios & Nóminas":(Ae==="Compra de Insumos"?"Suministros de Limpieza & Operativos":window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(z.trim())),'
    '_peId=`pe-${Date.now()}`,_expId=_isExt?void 0:`exp-sh-${String(nt?.id||"open")}-${_peId}`,'
    '_nowIso=new Date().toISOString(),_dt=nt?.date||window.__BISTRO_LOCAL_DATE_STR__(),'
    'va={id:_peId,expenseId:_expId,concept:z.trim(),amount:+(Number(ce)||0).toFixed(2),category:_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":"Compra de Insumos"),expenseCategory:_expCat,kind:_isExt?"extraction":(_isSal?"salary":"supplies"),isExtraction:_isExt,date:_dt,createdAt:_nowIso,registeredBy:f?.name||"Cajero",registeredById:f?.id||""};'
    'const _nx=[...(Array.isArray(te)?te:[]),va];se(_nx),_syncOpenShiftPetty(_nx);'
    'if(!_isExt&&typeof window<"u"&&window.__BISTRO_UPSERT_SHIFT_EXPENSE__){window.__BISTRO_UPSERT_SHIFT_EXPENSE__({id:_expId,expenseNumber:"GT-"+String(nt?.id||Date.now()).slice(-4).toUpperCase()+"-"+String(_nx.length),date:_dt,time:window.__BISTRO_LOCAL_TIME_24__?window.__BISTRO_LOCAL_TIME_24__(_nowIso):"",createdAt:_nowIso,timestamp:Date.now(),branchId:nt?.branchId||D||"branch-main",branchName:nt?.branchName||"",shiftId:nt?.id||"",shiftName:nt?.shiftType||"Turno",category:_expCat,payee:_isSal?(z.trim()):"Caja de Turno",concept:z.trim(),amount:va.amount,amountCUP:va.amount,paymentMethod:"Efectivo",registeredBy:f?.name||"Cajero",registeredById:f?.id||"",source:"cash_register_extraction",isExtraction:!1,notes:(_isSal?"Pago de salario desde caja":"Compra de insumos / gasto desde caja")+" ("+(nt?.shiftType||"Turno")+")"})}'
    'Z(""),ge(0)}'
)
new_ws_oe = (
    'Oe=ot=>{ot.preventDefault();const _amt=window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2(Number(ce)):+(Number(ce)||0).toFixed(2);if(!Number.isFinite(_amt)||_amt<=0)return;'
    'const _isExt=Ae==="Extracción de Caja",_isSal=Ae==="Salarios & Nóminas",'
    '_conc=String(z||"").trim()||(_isExt?"Extracción de efectivo de caja":_isSal?"Pago de salario desde caja":"Gasto de caja chica"),'
    '_expCat=_isExt?"Extracción de Caja":_isSal?"Salarios & Nóminas":(Ae==="Compra de Insumos"?"Suministros de Limpieza & Operativos":window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(_conc)),'
    '_peId=`pe-${Date.now()}`,_expId=_isExt?void 0:`exp-sh-${String(nt?.id||"open")}-${_peId}`,'
    '_nowIso=new Date().toISOString(),_dt=nt?.date||window.__BISTRO_LOCAL_DATE_STR__(),'
    'va={id:_peId,expenseId:_expId,concept:_conc,amount:_amt,category:_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":"Compra de Insumos"),expenseCategory:_expCat,kind:_isExt?"extraction":(_isSal?"salary":"supplies"),isExtraction:_isExt,date:_dt,createdAt:_nowIso,registeredBy:f?.name||"Cajero",registeredById:f?.id||""};'
    'const _nx=[...(Array.isArray(te)?te:[]),va];se(_nx),_syncOpenShiftPetty(_nx);'
    'if(!_isExt&&typeof window<"u"&&window.__BISTRO_UPSERT_SHIFT_EXPENSE__){window.__BISTRO_UPSERT_SHIFT_EXPENSE__({id:_expId,expenseNumber:"GT-"+String(nt?.id||Date.now()).slice(-4).toUpperCase()+"-"+String(_nx.length),date:_dt,time:window.__BISTRO_LOCAL_TIME_24__?window.__BISTRO_LOCAL_TIME_24__(_nowIso):"",createdAt:_nowIso,timestamp:Date.now(),branchId:nt?.branchId||D||"branch-main",branchName:nt?.branchName||"",shiftId:nt?.id||"",shiftName:nt?.shiftType||"Turno",category:_expCat,payee:_isSal?_conc:"Caja de Turno",concept:_conc,amount:va.amount,amountCUP:va.amount,paymentMethod:"Efectivo",registeredBy:f?.name||"Cajero",registeredById:f?.id||"",source:"cash_register_extraction",isExtraction:!1,notes:(_isSal?"Pago de salario desde caja":"Compra de insumos / gasto desde caja")+" ("+(nt?.shiftType||"Turno")+")"})}'
    'Z(""),ge(0)}'
)
src = replace_exact(src, old_ws_oe, new_ws_oe, "2A. WorkShiftModal Oe allow default concept when amount > 0")

old_ws_ct = (
    'let _finTe=Array.isArray(te)?[...te]:[],_finPetty=ct.totalPettyExpenses,_finExpCash=ct.expectedCash,_finDiff=ct.difference,_finStatus=ct.status;'
    'if(z.trim()&&Number(ce)>0){'
    'const _isExt=Ae==="Extracción de Caja",_isSal=Ae==="Salarios & Nóminas",_expCat=_isExt?"Extracción de Caja":_isSal?"Salarios & Nóminas":(Ae==="Compra de Insumos"?"Suministros de Limpieza & Operativos":window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(z.trim())),_peId="pe-"+Date.now(),_expId=_isExt?void 0:"exp-sh-"+String(nt?.id||"open")+"-"+_peId,_nowIso=new Date().toISOString(),_dt=nt?.date||window.__BISTRO_LOCAL_DATE_STR__(),_amt=+(Number(ce)||0).toFixed(2);'
    '_finTe.push({id:_peId,expenseId:_expId,concept:z.trim(),amount:_amt,category:_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":"Compra de Insumos"),expenseCategory:_expCat,kind:_isExt?"extraction":(_isSal?"salary":"supplies"),isExtraction:_isExt,date:_dt,createdAt:_nowIso,registeredBy:f?.name||"Cajero",registeredById:f?.id||""});'
    '_finPetty=+(_finPetty+_amt).toFixed(2);_finExpCash=+(_finExpCash-_amt).toFixed(2);_finDiff=+(Number(Q)-_finExpCash).toFixed(2);_finStatus=Math.abs(_finDiff)<0.01?"Cuadrado":(_finDiff>0?"Sobrante":"Faltante")}'
    'p(nt.id,{actualCountedCash:Number(Q),difference:_finDiff,closingStatus:_finStatus,notes:he.trim()||void 0,pettyCashExpenses:_finTe,pettyExpensesTotal:_finPetty,closedBy:f.name,closedAt:new Date().toISOString(),cashSales:ct.cashSales,cardSales:ct.cardSales,transferSales:ct.transferSales,deliverySales:ct.deliverySales,totalSalesAmount:ct.totalGrossSales,totalSalesCount:ct.totalTickets,expectedCash:_finExpCash,expectedCashInDrawer:_finExpCash}),r()'
)
new_ws_ct = (
    'let _cachedShPetty=[];try{["bistro_work_shifts","bistro_local_biz-main_work_shifts","cache_work_shifts"].forEach(kN=>{const raw=localStorage.getItem(kN);if(raw){const arr=JSON.parse(raw);const hit=Array.isArray(arr)&&arr.find(x=>x&&x.id===nt.id);if(hit&&Array.isArray(hit.pettyCashExpenses))_cachedShPetty=_cachedShPetty.concat(hit.pettyCashExpenses)}})}catch{}'
    'let _baseTe=window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(nt.id,[...(Array.isArray(te)?te:[]),...(Array.isArray(nt?.pettyCashExpenses)?nt.pettyCashExpenses:[])],_cachedShPetty).pettyCashExpenses:[...(Array.isArray(te)?te:[])];'
    'const _pendAmt=window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2(Number(ce)):+(Number(ce)||0).toFixed(2);'
    'if(Number.isFinite(_pendAmt)&&_pendAmt>0){'
    'const _isExt=Ae==="Extracción de Caja",_isSal=Ae==="Salarios & Nóminas",_conc=String(z||"").trim()||(_isExt?"Extracción de efectivo de caja":_isSal?"Pago de salario desde caja":"Gasto de caja chica"),_expCat=_isExt?"Extracción de Caja":_isSal?"Salarios & Nóminas":(Ae==="Compra de Insumos"?"Suministros de Limpieza & Operativos":window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(_conc)),_peId="pe-"+Date.now(),_expId=_isExt?void 0:"exp-sh-"+String(nt?.id||"open")+"-"+_peId,_nowIso=new Date().toISOString(),_dt=nt?.date||window.__BISTRO_LOCAL_DATE_STR__();'
    '_baseTe.push({id:_peId,expenseId:_expId,concept:_conc,amount:_pendAmt,category:_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":"Compra de Insumos"),expenseCategory:_expCat,kind:_isExt?"extraction":(_isSal?"salary":"supplies"),isExtraction:_isExt,date:_dt,createdAt:_nowIso,registeredBy:f?.name||"Cajero",registeredById:f?.id||""})}'
    'const _finTot=window.__BISTRO_CALC_PETTY_TOTALS__?window.__BISTRO_CALC_PETTY_TOTALS__(_baseTe):{pettyCashExpenses:_baseTe,pettyExpensesTotal:+_baseTe.reduce((a1,b1)=>a1+(Number(b1?.amount)||0),0).toFixed(2),shiftRealExpensesTotal:0,shiftExtractionsTotal:0};'
    'const _finTe=_finTot.pettyCashExpenses,_finPetty=_finTot.pettyExpensesTotal,_finExpCash=+(ct.initialFund+ct.cashSales-_finPetty).toFixed(2),_finDiff=+(Number(Q)-_finExpCash).toFixed(2),_finStatus=Math.abs(_finDiff)<0.01?"Cuadrado":(_finDiff>0?"Sobrante":"Faltante");'
    'Z(""),ge(0);'
    'p(nt.id,{actualCountedCash:Number(Q),difference:_finDiff,closingStatus:_finStatus,notes:he.trim()||void 0,pettyCashExpenses:_finTe,pettyExpensesTotal:_finPetty,shiftRealExpensesTotal:_finTot.shiftRealExpensesTotal,shiftExtractionsTotal:_finTot.shiftExtractionsTotal,closedBy:f.name,closedAt:new Date().toISOString(),cashSales:ct.cashSales,cardSales:ct.cardSales,transferSales:ct.transferSales,deliverySales:ct.deliverySales,totalSalesAmount:ct.totalGrossSales,totalSalesCount:ct.totalTickets,expectedCash:_finExpCash,expectedCashInDrawer:_finExpCash}),r()'
)
src = replace_exact(src, old_ws_ct, new_ws_ct, "2B. WorkShiftModal Ct merge all petty + default concept")

# ---------------------------------------------------------------------------
# 3. App.tsx Nn (onCloseShift):
#    - Timeout on Lv() so mobile never hangs
#    - Resolve $e from Jt + all 3 localStorage caches
#    - UNION-MERGE mt.pettyCashExpenses with $e.pettyCashExpenses (NEVER wipe!)
#    - Recalculate expectedCash/difference even when _linked.length === 0
#    - Stamp updatedAt & persist via __BISTRO_PERSIST_WORK_SHIFTS_NOW__ + Va.setLocalCache
# ---------------------------------------------------------------------------
old_nn_head = (
    'const $e=Jt.find(sr=>sr.id===Ve),le=l||b;let tt=le?.supabaseUid||"";'
    'if(Nr())try{const sr=await Lv();sr?.id&&(tt=sr.id)}catch(sr){console.warn("Verificación Supabase Auth al cerrar turno:",sr)}'
    'const qe=window.__BISTRO_UUID_OR_NULL__?window.__BISTRO_UUID_OR_NULL__(tt||le?.id):null,et=qe||le?.id||le?.name,'
    'Rt=(()=>{const _isAdmClose=window.__BISTRO_IS_ADMIN_USER__?window.__BISTRO_IS_ADMIN_USER__(le):String(le?.role||"").toLowerCase()==="admin";'
    'const _base={...$e||{id:Ve},...mt,id:Ve,status:"closed",closedAt:mt.closedAt||new Date().toISOString(),closedBy:qe||mt.closedBy||et,closedByName:mt.closedByName||le.name,closedByRole:le?.role||(_isAdmClose?"admin":"staff"),closedByAdmin:!!_isAdmClose};'
    'try{const _linked=(Array.isArray(it)?it:[]).filter(_s=>_s&&!window.__BISTRO_IS_SALE_CANCELLED__(_s)&&_s.status!=="pending_payment"&&_s.paymentStatus!=="pending"&&_s.isPaid!==!1&&String(_s.shiftId||_s.shift_id||"")===String(Ve));'
    'const _pettyArr=Array.isArray(_base.pettyCashExpenses)?_base.pettyCashExpenses:[];'
    'const _pettyCalc=_pettyArr.length>0?_pettyArr.reduce((acc,px)=>acc+(Number(px?.amount)||0),0):(Number(_base.pettyExpensesTotal??0)||0);'
    'const _realExpCalc=_pettyArr.reduce((acc,px)=>acc+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px)?0:(Number(px?.amount)||0)),0);'
    'const _extCalc=_pettyArr.reduce((acc,px)=>acc+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px)?(Number(px?.amount)||0):0),0);'
    '_base.pettyExpensesTotal=+_pettyCalc.toFixed(2);_base.shiftRealExpensesTotal=+_realExpCalc.toFixed(2);_base.shiftExtractionsTotal=+_extCalc.toFixed(2);'
)
new_nn_head = (
    'const _cachedSh=(()=>{try{for(const kN of["bistro_work_shifts","bistro_local_biz-main_work_shifts","cache_work_shifts"]){const raw=localStorage.getItem(kN);if(raw){const arr=JSON.parse(raw);const hit=Array.isArray(arr)&&arr.find(x=>x&&x.id===Ve);if(hit)return hit}}}catch{}return null})();'
    'const $e=Jt.find(sr=>sr.id===Ve)||_cachedSh,le=l||b;let tt=le?.supabaseUid||"";'
    'if(Nr())try{const sr=await Promise.race([Lv(),new Promise(res=>setTimeout(()=>res(null),1500))]);sr?.id&&(tt=sr.id)}catch(sr){console.warn("Verificación Supabase Auth al cerrar turno:",sr)}'
    'const qe=window.__BISTRO_UUID_OR_NULL__?window.__BISTRO_UUID_OR_NULL__(tt||le?.id):null,et=qe||le?.id||le?.name,'
    'Rt=(()=>{const _isAdmClose=window.__BISTRO_IS_ADMIN_USER__?window.__BISTRO_IS_ADMIN_USER__(le):String(le?.role||"").toLowerCase()==="admin";'
    'const _nowIso=new Date().toISOString();'
    'const _base={...(_cachedSh||{}),...($e||{id:Ve}),...mt,id:Ve,status:"closed",closedAt:mt.closedAt||_nowIso,updatedAt:_nowIso,closedBy:qe||mt.closedBy||et,closedByName:mt.closedByName||le.name,closedByRole:le?.role||(_isAdmClose?"admin":"staff"),closedByAdmin:!!_isAdmClose};'
    'try{const _linked=(Array.isArray(it)?it:[]).filter(_s=>_s&&!window.__BISTRO_IS_SALE_CANCELLED__(_s)&&_s.status!=="pending_payment"&&_s.paymentStatus!=="pending"&&_s.isPaid!==!1&&String(_s.shiftId||_s.shift_id||"")===String(Ve));'
    'const _mergedPetty=window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(Ve,[...(Array.isArray(mt?.pettyCashExpenses)?mt.pettyCashExpenses:[]),...(Array.isArray(mt?.pettyExpenses)?mt.pettyExpenses:[])],[...(Array.isArray($e?.pettyCashExpenses)?$e.pettyCashExpenses:[]),...(Array.isArray(_cachedSh?.pettyCashExpenses)?_cachedSh.pettyCashExpenses:[])]):null;'
    'if(_mergedPetty){_base.pettyCashExpenses=_mergedPetty.pettyCashExpenses;_base.pettyExpensesTotal=_mergedPetty.pettyCashExpenses.length>0?_mergedPetty.pettyExpensesTotal:(Number(_base.pettyExpensesTotal??0)||0);_base.shiftRealExpensesTotal=_mergedPetty.shiftRealExpensesTotal;_base.shiftExtractionsTotal=_mergedPetty.shiftExtractionsTotal}else{'
    'const _pettyArr=Array.isArray(_base.pettyCashExpenses)?_base.pettyCashExpenses:[];'
    'const _pettyCalc=_pettyArr.length>0?_pettyArr.reduce((acc,px)=>acc+(Number(px?.amount)||0),0):(Number(_base.pettyExpensesTotal??0)||0);'
    'const _realExpCalc=_pettyArr.reduce((acc,px)=>acc+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px)?0:(Number(px?.amount)||0)),0);'
    'const _extCalc=_pettyArr.reduce((acc,px)=>acc+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px)?(Number(px?.amount)||0):0),0);'
    '_base.pettyExpensesTotal=+_pettyCalc.toFixed(2);_base.shiftRealExpensesTotal=+_realExpCalc.toFixed(2);_base.shiftExtractionsTotal=+_extCalc.toFixed(2)}'
    'if(_linked.length===0){const _init0=Number(_base.initialCash??0)||0,_cash0=Number(_base.cashSales??0)||0,_exp0=+(_init0+_cash0-_base.pettyExpensesTotal).toFixed(2),_act0=Number(_base.actualCountedCash??_exp0)||0;_base.expectedCash=_exp0;_base.expectedCashInDrawer=_exp0;_base.difference=+(_act0-_exp0).toFixed(2);_base.closingStatus=Math.abs(_base.difference)<.05?"Cuadrado":_base.difference>0?"Sobrante":"Faltante"}'
)
src = replace_exact(src, old_nn_head, new_nn_head, "3A. App.tsx Nn union-merge pettyCashExpenses & timeout Lv()")

old_nn_persist = 'const ga=Jt.some(sr=>sr.id===Ve)?Jt.map(sr=>sr.id===Ve?Rt:sr):[Rt,...Jt];Ge(ga);try{localStorage.setItem("bistro_work_shifts",JSON.stringify(ga)),window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:ga}))}catch{}'
new_nn_persist = 'const ga=Jt.some(sr=>sr.id===Ve)?Jt.map(sr=>sr.id===Ve?Rt:sr):[Rt,...Jt];Ge(ga);try{window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__?window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__(ga):localStorage.setItem("bistro_work_shifts",JSON.stringify(ga)),Va.setLocalCache&&Va.setLocalCache("work_shifts",ga),window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:ga}))}catch{}'
src = replace_exact(src, old_nn_persist, new_nn_persist, "3B. App.tsx Nn immediate multi-cache persist")

# ---------------------------------------------------------------------------
# 4. __BISTRO_MARK_SHIFT_CLOSED__ & __BISTRO_MERGE_WORK_SHIFTS__ ($ overlay):
#    Union-merge pettyCashExpenses when marking/overlaying closed shifts!
# ---------------------------------------------------------------------------
old_mark_closed = (
    'pettyCashExpenses:p.pettyCashExpenses,pettyExpensesTotal:p.pettyExpensesTotal,notes:p.notes,'
)
new_mark_closed = (
    'pettyCashExpenses:(window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(p.id,p.pettyCashExpenses,f[p.id]?.pettyCashExpenses).pettyCashExpenses:(Array.isArray(p.pettyCashExpenses)?p.pettyCashExpenses:f[p.id]?.pettyCashExpenses)),'
    'pettyExpensesTotal:(window.__BISTRO_MERGE_PETTY_LISTS__?Math.max(window.__BISTRO_MERGE_PETTY_LISTS__(p.id,p.pettyCashExpenses,f[p.id]?.pettyCashExpenses).pettyExpensesTotal,Number(p.pettyExpensesTotal||0)):p.pettyExpensesTotal),'
    'shiftRealExpensesTotal:(window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(p.id,p.pettyCashExpenses,f[p.id]?.pettyCashExpenses).shiftRealExpensesTotal:p.shiftRealExpensesTotal),'
    'shiftExtractionsTotal:(window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(p.id,p.pettyCashExpenses,f[p.id]?.pettyCashExpenses).shiftExtractionsTotal:p.shiftExtractionsTotal),'
    'notes:p.notes,'
)
src = replace_exact(src, old_mark_closed, new_mark_closed, "4A. __BISTRO_MARK_SHIFT_CLOSED__ union-merge pettyCashExpenses")

old_overlay_dollar = (
    '$=function(I){if(!I||!I.id)return I;var T=y[I.id];return T&&T.status==="closed"?Object.assign({},I,T,{status:"closed",closedAt:I.closedAt||T.closedAt}):I};'
)
new_overlay_dollar = (
    '$=function(I){if(!I||!I.id)return I;var T=y[I.id];if(!(T&&T.status==="closed"))return I;var _res=Object.assign({},I,T,{status:"closed",closedAt:I.closedAt||T.closedAt});if(window.__BISTRO_MERGE_PETTY_LISTS__&&((Array.isArray(I.pettyCashExpenses)&&I.pettyCashExpenses.length>0)||(Array.isArray(T.pettyCashExpenses)&&T.pettyCashExpenses.length>0))){var _pm=window.__BISTRO_MERGE_PETTY_LISTS__(I.id,T.pettyCashExpenses,I.pettyCashExpenses);_res=Object.assign({},_res,_pm)}return _res};'
)
src = replace_exact(src, old_overlay_dollar, new_overlay_dollar, "4B. __BISTRO_MERGE_WORK_SHIFTS__ $ closed overlay preserve pettyCashExpenses")

# ---------------------------------------------------------------------------
# 5. Display consistency:
#    - App.tsx: create memoized _mergedShiftExps (using ot=ipvSheets, NOT Dt=ingredients!)
#      and pass it to Ja (PnL), SalesExpensesView (kAe), and FinancialReports (VAe)
#    - CashRegisterView _allExtractions: also include cashClosings ($ -> pettyCashExpenses / pettyExpenses)
# ---------------------------------------------------------------------------
old_app_ja = (
    'const Ja=S.useMemo(()=>Xv(ta,it,window.__BISTRO_MERGE_SHIFT_EXPENSES__?window.__BISTRO_MERGE_SHIFT_EXPENSES__(Ot,Jt,Lt,Dt):Ot,C,Oe,We,Vt,ze),[ta,it,Ot,Jt,Lt,Dt,C,Oe,We,Vt,ze]),'
)
new_app_ja = (
    'const _allMergedExpenses=S.useMemo(()=>window.__BISTRO_MERGE_SHIFT_EXPENSES__?window.__BISTRO_MERGE_SHIFT_EXPENSES__(Ot,Jt,Lt,ot):Ot,[Ot,Jt,Lt,ot]),'
    'Ja=S.useMemo(()=>Xv(ta,it,_allMergedExpenses,C,Oe,We,Vt,ze),[ta,it,_allMergedExpenses,C,Oe,We,Vt,ze]),'
)
src = replace_exact(src, old_app_ja, new_app_ja, "5A. App.tsx _allMergedExpenses using ot (ipvSheets) instead of Dt")

old_sev_mount = 'r==="sales-expenses"&&e.jsxDEV(kAe,{sales:it,expenses:Ot,currency:q,currentUser:l,branches:N,'
new_sev_mount = 'r==="sales-expenses"&&e.jsxDEV(kAe,{sales:it,expenses:_allMergedExpenses,currency:q,currentUser:l,branches:N,'
src = replace_exact(src, old_sev_mount, new_sev_mount, "5B. App.tsx pass _allMergedExpenses to SalesExpensesView")

old_fin_mount = 'r==="financial-reports"&&e.jsxDEV(VAe,{pnlData:Ja,inventory:We,invoices:Oe,cashClosings:Lt,expenses:Ot,wasteLogs:ze,'
new_fin_mount = 'r==="financial-reports"&&e.jsxDEV(VAe,{pnlData:Ja,inventory:We,invoices:Oe,cashClosings:Lt,expenses:_allMergedExpenses,wasteLogs:ze,'
src = replace_exact(src, old_fin_mount, new_fin_mount, "5C. App.tsx pass _allMergedExpenses to FinancialReports")

old_cr_all_ext = (
    '_allExtractions=S.useMemo(()=>{const _rows=[];D.forEach(sh=>{const _list=Array.isArray(sh?.pettyCashExpenses)?sh.pettyCashExpenses:[];_list.forEach(px=>{if(!px)return;const _isExt=window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px);const _cat=px.expenseCategory||px.category||(_isExt?"Extracción de Caja":"Gasto de caja");const _isSal=!_isExt&&(px.kind==="salary"||String(_cat).toLowerCase().includes("salar")||String(_cat).toLowerCase().includes("nómin"));_rows.push({...px,shiftId:sh.id,shiftType:sh.shiftType,shiftStatus:sh.status,branchId:sh.branchId,branchName:sh.branchName||o.find(br=>br.id===sh.branchId)?.name||"Sucursal",cashierName:px.registeredBy||sh.cashierName||f.name,date:px.date||sh.date,isExtraction:_isExt,isSalary:_isSal,resolvedCategory:_cat})})});return window.__BISTRO_SORT_CHRONO__(_rows,"desc",{preferFields:["createdAt","date"]})},[D,o,f.name]),'
)
new_cr_all_ext = (
    '_allExtractions=S.useMemo(()=>{const _rows=[],_seenIds=new Set(),_seenSigs=new Set();const _pushRow=(px,meta)=>{if(!px)return;const _pid=String(px.id||"").trim();const _sig=(String(px.concept||px.description||"").trim().toLowerCase()+"|"+(Number(px.amount)||0).toFixed(2)+"|"+String(px.date||meta.date||""));if(_pid&&_seenIds.has(_pid))return;if(!_pid&&_seenSigs.has(_sig))return;if(_pid)_seenIds.add(_pid);_seenSigs.add(_sig);const _isExt=window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px);const _cat=px.expenseCategory||px.category||(_isExt?"Extracción de Caja":"Gasto de caja");const _isSal=!_isExt&&(px.kind==="salary"||String(_cat).toLowerCase().includes("salar")||String(_cat).toLowerCase().includes("nómin"));_rows.push({...px,shiftId:meta.shiftId,shiftType:meta.shiftType,shiftStatus:meta.shiftStatus,branchId:meta.branchId,branchName:meta.branchName,cashierName:px.registeredBy||meta.cashierName||f.name,date:px.date||meta.date,isExtraction:_isExt,isSalary:_isSal,resolvedCategory:_cat})};'
    'D.forEach(sh=>{const _list=Array.isArray(sh?.pettyCashExpenses)?sh.pettyCashExpenses:[];const _bn=sh.branchName||o.find(br=>br.id===sh.branchId)?.name||"Sucursal";_list.forEach(px=>_pushRow(px,{shiftId:sh.id,shiftType:sh.shiftType,shiftStatus:sh.status,branchId:sh.branchId,branchName:_bn,cashierName:sh.cashierName,date:sh.date}))});'
    '$.forEach(cc=>{const _list=Array.isArray(cc?.pettyCashExpenses)&&cc.pettyCashExpenses.length>0?cc.pettyCashExpenses:(Array.isArray(cc?.pettyExpenses)?cc.pettyExpenses:[]);const _bn=cc.branchName||o.find(br=>br.id===cc.branchId)?.name||"Sucursal";_list.forEach(px=>_pushRow(px,{shiftId:cc.shiftId||cc.id,shiftType:cc.shift||cc.shiftName||"Arqueo",shiftStatus:"closed",branchId:cc.branchId,branchName:_bn,cashierName:cc.responsible,date:cc.date}))});'
    'return window.__BISTRO_SORT_CHRONO__(_rows,"desc",{preferFields:["createdAt","date"]})},[D,$,o,f.name]),'
)
src = replace_exact(src, old_cr_all_ext, new_cr_all_ext, "5D. CashRegisterView _allExtractions include cashClosings pettyCashExpenses & pettyExpenses")

BUNDLE_PATH.write_text(src, encoding="utf-8")
print("ALL SHIFT-CLOSE PETTY CASH FIXES APPLIED SUCCESSFULLY!")
