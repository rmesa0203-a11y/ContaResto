#!/usr/bin/env python3
import os
import re

BUNDLE_PATH = 'assets/index-DCC2oYkl.js'

with open(BUNDLE_PATH, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Fix Wr block completely
idx_wr = text.find('const Wr = (k, C) => {')
idx_wr_end = text.find('dN({', idx_wr)
assert idx_wr != -1 and idx_wr_end != -1, "Wr bounds not found"

clean_wr = """const Wr = (k, C) => {
  if (k < 0 || k >= us.length) return;
  const consumoNum = Number(C);
  if (isNaN(consumoNum) || !isFinite(consumoNum) || consumoNum <= 0) {
    console.warn(`[SafeEscandallo] Consumo inválido (${C}) para índice ${k}. Omitiendo sobreescritura local; delegando a Supabase trigger.`);
    return;
  }
  const T = us[k];
  const rawId = String(T.id || "");
  const cid = cleanId(rawId);
  let stockNum = -1;
  const potentialSources = [
    branchStockMap[te + "_" + rawId],
    branchStockMap[te + "_" + cid],
    branchStockMap[rawId],
    branchStockMap[cid],
    T.branchStock ? T.branchStock[te] : undefined,
    T.branchStock ? T.branchStock["branch-1792458194300-3i4l"] : undefined,
    T.branchStock ? T.branchStock["branch-main"] : undefined,
    T.current_stock,
    T.currentStock,
    T.stock,
    T.initialStock,
    T.initial_stock
  ];
  for (let i = 0; i < potentialSources.length; i++) {
    const val = Number(potentialSources[i]);
    if (!isNaN(val) && isFinite(val) && val > 0) {
      stockNum = val;
      break;
    }
  }
  if (stockNum <= 0 && typeof window !== "undefined" && window.__BISTRO_LOCAL_STORE__) {
    try {
      const localInv = window.__BISTRO_LOCAL_STORE__.getLocalInventory(te) || [];
      const match = localInv.find(function(x) {
        return String(x.id) === rawId || String(x.id) === cid || String(x.item_id) === rawId || String(x.item_id) === cid;
      });
      if (match) {
        const val = Number((match.branchStock ? match.branchStock[te] : undefined) ?? (match.branchStock ? match.branchStock["branch-1792458194300-3i4l"] : undefined) ?? match.current_stock ?? match.stock ?? 0);
        if (val > 0) stockNum = val;
      }
    } catch(e) {}
  }
  if (stockNum <= 0 || isNaN(stockNum) || !isFinite(stockNum)) {
    console.warn(`[SafeEscandallo] Stock local no disponible o en 0 (${stockNum}) para ${T.name} (${rawId}). Omitiendo sobreescritura local a 0; delegando a Supabase trigger.`);
    zn.push({ id: T.id, newStock: 0, newBranchStock: 0, quantity: consumoNum, qtyDeducted: consumoNum, branchId: te, item: T });
    return;
  }
  const newStock = Math.max(0, +(stockNum - consumoNum).toFixed(4));
  if (isNaN(newStock) || !isFinite(newStock)) {
    console.warn(`[SafeEscandallo] Nuevo stock produjo NaN para ${T.name}. Omitiendo sobreescritura local; delegando a Supabase trigger.`);
    return;
  }
  const Ke = newStock;
  const Be = stockNum;
  const lt = Object.assign({}, T.branchStock || {}, { [te]: Ke, ["branch-1792458194300-3i4l"]: Ke });
  let totalFifoCost = 0;
  const batches = Array.isArray(T.fifoBatches) ? T.fifoBatches.slice() : [];
  const consumedBatches = [];
  let needed = consumoNum;
  for (let i = 0; i < batches.length; i++) {
    const b = batches[i];
    const bQty = Number(b.quantityRemaining ?? b.quantity ?? 0);
    if (bQty > 0) {
      const take = Math.min(needed, bQty);
      const bCost = Number(b.unitCostCUP ?? b.costPerUnit ?? T.costPerUnit ?? 0);
      totalFifoCost += +(take * bCost).toFixed(4);
      batches[i] = Object.assign({}, b, { quantityRemaining: +(bQty - take).toFixed(4) });
      consumedBatches.push({ batchId: b.id, quantityConsumed: take, unitCost: bCost });
      needed -= take;
      if (needed <= 0) break;
    }
  }
  if (needed > 0) {
    totalFifoCost += +(needed * (T.costPerUnit || 0)).toFixed(4);
  }
  ws += totalFifoCost;
  const Rt = Object.assign({}, T, {
    branchStock: lt,
    currentStock: Ke,
    stock: Ke,
    current_stock: Ke,
    fifoBatches: batches,
    totalValue: +(Ke * (T.costPerUnit || 0)).toFixed(2),
    status: Ke <= (T.minStock || 0) * 0.5 ? "critical" : Ke <= (T.minStock || 0) ? "low" : "optimal"
  });
  us[k] = Rt;
  zn.push({ id: T.id, newStock: Ke, newBranchStock: Ke, quantity: consumoNum, qtyDeducted: consumoNum, branchId: te, item: Rt });
  branchStockMap[te + "_" + rawId] = Ke;
  branchStockMap[te + "_" + cid] = Ke;
  branchStockMap[rawId] = Ke;
  branchStockMap[cid] = Ke;
  branchStockMap["branch-1792458194300-3i4l_" + rawId] = Ke;
  branchStockMap["branch-1792458194300-3i4l_" + cid] = Ke;
  """

text = text[:idx_wr] + clean_wr + text[idx_wr_end:]
print("Fixed Wr block cleanly.")

# 2. Fix Post-sale persistence block completely
idx_sale_anchor = text.find('window.__BISTRO_OFFLINE_SYNC__?.enqueueSale(ts, te, ye?.tenant_id, zn);')
assert idx_sale_anchor != -1, "enqueueSale anchor not found"

# Find preceding N(ts);\nV(us);
idx_nv = text.rfind('N(ts);\nV(us);', 0, idx_sale_anchor)
assert idx_nv != -1, "N(ts);\\nV(us); not found"

clean_sale_persistence = """N(ts);
V(us);
if (typeof setBranchStockMap === "function") {
  try { setBranchStockMap(Object.assign({}, branchStockMap)); } catch(e) {}
}
if (typeof window !== "undefined" && window.__BISTRO_LOCAL_STORE__) {
  try { window.__BISTRO_LOCAL_STORE__.saveLocalInventory(te, us); } catch(e) {}
}
try {
  localStorage.setItem("contaresto_branch_stock_" + te, JSON.stringify(branchStockMap));
  localStorage.setItem("contaresto_branch_stock_branch-1792458194300-3i4l", JSON.stringify(branchStockMap));
  localStorage.setItem("contaresto_inventory_" + te, JSON.stringify(us));
  localStorage.setItem("contaresto_inventory_branch-1792458194300-3i4l", JSON.stringify(us));
  localStorage.setItem("bistro_local_catalog_" + te, JSON.stringify(us));
  localStorage.setItem("bistro_local_catalog_branch-1792458194300-3i4l", JSON.stringify(us));
  localStorage.setItem("bistro_inventory", JSON.stringify(us));
  localStorage.setItem("cache_inventory", JSON.stringify(us));
  localStorage.setItem("contaresto_catalog_items", JSON.stringify(us));
  window.dispatchEvent(new CustomEvent("bistro_branch_stock_updated", { detail: branchStockMap }));
  window.dispatchEvent(new CustomEvent("bistro_inventory_updated", { detail: us }));
  window.dispatchEvent(new CustomEvent("bistro_catalog_updated", { detail: { branchId: te, count: us.length } }));
} catch(e) {
  console.warn("[PosView] Error persistiendo inventario local tras venta:", e);
}
"""

text = text[:idx_nv] + clean_sale_persistence + text[idx_sale_anchor:]
print("Fixed PosView sale persistence block cleanly.")

with open(BUNDLE_PATH, 'w', encoding='utf-8') as f:
    f.write(text)

print("Saved updated assets/index-DCC2oYkl.js.")
