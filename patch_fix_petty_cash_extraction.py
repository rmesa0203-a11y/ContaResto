#!/usr/bin/env python3
"""
Surgical patch fixing petty cash extraction persistence, Supabase/offline sync,
cloud merge preservation, and immediate UI display across:
  1. window.__BISTRO_MERGE_WORK_SHIFTS__ + Petty-Cash Union-Merge & Tombstone Helpers
  2. window.__BISTRO_STORAGE_BATCHER__ immediate writeNow helper
  3. window.__BISTRO_MERGE_PRESERVE_PENDING__ offline work_shift ID resolution + qe.workShifts merge
  4. Va._upsertWorkShiftRow & Va.updateWorkShift & Cn.processQueue (never overwrite newer pettyCashExpenses)
  5. WorkShiftModal.tsx (_syncOpenShiftPetty fallback, Xe tombstone, non-admin branch & live te sync)
  6. CashRegisterView.tsx (_handleSubmitExtraction, _handleDeleteExtraction, Open Shift Card & Shifts Table display)
"""
from pathlib import Path
import sys

BUNDLE_PATH = Path("/app/applet/assets/index-DCC2oYkl.js")
src = BUNDLE_PATH.read_text(encoding="utf-8")

def replace_exact(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 match, found {count}.\nAnchor prefix: {old[:140]!r}")
    print(f"OK: {label} (delta {len(new) - len(old):+d} chars)")
    return text.replace(old, new, 1)

# ---------------------------------------------------------------------------
# 1. Add writeNow(key, value) to window.__BISTRO_STORAGE_BATCHER__ so critical
#    mutations (like petty cash extractions) immediately persist & cancel any
#    stale debounced write for the same key.
# ---------------------------------------------------------------------------
old_batcher = (
    '  window.__BISTRO_STORAGE_BATCHER__ = {\n'
    '    schedule: function(key, value, delayMs) {\n'
    '      if (!key) return;\n'
    '      if (_lastWrittenRef.has(key) && _lastWrittenRef.get(key) === value) return;\n'
    '      _pendingWrites.set(String(key), value);\n'
    '      _scheduleFlush(delayMs);\n'
    '    },\n'
    '    flushNow: _flushAllNow,\n'
    '    getPendingCount: function() { return _pendingWrites.size; }\n'
    '  };'
)
new_batcher = (
    '  window.__BISTRO_STORAGE_BATCHER__ = {\n'
    '    schedule: function(key, value, delayMs) {\n'
    '      if (!key) return;\n'
    '      if (_lastWrittenRef.has(key) && _lastWrittenRef.get(key) === value) return;\n'
    '      _pendingWrites.set(String(key), value);\n'
    '      _scheduleFlush(delayMs);\n'
    '    },\n'
    '    writeNow: function(key, value) {\n'
    '      if (!key) return;\n'
    '      var k = String(key);\n'
    '      _pendingWrites.delete(k);\n'
    '      try {\n'
    '        var s = typeof value === "string" ? value : JSON.stringify(value);\n'
    '        localStorage.setItem(k, s);\n'
    '        _lastWrittenRef.set(k, value);\n'
    '      } catch {}\n'
    '    },\n'
    '    flushNow: _flushAllNow,\n'
    '    getPendingCount: function() { return _pendingWrites.size; }\n'
    '  };'
)
src = replace_exact(src, old_batcher, new_batcher, "1. __BISTRO_STORAGE_BATCHER__.writeNow")

# ---------------------------------------------------------------------------
# 2. Upgrade window.__BISTRO_MERGE_WORK_SHIFTS__ with Petty-Cash Union-Merge,
#    deleted petty ID tombstones, multi-cache local fallback, and
#    window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__ helper.
# ---------------------------------------------------------------------------
old_merge_ws = (
    'window.__BISTRO_MERGE_WORK_SHIFTS__=function(p,f){'
    'var y=window.__BISTRO_GET_CLOSED_SHIFTS_MAP__(),N=Array.isArray(f)?f:[];'
    'if(N.length===0)try{var E=localStorage.getItem("bistro_work_shifts");if(E){var g=JSON.parse(E);Array.isArray(g)&&(N=g)}}catch{}'
    'var k=Array.isArray(p)?p:[],C=Date.now(),D=new Map,$=function(I){if(!I||!I.id)return I;var T=y[I.id];return T&&T.status==="closed"?Object.assign({},I,T,{status:"closed",closedAt:I.closedAt||T.closedAt}):(I.status==="closed"&&I.closedAt,I)};'
    'return k.forEach(function(I){I&&I.id&&D.set(I.id,$(I))}),'
    'N.forEach(function(I){if(!(!I||!I.id))if(D.has(I.id))D.set(I.id,$(D.get(I.id)));else{var T=I.createdAt||I.openedAt?new Date(I.createdAt||I.openedAt).getTime():0,L=!!(y[I.id]&&y[I.id].status==="closed");(L||T>0&&C-T<6e5)&&D.set(I.id,$(I))}}),'
    'window.__BISTRO_SANITIZE_BRANCH_OPEN_SHIFTS__(Array.from(D.values()).sort(function(I,T){var L=window.__BISTRO_OP_EPOCH_MS__?window.__BISTRO_OP_EPOCH_MS__(I,{preferFields:["openedAt","opened_at","createdAt","created_at"]}):new Date(I.openedAt||I.date||0).getTime()||0,M=window.__BISTRO_OP_EPOCH_MS__?window.__BISTRO_OP_EPOCH_MS__(T,{preferFields:["openedAt","opened_at","createdAt","created_at"]}):new Date(T.openedAt||T.date||0).getTime()||0;return M-L}))}'
)

new_merge_ws = (
    'window.__BISTRO_GET_DELETED_PETTY_MAP__=function(){'
    'try{var raw=localStorage.getItem("bistro_deleted_petty_ids");if(raw){var parsed=JSON.parse(raw);if(parsed&&typeof parsed==="object")return parsed}}catch{}return{}},'
    'window.__BISTRO_MARK_PETTY_DELETED__=function(shiftId,peId){'
    'if(!peId)return;try{var m=window.__BISTRO_GET_DELETED_PETTY_MAP__();var k=String(shiftId||"")+"::"+String(peId);m[k]=Date.now();m[String(peId)]=Date.now();var keys=Object.keys(m);if(keys.length>600){keys.sort(function(a,b){return (m[a]||0)-(m[b]||0)}).slice(0,keys.length-500).forEach(function(dk){delete m[dk]})}localStorage.setItem("bistro_deleted_petty_ids",JSON.stringify(m))}catch{}},'
    'window.__BISTRO_CALC_PETTY_TOTALS__=function(list){'
    'var arr=Array.isArray(list)?list.filter(function(x){return x&&typeof x==="object"}):[];'
    'var _r=function(v){return window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2(v):Math.round(((Number(v)||0)+Number.EPSILON)*100)/100};'
    'var _isEx=function(x){return window.__BISTRO_IS_EXTRACTION_MOVEMENT__?window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x):Boolean(x&&(x.isExtraction===!0||x.kind==="extraction"))};'
    'var all=0,real=0,ext=0;arr.forEach(function(x){var a=Number(x.amount)||0;all+=a;if(_isEx(x))ext+=a;else real+=a});'
    'return{pettyCashExpenses:arr,pettyExpensesTotal:_r(all),shiftRealExpensesTotal:_r(real),shiftExtractionsTotal:_r(ext)}},'
    'window.__BISTRO_MERGE_PETTY_LISTS__=function(shiftId,primaryList,secondaryList){'
    'var delMap=window.__BISTRO_GET_DELETED_PETTY_MAP__();'
    'var sid=String(shiftId||"");'
    'var isDel=function(item){if(!item)return!0;var id=String(item.id||"").trim();if(!id)return!1;return Boolean(delMap[sid+"::"+id]||delMap[id])};'
    'var byId=new Map(),bySig=new Set(),out=[];'
    'var push=function(item){if(!item||typeof item!=="object"||isDel(item))return;var id=String(item.id||"").trim();var sig=(String(item.concept||item.description||"").trim().toLowerCase()+"|"+(Number(item.amount)||0).toFixed(2)+"|"+String(item.date||"")+"|"+String(item.createdAt||"").slice(0,16));if(id){if(byId.has(id))return;byId.set(id,item);bySig.add(sig);out.push(item)}else{if(bySig.has(sig))return;bySig.add(sig);out.push(item)}};'
    '(Array.isArray(primaryList)?primaryList:[]).forEach(push);'
    '(Array.isArray(secondaryList)?secondaryList:[]).forEach(push);'
    'out.sort(function(a,b){var ta=Date.parse(a.createdAt||a.date||0)||0,tb=Date.parse(b.createdAt||b.date||0)||0;return ta-tb});'
    'return window.__BISTRO_CALC_PETTY_TOTALS__(out)},'
    'window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__=function(shifts){'
    'if(!Array.isArray(shifts))return;'
    'try{'
    'if(window.__BISTRO_STORAGE_BATCHER__&&window.__BISTRO_STORAGE_BATCHER__.writeNow){window.__BISTRO_STORAGE_BATCHER__.writeNow("bistro_work_shifts",shifts)}else{localStorage.setItem("bistro_work_shifts",JSON.stringify(shifts))}'
    'var s=JSON.stringify(shifts);'
    'localStorage.setItem("cache_work_shifts",s);'
    'localStorage.setItem("bistro_local_biz-main_work_shifts",s);'
    '}catch{}},'
    'window.__BISTRO_MERGE_WORK_SHIFTS__=function(p,f){'
    'var y=window.__BISTRO_GET_CLOSED_SHIFTS_MAP__(),N=[];'
    'var _addLocal=function(arr){if(!Array.isArray(arr))return;arr.forEach(function(item){if(item&&item.id)N.push(item)})};'
    '_addLocal(f);'
    'try{["bistro_work_shifts","bistro_local_biz-main_work_shifts","cache_work_shifts"].forEach(function(kName){var raw=localStorage.getItem(kName);if(raw){var parsed=JSON.parse(raw);_addLocal(parsed)}})}catch{}'
    'var k=Array.isArray(p)?p:[],C=Date.now(),D=new Map,$=function(I){if(!I||!I.id)return I;var T=y[I.id];return T&&T.status==="closed"?Object.assign({},I,T,{status:"closed",closedAt:I.closedAt||T.closedAt}):I};'
    'var _mergePair=function(baseSh,otherSh){'
    'var merged=$(baseSh);'
    'if(!otherSh||typeof otherSh!=="object")return merged;'
    'var pBase=Array.isArray(merged.pettyCashExpenses)?merged.pettyCashExpenses:[];'
    'var pOther=Array.isArray(otherSh.pettyCashExpenses)?otherSh.pettyCashExpenses:[];'
    'if(pBase.length>0||pOther.length>0){'
    'var pm=window.__BISTRO_MERGE_PETTY_LISTS__(merged.id,pBase,pOther);'
    'var u1=Date.parse(merged.updatedAt||merged.updated_at||0)||0,u2=Date.parse(otherSh.updatedAt||otherSh.updated_at||0)||0;'
    'merged=Object.assign({},merged,pm,u2>u1?{updatedAt:otherSh.updatedAt||otherSh.updated_at}:{});'
    '}'
    'return merged};'
    'return k.forEach(function(I){if(!I||!I.id)return;D.set(I.id,D.has(I.id)?_mergePair(I,D.get(I.id)):$(I))}),'
    'N.forEach(function(I){if(!(!I||!I.id))if(D.has(I.id))D.set(I.id,_mergePair(D.get(I.id),I));else{var T=I.createdAt||I.openedAt?new Date(I.createdAt||I.openedAt).getTime():0,L=!!(y[I.id]&&y[I.id].status==="closed"),hasPetty=Array.isArray(I.pettyCashExpenses)&&I.pettyCashExpenses.length>0;(L||hasPetty||T>0&&C-T<6e5)&&D.set(I.id,$(I))}}),'
    'window.__BISTRO_SANITIZE_BRANCH_OPEN_SHIFTS__(Array.from(D.values()).sort(function(I,T){var L=window.__BISTRO_OP_EPOCH_MS__?window.__BISTRO_OP_EPOCH_MS__(I,{preferFields:["openedAt","opened_at","createdAt","created_at"]}):new Date(I.openedAt||I.date||0).getTime()||0,M=window.__BISTRO_OP_EPOCH_MS__?window.__BISTRO_OP_EPOCH_MS__(T,{preferFields:["openedAt","opened_at","createdAt","created_at"]}):new Date(T.openedAt||T.date||0).getTime()||0;return M-L}))}'
)
src = replace_exact(src, old_merge_ws, new_merge_ws, "2. __BISTRO_MERGE_WORK_SHIFTS__ petty-cash union-merge")

# ---------------------------------------------------------------------------
# 3. Fix __BISTRO_MERGE_PRESERVE_PENDING__ to detect offline SHIFT_START/SHIFT_END
#    shift IDs at payload.shift.id / payload.coreRow.id / payload.extRow.id,
#    AND route qe.workShifts through __BISTRO_MERGE_WORK_SHIFTS__.
# ---------------------------------------------------------------------------
old_rid = 'var rid=String(it.recordId||it.data?.id||it.payload?.sale?.id||it.id||"").trim();'
new_rid = 'var rid=String(it.recordId||it.data?.id||it.payload?.sale?.id||it.payload?.shift?.id||it.payload?.coreRow?.id||it.payload?.extRow?.id||it.id||"").trim();'
src = replace_exact(src, old_rid, new_rid, "3a. __BISTRO_MERGE_PRESERVE_PENDING__ work_shift payload ID")

old_qe_ws = 'Array.isArray(qe.workShifts)&&(Ge(qe.workShifts),localStorage.setItem("bistro_work_shifts",JSON.stringify(qe.workShifts)))'
new_qe_ws = 'Array.isArray(qe.workShifts)&&(()=>{const _mws=window.__BISTRO_MERGE_WORK_SHIFTS__?window.__BISTRO_MERGE_WORK_SHIFTS__(qe.workShifts):qe.workShifts;Ge(_mws);window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__?window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__(_mws):localStorage.setItem("bistro_work_shifts",JSON.stringify(_mws))})()'
src = replace_exact(src, old_qe_ws, new_qe_ws, "3b. qe.workShifts merge via __BISTRO_MERGE_WORK_SHIFTS__")

# ---------------------------------------------------------------------------
# 4. Protect Va._upsertWorkShiftRow, Va.updateWorkShift, and Cn.processQueue
#    from ever pushing a stale empty pettyCashExpenses over newer local extractions.
# ---------------------------------------------------------------------------
old_upsert_ws = 'static async _upsertWorkShiftRow(t){if(!t||!t.id)return;const a=new Date().toISOString(),'
new_upsert_ws = (
    'static async _upsertWorkShiftRow(t){if(!t||!t.id)return;'
    'try{'
    'if(typeof window<"u"&&window.__BISTRO_MERGE_PETTY_LISTS__){'
    'const _lc=this.getLocalCache("work_shifts")||[];const _ex=_lc.find(x=>x&&x.id===t.id);'
    'if(_ex&&(Array.isArray(_ex.pettyCashExpenses)&&_ex.pettyCashExpenses.length>0||Array.isArray(t.pettyCashExpenses)&&t.pettyCashExpenses.length>0)){'
    'const _pm=window.__BISTRO_MERGE_PETTY_LISTS__(t.id,t.pettyCashExpenses,_ex.pettyCashExpenses);'
    't={...t,..._pm};'
    '}}'
    '}catch{}'
    'const a=new Date().toISOString(),'
)
src = replace_exact(src, old_upsert_ws, new_upsert_ws, "4a. Va._upsertWorkShiftRow merge local petty before cloud push")

old_upsert_timeout = 'E=new AbortController,g=setTimeout(()=>{try{E.abort()}catch{}},3e3);let{error:k}=window.__BISTRO_SCHEMA_SAFE_UPSERT__?await window.__BISTRO_SCHEMA_SAFE_UPSERT__(u,"work_shifts",N,{onConflict:"id"}):await u.from("work_shifts").upsert(N,{onConflict:"id"}).abortSignal(E.signal);'
new_upsert_timeout = 'E=new AbortController,g=setTimeout(()=>{try{E.abort()}catch{}},6500);let{error:k}=window.__BISTRO_SCHEMA_SAFE_UPSERT__?await window.__BISTRO_SCHEMA_SAFE_UPSERT__(u,"work_shifts",N,{onConflict:"id"}):await u.from("work_shifts").upsert(N,{onConflict:"id"}).abortSignal(E.signal);'
src = replace_exact(src, old_upsert_timeout, new_upsert_timeout, "4b. Va._upsertWorkShiftRow increase abort timeout to 6500ms")

old_cn_ws = 't.entity==="work_shift"?t.data?.status==="closed"?await Va.updateWorkShift(t.data.id,t.data):await Va.createWorkShift(t.data):'
new_cn_ws = 't.entity==="work_shift"?(t.data?.id?await Va.updateWorkShift(t.data.id,t.data):await Va.createWorkShift(t.data)):'
src = replace_exact(src, old_cn_ws, new_cn_ws, "4c. Cn.processQueue route work_shift updates via Va.updateWorkShift")

# ---------------------------------------------------------------------------
# 5. Fix WorkShiftModal.tsx:
#    - _syncOpenShiftPetty: never silently fail when nt.id isn't in bistro_work_shifts,
#      compute all 3 petty totals + updatedAt, persist synchronously to all caches,
#      update Va local cache, enqueue + push to Supabase, dispatch event immediately.
#    - Xe: mark tombstone via __BISTRO_MARK_PETTY_DELETED__ before removing.
#    - useEffect: fix non-admin branch lookup + keep te synced when nt updates externally.
# ---------------------------------------------------------------------------
old_ws_sync_petty = (
    '_syncOpenShiftPetty=nextList=>{if(!nt||!nt.id)return;try{const _sum=+nextList.reduce((a1,b1)=>a1+(Number(b1?.amount)||0),0).toFixed(2),_raw=JSON.parse(localStorage.getItem("bistro_work_shifts")||"[]");if(Array.isArray(_raw)){const _upd=_raw.map(s1=>s1&&s1.id===nt.id?{...s1,pettyCashExpenses:nextList,pettyExpensesTotal:_sum}:s1);localStorage.setItem("bistro_work_shifts",JSON.stringify(_upd));const _sh=_upd.find(s1=>s1&&s1.id===nt.id);_sh&&(Cn.enqueue("work_shift","upsert",_sh),Va.updateWorkShift(_sh.id,_sh).catch(()=>{}));setTimeout(()=>{try{window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:_upd}))}catch{}},0)}}catch{}}'
)
new_ws_sync_petty = (
    '_syncOpenShiftPetty=nextList=>{if(!nt||!nt.id)return;try{'
    'const _tot=window.__BISTRO_CALC_PETTY_TOTALS__?window.__BISTRO_CALC_PETTY_TOTALS__(nextList):{pettyCashExpenses:Array.isArray(nextList)?nextList:[],pettyExpensesTotal:+nextList.reduce((a1,b1)=>a1+(Number(b1?.amount)||0),0).toFixed(2),shiftRealExpensesTotal:0,shiftExtractionsTotal:0};'
    'const _nowIso=new Date().toISOString();'
    'let _raw=[];try{const _ls=JSON.parse(localStorage.getItem("bistro_work_shifts")||"[]");if(Array.isArray(_ls))_raw=_ls}catch{}'
    'if((!Array.isArray(_raw)||!_raw.some(s1=>s1&&s1.id===nt.id))&&Array.isArray(m)&&m.length>0){const _byId=new Map();_raw.forEach(s1=>s1&&s1.id&&_byId.set(s1.id,s1));m.forEach(s1=>s1&&s1.id&&!_byId.has(s1.id)&&_byId.set(s1.id,s1));_raw=Array.from(_byId.values())}'
    'const _baseSh=_raw.find(s1=>s1&&s1.id===nt.id)||nt;'
    'const _sh={..._baseSh,..._tot,updatedAt:_nowIso};'
    'const _upd=_raw.some(s1=>s1&&s1.id===nt.id)?_raw.map(s1=>s1&&s1.id===nt.id?_sh:s1):[_sh,..._raw];'
    'window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__?window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__(_upd):localStorage.setItem("bistro_work_shifts",JSON.stringify(_upd));'
    'try{Va.setLocalCache&&Va.setLocalCache("work_shifts",_upd)}catch{}'
    'try{window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:_upd}))}catch{}'
    'try{Va.updateWorkShift&&Va.updateWorkShift(_sh.id,_sh).catch(()=>{}),Cn.enqueue("work_shift","upsert",_sh)}catch{}'
    '}catch{}}'
)
src = replace_exact(src, old_ws_sync_petty, new_ws_sync_petty, "5a. WorkShiftModal _syncOpenShiftPetty bulletproof persist & sync")

old_ws_xe = 'Xe=ot=>{const _rem=(Array.isArray(te)?te:[]).find(Jt=>Jt.id===ot);const _nx=(Array.isArray(te)?te:[]).filter(Jt=>Jt.id!==ot);se(_nx),_syncOpenShiftPetty(_nx);'
new_ws_xe = 'Xe=ot=>{const _rem=(Array.isArray(te)?te:[]).find(Jt=>Jt.id===ot);nt?.id&&window.__BISTRO_MARK_PETTY_DELETED__&&window.__BISTRO_MARK_PETTY_DELETED__(nt.id,ot);const _nx=(Array.isArray(te)?te:[]).filter(Jt=>Jt.id!==ot);se(_nx),_syncOpenShiftPetty(_nx);'
src = replace_exact(src, old_ws_xe, new_ws_xe, "5b. WorkShiftModal Xe mark deleted petty tombstone")

old_ws_effect = (
    'const ot=u||m.find(va=>va.status==="open"&&va.branchId===(n?.id||g[0]?.id));'
    'ot&&($(ot.branchId),ee(ot.actualCountedCash!==void 0?ot.actualCountedCash:0),we(ot.notes||""),se(ot.pettyCashExpenses||[]))}'
    'at.current=t},[t,a,n,g,E,f]),S.useEffect(()=>{!y&&g.length>0&&D&&!g.some(ot=>ot.id===D)&&$(g[0].id)},[g,D]);'
)
new_ws_effect = (
    'const _targetBr=y?N:(n?.id||g[0]?.id);'
    'const _freshFromM=u?.id?m.find(va=>va&&va.id===u.id):null;'
    'const ot=_freshFromM||u||m.find(va=>va.status==="open"&&va.branchId===_targetBr)||m.find(va=>va.status==="open");'
    'const _initPetty=(ot&&window.__BISTRO_MERGE_PETTY_LISTS__)?window.__BISTRO_MERGE_PETTY_LISTS__(ot.id,ot.pettyCashExpenses,u&&u.id===ot.id?u.pettyCashExpenses:[]).pettyCashExpenses:(ot?.pettyCashExpenses||[]);'
    'ot&&($(ot.branchId),ee(ot.actualCountedCash!==void 0?ot.actualCountedCash:0),we(ot.notes||""),se(_initPetty))}'
    'at.current=t},[t,a,n,g,E,f,u,m,y,N]),'
    'S.useEffect(()=>{if(!t||k==="open")return;const _srcSh=(u?.id?m.find(va=>va&&va.id===u.id):null)||u||m.find(va=>va&&va.status==="open"&&va.branchId===D);if(!_srcSh||!Array.isArray(_srcSh.pettyCashExpenses))return;se(prev=>{const _m=window.__BISTRO_MERGE_PETTY_LISTS__?window.__BISTRO_MERGE_PETTY_LISTS__(_srcSh.id,_srcSh.pettyCashExpenses,prev).pettyCashExpenses:_srcSh.pettyCashExpenses;return JSON.stringify(_m)===JSON.stringify(prev)?prev:_m})},[t,k,u?.id,m,D]),'
    'S.useEffect(()=>{!y&&g.length>0&&D&&!g.some(ot=>ot.id===D)&&$(g[0].id)},[g,D]);'
)
src = replace_exact(src, old_ws_effect, new_ws_effect, "5c. WorkShiftModal useEffect non-admin branch & live te sync")

# ---------------------------------------------------------------------------
# 6. Fix CashRegisterView.tsx:
#    - _handleSubmitExtraction: fallback to _openShiftsScoped[0] (matching modal UI),
#      stamp updatedAt, persist synchronously to all 3 localStorage caches + Va cache,
#      and keep _nextShifts safe even if _sh wasn't in s.
#    - _handleDeleteExtraction: mark deleted petty tombstone, stamp updatedAt,
#      persist synchronously to all caches.
#    - Open Shift Card UI: display live Caja Chica / Extracciones & Efectivo en Caja
#      directly on the card so users immediately see every saved extraction!
#    - Shifts Table UI: show compact Caja chica sub-label under Fondo Declarado when > 0.
# ---------------------------------------------------------------------------
old_cr_submit = (
    '_handleSubmitExtraction=ev=>{ev.preventDefault();if(!_canExtractCash)return;'
    'const _sh=(s||[]).find(x=>x&&x.id===_extShiftId&&x.status==="open");'
    'if(!_sh){_setExtMsg({type:"error",text:"No se encontró el turno activo seleccionado."});return}'
    'const _amt=+(parseFloat(_extAmount)||0).toFixed(2);const _conc=String(_extConcept||"").trim();'
    'if(!_conc){_setExtMsg({type:"error",text:"Ingresa el concepto o motivo del movimiento."});return}'
    'if(!Number.isFinite(_amt)||_amt<=0){_setExtMsg({type:"error",text:"El monto debe ser mayor que 0."});return}'
    'const _isExt=_extKind==="extraction",_isSal=_extKind==="salary";'
    'const _finalExpCat=_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":(_extExpCat||"Suministros de Limpieza & Operativos"));'
    'const _peId="pe-"+Date.now();const _expId=_isExt?void 0:("exp-sh-"+String(_sh.id)+"-"+_peId);'
    'const _nowIso=new Date().toISOString();const _dt=_sh.date||window.__BISTRO_LOCAL_DATE_STR__();'
    'const _entry={id:_peId,expenseId:_expId,concept:_conc,payee:String(_extPayee||"").trim()||(_isSal?_conc:_isExt?"Retiro / Fondo de Trabajo":"Compra de Insumos"),amount:_amt,category:_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":"Compra de Insumos"),expenseCategory:_finalExpCat,kind:_isExt?"extraction":(_isSal?"salary":"supplies"),isExtraction:_isExt,date:_dt,createdAt:_nowIso,registeredBy:f?.name||"Cajero",registeredById:f?.id||""};'
    'const _nextPetty=[...(Array.isArray(_sh.pettyCashExpenses)?_sh.pettyCashExpenses:[]),_entry];'
    'const _sumAll=+_nextPetty.reduce((ac,x)=>ac+(Number(x?.amount)||0),0).toFixed(2);'
    'const _sumReal=+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?0:(Number(x?.amount)||0)),0).toFixed(2);'
    'const _sumExt=+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?(Number(x?.amount)||0):0),0).toFixed(2);'
    'const _updShift={..._sh,pettyCashExpenses:_nextPetty,pettyExpensesTotal:_sumAll,shiftRealExpensesTotal:_sumReal,shiftExtractionsTotal:_sumExt};'
    'const _nextShifts=(s||[]).map(x=>x&&x.id===_sh.id?_updShift:x);'
    'p&&p(_nextShifts);'
    'try{localStorage.setItem("bistro_work_shifts",JSON.stringify(_nextShifts)),window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:_nextShifts}))}catch{}'
    'try{Va.updateWorkShift&&Va.updateWorkShift(_updShift.id,_updShift).catch(()=>{}),Cn.enqueue("work_shift","upsert",_updShift)}catch{}'
)

new_cr_submit = (
    '_handleSubmitExtraction=ev=>{ev.preventDefault();if(!_canExtractCash)return;'
    'const _sh=(s||[]).find(x=>x&&x.id===_extShiftId&&x.status==="open")||_openShiftsScoped.find(x=>x&&x.id===_extShiftId)||_openShiftsScoped[0]||null;'
    'if(!_sh){_setExtMsg({type:"error",text:"No se encontró el turno activo seleccionado."});return}'
    'const _amt=window.__BISTRO_MATH__?window.__BISTRO_MATH__.round2(parseFloat(_extAmount)):+(parseFloat(_extAmount)||0).toFixed(2);const _conc=String(_extConcept||"").trim();'
    'if(!_conc){_setExtMsg({type:"error",text:"Ingresa el concepto o motivo del movimiento."});return}'
    'if(!Number.isFinite(_amt)||_amt<=0){_setExtMsg({type:"error",text:"El monto debe ser mayor que 0."});return}'
    'const _isExt=_extKind==="extraction",_isSal=_extKind==="salary";'
    'const _finalExpCat=_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":(_extExpCat||"Suministros de Limpieza & Operativos"));'
    'const _peId="pe-"+Date.now();const _expId=_isExt?void 0:("exp-sh-"+String(_sh.id)+"-"+_peId);'
    'const _nowIso=new Date().toISOString();const _dt=_sh.date||window.__BISTRO_LOCAL_DATE_STR__();'
    'const _entry={id:_peId,expenseId:_expId,concept:_conc,payee:String(_extPayee||"").trim()||(_isSal?_conc:_isExt?"Retiro / Fondo de Trabajo":"Compra de Insumos"),amount:_amt,category:_isExt?"Extracción de Caja":(_isSal?"Salarios & Nóminas":"Compra de Insumos"),expenseCategory:_finalExpCat,kind:_isExt?"extraction":(_isSal?"salary":"supplies"),isExtraction:_isExt,date:_dt,createdAt:_nowIso,registeredBy:f?.name||"Cajero",registeredById:f?.id||""};'
    'const _nextPetty=[...(Array.isArray(_sh.pettyCashExpenses)?_sh.pettyCashExpenses:[]),_entry];'
    'const _tot=window.__BISTRO_CALC_PETTY_TOTALS__?window.__BISTRO_CALC_PETTY_TOTALS__(_nextPetty):{pettyCashExpenses:_nextPetty,pettyExpensesTotal:+_nextPetty.reduce((ac,x)=>ac+(Number(x?.amount)||0),0).toFixed(2),shiftRealExpensesTotal:+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?0:(Number(x?.amount)||0)),0).toFixed(2),shiftExtractionsTotal:+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?(Number(x?.amount)||0):0),0).toFixed(2)};'
    'const _updShift={..._sh,..._tot,updatedAt:_nowIso};'
    'const _baseArr=Array.isArray(s)?s:[];'
    'const _nextShifts=_baseArr.some(x=>x&&x.id===_sh.id)?_baseArr.map(x=>x&&x.id===_sh.id?_updShift:x):[_updShift,..._baseArr];'
    'p&&p(_nextShifts);'
    'try{window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__?window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__(_nextShifts):localStorage.setItem("bistro_work_shifts",JSON.stringify(_nextShifts)),Va.setLocalCache&&Va.setLocalCache("work_shifts",_nextShifts),window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:_nextShifts}))}catch{}'
    'try{Va.updateWorkShift&&Va.updateWorkShift(_updShift.id,_updShift).catch(()=>{}),Cn.enqueue("work_shift","upsert",_updShift)}catch{}'
)
src = replace_exact(src, old_cr_submit, new_cr_submit, "6a. CashRegisterView _handleSubmitExtraction persist & sync")

old_cr_del = (
    '_handleDeleteExtraction=(shId,peId)=>{const _sh=(s||[]).find(x=>x&&x.id===shId);if(!_sh||_sh.status!=="open")return;'
    'const _curList=Array.isArray(_sh.pettyCashExpenses)?_sh.pettyCashExpenses:[];const _rem=_curList.find(x=>x&&x.id===peId);if(!_rem)return;'
    'if(!window.confirm("¿Eliminar este movimiento de caja ("+_rem.concept+" - "+kt(_rem.amount,a)+")?"))return;'
    'const _nextPetty=_curList.filter(x=>x&&x.id!==peId);'
    'const _sumAll=+_nextPetty.reduce((ac,x)=>ac+(Number(x?.amount)||0),0).toFixed(2);'
    'const _sumReal=+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?0:(Number(x?.amount)||0)),0).toFixed(2);'
    'const _sumExt=+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?(Number(x?.amount)||0):0),0).toFixed(2);'
    'const _updShift={..._sh,pettyCashExpenses:_nextPetty,pettyExpensesTotal:_sumAll,shiftRealExpensesTotal:_sumReal,shiftExtractionsTotal:_sumExt};'
    'const _nextShifts=(s||[]).map(x=>x&&x.id===_sh.id?_updShift:x);'
    'p&&p(_nextShifts);'
    'try{localStorage.setItem("bistro_work_shifts",JSON.stringify(_nextShifts)),window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:_nextShifts}))}catch{}'
    'try{Va.updateWorkShift&&Va.updateWorkShift(_updShift.id,_updShift).catch(()=>{}),Cn.enqueue("work_shift","upsert",_updShift)}catch{}'
)
new_cr_del = (
    '_handleDeleteExtraction=(shId,peId)=>{const _sh=(s||[]).find(x=>x&&x.id===shId);if(!_sh||_sh.status!=="open")return;'
    'const _curList=Array.isArray(_sh.pettyCashExpenses)?_sh.pettyCashExpenses:[];const _rem=_curList.find(x=>x&&x.id===peId);if(!_rem)return;'
    'if(!window.confirm("¿Eliminar este movimiento de caja ("+_rem.concept+" - "+kt(_rem.amount,a)+")?"))return;'
    'window.__BISTRO_MARK_PETTY_DELETED__&&window.__BISTRO_MARK_PETTY_DELETED__(_sh.id,peId);'
    'const _nextPetty=_curList.filter(x=>x&&x.id!==peId);'
    'const _tot=window.__BISTRO_CALC_PETTY_TOTALS__?window.__BISTRO_CALC_PETTY_TOTALS__(_nextPetty):{pettyCashExpenses:_nextPetty,pettyExpensesTotal:+_nextPetty.reduce((ac,x)=>ac+(Number(x?.amount)||0),0).toFixed(2),shiftRealExpensesTotal:+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?0:(Number(x?.amount)||0)),0).toFixed(2),shiftExtractionsTotal:+_nextPetty.reduce((ac,x)=>ac+(window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x)?(Number(x?.amount)||0):0),0).toFixed(2)};'
    'const _updShift={..._sh,..._tot,updatedAt:new Date().toISOString()};'
    'const _nextShifts=(s||[]).map(x=>x&&x.id===_sh.id?_updShift:x);'
    'p&&p(_nextShifts);'
    'try{window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__?window.__BISTRO_PERSIST_WORK_SHIFTS_NOW__(_nextShifts):localStorage.setItem("bistro_work_shifts",JSON.stringify(_nextShifts)),Va.setLocalCache&&Va.setLocalCache("work_shifts",_nextShifts),window.dispatchEvent(new CustomEvent("bistro_work_shifts_updated",{detail:_nextShifts}))}catch{}'
    'try{Va.updateWorkShift&&Va.updateWorkShift(_updShift.id,_updShift).catch(()=>{}),Cn.enqueue("work_shift","upsert",_updShift)}catch{}'
)
src = replace_exact(src, old_cr_del, new_cr_del, "6b. CashRegisterView _handleDeleteExtraction tombstone & persist")

# 6c. Display Caja Chica / Extracciones & live Efectivo en Caja right on the Open Shift Card
old_open_card_grid = (
    'e.jsxDEV("div",{className:"grid grid-cols-2 gap-2 p-2.5 bg-slate-50 dark:bg-slate-800/60 rounded-xl text-xs",children:['
    'e.jsxDEV("div",{children:[e.jsxDEV("span",{className:"text-[10px] text-slate-400 block",children:"Fondo Declarado"},void 0,!1,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:528,columnNumber:25},void 0),'
    'e.jsxDEV("span",{className:"font-bold text-emerald-600 dark:text-emerald-400",children:kt(ze.initialCash,a)},void 0,!1,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:529,columnNumber:25},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:527,columnNumber:23},void 0),'
    'e.jsxDEV("div",{children:[e.jsxDEV("span",{className:"text-[10px] text-slate-400 block",children:"Ventas en Vivo"},void 0,!1,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:534,columnNumber:25},void 0),'
    'e.jsxDEV("span",{className:"font-bold text-slate-900 dark:text-white",children:[kt(ot,a)," (",Ct.length," tkts)"]},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:535,columnNumber:25},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:533,columnNumber:23},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:526,columnNumber:21},void 0),'
)
new_open_card_grid = (
    'e.jsxDEV("div",{className:"grid grid-cols-2 gap-2 p-2.5 bg-slate-50 dark:bg-slate-800/60 rounded-xl text-xs",children:['
    'e.jsxDEV("div",{children:[e.jsxDEV("span",{className:"text-[10px] text-slate-400 block",children:"Fondo Declarado"},void 0,!1,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:528,columnNumber:25},void 0),'
    'e.jsxDEV("span",{className:"font-bold text-emerald-600 dark:text-emerald-400",children:kt(ze.initialCash,a)},void 0,!1,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:529,columnNumber:25},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:527,columnNumber:23},void 0),'
    'e.jsxDEV("div",{children:[e.jsxDEV("span",{className:"text-[10px] text-slate-400 block",children:"Ventas en Vivo"},void 0,!1,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:534,columnNumber:25},void 0),'
    'e.jsxDEV("span",{className:"font-bold text-slate-900 dark:text-white",children:[kt(ot,a)," (",Ct.length," tkts)"]},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:535,columnNumber:25},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:533,columnNumber:23},void 0),'
    '(()=>{const _pArr=Array.isArray(ze.pettyCashExpenses)?ze.pettyCashExpenses:[];const _pSum=_pArr.reduce((ac,px)=>ac+(Number(px?.amount)||0),0);const _availNow=_calcShiftCashAvail(ze);return _pArr.length>0||_pSum>0?e.jsxDEV("button",{type:"button",onClick:()=>B("extractions"),className:"col-span-2 pt-2 mt-0.5 border-t border-slate-200/80 dark:border-slate-700/70 flex items-center justify-between text-left hover:opacity-80 transition cursor-pointer",children:[e.jsxDEV("div",{children:[e.jsxDEV("span",{className:"text-[10px] text-amber-600 dark:text-amber-400 font-semibold block",children:["Caja Chica / Extracciones (",_pArr.length,")"]},void 0,!0,{},void 0),e.jsxDEV("span",{className:"font-bold text-amber-700 dark:text-amber-300 font-mono",children:["-",kt(_pSum,a)]},void 0,!0,{},void 0)]},void 0,!0,{},void 0),e.jsxDEV("div",{className:"text-right",children:[e.jsxDEV("span",{className:"text-[10px] text-slate-400 block",children:"Efectivo en Caja"},void 0,!1,{},void 0),e.jsxDEV("span",{className:"font-bold text-slate-900 dark:text-white font-mono",children:kt(_availNow,a)},void 0,!1,{},void 0)]},void 0,!0,{},void 0)]},void 0,!0,{},void 0):null})()'
    ']},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:526,columnNumber:21},void 0),'
)
src = replace_exact(src, old_open_card_grid, new_open_card_grid, "6c. CashRegisterView Open Shift Card live petty cash & cash in drawer")

# 6d. Show compact Caja Chica sub-line under Fondo Declarado in Shifts History Table when > 0
old_shift_row_fondo = 'e.jsxDEV("td",{className:"py-3 px-4 text-right font-semibold text-emerald-600 dark:text-emerald-400",children:kt(ze.initialCash,a)},void 0,!1,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:675,columnNumber:21},void 0),'
new_shift_row_fondo = (
    'e.jsxDEV("td",{className:"py-3 px-4 text-right font-semibold text-emerald-600 dark:text-emerald-400",children:['
    'e.jsxDEV("div",{children:kt(ze.initialCash,a)},void 0,!1,{},void 0),'
    '(()=>{const _pa=Array.isArray(ze.pettyCashExpenses)?ze.pettyCashExpenses:[];const _ps=_pa.length>0?_pa.reduce((ac,px)=>ac+(Number(px?.amount)||0),0):Number(ze.pettyExpensesTotal||0);return _ps>0?e.jsxDEV("div",{className:"text-[10px] font-bold text-amber-600 dark:text-amber-400 font-mono",children:["Caja chica: -",kt(_ps,a),_pa.length>0?" ("+_pa.length+")":""]},void 0,!0,{},void 0):null})()'
    ']},void 0,!0,{fileName:"/app/applet/src/components/CashRegisterView.tsx",lineNumber:675,columnNumber:21},void 0),'
)
src = replace_exact(src, old_shift_row_fondo, new_shift_row_fondo, "6d. CashRegisterView Shifts Table Caja chica sub-line")

BUNDLE_PATH.write_text(src, encoding="utf-8")
print("ALL PATCHES APPLIED SUCCESSFULLY to", BUNDLE_PATH)
