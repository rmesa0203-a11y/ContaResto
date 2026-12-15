#!/usr/bin/env python3
"""
apply_branch_pricing_patch.py
Applies complete branch pricing, cost separation, transfer valuation integration and TPV pricing.
"""

import sys
import os

BUNDLE_PATH = 'assets/index-DCC2oYkl.js'

def main():
    if not os.path.exists(BUNDLE_PATH):
        print(f"Error: {BUNDLE_PATH} not found.")
        sys.exit(1)

    with open(BUNDLE_PATH, 'r', encoding='utf-8') as f:
        content = f.read()

    print(f"Input bundle length: {len(content)}")

    # 1. BranchesTransfersView: ot (Executing transfer)
    target_ut = ",ut=s.map(ht=>{const Qt=ye.find(Ct=>Ct.itemId===ht.id);if(Qt){const Ct=Number(ht.branchStock?.[be]||0),oa=Number(ht.branchStock?.[se]||0),ia={...ht.branchStock,[be]:Math.max(0,+(Ct-Qt.quantity).toFixed(2)),[se]:+(oa+Qt.quantity).toFixed(2)};return{...ht,branchStock:ia,currentStock:Object.values(ia).reduce((Cr,Wt)=>Cr+(Number(Wt)||0),0)}}return ht});"
    
    replacement_ut = ''',ut=(()=>{
  const res = s.map(ht => {
    const Qt = ye.find(Ct => Ct.itemId === ht.id);
    if (!Qt) return ht;

    const originQty = Number(Qt.quantity || 0);
    const originUnitCost = Number(Qt.costUnitCUP ?? ht.branchCosts?.[be] ?? ht.cost_cup ?? ht.costCUP ?? ht.costPerUnit ?? 0);
    const prevOriginStock = Number(ht.branchStock?.[be] || 0);
    const newOriginStock = Math.max(0, +(prevOriginStock - originQty).toFixed(2));

    const prevDestStock = Math.max(0, Number(ht.branchStock?.[se] || 0));
    const newDestStock = +(prevDestStock + originQty).toFixed(2);
    const prevDestCost = Number(ht.branchCosts?.[se] ?? ht.costPerUnit ?? ht.costCUP ?? originUnitCost);

    // Determinar método de valoración configurado para la empresa / sucursal
    let valMethod = "dual";
    try {
      const rawVal = localStorage.getItem("bistro_inventory_valuation_method") || localStorage.getItem("inventory_valuation_method");
      if (rawVal) {
        valMethod = rawVal;
      } else {
        const rawSet = localStorage.getItem("bistro_settings");
        if (rawSet) {
          const sObj = JSON.parse(rawSet);
          if (sObj.inventoryValuation) valMethod = sObj.inventoryValuation;
        }
      }
    } catch(e) {}

    // 1. Promedio Ponderado Móvil (PMP)
    const weightedDestCost = (prevDestStock + originQty) > 0
      ? +(((prevDestStock * prevDestCost) + (originQty * originUnitCost)) / (prevDestStock + originQty)).toFixed(4)
      : originUnitCost;

    // 2. FIFO batches para sucursal destino
    const existingDestBatches = Array.isArray(ht.branchFifoBatches?.[se]) ? [...ht.branchFifoBatches[se]] : (Array.isArray(ht.fifoBatches) ? [...ht.fifoBatches] : []);
    const newTransferBatch = {
      id: `lote-tr-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      date: Ue,
      entryTimestamp: Date.now(),
      originalQuantity: originQty,
      quantityRemaining: originQty,
      quantity: originQty,
      unitCostCUP: originUnitCost,
      costPerUnit: originUnitCost,
      transferRef: fe,
      originBranchId: be,
      destinationBranchId: se
    };
    existingDestBatches.push(newTransferBatch);

    // Deducir del lote FIFO de la sucursal de origen si existen
    const existingOriginBatches = Array.isArray(ht.branchFifoBatches?.[be]) ? [...ht.branchFifoBatches[be]] : [];
    let remainingToDeduct = originQty;
    for (const b of existingOriginBatches) {
      if (remainingToDeduct <= 0) break;
      const rem = Number(b.quantityRemaining ?? b.quantity ?? 0);
      if (rem > 0) {
        const deduct = Math.min(remainingToDeduct, rem);
        b.quantityRemaining = +(rem - deduct).toFixed(4);
        b.quantity = b.quantityRemaining;
        remainingToDeduct = +(remainingToDeduct - deduct).toFixed(4);
      }
    }

    // Costo efectivo activo según método
    const activeDestFifoBatch = existingDestBatches.find(b => Number(b.quantityRemaining ?? b.quantity ?? 0) > 0);
    const fifoDestCost = activeDestFifoBatch ? Number(activeDestFifoBatch.unitCostCUP ?? activeDestFifoBatch.costPerUnit ?? originUnitCost) : originUnitCost;

    const finalDestCost = (valMethod === "fifo")
      ? fifoDestCost
      : (valMethod === "weighted_average" || valMethod === "promedio_ponderado")
        ? weightedDestCost
        : weightedDestCost;

    // Actualizar branchStock
    const updatedBranchStock = Object.assign({}, ht.branchStock || {}, {
      [be]: newOriginStock,
      [se]: newDestStock
    });

    // Actualizar branchCosts (costo propio de cada sucursal)
    const updatedBranchCosts = Object.assign({}, ht.branchCosts || {}, {
      [be]: Number(ht.branchCosts?.[be] ?? originUnitCost),
      [se]: finalDestCost
    });

    // Conservar precio de venta definido por sucursal
    const updatedBranchPrices = Object.assign({}, ht.branchPrices || {});
    if (updatedBranchPrices[se] === undefined) {
      updatedBranchPrices[se] = Number(ht.branchPrices?.[be] ?? ht.selling_price ?? ht.sellingPriceCUP ?? ht.price ?? 0);
    }

    // Actualizar mapa de lotes FIFO por sucursal
    const updatedBranchFifoBatches = Object.assign({}, ht.branchFifoBatches || {}, {
      [be]: existingOriginBatches,
      [se]: existingDestBatches
    });

    const activeBranchId = localStorage.getItem("selected_branch_id") || "branch-1792458194300-3i4l";
    const isDestActive = se === activeBranchId;
    const isMain = se === "branch-main";

    return {
      ...ht,
      branchStock: updatedBranchStock,
      branchCosts: updatedBranchCosts,
      branchPrices: updatedBranchPrices,
      branchFifoBatches: updatedBranchFifoBatches,
      currentStock: Object.values(updatedBranchStock).reduce((Cr, Wt) => Cr + (Number(Wt) || 0), 0),
      costPerUnit: isDestActive || isMain ? finalDestCost : (ht.costPerUnit ?? finalDestCost),
      cost_cup: isDestActive || isMain ? finalDestCost : (ht.cost_cup ?? finalDestCost),
      costCUP: isDestActive || isMain ? finalDestCost : (ht.costCUP ?? finalDestCost),
      weightedCostCUP: isDestActive || isMain ? weightedDestCost : (ht.weightedCostCUP ?? weightedDestCost),
      fifoCostCUP: isDestActive || isMain ? fifoDestCost : (ht.fifoCostCUP ?? fifoDestCost),
      lastTransferCost: originUnitCost
    };
  });

  // Recálculo en cascada para recetas / elaboraciones en la sucursal destino
  try {
    const rawRecipes = localStorage.getItem("bistro_recipes") || localStorage.getItem("cache_recipes");
    if (rawRecipes) {
      const parsedRecipes = JSON.parse(rawRecipes);
      if (Array.isArray(parsedRecipes)) {
        let recipesChanged = false;
        parsedRecipes.forEach(rec => {
          if (!rec || !Array.isArray(rec.ingredients)) return;
          const usesTransferred = rec.ingredients.some(ing =>
            ye.some(tr => tr.itemId === ing.ingredientId || tr.itemId === ing.id || (tr.itemName && ing.name && tr.itemName.toLowerCase() === ing.name.toLowerCase()))
          );
          if (usesTransferred) {
            recipesChanged = true;
            let totalElabCost = 0;
            rec.ingredients.forEach(ing => {
              const matchedInv = res.find(inv => inv.id === ing.ingredientId || inv.id === ing.id || (inv.name && ing.name && inv.name.toLowerCase() === ing.name.toLowerCase()));
              const ingUnitCost = matchedInv ? Number(matchedInv.branchCosts?.[se] ?? matchedInv.costPerUnit ?? matchedInv.costCUP ?? 0) : Number(ing.unitCost || 0);
              const ingQty = Number(ing.quantity || 1);
              totalElabCost += (ingQty * ingUnitCost);
            });
            const yieldPortions = Math.max(1, Number(rec.yieldPortions || rec.portions || 1));
            const elabCostPerPortion = +(totalElabCost / yieldPortions).toFixed(4);
            if (!rec.branchCosts) rec.branchCosts = {};
            rec.branchCosts[se] = elabCostPerPortion;

            const elabInvIdx = res.findIndex(it => it.id === rec.id || it.recipe_id === rec.id || (it.name && rec.name && it.name.toLowerCase() === rec.name.toLowerCase()));
            if (elabInvIdx >= 0) {
              const prevElab = res[elabInvIdx];
              const updatedElabCosts = Object.assign({}, prevElab.branchCosts || {}, { [se]: elabCostPerPortion });
              res[elabInvIdx] = {
                ...prevElab,
                branchCosts: updatedElabCosts,
                costPerUnit: se === (localStorage.getItem("selected_branch_id") || "branch-1792458194300-3i4l") ? elabCostPerPortion : prevElab.costPerUnit
              };
            }
          }
        });
        if (recipesChanged) {
          localStorage.setItem("bistro_recipes", JSON.stringify(parsedRecipes));
          localStorage.setItem("cache_recipes", JSON.stringify(parsedRecipes));
          window.dispatchEvent(new CustomEvent("bistro_recipes_updated", { detail: parsedRecipes }));
        }
      }
    }
  } catch(err) {
    console.warn("[BranchesTransfersView] Notice recalculating destination recipes:", err);
  }

  // Persistencia multi-capa síncrona en todas las claves de sucursales e inventario
  try {
    const serInv = JSON.stringify(res);
    localStorage.setItem("contaresto_inventory_" + se, serInv);
    localStorage.setItem("contaresto_inventory_" + be, serInv);
    localStorage.setItem("bistro_local_catalog_" + se, serInv);
    localStorage.setItem("bistro_local_catalog_" + be, serInv);
    localStorage.setItem("contaresto_catalog_items", serInv);
    localStorage.setItem("bistro_inventory", serInv);
    localStorage.setItem("cache_inventory", serInv);

    if (window.__BISTRO_LOCAL_STORE__ && typeof window.__BISTRO_LOCAL_STORE__.saveLocalInventory === "function") {
      window.__BISTRO_LOCAL_STORE__.saveLocalInventory(se, res);
      window.__BISTRO_LOCAL_STORE__.saveLocalInventory(be, res);
    }

    const destStockMap = {};
    const originStockMap = {};
    res.forEach(item => {
      const rawId = String(item.id || item.item_id || "");
      const cid = rawId.replace(/^(inv_|ing_)/, "");
      const dStk = Number(item.branchStock?.[se] ?? 0);
      const oStk = Number(item.branchStock?.[be] ?? 0);
      destStockMap[rawId] = dStk;
      destStockMap[cid] = dStk;
      destStockMap[`${se}_${rawId}`] = dStk;
      destStockMap[`${se}_${cid}`] = dStk;

      originStockMap[rawId] = oStk;
      originStockMap[cid] = oStk;
      originStockMap[`${be}_${rawId}`] = oStk;
      originStockMap[`${be}_${cid}`] = oStk;
    });
    localStorage.setItem("contaresto_branch_stock_" + se, JSON.stringify(destStockMap));
    localStorage.setItem("contaresto_branch_stock_" + be, JSON.stringify(originStockMap));

    window.dispatchEvent(new CustomEvent("bistro_inventory_updated", { detail: res }));
    window.dispatchEvent(new CustomEvent("bistro_branch_stock_updated", { detail: destStockMap }));
    window.dispatchEvent(new CustomEvent("bistro_catalog_updated", { detail: { branchId: se, count: res.length } }));
  } catch(err) {
    console.warn("[BranchesTransfersView] Error persistiendo inventario de traslado:", err);
  }

  return res;
})()'''

    if target_ut in content:
        content = content.replace(target_ut, replacement_ut, 1)
        print("✓ Successfully patched ut (transfer execution & valuation)")
    else:
        print("Error: target_ut not found!")
        sys.exit(1)

    # 2. PosView: posCatalog (Show branch price in TPV)
    target_pos_price = 'seenIds.add(cId);if(cName)seenNames.add(cName);const finalPrice=itemPrice>0?itemPrice:Number(matchedRecipe?.selling_price_cup??matchedRecipe?.selling_price??matchedRecipe?.sellingPriceCUP??matchedRecipe?.sellingPrice??0);'
    replacement_pos_price = 'seenIds.add(cId);if(cName)seenNames.add(cName);const branchSpecificPrice=Number(it.branchPrices?.[te]??it.branch_prices?.[te]??matchedRecipe?.branchPrices?.[te]??matchedRecipe?.branch_prices?.[te]??0);const finalPrice=branchSpecificPrice>0?branchSpecificPrice:(itemPrice>0?itemPrice:Number(matchedRecipe?.selling_price_cup??matchedRecipe?.selling_price??matchedRecipe?.sellingPriceCUP??matchedRecipe?.sellingPrice??0));'

    if target_pos_price in content:
        content = content.replace(target_pos_price, replacement_pos_price, 1)
        print("✓ Successfully patched posCatalog (TPV branch selling price)")
    else:
        print("Error: target_pos_price not found!")
        sys.exit(1)

    # 3. PosView: unitPriceVal (Cart item price)
    target_unit_price = 'const currentPrice = Number(item.price ?? rawObj.price ?? rawObj.selling_price ?? rawObj.sellingPriceCUP ?? 0);\n  const unitPriceVal = currentPrice > 0 ? currentPrice : U(rawObj, vt);'
    replacement_unit_price = 'const bBranchPrice = Number(rawObj.branchPrices?.[te] ?? rawObj.branch_prices?.[te] ?? item.branchPrices?.[te] ?? item.branch_prices?.[te] ?? 0); const currentPrice = bBranchPrice > 0 ? bBranchPrice : Number(item.price ?? rawObj.price ?? rawObj.selling_price ?? rawObj.sellingPriceCUP ?? 0);\n  const unitPriceVal = currentPrice > 0 ? currentPrice : U(rawObj, vt);'

    if target_unit_price in content:
        content = content.replace(target_unit_price, replacement_unit_price, 1)
        print("✓ Successfully patched unitPriceVal (cart addition with branch price)")
    else:
        print("Error: target_unit_price not found!")
        sys.exit(1)

    # 4. PosView: U(rawObj, vt) (Tier price helper)
    target_u_fn = 'const U=(Ee,Nt=vt)=>{const qt=Array.isArray(t)&&t.find(ea=>ea.id===Ee.id||ea.sku&&Ee.sku&&ea.sku===Ee.sku||ea.name===Ee.name)||Array.isArray(e)&&e.find(ea=>ea.id===Ee.id||ea.name===Ee.name)||Ee,Ot=Number(qt.selling_price??qt.price??qt.sellingPriceCUP??qt.sellingPrice??0)'
    replacement_u_fn = 'const U=(Ee,Nt=vt)=>{const qt=Array.isArray(t)&&t.find(ea=>ea.id===Ee.id||ea.sku&&Ee.sku&&ea.sku===Ee.sku||ea.name===Ee.name)||Array.isArray(e)&&e.find(ea=>ea.id===Ee.id||ea.name===Ee.name)||Ee,brP=Number(qt.branchPrices?.[te]??qt.branch_prices?.[te]??0),Ot=brP>0?brP:Number(qt.selling_price??qt.price??qt.sellingPriceCUP??qt.sellingPrice??0)'

    if target_u_fn in content:
        content = content.replace(target_u_fn, replacement_u_fn, 1)
        print("✓ Successfully patched U helper (branch pricing in tiers)")
    else:
        print("Error: target_u_fn not found!")
        sys.exit(1)

    # 5. InventoryView: Item mapping (ia = S.useMemo(...))
    target_ia_map = 'const Ba=Me.costPerUnit||0,Ra=tt*Ba;let mr=0;const Or=Me.fifoBatches||Me.batches||[];if(Or.length>0){let _a=tt;const kr=[...Or].reverse();for(const an of kr){const Pa=an.quantityRemaining??an.quantity??0,sa=an.unitCostCUP??an.costPerUnit??Ba,Xa=Math.min(_a,Pa);if(mr+=Xa*sa,_a-=Xa,_a<=0)break}_a>0&&(mr+=_a*Ba)}else mr=Ra;return{...Me,effectiveStock:tt,status:St,daysToExpire:Xt,expiryStatus:ga,weightedValue:Ra,fifoValue:mr,costPerUnit:Ba}})'

    replacement_ia_map = '''const activeBranchCost = (ve !== "all" && Me.branchCosts?.[ve] !== void 0) ? Number(Me.branchCosts[ve]) : Number(Me.costPerUnit || Me.cost_cup || Me.costCUP || 0);
const activeBranchPrice = (ve !== "all" && Me.branchPrices?.[ve] !== void 0) ? Number(Me.branchPrices[ve]) : Number(Me.selling_price ?? Me.price ?? Me.sellingPriceCUP ?? 0);
const Ba = activeBranchCost;
const Ra = Ba;
let mr = Ba;
const Or = (ve !== "all" && Array.isArray(Me.branchFifoBatches?.[ve])) ? Me.branchFifoBatches[ve] : (Me.fifoBatches || Me.batches || []);
if (Or.length > 0) {
  const activeBatch = Or.find(b => Number(b.quantityRemaining ?? b.quantity ?? 0) > 0);
  if (activeBatch) mr = Number(activeBatch.unitCostCUP ?? activeBatch.costPerUnit ?? Ba);
}
return {
  ...Me,
  effectiveStock: tt,
  status: St,
  daysToExpire: Xt,
  expiryStatus: ga,
  weightedValue: Ra,
  fifoValue: mr,
  costPerUnit: Ba,
  cost_cup: Ba,
  costCUP: Ba,
  selling_price: activeBranchPrice,
  sellingPriceCUP: activeBranchPrice,
  price: activeBranchPrice
}})'''

    if target_ia_map in content:
        content = content.replace(target_ia_map, replacement_ia_map, 1)
        print("✓ Successfully patched ia mapping in InventoryView (branch prices & costs per branch)")
    else:
        print("Error: target_ia_map not found!")
        sys.exit(1)

    # 6. InventoryView: Save item modal (Ha)
    target_ha = 'if(It){const Pa=It.id,sa=Me,Xa=ka(),jt=Number(Ct.sellingPrice!==""?Ct.sellingPrice:Ct.selling_price||Ct.sellingPriceCUP||Ct.price||0),rt=Number(Ct.costPerUnit!==""?Ct.costPerUnit:Ct.cost_per_unit||Ct.cost||0),Ie=Number(Ct.taxPct!==""?Ct.taxPct:Ct.tax_rate||0),ha=It.warehousePrices?{...It.warehousePrices}:{};Object.keys(ha).forEach(ir=>{ha[ir]={...ha[ir],retailPriceCUP:jt,sellingPriceCUP:jt}});const Fa={...It,sku:mr,barcode:Ct.barcode.trim()||void 0,name:Ct.name.trim(),category:Ct.category,productType:Ct.productType,currentStock:sa,current_stock:sa,'

    replacement_ha = '''if(It){const Pa=It.id,sa=Me,Xa=ka(),jt=Number(Ct.sellingPrice!==""?Ct.sellingPrice:Ct.selling_price||Ct.sellingPriceCUP||Ct.price||0),rt=Number(Ct.costPerUnit!==""?Ct.costPerUnit:Ct.cost_per_unit||Ct.cost||0),Ie=Number(Ct.taxPct!==""?Ct.taxPct:Ct.tax_rate||0),ha=It.warehousePrices?{...It.warehousePrices}:{};Object.keys(ha).forEach(ir=>{ha[ir]={...ha[ir],retailPriceCUP:jt,sellingPriceCUP:jt}});const updBranchPrices=Object.assign({},It.branchPrices||{});const updBranchCosts=Object.assign({},It.branchCosts||{});if(ve!=="all"){updBranchPrices[ve]=jt;updBranchCosts[ve]=rt;}else{(s||[]).forEach(br=>{if(br.id){updBranchPrices[br.id]=jt;updBranchCosts[br.id]=rt;}});}const Fa={...It,sku:mr,barcode:Ct.barcode.trim()||void 0,name:Ct.name.trim(),category:Ct.category,productType:Ct.productType,currentStock:sa,current_stock:sa,branchPrices:updBranchPrices,branchCosts:updBranchCosts,'''

    if target_ha in content:
        content = content.replace(target_ha, replacement_ha, 1)
        print("✓ Successfully patched Ha in InventoryView (saving branchPrices & branchCosts)")
    else:
        print("Error: target_ha not found!")
        sys.exit(1)

    # Write output
    with open(BUNDLE_PATH, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"Patched bundle length: {len(content)}")
    print("Bundle updated successfully!")

if __name__ == '__main__':
    main()
