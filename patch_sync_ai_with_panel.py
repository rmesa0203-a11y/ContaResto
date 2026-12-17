#!/usr/bin/env python3
"""
Surgical patch for BistroConta / ContaResto POS bundle (assets/index-DCC2oYkl.js):
Aligns Asesor IA ('y6e') 100% with the Panel ('Ske') live financial engine & active period/branch:
  1. Adds window.__BISTRO_COMPUTE_LIVE_FINANCIALS__ using the EXACT same formula as Panel's `Me`
     (Ventas Netas, tickets activos, CMV / Food Cost %, Roturas & Mermas %, Costo Mercancía %,
      Costo Laboral %, OpEx & Nómina, Prime Cost %, Utilidad Neta Real & Margen Neto %).
     Defaults to 'Todo el Período' (all branches, all months combined — matching Panel default)
     and automatically mirrors the Panel's active period/branch filter whenever changed on Panel.
  2. Preserves `ticketsCount` and `opexAndLabor` inside Wi(t) so y6e has all Panel KPIs cleanly.
  3. Syncs Panel (`Ske`) active filter state (period, branch, start/end dates, labels) to
     window.__BISTRO_DASH_FILTER_STATE__ so Asesor IA matches whatever filter the user chose.
  4. Computes `_aiLivePnL` in App.tsx (live memoized from sales, expenses, waste, employees,
     recipes, inventory, presentations, workShifts, cashClosings, settings, pnlData, and active
     Panel filter) and passes it to `y6e` as `currentPnL`, leaving `Ea` untouched for Breakeven/Waste.
  5. Updates `y6e` welcome message, header badge, quick prompt, and AI context payload (`Qt`)
     so every single metric matches the Panel to the cent and updates live on any new sale/sync.
"""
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
# 1. Preserve ticketsCount & opexAndLabor in Wi(t)
# ---------------------------------------------------------------------------
old_wi_end = 'depreciation:t.depreciation||0,taxes:t.taxes||0,netProfit:t.netProfit||0,netMarginPct:t.netMarginPct||0}}'
new_wi_end = (
    'depreciation:t.depreciation||0,taxes:t.taxes||0,netProfit:t.netProfit||0,netMarginPct:t.netMarginPct||0,'
    'ticketsCount:Number(t.ticketsCount||0),'
    'opexAndLabor:t.opexAndLabor!==void 0?Number(t.opexAndLabor):+(Number(t.totalLaborCost||0)+Number(t.totalOpex||0)).toFixed(2)}}'
)
code = replace_exact(code, old_wi_end, new_wi_end, "Wi(t) extra Panel KPI fields")

# ---------------------------------------------------------------------------
# 2. Add window.__BISTRO_COMPUTE_LIVE_FINANCIALS__ right alongside our helpers
# ---------------------------------------------------------------------------
live_fin_helper = (
    'if(typeof window<"u"&&!window.__BISTRO_COMPUTE_LIVE_FINANCIALS__){'
    'window.__BISTRO_COMPUTE_LIVE_FINANCIALS__=function(_opts){'
    'const _o=_opts&&typeof _opts=="object"?_opts:{};'
    'const _f=(_o.filter&&typeof _o.filter=="object")?_o.filter:(window.__BISTRO_DASH_FILTER_STATE__||{period:"all",branchId:"all",filterStart:null,filterEnd:null,periodLabel:"Todo el Período",branchLabel:"Todas las Sucursales",isFiltered:!1});'
    'const _period=String(_f.period||"all");'
    'const _br=String(_f.branchId||"all");'
    'const _start=_f.filterStart||null;'
    'const _end=_f.filterEnd||null;'
    'const _pLabel=String(_f.periodLabel||"Todo el Período");'
    'const _bLabel=String(_f.branchLabel||"Todas las Sucursales");'
    'const _scopeLabel=_br!=="all"?`${_bLabel} · ${_pLabel}`:_pLabel;'
    'const _isFiltered=_br!=="all"||_period!=="all"||!!_start||!!_end;'
    'const _sales=Array.isArray(_o.sales)?_o.sales:[];'
    'const _rawExp=Array.isArray(_o.expenses)?_o.expenses:[];'
    'const _shifts=Array.isArray(_o.workShifts)?_o.workShifts:[];'
    'const _closings=Array.isArray(_o.cashClosings)?_o.cashClosings:[];'
    'const _waste=Array.isArray(_o.wasteLogs)?_o.wasteLogs:[];'
    'const _emps=Array.isArray(_o.employees)?_o.employees:[];'
    'const _recipes=Array.isArray(_o.recipes)?_o.recipes:[];'
    'const _inv=Array.isArray(_o.inventory)?_o.inventory:[];'
    'const _pnlSeries=Array.isArray(_o.pnlSeries)?_o.pnlSeries:[];'
    'const _rawPres=Array.isArray(_o.presentations)&&_o.presentations.length>0?_o.presentations:(Array.isArray(_o.settings?.productPresentations)&&_o.settings.productPresentations.length>0?_o.settings.productPresentations:[]);'
    'const _pres=window.__BISTRO_GET_PRES_LIST__?window.__BISTRO_GET_PRES_LIST__(_rawPres):_rawPres;'
    'const _allExp=window.__BISTRO_MERGE_SHIFT_EXPENSES__?window.__BISTRO_MERGE_SHIFT_EXPENSES__(_rawExp,_shifts,_closings):_rawExp;'
    'const _matchRow=(_row,_dateField)=>{'
    'if(!_row)return!1;'
    'if(_br!=="all"&&(_row.branchId||_row.branch_id||"branch-main")!==_br)return!1;'
    'if(_start||_end){'
    'const _rawD=_dateField?_row[_dateField]:(_row.date||_row.issueDate);'
    'const _ds=_rawD&&window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__(_rawD):(_rawD?String(_rawD).slice(0,10):"");'
    'if(!_ds||(_start&&_ds<_start)||(_end&&_ds>_end))return!1;'
    '}'
    'return!0;'
    '};'
    'const _isCan=_s=>window.__BISTRO_IS_SALE_CANCELLED__?window.__BISTRO_IS_SALE_CANCELLED__(_s):(!_s||_s.isCancelled||_s.status==="cancelled"||_s.status==="anulada");'
    'const _fSales=_sales.filter(_s=>_matchRow(_s,"date")&&!_isCan(_s));'
    'const _fExp=_allExp.filter(_e=>_e&&!_e.isCancelled&&_matchRow(_e,"date"));'
    'const _fWaste=_waste.filter(_w=>_w&&!_w.isCancelled&&_matchRow(_w,"date"));'
    'const _fEmps=_emps.filter(_em=>_em&&(_br==="all"||(_em.branchId||_em.assignedBranchId||"branch-main")===_br));'
    'let _rev=0,_cogs=0;'
    '_fSales.forEach(_st=>{'
    '_rev+=window.__BISTRO_NET_SALE_REV__?window.__BISTRO_NET_SALE_REV__(_st):Number(_st.subtotal||_st.totalAmount||_st.amountCUP||0);'
    '_cogs+=window.__BISTRO_RESOLVE_SALE_COGS__?window.__BISTRO_RESOLVE_SALE_COGS__(_st,_recipes,_inv,_pres):Number(_st.totalCostCUP||0);'
    '});'
    'let _expCogs=0,_opexOnly=0,_expLabor=0;'
    '_fExp.forEach(_st=>{'
    'if(window.__BISTRO_IS_EXTRACTION_MOVEMENT__&&window.__BISTRO_IS_EXTRACTION_MOVEMENT__(_st))return;'
    'const _amt=Number(_st.amount||_st.amountCUP||0),_cat=String(_st.category||"");'
    'const _isShOpex=!!(window.__BISTRO_IS_SHIFT_OPEX_EXPENSE__&&window.__BISTRO_IS_SHIFT_OPEX_EXPENSE__(_st));'
    '(window.__BISTRO_IS_LABOR_CATEGORY__?window.__BISTRO_IS_LABOR_CATEGORY__(_cat):_cat==="Salarios & Nóminas")?_expLabor+=_amt:'
    '(!_isShOpex&&(window.__BISTRO_IS_COGS_CATEGORY__?window.__BISTRO_IS_COGS_CATEGORY__(_cat):_cat.toLowerCase().includes("cogs")))?_expCogs+=_amt:_opexOnly+=_amt;'
    '});'
    'const _wasteTotal=_fWaste.reduce((_acc,_w)=>_acc+(window.__BISTRO_WASTE_ROW_COST__?window.__BISTRO_WASTE_ROW_COST__(_w):0),0);'
    'const _empSlice=(_period==="month"||_period==="all")?_fEmps:[];'
    'const _empPay=window.__BISTRO_COMPUTE_EMP_PAYROLL__?window.__BISTRO_COMPUTE_EMP_PAYROLL__(_empSlice):0;'
    'const _taxMult=1+(window.__BISTRO_GET_PAYROLL_TAX_PCT__?window.__BISTRO_GET_PAYROLL_TAX_PCT__():0)/100;'
    'const _baseLabor=_expLabor>0?_expLabor:_empPay;'
    'const _laborWithTax=+(_baseLabor*_taxMult).toFixed(2);'
    'const _aggPnl=(()=>{if(_pnlSeries.length===0)return null;const _sum={totalRevenue:0,totalCOGS:0,totalWasteCost:0,totalLaborCost:0,totalOpex:0,taxes:0,depreciation:0,coffeeCost:0,dairyCost:0,rent:0};_pnlSeries.forEach(_p=>{if(!_p)return;Object.keys(_sum).forEach(_k=>{_sum[_k]+=Number(_p[_k]||0)})});return _sum})();'
    'const _finalRev=(_isFiltered||_rev>0)?_rev:Number(_aggPnl?.totalRevenue||0);'
    'const _finalCogs=_isFiltered?(_cogs>0?_cogs:_expCogs):(_cogs>0?_cogs:(_expCogs>0?_expCogs:Number(_aggPnl?.totalCOGS||0)));'
    'const _finalWaste=(_isFiltered||_wasteTotal>0)?_wasteTotal:Number(_aggPnl?.totalWasteCost||0);'
    'const _merchCost=_finalCogs+_finalWaste;'
    'const _finalLabor=_laborWithTax>0?_laborWithTax:(!_isFiltered&&_opexOnly===0?Number(_aggPnl?.totalLaborCost||0):0);'
    'const _finalOpex=_opexOnly>0?_opexOnly:(!_isFiltered&&_finalLabor===0?Number(_aggPnl?.totalOpex||0)+Number(_aggPnl?.taxes||0)+Number(_aggPnl?.depreciation||0):0);'
    'const _opexAndLabor=_finalLabor+_finalOpex;'
    'const _grossMargin=_finalRev-_merchCost;'
    'const _netProfit=_grossMargin-_opexAndLabor;'
    'const _cogsPct=_finalRev>0?_finalCogs/_finalRev*100:0;'
    'const _wastePct=_finalRev>0?_finalWaste/_finalRev*100:0;'
    'const _merchPct=_finalRev>0?_merchCost/_finalRev*100:0;'
    'const _laborPct=_finalRev>0?_finalLabor/_finalRev*100:0;'
    'const _primeCost=_merchCost+_finalLabor;'
    'const _primePct=_finalRev>0?_primeCost/_finalRev*100:0;'
    'const _grossPct=_finalRev>0?_grossMargin/_finalRev*100:0;'
    'const _netPct=_finalRev>0?_netProfit/_finalRev*100:0;'
    'return Wi({'
    'month:_scopeLabel,'
    'ticketsCount:_fSales.length,'
    'totalRevenue:+_finalRev.toFixed(2),'
    'totalCOGS:+_finalCogs.toFixed(2),'
    'totalWasteCost:+_finalWaste.toFixed(2),'
    'wastePct:+_wastePct.toFixed(2),'
    'totalMerchandiseCost:+_merchCost.toFixed(2),'
    'merchandisePct:+_merchPct.toFixed(1),'
    'grossMargin:+_grossMargin.toFixed(2),'
    'grossMarginPct:+_grossPct.toFixed(1),'
    'foodCostPct:+_cogsPct.toFixed(1),'
    'totalLaborCost:+_finalLabor.toFixed(2),'
    'laborCostPct:+_laborPct.toFixed(1),'
    'primeCost:+_primeCost.toFixed(2),'
    'primeCostPct:+_primePct.toFixed(1),'
    'totalOpex:+_finalOpex.toFixed(2),'
    'opexAndLabor:+_opexAndLabor.toFixed(2),'
    'ebitda:+_netProfit.toFixed(2),'
    'ebitdaMarginPct:+_netPct.toFixed(1),'
    'netProfit:+_netProfit.toFixed(2),'
    'netMarginPct:+_netPct.toFixed(1),'
    'coffeeCost:Number(_aggPnl?.coffeeCost||0),'
    'dairyCost:Number(_aggPnl?.dairyCost||0),'
    'rent:Number(_aggPnl?.rent||0)'
    '});'
    '};'
    '}'
)

anchor_helper = 'if(typeof window<"u"&&!window.__BISTRO_EXTRACT_YYYY_MM__){'
code = replace_exact(code, anchor_helper, live_fin_helper + anchor_helper, "Install __BISTRO_COMPUTE_LIVE_FINANCIALS__")

# ---------------------------------------------------------------------------
# 3. Sync Panel (Ske) active filter state to window.__BISTRO_DASH_FILTER_STATE__
# ---------------------------------------------------------------------------
old_ske = 'ce=M!=="all"||O!=="all"||_cf!=="all",ge=S.useMemo(()=>M==="all"?"Todas las Sucursales":I.find(me=>me?.id===M)?.name||M,[M,I]),[Ae,J]=S.useState(0);'
new_ske = (
    'ce=M!=="all"||O!=="all"||_cf!=="all",'
    'ge=S.useMemo(()=>M==="all"?"Todas las Sucursales":I.find(me=>me?.id===M)?.name||M,[M,I]),'
    '[Ae,J]=S.useState(0);'
    'S.useEffect(()=>{try{window.__BISTRO_DASH_FILTER_STATE__={period:O,branchId:M,filterStart:se||null,filterEnd:z||null,periodLabel:Z||"Todo el Período",branchLabel:ge||"Todas las Sucursales",isFiltered:ce};window.dispatchEvent(new CustomEvent("bistro_dashboard_filter_changed"))}catch{}},[O,M,se,z,Z,ge,ce]);'
)
code = replace_exact(code, old_ske, new_ske, "Ske sync dashboard filter state")

# ---------------------------------------------------------------------------
# 4. Compute live _aiLivePnL in App.tsx and pass it to y6e
# ---------------------------------------------------------------------------
old_ea_app = 'Ea=S.useMemo(()=>Wi(window.__BISTRO_PICK_ACTIVE_PNL__?window.__BISTRO_PICK_ACTIVE_PNL__(Ja):(Ja&&Ja.length>0?Ja[Ja.length-1]||Ja[0]:null)),[Ja]),'
new_ea_app = (
    'Ea=S.useMemo(()=>Wi(window.__BISTRO_PICK_ACTIVE_PNL__?window.__BISTRO_PICK_ACTIVE_PNL__(Ja):(Ja&&Ja.length>0?Ja[Ja.length-1]||Ja[0]:null)),[Ja]),'
    '_aiLivePnL=S.useMemo(()=>window.__BISTRO_COMPUTE_LIVE_FINANCIALS__?window.__BISTRO_COMPUTE_LIVE_FINANCIALS__({pnlSeries:Ja,sales:it,expenses:Ot,workShifts:Jt,cashClosings:Lt,wasteLogs:ze,employees:C,recipes:Vt,inventory:We,presentations:ma,settings:f}):Ea,[Ja,it,Ot,Jt,Lt,ze,C,Vt,We,ma,f,Ea,r]),'
)
code = replace_exact(code, old_ea_app, new_ea_app, "App.tsx _aiLivePnL memo")

old_y6e_render = 'r==="ai-advisor"&&e.jsxDEV(y6e,{currentPnL:Ea,'
new_y6e_render = 'r==="ai-advisor"&&e.jsxDEV(y6e,{currentPnL:_aiLivePnL,'
code = replace_exact(code, old_y6e_render, new_y6e_render, "App.tsx pass _aiLivePnL to y6e")

# ---------------------------------------------------------------------------
# 5. Update y6e welcome message, header badge, quick prompt, and Qt context
# ---------------------------------------------------------------------------
old_y6e_welcome = (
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
)

new_y6e_welcome = (
    '_liveWelcomeText=S.useMemo(()=>`### ☕ ¡Hola! Soy tu Asesor Financiero & Auditor Gastronómico con IA.\n\n'
    'He analizado en tiempo real las finanzas de tu cafetería/restaurante para **${y.month}**:\n'
    '- **Ventas Totales:** \\`${kt(y.totalRevenue,r)}\\`${y.ticketsCount>0?` (${y.ticketsCount} tickets)`:""}\n'
    '- **Costo Mercancía / Food Cost:** \\`${Fn(y.merchandisePct,1)}\\` (CMV \\`${Fn(y.foodCostPct,1)}\\` · Roturas \\`${Fn(y.wastePct,1)}\\` · Target: 28% - 32%)\n'
    '- **OpEx & Nómina:** \\`${kt(y.opexAndLabor,r)}\\` (Costo Laboral: \\`${Fn(y.laborCostPct,1)}\\`)\n'
    '- **Prime Cost:** \\`${Fn(y.primeCostPct,1)}\\` (Benchmark seguro: < 60%)\n'
    '- **Utilidad Neta (Real):** \\`${kt(y.netProfit,r)}\\` (\\`${Fn(y.netMarginPct,1)}\\`)\n\n'
    '📎 **Lector de Documentos & Conciliación POS:** Carga tu **CSV exportado desde Excel** o un **PDF de resumen de ventas**. '
    'La app comparará automáticamente **nombres y precios unitarios contra el stock de la sucursal elegida**, '
    'te mostrará sugerencias con sus precios reales y te permitirá corregir cualquier diferencia antes de registrar la venta POS.`,'
    '[y.month,y.ticketsCount,y.merchandisePct,y.foodCostPct,y.wastePct,y.opexAndLabor,y.laborCostPct,y.primeCostPct,y.totalRevenue,y.netProfit,y.netMarginPct,r?.code,r?.symbol,r?.position]),'
)
code = replace_exact(code, old_y6e_welcome, new_y6e_welcome, "y6e Panel-aligned welcome message")

old_qt = 'Qt={month:y.month,totalRevenue:y.totalRevenue,foodCostPct:y.foodCostPct,laborCostPct:y.laborCostPct,primeCostPct:y.primeCostPct,netProfit:y.netProfit,netMarginPct:y.netMarginPct,ebitda:y.ebitda,'
new_qt = 'Qt={month:y.month,ticketsCount:y.ticketsCount,totalRevenue:y.totalRevenue,merchandisePct:y.merchandisePct,foodCostPct:y.foodCostPct,wastePct:y.wastePct,totalWasteCost:y.totalWasteCost,laborCostPct:y.laborCostPct,totalLaborCost:y.totalLaborCost,totalOpex:y.totalOpex,opexAndLabor:y.opexAndLabor,primeCostPct:y.primeCostPct,netProfit:y.netProfit,netMarginPct:y.netMarginPct,ebitda:y.ebitda,'
code = replace_exact(code, old_qt, new_qt, "y6e Qt context payload")

old_badge = 'children:[y.month," (FC: ",Fn(y.foodCostPct,1)," | Prime:"," ",Fn(y.primeCostPct,1),")"]'
new_badge = 'children:[y.month," (CM: ",Fn(y.merchandisePct,1)," | Prime:"," ",Fn(y.primeCostPct,1),")"]'
code = replace_exact(code, old_badge, new_badge, "y6e header badge")

old_qprompt = 'prompt:y.foodCostPct>0?`Mi Food Cost actual está en ${Fn(y.foodCostPct,1)} (mes ${y.month}).'
new_qprompt = 'prompt:(y.merchandisePct||y.foodCostPct)>0?`Mi Costo de Mercancía actual está en ${Fn(y.merchandisePct||y.foodCostPct,1)} (CMV ${Fn(y.foodCostPct,1)}, Roturas ${Fn(y.wastePct,1)}, período: ${y.month}).'
code = replace_exact(code, old_qprompt, new_qprompt, "y6e quick prompt merchandisePct")

BUNDLE.write_text(code, encoding="utf-8")
print(f"PATCH_OK: {orig_len} -> {len(code)} bytes (+{len(code) - orig_len})")
