#!/usr/bin/env python3
"""
Surgical patch for BistroConta / ContaResto POS bundle (assets/index-DCC2oYkl.js):
Fixes Shift Audit ('Auditoría de Turnos' / ShiftReviewView) sales tickets omitting sold articles:
  1. Updates `filterTicketItems(sale)` so it NEVER drops/hides sold articles that are not matched
     by `invIndex.isInActiveInventory(it)` (recipes, presentations, combos, renamed or historical
     items). Also resolves items from `sale.itemsList`, `sale.items`, and falls back to parsing
     `sale.itemsSummary` / `sale.items_summary` so 100% of sold articles are always displayed.
  2. Fixes line-item subtotal fallback (`it.subtotal ?? it.total ?? (unitPrice * quantity)`) using
     `unitPrice` in addition to `price`, and wraps long item names cleanly instead of truncating.
  3. Fixes ticket title (`sale.saleNumber || sale.ticketNumber || sale.folio || "Venta"`) on both
     active and cancelled tickets, and updates the subtitle count to show real sold articles/units.
  4. Fixes swapped `(recipes, inventory)` arguments in `__BISTRO_RESOLVE_SALE_COGS__` on ticket rows.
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
# 1. Replace filterTicketItems in reconcileShift so 100% of sold articles show
# ---------------------------------------------------------------------------
old_filter = '''  const filterTicketItems=(sale)=>{
    const items=Array.isArray(sale?.itemsList)?sale.itemsList:[];
    const validItems=[];
    let omittedCount=0;
    items.forEach(it=>{
      if(invIndex.isInActiveInventory(it))validItems.push(it);
      else omittedCount++;
    });
    return {validItems,omittedCount,totalItems:items.length};
  };'''

new_filter = '''  const filterTicketItems=(sale)=>{
    const rawList=Array.isArray(sale?.itemsList)&&sale.itemsList.length>0
      ?sale.itemsList
      :(Array.isArray(sale?.items)&&sale.items.length>0?sale.items:[]);
    let normalized=[];
    if(rawList.length>0){
      normalized=rawList.filter(Boolean).map(it=>{
        const qty=_num(it.quantity??it.qty??1)||1;
        const unitPrice=_num(it.unitPrice??it.price??it.sellingPrice??it.unit_price??0);
        const subRaw=it.subtotal??it.total??it.lineTotal;
        const subtotal=subRaw!==undefined&&subRaw!==null&&subRaw!==""?_num(subRaw):_round2(unitPrice*qty);
        const name=String(it.name||it.productName||it.product_name||it.title||"Artículo").trim()||"Artículo";
        return {...it,quantity:qty,name,unitPrice,price:unitPrice,subtotal};
      });
    }else{
      const summaryStr=String(sale?.itemsSummary||sale?.items_summary||"").trim();
      if(summaryStr&&!/^comanda cancelada$/i.test(summaryStr)){
        const parts=summaryStr.split(/\\s*\\+\\s*/).map(s=>s.trim()).filter(Boolean);
        normalized=parts.map(seg=>{
          const m=seg.match(/^(\\d+(?:[.,]\\d+)?)\\s*[xX×]\\s*(.+)$/);
          const qty=m?(_num(String(m[1]).replace(",","."))||1):1;
          const name=(m?m[2]:seg).trim()||"Artículo";
          return {name,quantity:qty,unitPrice:0,price:0,subtotal:0,_fromSummary:true};
        });
      }
    }
    const totalUnits=_round2(normalized.reduce((acc,it)=>acc+_num(it.quantity||0),0));
    return {validItems:normalized,allItems:normalized,omittedCount:0,totalItems:normalized.length,totalUnits};
  };'''

code = replace_exact(code, old_filter, new_filter, "ShiftAudit filterTicketItems")

# ---------------------------------------------------------------------------
# 2. Update ShiftReviewView active ticket rendering & cancelled ticket title
# ---------------------------------------------------------------------------
old_ticket_render = '''                    const saleCogs=(typeof window!=="undefined"&&typeof window.__BISTRO_RESOLVE_SALE_COGS__==="function")
                      ?_num(window.__BISTRO_RESOLVE_SALE_COGS__(sale,resolvedInventory,recProp,resolvedPresentations))
                      :_num(sale.totalCostCUP??sale.cost??0);
                    const saleProfit=_round2(saleAmt-saleCogs);
                    const itemCheck=selectedRecon.filterTicketItems(sale);
                    return el("div",{key:sale.id,className:"bg-white dark:bg-slate-900"},
                      el("button",{
                        type:"button",
                        style:touchStyle,
                        onClick:()=>setExpandedTicketId(isOpenRow?null:sale.id),
                        className:"w-full px-3.5 py-2.5 flex items-center justify-between gap-2 hover:bg-slate-50 dark:hover:bg-slate-800/40 text-left transition"
                      },
                        el("div",{className:"min-w-0"},
                          el("div",{className:"flex items-center gap-2"},
                            el("span",{className:"text-xs font-bold text-slate-900 dark:text-white"},sale.ticketNumber||sale.folio||"Venta"),
                            el("span",{className:"px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[10px] font-semibold text-slate-600 dark:text-slate-300"},sale.paymentMethod||"Efectivo")
                          ),
                          el("div",{className:"text-[11px] text-slate-400"},`${sale.time||_fmtTime(sale.timestamp)} · ${itemCheck.validItems.length} prod. en inventario`)
                        ),
                        el("div",{className:"flex items-center gap-3 shrink-0"},
                          el("div",{className:"text-right"},
                            el("div",{className:"text-xs font-bold text-slate-900 dark:text-white"},kt(saleAmt,b)),
                            el("div",{className:"text-[10px] text-emerald-600 dark:text-emerald-400"},`Util: ${kt(saleProfit,b)}`)
                          ),
                          isOpenRow?el(j0,{className:"w-4 h-4 text-slate-400"}):el(vp,{className:"w-4 h-4 text-slate-400"})
                        )
                      ),
                      isOpenRow&&el("div",{className:"px-3.5 pb-3 pt-1 bg-slate-50/70 dark:bg-slate-800/30 border-t border-slate-100 dark:border-slate-800 space-y-1.5"},
                        itemCheck.validItems.length>0
                          ?itemCheck.validItems.map((it,idx)=>el("div",{key:idx,className:"flex items-center justify-between text-xs py-1 border-b border-slate-200/50 dark:border-slate-700/50"},
                            el("div",{className:"flex items-center gap-2 min-w-0"},
                              el("span",{className:"font-bold text-emerald-600 dark:text-emerald-400"},`${it.quantity}x`),
                              el("span",{className:"text-slate-800 dark:text-slate-200 truncate"},it.name)
                            ),
                            el("span",{className:"font-semibold text-slate-700 dark:text-slate-300 shrink-0"},kt(_num(it.subtotal??(_num(it.price)*_num(it.quantity))),b))
                          ))
                          :el("div",{className:"text-xs text-slate-400 py-1"},"Sin artículos activos en inventario en este ticket."),
                        itemCheck.omittedCount>0&&el("div",{className:"text-[11px] text-amber-600 dark:text-amber-400 pt-1"},
                          `${itemCheck.omittedCount} artículo(s) histórico(s) ya no existen en el inventario activo (omitidos del desglose).`
                        )
                      )
                    );'''

new_ticket_render = '''                    const saleCogs=(typeof window!=="undefined"&&typeof window.__BISTRO_RESOLVE_SALE_COGS__==="function")
                      ?_num(window.__BISTRO_RESOLVE_SALE_COGS__(sale,recProp,resolvedInventory,resolvedPresentations))
                      :_num(sale.totalCostCUP??sale.cost??0);
                    const saleProfit=_round2(saleAmt-saleCogs);
                    const itemCheck=selectedRecon.filterTicketItems(sale);
                    const ticketLabel=sale.saleNumber||sale.ticketNumber||sale.folio||"Venta";
                    const unitsSuffix=itemCheck.totalUnits>0&&itemCheck.totalUnits!==itemCheck.validItems.length?` (${itemCheck.totalUnits} uds)`:"";
                    return el("div",{key:sale.id,className:"bg-white dark:bg-slate-900"},
                      el("button",{
                        type:"button",
                        style:touchStyle,
                        onClick:()=>setExpandedTicketId(isOpenRow?null:sale.id),
                        className:"w-full px-3.5 py-2.5 flex items-center justify-between gap-2 hover:bg-slate-50 dark:hover:bg-slate-800/40 text-left transition"
                      },
                        el("div",{className:"min-w-0"},
                          el("div",{className:"flex items-center gap-2"},
                            el("span",{className:"text-xs font-bold text-slate-900 dark:text-white"},ticketLabel),
                            el("span",{className:"px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[10px] font-semibold text-slate-600 dark:text-slate-300"},sale.paymentMethod||"Efectivo")
                          ),
                          el("div",{className:"text-[11px] text-slate-400"},`${sale.time||_fmtTime(sale.timestamp)} · ${itemCheck.validItems.length} art.${unitsSuffix}`)
                        ),
                        el("div",{className:"flex items-center gap-3 shrink-0"},
                          el("div",{className:"text-right"},
                            el("div",{className:"text-xs font-bold text-slate-900 dark:text-white"},kt(saleAmt,b)),
                            el("div",{className:"text-[10px] text-emerald-600 dark:text-emerald-400"},`Util: ${kt(saleProfit,b)}`)
                          ),
                          isOpenRow?el(j0,{className:"w-4 h-4 text-slate-400"}):el(vp,{className:"w-4 h-4 text-slate-400"})
                        )
                      ),
                      isOpenRow&&el("div",{className:"px-3.5 pb-3 pt-1 bg-slate-50/70 dark:bg-slate-800/30 border-t border-slate-100 dark:border-slate-800 space-y-1.5"},
                        itemCheck.validItems.length>0
                          ?itemCheck.validItems.map((it,idx)=>{
                              const lineAmt=_num(it.subtotal??it.total??(_num(it.unitPrice??it.price)*_num(it.quantity||1)));
                              return el("div",{key:idx,className:"flex items-start justify-between gap-2 text-xs py-1 border-b border-slate-200/50 dark:border-slate-700/50"},
                                el("div",{className:"flex items-start gap-2 min-w-0"},
                                  el("span",{className:"font-bold text-emerald-600 dark:text-emerald-400 shrink-0"},`${it.quantity}x`),
                                  el("span",{className:"text-slate-800 dark:text-slate-200 break-words leading-snug"},it.name)
                                ),
                                el("span",{className:"font-semibold text-slate-700 dark:text-slate-300 shrink-0"},it._fromSummary&&lineAmt<=0?"—":kt(lineAmt,b))
                              );
                            })
                          :el("div",{className:"text-xs text-slate-400 py-1"},"Sin desglose de artículos registrado en este ticket.")
                      )
                    );'''

code = replace_exact(code, old_ticket_render, new_ticket_render, "ShiftReviewView active ticket render")

old_cancelled_title = '`${cs.ticketNumber||"Venta"} · ${cs.paymentMethod||"Efectivo"}`'
new_cancelled_title = '`${cs.saleNumber||cs.ticketNumber||cs.folio||"Venta"} · ${cs.paymentMethod||"Efectivo"}`'
code = replace_exact(code, old_cancelled_title, new_cancelled_title, "ShiftReviewView cancelled ticket title")

BUNDLE.write_text(code, encoding="utf-8")
print(f"PATCH_OK: {orig_len} -> {len(code)} bytes (+{len(code) - orig_len})")
