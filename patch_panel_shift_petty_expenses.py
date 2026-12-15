#!/usr/bin/env python3
"""
patch_panel_shift_petty_expenses.py

Fixes discrepancy where shift petty cash expenses ("gastos en caja chica")
visible in the Shift Auditor did not appear on the Dashboard Panel:
1. Upgrades `window.__BISTRO_MERGE_SHIFT_EXPENSES__(expenses, workShifts, cashClosings, ipvSheets)`
   to mirror ALL Shift Auditor sources with strict deduplication (zero double-counting):
   - `expenses` (direct records)
   - `workShifts[].pettyCashExpenses` (with `paymentMethod: "Efectivo (Caja Chica)"`)
   - `cashClosings[].pettyCashExpenses` + scalar `totalPettyExpenses` fallback
   - `ipvSheets[].pettyCashExpenses`
   - `workShifts[].pettyExpensesTotal` scalar fallback when a shift has unitemized petty total
   Also normalizes every synthesized date via `__BISTRO_LOCAL_DATE_STR__` so date filters match.
2. Passes `cashClosings` (`r`) into Dashboard's `_allExp` memo (and `Lt, Dt` in App.tsx).
3. Fixes Dashboard's `ae.pettyCash` ("Caja Chica:") classifier so shift petty cash expenses
   (which previously had `paymentMethod: "Efectivo"` and fell into `cashGeneral`) are properly
   counted under "Caja Chica:" on the Panel.
"""

BUNDLE_PATH = "assets/index-DCC2oYkl.js"


def assert_once(src: str, needle: str, label: str) -> int:
    cnt = src.count(needle)
    if cnt != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 occurrence, found {cnt}: {needle[:120]!r}")
    return src.index(needle)


def main():
    with open(BUNDLE_PATH, "r", encoding="utf-8") as f:
        src = f.read()

    if "__BISTRO_PANEL_PETTY_SYNC_V1__" in src:
        print("Patch already applied (__BISTRO_PANEL_PETTY_SYNC_V1__ found).")
        return

    # -------------------------------------------------------------------------
    # PATCH 1: Replace __BISTRO_IS_SHIFT_OPEX_EXPENSE__ and __BISTRO_MERGE_SHIFT_EXPENSES__
    # -------------------------------------------------------------------------
    start_marker = 'window.__BISTRO_IS_SHIFT_OPEX_EXPENSE__=function(ex){'
    end_marker = '},window.__BISTRO_DEDUP'
    i1 = assert_once(src, start_marker, "start_marker")
    i2 = src.index(end_marker, i1)
    if i2 - i1 > 4500:
        raise RuntimeError(f"Unexpected span for __BISTRO_MERGE_SHIFT_EXPENSES__: {i2 - i1}")

    new_merge_block = r"""window.__BISTRO_PANEL_PETTY_SYNC_V1__=!0,window.__BISTRO_IS_SHIFT_OPEX_EXPENSE__=function(ex){if(!ex||typeof ex!="object")return!1;if(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(ex))return!1;const src=String(ex.source||"").toLowerCase(),id=String(ex.id||"");return src==="shift_petty_expense"||src==="cash_register_extraction"||src==="arqueo"||src==="ipv"||id.startsWith("exp-sh-")||id.startsWith("cc-petty-")||id.startsWith("ipv-petty-")},window.__BISTRO_MERGE_SHIFT_EXPENSES__=function(expenses,workShifts,cashClosings,ipvSheets){const norm=v=>String(v||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/\s+/g," ").trim();const toLocalDate=v=>{if(!v)return window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__():new Date().toISOString().split("T")[0];if(/^\d{4}-\d{2}-\d{2}$/.test(String(v).trim()))return String(v).trim();return window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__(v):String(v).slice(0,10)};const base=Array.isArray(expenses)?expenses.filter(x=>x&&!x.isCancelled&&x.status!=="cancelled"&&x.status!=="anulado"&&!x.deletedFromDailyLog&&!(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(x))):[];const dedup=window.__BISTRO_DEDUP_BY_ID__?window.__BISTRO_DEDUP_BY_ID__(base):base;const out=[...dedup];const seenIds=new Set,seenKeys=new Set,seenDateKeys=new Set,shiftCapturedSum={},shiftExtSum={};const addCaptured=(shId,amt)=>{if(!shId)return;const k=String(shId);shiftCapturedSum[k]=+((shiftCapturedSum[k]||0)+amt).toFixed(2)};out.forEach(x=>{if(!x)return;if(x.id)seenIds.add(String(x.id));const shId=String(x.shiftId||x.shift_id||"").trim();const amt=+(Number(x.amount??x.amountCUP??0)||0).toFixed(2);const conc=norm(x.concept||x.description||x.notes||"");const br=String(x.branchId||x.branch_id||"branch-main").trim();const dt=x.date?toLocalDate(x.date):"";if(amt>0){if(shId){seenKeys.add(shId+"|"+amt.toFixed(2)+"|"+conc);addCaptured(shId,amt)}if(dt)seenDateKeys.add(dt+"|"+br+"|"+amt.toFixed(2)+"|"+conc)}});const inferCat=(rawCat,conc)=>{const rc=String(rawCat||"").trim();if(window.__BISTRO_IS_LABOR_CATEGORY__&&window.__BISTRO_IS_LABOR_CATEGORY__(rc))return"Salarios & Nóminas";if(!rc||rc==="Compra de Insumos"||rc==="Caja Chica"||rc==="Caja Chica (Arqueo)"||rc==="Caja Chica (IPV)"||(window.__BISTRO_IS_COGS_CATEGORY__&&window.__BISTRO_IS_COGS_CATEGORY__(rc))){return window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__?window.__BISTRO_INFER_SHIFT_EXPENSE_CATEGORY__(conc):"Suministros de Limpieza & Operativos"}return rc};const pushSynth=(opts)=>{const amt=+(Number(opts.amount)||0).toFixed(2);if(!Number.isFinite(amt)||amt<=0)return!1;const conc=String(opts.concept||"Gasto de caja chica").trim();const nConc=norm(conc);const br=String(opts.branchId||"branch-main").trim();const dt=toLocalDate(opts.date);const shId=String(opts.shiftId||"").trim();const eid=String(opts.id);const altId=opts.altId?String(opts.altId):eid;const shKey=shId?shId+"|"+amt.toFixed(2)+"|"+nConc:"";const dtKey=dt+"|"+br+"|"+amt.toFixed(2)+"|"+nConc;if(seenIds.has(eid)||seenIds.has(altId)||(shKey&&seenKeys.has(shKey))||seenDateKeys.has(dtKey))return!1;seenIds.add(eid);seenIds.add(altId);if(shKey)seenKeys.add(shKey);seenDateKeys.add(dtKey);addCaptured(shId,amt);const cat=inferCat(opts.rawCat,conc);const pm=opts.paymentMethod&&/transfer|tarjeta|card|cr[eé]dito|enzona|zelle|qr/i.test(String(opts.paymentMethod))?opts.paymentMethod:"Efectivo (Caja Chica)";out.push({id:eid,expenseNumber:opts.expenseNumber||("GT-"+String(shId||eid).slice(-4).toUpperCase()),date:dt,time:opts.time||"",createdAt:opts.createdAt||new Date().toISOString(),timestamp:Date.parse(opts.createdAt||"")||Date.now(),branchId:br,branchName:opts.branchName||"",shiftId:shId||void 0,shiftName:opts.shiftName||"Turno",category:cat,payee:opts.payee||((window.__BISTRO_IS_LABOR_CATEGORY__&&window.__BISTRO_IS_LABOR_CATEGORY__(cat))?conc:"Caja Chica"),concept:conc,amount:amt,amountCUP:amt,paymentMethod:pm,registeredBy:opts.registeredBy||"Cajero",registeredById:opts.registeredById||"",userId:opts.userId||"",cashierId:opts.cashierId||"",cashierName:opts.cashierName||"",source:"shift_petty_expense",isExtraction:!1,notes:opts.notes||"Gasto en caja chica de turno"});return!0};const shifts=Array.isArray(workShifts)?workShifts:[];shifts.forEach(sh=>{if(!sh||!sh.id)return;const pList=Array.isArray(sh.pettyCashExpenses)?sh.pettyCashExpenses:[];const shDate=toLocalDate(sh.date||sh.closedAt||sh.openedAt);const shBr=sh.branchId||sh.branch_id||"branch-main";pList.forEach((px,idx)=>{if(!px)return;const amt=+(Number(px.amount)||0).toFixed(2);if(!Number.isFinite(amt)||amt<=0)return;if(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px)){shiftExtSum[String(sh.id)]=+((shiftExtSum[String(sh.id)]||0)+amt).toFixed(2);return}const eid=String(px.expenseId||("exp-sh-"+String(sh.id)+"-"+String(px.id||idx)));const altId="exp-sh-"+String(sh.id)+"-"+String(px.id||idx);pushSynth({id:eid,altId:altId,expenseNumber:"GT-"+String(sh.id).slice(-4).toUpperCase()+"-"+(idx+1),date:px.date||shDate,time:px.time||(window.__BISTRO_LOCAL_TIME_24__&&px.createdAt?window.__BISTRO_LOCAL_TIME_24__(px.createdAt):""),createdAt:px.createdAt||sh.closedAt||sh.openedAt,branchId:px.branchId||shBr,branchName:sh.branchName||"",shiftId:sh.id,shiftName:sh.shiftType||"Turno",rawCat:px.expenseCategory||px.category||"",payee:px.payee||"",concept:px.concept||px.description||px.reason||"Gasto de caja de turno",amount:amt,paymentMethod:px.paymentMethod||px.payment_method||"Efectivo (Caja Chica)",registeredBy:px.registeredBy||sh.cashierName||sh.closedBy||"Cajero",registeredById:px.registeredById||sh.cashierId||sh.userId||"",userId:sh.userId||sh.cashierId||"",cashierId:sh.cashierId||sh.userId||"",cashierName:sh.cashierName||"",notes:"Gasto operativo de turno ("+(sh.shiftType||"Turno")+")"})})});let ccArr=Array.isArray(cashClosings)?cashClosings:null;if(!ccArr&&typeof localStorage<"u")try{const rawCc=localStorage.getItem("bistro_cash_closings");if(rawCc){const pCc=JSON.parse(rawCc);Array.isArray(pCc)&&(ccArr=pCc)}}catch{}(ccArr||[]).forEach((cc,cIdx)=>{if(!cc||cc.deletedFromDailyLog||cc.isCancelled||cc.status==="cancelled")return;if(window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__&&window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__(cc))return;const ccDate=toLocalDate(cc.date||cc.createdAt);const ccBr=cc.branchId||cc.branch_id||"branch-main";const ccSid=String(cc.shiftId||cc.shift_id||"").trim()||(shifts.find(sh=>sh&&sh.id&&toLocalDate(sh.date||sh.openedAt)===ccDate&&String(sh.branchId||sh.branch_id||"branch-main")===String(ccBr)&&(!cc.responsible||norm(sh.cashierName)===norm(cc.responsible)))?.id||"");const ccList=Array.isArray(cc.pettyCashExpenses)?cc.pettyCashExpenses:[];if(ccList.length>0){ccList.forEach((px,idx)=>{if(!px)return;const amt=+(Number(px.amount)||0).toFixed(2);if(!Number.isFinite(amt)||amt<=0)return;if(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px)){if(ccSid)shiftExtSum[String(ccSid)]=+((shiftExtSum[String(ccSid)]||0)+amt).toFixed(2);return}pushSynth({id:String(px.expenseId||px.id||("cc-petty-"+String(cc.id||cIdx)+"-"+idx)),altId:"cc-petty-"+String(cc.id||cIdx)+"-"+idx,date:px.date||ccDate,time:px.time||cc.time||"",createdAt:px.createdAt||cc.createdAt,branchId:px.branchId||ccBr,branchName:cc.branchName||"",shiftId:ccSid,shiftName:cc.shift||"Arqueo",rawCat:px.expenseCategory||px.category||"",payee:px.payee||"",concept:px.concept||px.description||px.reason||"Gasto de caja chica (Arqueo)",amount:amt,paymentMethod:px.paymentMethod||"Efectivo (Caja Chica)",registeredBy:px.registeredBy||cc.responsible||"Cajero",cashierName:cc.responsible||"",notes:"Gasto de caja chica registrado en Arqueo"})})}else{const scalarCc=+(Number(cc.totalRealExpenses??cc.totalPettyExpenses??0)||0).toFixed(2);const alreadySh=ccSid?(shiftCapturedSum[String(ccSid)]||0):0;const alreadyExt=ccSid?(shiftExtSum[String(ccSid)]||0):0;const remain=+(scalarCc-alreadySh-alreadyExt).toFixed(2);if(remain>0.01){pushSynth({id:"cc-petty-sum-"+String(cc.id||cIdx),date:ccDate,time:cc.time||"",createdAt:cc.createdAt,branchId:ccBr,branchName:cc.branchName||"",shiftId:ccSid,shiftName:cc.shift||"Arqueo",rawCat:"Caja Chica (Arqueo)",concept:"Gastos de caja chica (Arqueo)",amount:remain,paymentMethod:"Efectivo (Caja Chica)",registeredBy:cc.responsible||"Cajero",cashierName:cc.responsible||"",notes:"Total de gastos en caja chica reportado en Arqueo"})}}});let ipvArr=Array.isArray(ipvSheets)?ipvSheets:null;if(!ipvArr&&typeof localStorage<"u")try{const rawIpv=localStorage.getItem("bistro_ipv_sheets");if(rawIpv){const pIpv=JSON.parse(rawIpv);Array.isArray(pIpv)&&(ipvArr=pIpv)}}catch{}(ipvArr||[]).forEach((shIpv,iIdx)=>{if(!shIpv||shIpv.deletedFromDailyLog)return;const iList=Array.isArray(shIpv.pettyCashExpenses)?shIpv.pettyCashExpenses:[];if(iList.length===0)return;const iDate=toLocalDate(shIpv.date||shIpv.sheetDate||shIpv.createdAt);const iBr=shIpv.branchId||shIpv.branch_id||"branch-main";const iSid=String(shIpv.shiftId||shIpv.shift_id||"").trim();iList.forEach((px,idx)=>{if(!px)return;const amt=+(Number(px.amount)||0).toFixed(2);if(!Number.isFinite(amt)||amt<=0)return;if(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(px))return;pushSynth({id:String(px.expenseId||px.id||("ipv-petty-"+String(shIpv.id||iIdx)+"-"+idx)),altId:"ipv-petty-"+String(shIpv.id||iIdx)+"-"+idx,date:px.date||iDate,time:px.time||"",createdAt:px.createdAt||shIpv.createdAt,branchId:px.branchId||iBr,branchName:shIpv.branchName||"",shiftId:iSid,shiftName:shIpv.shift||"IPV",rawCat:px.expenseCategory||px.category||"",concept:px.concept||px.description||px.reason||"Gasto de caja chica (IPV)",amount:amt,paymentMethod:px.paymentMethod||"Efectivo (Caja Chica)",registeredBy:px.registeredBy||shIpv.responsibleUser||"Cajero",cashierName:shIpv.responsibleUser||"",notes:"Gasto de caja chica registrado en IPV"})})});shifts.forEach(sh=>{if(!sh||!sh.id)return;const shId=String(sh.id);const shScalar=+(Number(sh.realExpensesTotal??sh.pettyExpensesTotal??0)||0).toFixed(2);if(shScalar<=0)return;const captured=shiftCapturedSum[shId]||0;const ext=shiftExtSum[shId]||0;const diff=+(shScalar-captured-ext).toFixed(2);if(diff>0.01){const shDate=toLocalDate(sh.date||sh.closedAt||sh.openedAt);pushSynth({id:"exp-sh-total-"+shId,date:shDate,time:"",createdAt:sh.closedAt||sh.openedAt,branchId:sh.branchId||sh.branch_id||"branch-main",branchName:sh.branchName||"",shiftId:shId,shiftName:sh.shiftType||"Turno",rawCat:"Caja Chica",concept:"Gastos de caja chica del turno ("+(sh.shiftType||"Turno")+")",amount:diff,paymentMethod:"Efectivo (Caja Chica)",registeredBy:sh.cashierName||sh.closedBy||"Cajero",registeredById:sh.cashierId||sh.userId||"",userId:sh.userId||sh.cashierId||"",cashierId:sh.cashierId||sh.userId||"",cashierName:sh.cashierName||"",notes:"Saldo de gastos en caja chica registrado en cierre de turno"})}});return out}"""

    src = src[:i1] + new_merge_block + src[i2:]

    # -------------------------------------------------------------------------
    # PATCH 2: Pass `r` (cashClosings) to __BISTRO_MERGE_SHIFT_EXPENSES__ in Dashboard
    # and `Lt, Dt` in App.tsx
    # -------------------------------------------------------------------------
    old_dash_merge = '_allExp=S.useMemo(()=>window.__BISTRO_MERGE_SHIFT_EXPENSES__?window.__BISTRO_MERGE_SHIFT_EXPENSES__(l,v):(l||[]),[l,v,Ae]),'
    assert_once(src, old_dash_merge, "old_dash_merge")

    new_dash_merge = '_allExp=S.useMemo(()=>window.__BISTRO_MERGE_SHIFT_EXPENSES__?window.__BISTRO_MERGE_SHIFT_EXPENSES__(l,v,r):(l||[]),[l,v,r,Ae]),'
    src = src.replace(old_dash_merge, new_dash_merge, 1)

    old_app_merge = 'const Ja=S.useMemo(()=>Xv(ta,it,window.__BISTRO_MERGE_SHIFT_EXPENSES__?window.__BISTRO_MERGE_SHIFT_EXPENSES__(Ot,Jt):Ot,C,Oe,We,Vt,ze),[ta,it,Ot,Jt,C,Oe,We,Vt,ze])'
    assert_once(src, old_app_merge, "old_app_merge")

    new_app_merge = 'const Ja=S.useMemo(()=>Xv(ta,it,window.__BISTRO_MERGE_SHIFT_EXPENSES__?window.__BISTRO_MERGE_SHIFT_EXPENSES__(Ot,Jt,Lt,Dt):Ot,C,Oe,We,Vt,ze),[ta,it,Ot,Jt,Lt,Dt,C,Oe,We,Vt,ze])'
    src = src.replace(old_app_merge, new_app_merge, 1)

    # -------------------------------------------------------------------------
    # PATCH 3: Classify shift petty cash expenses properly under `ae.pettyCash`
    # ("Caja Chica:") on the Dashboard Panel instead of `cashGeneral`
    # -------------------------------------------------------------------------
    old_petty_cls = 'const Le=me(nn.paymentMethod||nn.payment_method||"");Le.includes("caja chica")||Le.includes("chica")||Le.includes("petty")?Bt+=Fe:Le.includes("transfer")||Le.includes("enzona")||Le.includes("zelle")||Le.includes("qr")||Le.includes("banca")?$a+=Fe:Le.includes("tarjeta")||Le.includes("card")||Le.includes("visa")||Le.includes("master")?sa+=Fe:Le.includes("credito")||Le.includes("proveedor")||Le.includes("fiado")?Er+=Fe:!Le||Le.includes("efectivo")||Le.includes("cash")||Le.includes("contado")||Le==="cup"||Le==="usd"||Le==="mlc"||Le==="eur"||Le.startsWith("cup ")||Le.startsWith("usd ")?_t+=Fe:Qa+=Fe'
    assert_once(src, old_petty_cls, "old_petty_cls")

    new_petty_cls = 'const Le=me(nn.paymentMethod||nn.payment_method||""),_isNonCashMethod=Le.includes("transfer")||Le.includes("enzona")||Le.includes("zelle")||Le.includes("qr")||Le.includes("banca")||Le.includes("tarjeta")||Le.includes("card")||Le.includes("visa")||Le.includes("master")||Le.includes("credito")||Le.includes("proveedor")||Le.includes("fiado"),_isShiftPetty=Boolean((window.__BISTRO_IS_SHIFT_OPEX_EXPENSE__&&window.__BISTRO_IS_SHIFT_OPEX_EXPENSE__(nn))||nn.shiftId||nn.shift_id||me(nn.category||"").includes("caja chica"));(Le.includes("caja chica")||Le.includes("chica")||Le.includes("petty")||(_isShiftPetty&&!_isNonCashMethod))?Bt+=Fe:Le.includes("transfer")||Le.includes("enzona")||Le.includes("zelle")||Le.includes("qr")||Le.includes("banca")?$a+=Fe:Le.includes("tarjeta")||Le.includes("card")||Le.includes("visa")||Le.includes("master")?sa+=Fe:Le.includes("credito")||Le.includes("proveedor")||Le.includes("fiado")?Er+=Fe:!Le||Le.includes("efectivo")||Le.includes("cash")||Le.includes("contado")||Le==="cup"||Le==="usd"||Le==="mlc"||Le==="eur"||Le.startsWith("cup ")||Le.startsWith("usd ")?_t+=Fe:Qa+=Fe'
    src = src.replace(old_petty_cls, new_petty_cls, 1)

    with open(BUNDLE_PATH, "w", encoding="utf-8") as f:
        f.write(src)

    print("SUCCESS: Applied all 3 Panel shift petty cash expense patches to", BUNDLE_PATH)


if __name__ == "__main__":
    main()
