#!/usr/bin/env python3
"""
patch_branch_pricing_transfers.py
Applies branch pricing & cost separation, transfer emigrating with origin cost & integrating with destination valuation method,
and TPV branch price display to assets/index-DCC2oYkl.js.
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

    print(f"Original bundle length: {len(content)}")

    # -------------------------------------------------------------
    # 1. BranchesTransfersView: Dt (Adding item to transfer)
    # Ensure item emigrates with origin branch unit cost:
    # ge.branchCosts?.[be] ?? ge.costCUP ?? ge.costUSD * D.usdRateCUP
    # -------------------------------------------------------------
    target_dt = 'else{const fe=ge.costCUP||ge.costUSD*D.usdRateCUP,Ue=ge.costUSD||fe/D.usdRateCUP,Ae={itemId:ge.id,itemName:ge.name,sku:ge.sku,quantity:Le,unit:ge.unit,costUnitCUP:fe,costUnitUSD:Ue,totalCostCUP:fe*Le};ae([...ye,Ae])}'
    replacement_dt = 'else{const fe=Number(ge.branchCosts?.[be]??ge.cost_cup??ge.costCUP??ge.costPerUnit??(ge.costUSD?ge.costUSD*D.usdRateCUP:0)),Ue=ge.costUSD||fe/(D.usdRateCUP||1),Ae={itemId:ge.id,itemName:ge.name,sku:ge.sku,quantity:Le,unit:ge.unit,costUnitCUP:fe,costUnitUSD:Ue,totalCostCUP:+(fe*Le).toFixed(2),originBranchId:be};ae([...ye,Ae])}'

    if target_dt not in content:
        print("Error: target_dt not found in bundle!")
        sys.exit(1)

    content = content.replace(target_dt, replacement_dt, 1)
    print("✓ Successfully patched Dt (emigrate with origin branch cost)")

    # -------------------------------------------------------------
    # 2. BranchesTransfersView: ot (Executing transfer)
    # When transfer executes:
    # - Deduct from origin branch (be) stock & FIFO batches
    # - Add to destination branch (se) stock
    # - Integrate into destination accounting using configured valuation method
    #   (PMP / Promedio ponderado móvil, FIFO, or Dual/Ambos)
    # - Recalculate any affected recipes/elaborations in destination branch
    # - Synchronously persist to all branch stores & dispatch events
    # -------------------------------------------------------------
    target_ut = 'const ut=s.map(ht=>{const Qt=ye.find(Ct=>Ct.itemId===ht.id);if(Qt){const Ct=Number(ht.branchStock?.[be]||0),oa=Number(ht.branchStock?.[se]||0),ia={...ht.branchStock,[be]:Math.max(0,+(Ct-Qt.quantity).toFixed(2)),[se]:+(oa+Qt.quantity).toFixed(2)};return{...ht,branchStock:ia,currentStock:Object.values(ia).reduce((Cr,Wt)=>Cr+(Number(Wt)||0),0)}}return ht});'

    replacement_ut = '''const ut = s.map(ht => {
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
      : weightedDestCost; // ambos / dual usa weighted como base y conserva batches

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

  // Si la sucursal destino es la activa en este momento, sincronizar campos principales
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
          // Recalcular costo de receta para la sucursal destino
          let totalElabCost = 0;
          rec.ingredients.forEach(ing => {
            const matchedInv = ut.find(inv => inv.id === ing.ingredientId || inv.id === ing.id || (inv.name && ing.name && inv.name.toLowerCase() === ing.name.toLowerCase()));
            const ingUnitCost = matchedInv ? Number(matchedInv.branchCosts?.[se] ?? matchedInv.costPerUnit ?? matchedInv.costCUP ?? 0) : Number(ing.unitCost || 0);
            const ingQty = Number(ing.quantity || 1);
            totalElabCost += (ingQty * ingUnitCost);
          });
          const yieldPortions = Math.max(1, Number(rec.yieldPortions || rec.portions || 1));
          const elabCostPerPortion = +(totalElabCost / yieldPortions).toFixed(4);
          if (!rec.branchCosts) rec.branchCosts = {};
          rec.branchCosts[se] = elabCostPerPortion;

          // También actualizar la elaboración en el array de inventario ut para la sucursal destino
          const elabInvIdx = ut.findIndex(it => it.id === rec.id || it.recipe_id === rec.id || (it.name && rec.name && it.name.toLowerCase() === rec.name.toLowerCase()));
          if (elabInvIdx >= 0) {
            const prevElab = ut[elabInvIdx];
            const updatedElabCosts = Object.assign({}, prevElab.branchCosts || {}, { [se]: elabCostPerPortion });
            ut[elabInvIdx] = {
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
  const serInv = JSON.stringify(ut);
  localStorage.setItem("contaresto_inventory_" + se, serInv);
  localStorage.setItem("contaresto_inventory_" + be, serInv);
  localStorage.setItem("bistro_local_catalog_" + se, serInv);
  localStorage.setItem("bistro_local_catalog_" + be, serInv);
  localStorage.setItem("contaresto_catalog_items", serInv);
  localStorage.setItem("bistro_inventory", serInv);
  localStorage.setItem("cache_inventory", serInv);

  if (window.__BISTRO_LOCAL_STORE__ && typeof window.__BISTRO_LOCAL_STORE__.saveLocalInventory === "function") {
    window.__BISTRO_LOCAL_STORE__.saveLocalInventory(se, ut);
    window.__BISTRO_LOCAL_STORE__.saveLocalInventory(be, ut);
  }

  // Stock maps por sucursal
  const destStockMap = {};
  const originStockMap = {};
  ut.forEach(item => {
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

  window.dispatchEvent(new CustomEvent("bistro_inventory_updated", { detail: ut }));
  window.dispatchEvent(new CustomEvent("bistro_branch_stock_updated", { detail: destStockMap }));
  window.dispatchEvent(new CustomEvent("bistro_catalog_updated", { detail: { branchId: se, count: ut.length } }));
} catch(err) {
  console.warn("[BranchesTransfersView] Error persistiendo inventario de traslado:", err);
}'''

    if target_ut not in content:
        print("Error: target_ut not found in bundle!")
        sys.exit(1)

    content = content.replace(target_ut, replacement_ut, 1)
    print("✓ Successfully patched ut (destination accounting integration & cascade)")

    # -------------------------------------------------------------
    # 3. PosView: posCatalog (Displaying branch selling price in TPV)
    # Search for posCatalog finalPrice calculation and ensure it resolves
    # it.branchPrices?.[te] ?? it.branch_prices?.[te]
    # -------------------------------------------------------------
    target_pos_price = 'seenIds.add(cId);if(cName)seenNames.add(cName);const finalPrice=itemPrice>0?itemPrice:Number(matchedRecipe?.selling_price_cup??matchedRecipe?.selling_price??matchedRecipe?.sellingPriceCUP??matchedRecipe?.sellingPrice??0);'
    replacement_pos_price = 'seenIds.add(cId);if(cName)seenNames.add(cName);const branchSpecificPrice=Number(it.branchPrices?.[te]??it.branch_prices?.[te]??matchedRecipe?.branchPrices?.[te]??matchedRecipe?.branch_prices?.[te]??0);const finalPrice=branchSpecificPrice>0?branchSpecificPrice:(itemPrice>0?itemPrice:Number(matchedRecipe?.selling_price_cup??matchedRecipe?.selling_price??matchedRecipe?.sellingPriceCUP??matchedRecipe?.sellingPrice??0));'

    if target_pos_price not in content:
        print("Error: target_pos_price not found in bundle!")
        sys.exit(1)

    content = content.replace(target_pos_price, replacement_pos_price, 1)
    print("✓ Successfully patched posCatalog (TPV branch selling price)")

    # -------------------------------------------------------------
    # 4. PosView: unitPriceVal (Adding item to cart with branch price)
    # -------------------------------------------------------------
    target_unit_price = 'const currentPrice = Number(item.price ?? rawObj.price ?? rawObj.selling_price ?? rawObj.sellingPriceCUP ?? 0);  const unitPriceVal = currentPrice > 0 ? currentPrice : U(rawObj, vt);'
    replacement_unit_price = 'const bBranchPrice = Number(rawObj.branchPrices?.[te] ?? rawObj.branch_prices?.[te] ?? item.branchPrices?.[te] ?? item.branch_prices?.[te] ?? 0); const currentPrice = bBranchPrice > 0 ? bBranchPrice : Number(item.price ?? rawObj.price ?? rawObj.selling_price ?? rawObj.sellingPriceCUP ?? 0);  const unitPriceVal = currentPrice > 0 ? currentPrice : U(rawObj, vt);'

    if target_unit_price not in content:
        print("Error: target_unit_price not found in bundle!")
        sys.exit(1)

    content = content.replace(target_unit_price, replacement_unit_price, 1)
    print("✓ Successfully patched unitPriceVal (TPV cart item branch price)")

    # -------------------------------------------------------------
    # 5. PosView: U(rawObj, vt) (Tier/default pricing helper)
    # -------------------------------------------------------------
    target_u_fn = 'const U=(Ee,Nt=vt)=>{const qt=Array.isArray(t)&&t.find(ea=>ea.id===Ee.id||ea.sku&&Ee.sku&&ea.sku===Ee.sku||ea.name===Ee.name)||Array.isArray(e)&&e.find(ea=>ea.id===Ee.id||ea.name===Ee.name)||Ee,Ot=Number(qt.selling_price??qt.price??qt.sellingPriceCUP??qt.sellingPrice??0)'
    replacement_u_fn = 'const U=(Ee,Nt=vt)=>{const qt=Array.isArray(t)&&t.find(ea=>ea.id===Ee.id||ea.sku&&Ee.sku&&ea.sku===Ee.sku||ea.name===Ee.name)||Array.isArray(e)&&e.find(ea=>ea.id===Ee.id||ea.name===Ee.name)||Ee,brP=Number(qt.branchPrices?.[te]??qt.branch_prices?.[te]??0),Ot=brP>0?brP:Number(qt.selling_price??qt.price??qt.sellingPriceCUP??qt.sellingPrice??0)'

    if target_u_fn not in content:
        print("Error: target_u_fn not found in bundle!")
        sys.exit(1)

    content = content.replace(target_u_fn, replacement_u_fn, 1)
    print("✓ Successfully patched U helper (PosView tier & branch pricing)")

    # -------------------------------------------------------------
    # 6. InventoryView: Displaying branch selling price & cost in table
    # When a specific branch `ve !== 'all'` is selected in InventoryView:
    # Column 1 (selling price): show $.branchPrices?.[ve]
    # Column 2 (cost): show $.branchCosts?.[ve]
    # -------------------------------------------------------------
    target_inv_price_col = 'Number($.selling_price??$.price??$.sellingPriceCUP??0)>0?a.jsxDEV("div",{children:[a.jsxDEV("div",{children:Za(Number($.selling_price??$.price??$.sellingPriceCUP??0))}'
    replacement_inv_price_col = '(()=>{const itemBranchPrice=ve!=="all"&&$.branchPrices?.[ve]!==void 0?Number($.branchPrices[ve]):Number($.selling_price??$.price??$.sellingPriceCUP??0);return itemBranchPrice>0?a.jsxDEV("div",{children:[a.jsxDEV("div",{children:Za(itemBranchPrice)})'

    if target_inv_price_col not in content:
        print("Error: target_inv_price_col not found in bundle!")
        sys.exit(1)

    # Note: also find the margin calculation in that column
    # "+",Math.round((Number($.selling_price??$.price??$.sellingPriceCUP??0)-$.costPerUnit)/Number($.selling_price??$.price??$.sellingPriceCUP??1)*100),"%"
    content = content.replace(target_inv_price_col, replacement_inv_price_col, 1)
    # Close the IIFE at the end of the selling price column
    target_inv_price_end = ':a.jsxDEV("span",{className:"text-slate-400 font-normal text-[11px]",children:"—"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2304,columnNumber:27},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2288,columnNumber:23},void 0)'
    replacement_inv_price_end = ':a.jsxDEV("span",{className:"text-slate-400 font-normal text-[11px]",children:"—"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2304,columnNumber:27},void 0)})(),void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2288,columnNumber:23},void 0)'

    if target_inv_price_end not in content:
        print("Error: target_inv_price_end not found in bundle!")
        sys.exit(1)

    content = content.replace(target_inv_price_end, replacement_inv_price_end, 1)
    print("✓ Successfully patched InventoryView selling price column")

    # -------------------------------------------------------------
    # 7. InventoryView: Cost column with branch cost support
    # -------------------------------------------------------------
    target_inv_cost_col = 'a.jsxDEV("td",{className:"py-3.5 px-3 text-right font-bold text-slate-900 dark:text-white font-mono",children:y?a.jsxDEV("span",{className:"text-slate-400 text-xs italic",children:"—"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2311,columnNumber:27},void 0):J==="both"?a.jsxDEV("div",{children:[a.jsxDEV("div",{children:[Za($.weightedValue)," ",a.jsxDEV("span",{className:"text-[9px] font-normal text-slate-400",children:"(Pond)"}'
    replacement_inv_cost_col = 'a.jsxDEV("td",{className:"py-3.5 px-3 text-right font-bold text-slate-900 dark:text-white font-mono",children:y?a.jsxDEV("span",{className:"text-slate-400 text-xs italic",children:"—"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2311,columnNumber:27},void 0):(()=>{const activeItemCost=ve!=="all"&&$.branchCosts?.[ve]!==void 0?Number($.branchCosts[ve]):Number($.costPerUnit??$.cost_cup??$.costCUP??0);return J==="both"?a.jsxDEV("div",{children:[a.jsxDEV("div",{children:[Za(activeItemCost)," ",a.jsxDEV("span",{className:"text-[9px] font-normal text-slate-400",children:"(Pond)"}'

    if target_inv_cost_col not in content:
        print("Error: target_inv_cost_col not found in bundle!")
        sys.exit(1)

    content = content.replace(target_inv_cost_col, replacement_inv_cost_col, 1)

    # In that same cost column, replace the single cost view and close the IIFE
    target_single_cost = 'Za($.costPerUnit)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2319,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2310,columnNumber:23},void 0)'
    replacement_single_cost = 'Za(activeItemCost)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2319,columnNumber:29},void 0)})(),void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2310,columnNumber:23},void 0)'

    if target_single_cost not in content:
        print("Error: target_single_cost not found in bundle!")
        sys.exit(1)

    content = content.replace(target_single_cost, replacement_single_cost, 1)
    print("✓ Successfully patched InventoryView cost column")

    # -------------------------------------------------------------
    # 8. InventoryView: ba (Open edit modal with branch price & cost)
    # -------------------------------------------------------------
    target_ba = 'ba=$=>{Le($),oa({sku:$.sku||"",barcode:$.barcode||"",name:$.name||"",category:$.category||ae[0]||"Ingredientes Frescos",productType:$.productType||"raw_ingredient",currentStock:$.currentStock!==void 0&&$.currentStock!==null?$.currentStock:"0",minStock:$.minStock!==void 0&&$.minStock!==null?$.minStock:"",optimalStock:$.optimalStock!==void 0&&$.optimalStock!==null?$.optimalStock:"",unit:$.unit||"unidades",costPerUnit:$.costPerUnit!==void 0&&$.costPerUnit!==null?$.costPerUnit:"",sellingPrice:Number($.selling_price??$.price??$.sellingPriceCUP??0)||($.sellingPrice!==void 0?$.sellingPrice:""),'
    replacement_ba = 'ba=$=>{const branchP=ve!=="all"&&$.branchPrices?.[ve]!==void 0?Number($.branchPrices[ve]):(Number($.selling_price??$.price??$.sellingPriceCUP??0)||($.sellingPrice!==void 0?$.sellingPrice:""));const branchC=ve!=="all"&&$.branchCosts?.[ve]!==void 0?Number($.branchCosts[ve]):($.costPerUnit!==void 0&&$.costPerUnit!==null?$.costPerUnit:"");Le($),oa({sku:$.sku||"",barcode:$.barcode||"",name:$.name||"",category:$.category||ae[0]||"Ingredientes Frescos",productType:$.productType||"raw_ingredient",currentStock:$.currentStock!==void 0&&$.currentStock!==null?$.currentStock:"0",minStock:$.minStock!==void 0&&$.minStock!==null?$.minStock:"",optimalStock:$.optimalStock!==void 0&&$.optimalStock!==null?$.optimalStock:"",unit:$.unit||"unidades",costPerUnit:branchC,sellingPrice:branchP,'

    if target_ba not in content:
        print("Error: target_ba not found in bundle!")
        sys.exit(1)

    content = content.replace(target_ba, replacement_ba, 1)
    print("✓ Successfully patched ba (open edit modal with branch price/cost)")

    # -------------------------------------------------------------
    # 9. InventoryView: Ha (Save edit modal with branchPrices & branchCosts)
    # -------------------------------------------------------------
    target_ha = 'if(It){const Pa=It.id,sa=Me,Xa=ka(),jt=Number(Ct.sellingPrice!==""?Ct.sellingPrice:Ct.selling_price||Ct.sellingPriceCUP||Ct.price||0),rt=Number(Ct.costPerUnit!==""?Ct.costPerUnit:Ct.cost_per_unit||Ct.cost||0),Ie=Number(Ct.taxPct!==""?Ct.taxPct:Ct.tax_rate||0),ha=It.warehousePrices?{...It.warehousePrices}:{};Object.keys(ha).forEach(ir=>{ha[ir]={...ha[ir],retailPriceCUP:jt,sellingPriceCUP:jt}});const Fa={...It,sku:mr,barcode:Ct.barcode.trim()||void 0,name:Ct.name.trim(),category:Ct.category,productType:Ct.productType,currentStock:sa,current_stock:sa,'
    replacement_ha = '''if(It){const Pa=It.id,sa=Me,Xa=ka(),jt=Number(Ct.sellingPrice!==""?Ct.sellingPrice:Ct.selling_price||Ct.sellingPriceCUP||Ct.price||0),rt=Number(Ct.costPerUnit!==""?Ct.costPerUnit:Ct.cost_per_unit||Ct.cost||0),Ie=Number(Ct.taxPct!==""?Ct.taxPct:Ct.tax_rate||0),ha=It.warehousePrices?{...It.warehousePrices}:{};Object.keys(ha).forEach(ir=>{ha[ir]={...ha[ir],retailPriceCUP:jt,sellingPriceCUP:jt}});const updBranchPrices=Object.assign({},It.branchPrices||{});const updBranchCosts=Object.assign({},It.branchCosts||{});if(ve!=="all"){updBranchPrices[ve]=jt;updBranchCosts[ve]=rt;}else{(s||[]).forEach(br=>{if(br.id){updBranchPrices[br.id]=jt;updBranchCosts[br.id]=rt;}});}const Fa={...It,sku:mr,barcode:Ct.barcode.trim()||void 0,name:Ct.name.trim(),category:Ct.category,productType:Ct.productType,currentStock:sa,current_stock:sa,branchPrices:updBranchPrices,branchCosts:updBranchCosts,'''

    if target_ha not in content:
        print("Error: target_ha not found in bundle!")
        sys.exit(1)

    content = content.replace(target_ha, replacement_ha, 1)
    print("✓ Successfully patched Ha (save edit modal with branchPrices & branchCosts)")

    # -------------------------------------------------------------
    # 10. Write patched content to file
    # -------------------------------------------------------------
    with open(BUNDLE_PATH, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"Patched bundle length: {len(content)}")
    print("Bundle patched successfully.")

if __name__ == '__main__':
    main()
