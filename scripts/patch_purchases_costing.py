#!/usr/bin/env python3
import os

BUNDLE_PATH = 'assets/index-DCC2oYkl.js'

with open(BUNDLE_PATH, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Locate T9e
idx_t9e_start = text.find('function T9e(e,t,r,n,s,o,l="main",d=350){')
assert idx_t9e_start != -1, "T9e start not found"

idx_t9e_end_anchor = ',affectedRecipesCount:V,newExpenseId:_}}'
idx_t9e_end = text.find(idx_t9e_end_anchor, idx_t9e_start)
assert idx_t9e_end != -1, "T9e end not found"
idx_t9e_end += len(idx_t9e_end_anchor)

clean_t9e = """function T9e(e, t, r, n, s, o, l = "main", d = 350) {
  if (e.status === "borrador") {
    const R = (e.items || []).map(G => `${G.name} (${G.quantity} ${G.unit})`).join(", "),
      B = {
        id: e.id || `inv-draft-${Date.now()}`,
        supplierName: e.supplierName || "Proveedor",
        invoiceNumber: e.invoiceNumber || e.purchaseNumber,
        category: e.categoryType === "materia_prima" ? "Materia Prima / Alimentos" : "Insumos & Útiles",
        issueDate: e.date,
        dueDate: e.dueDate || e.date,
        amount: e.totalAmount,
        status: "Pendiente",
        notes: `[BORRADOR Soluciones 360 - Pendiente Aprobación]: ${R}`
      };
    return {
      updatedInventory: t,
      updatedIngredients: r,
      updatedRecipes: n,
      updatedExpenses: s,
      updatedInvoices: [B, ...o],
      affectedRecipesCount: 0,
      newExpenseId: ""
    };
  }

  const u = e.destinationWarehouseId || e.branchId || l;
  const { proratedItems: p, batchesByItemId: f } = r9e(e, u, d);

  let activeValuationSetting = "dual";
  try {
    const rawSet = localStorage.getItem("bistro_settings");
    if (rawSet) {
      const sObj = JSON.parse(rawSet);
      if (sObj.inventoryValuation) activeValuationSetting = sObj.inventoryValuation;
    }
  } catch(err) {}

  let h = [...t], x = [...r];
  const updatedItemCosts = new Map();

  const localCleanId = id => String(id || "").replace(/^(row-inv-|row-bi-|row-rec-|inv_|ing_|elab-)/, "").trim();
  const localNorm = str => String(str || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();

  for (const R of p) {
    const rawName = (R.name || "").trim().toLowerCase();
    const normName = localNorm(rawName);
    const G = Number(R.effectiveUnitCostWithFreight ?? R.unitCost ?? 0);
    const purchaseQty = Number(R.quantity || 0);
    const F = R.matchedInventoryId || R.matchedIngredientId || R.id;
    const Y = f[F];

    const itemMethod = R.updateMethod || (activeValuationSetting === "weighted_average" ? "promedio_ponderado" : activeValuationSetting === "fifo" ? "fifo" : "ambos");

    let q = h.findIndex(O =>
      (R.matchedInventoryId && O.id === R.matchedInventoryId) ||
      (R.id && (O.id === R.id || localCleanId(O.id) === localCleanId(R.id))) ||
      localNorm(O.name) === normName
    );

    let finalCostForRecipes = G;

    if (q >= 0) {
      const O = h[q];
      const Z = Number(O.currentStock ?? O.current_stock ?? O.stock ?? 0);
      const z = Number(O.costPerUnit ?? O.cost_cup ?? O.costCUP ?? O.weightedCostCUP ?? 0);
      const ve = +(Z + purchaseQty).toFixed(4);
      const curBranchSt = Number(O.branchStock?.[u] ?? Z);
      const oe = +(curBranchSt + purchaseQty).toFixed(4);
      const be = Object.assign({}, O.branchStock || {}, {
        [u]: oe,
        ["branch-1792458194300-3i4l"]: +(Number(O.branchStock?.["branch-1792458194300-3i4l"] ?? curBranchSt) + (u === "branch-1792458194300-3i4l" ? purchaseQty : 0)).toFixed(4)
      });

      // Cálculo de Costo Promedio Ponderado (PMP)
      const validPrevStock = Math.max(0, Z);
      const validPrevCost = z > 0 ? z : G;
      const weightedCost = (validPrevStock + purchaseQty) > 0
        ? +(((validPrevStock * validPrevCost) + (purchaseQty * G)) / (validPrevStock + purchaseQty)).toFixed(4)
        : G;

      // Cálculo de Lotes FIFO
      const se = Y || {
        id: `lote-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        date: e.date || new Date().toISOString().split("T")[0],
        entryTimestamp: new Date(e.date || Date.now()).getTime() || Date.now(),
        quantityRemaining: purchaseQty,
        originalQuantity: purchaseQty,
        unitCostUSD: +(G / d).toFixed(4),
        unitCostCUP: G,
        costPerUnit: G,
        supplierName: e.supplierName || O.supplierName,
        invoiceRef: e.invoiceNumber || e.purchaseNumber || "",
        invoiceId: e.id || "",
        branchId: u,
        freightProratedPerUnit: R.freightProratedUnitCost || 0,
        expirationDate: R.expirationDate || O.expirationDate
      };
      const updatedBatches = [se, ...(Array.isArray(O.fifoBatches) ? O.fifoBatches : [])];
      const oldestActive = [...updatedBatches].reverse().find(b => Number(b.quantityRemaining || 0) > 0);
      const fifoActiveCost = oldestActive ? Number(oldestActive.unitCostCUP ?? oldestActive.costPerUnit ?? G) : G;

      // Asignación según método de valuación
      let De = weightedCost;
      if (itemMethod === "fifo") {
        De = fifoActiveCost;
        finalCostForRecipes = fifoActiveCost;
      } else if (itemMethod === "promedio_ponderado") {
        De = weightedCost;
        finalCostForRecipes = weightedCost;
      } else if (itemMethod === "ultimo_costo") {
        De = G;
        finalCostForRecipes = G;
      } else {
        // "ambos" / "dual": el costo base es ponderado, pero almacena y mantiene ambos
        De = weightedCost;
        finalCostForRecipes = weightedCost;
      }

      h[q] = Object.assign({}, O, {
        currentStock: ve,
        current_stock: ve,
        stock: ve,
        branchStock: be,
        costPerUnit: +De.toFixed(4),
        cost_per_unit: +De.toFixed(4),
        cost_cup: +De.toFixed(4),
        costCUP: +De.toFixed(4),
        weightedCostCUP: +weightedCost.toFixed(4),
        fifoCostCUP: +fifoActiveCost.toFixed(4),
        lastPurchaseCost: +G.toFixed(4),
        lastCost: +G.toFixed(4),
        totalValue: +(ve * De).toFixed(2),
        lastRestockedDate: e.date,
        expirationDate: R.expirationDate || O.expirationDate,
        supplierName: e.supplierName || O.supplierName,
        status: ve <= (O.minStock || 0) * 0.5 ? "critical" : ve <= (O.minStock || 0) ? "low" : "optimal",
        fifoBatches: updatedBatches
      });

      const pId = String(O.id);
      updatedItemCosts.set(pId, { cost: finalCostForRecipes, unit: O.unit });
      updatedItemCosts.set(localCleanId(pId), { cost: finalCostForRecipes, unit: O.unit });
      if (normName) updatedItemCosts.set(normName, { cost: finalCostForRecipes, unit: O.unit });

      dN({
        id: `kardex-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        timestamp: Date.now(),
        date: e.date,
        branchId: u,
        originType: "factura_compra",
        referenceDocumentId: e.id,
        referenceDocumentNumber: e.invoiceNumber || e.purchaseNumber,
        productId: O.id,
        productName: O.name,
        movementType: "entrada",
        quantity: purchaseQty,
        unit: O.unit,
        unitCostFifo: G,
        totalValue: +(purchaseQty * G).toFixed(2),
        stockBefore: Z,
        stockAfter: ve,
        operatorName: e.registeredBy || "Administración",
        details: `Recepción compra (${itemMethod.toUpperCase()}: PMP $${weightedCost}/u, FIFO $${fifoActiveCost}/u, Flete $${R.freightProratedUnitCost || 0}/u)`
      });
    } else {
      const isActivo = R.itemType === "activo_fijo", isUtil = R.itemType === "util_suministro";
      const z = Y || {
        id: `lote-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        date: e.date,
        entryTimestamp: new Date(e.date).getTime() || Date.now(),
        quantityRemaining: purchaseQty,
        originalQuantity: purchaseQty,
        unitCostUSD: +(G / d).toFixed(4),
        unitCostCUP: G,
        costPerUnit: G,
        supplierName: e.supplierName,
        invoiceRef: e.invoiceNumber || e.purchaseNumber,
        invoiceId: e.id,
        branchId: u,
        freightProratedPerUnit: R.freightProratedUnitCost || 0,
        expirationDate: R.expirationDate
      };
      const re = {
        id: `inv-item-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        sku: isActivo ? `ACT-${Date.now().toString().slice(-4)}` : `INS-${Date.now().toString().slice(-4)}`,
        name: R.name,
        category: isActivo ? "Productos Secos & Granos" : isUtil ? "Desechables & Packaging" : "Ingredientes Frescos",
        productType: isActivo ? "activo_fijo" : isUtil ? "supplies" : R.itemType === "producto_sellado" ? "sealed_canned" : "raw_ingredient",
        currentStock: purchaseQty,
        current_stock: purchaseQty,
        stock: purchaseQty,
        branchStock: { [u]: purchaseQty, ["branch-1792458194300-3i4l"]: purchaseQty },
        minStock: isActivo ? 1 : Math.max(2, Math.round(purchaseQty * 0.25)),
        optimalStock: isActivo ? 1 : Math.round(purchaseQty * 1.5),
        unit: R.unit || "unidades",
        costUSD: +(G / d).toFixed(4),
        costCUP: G,
        cost_cup: G,
        costPerUnit: G,
        cost_per_unit: G,
        weightedCostCUP: G,
        fifoCostCUP: G,
        lastPurchaseCost: G,
        totalValue: +(purchaseQty * G).toFixed(2),
        weightedCostUSD: +(G / d).toFixed(4),
        expirationDate: R.expirationDate,
        fifoBatches: [z],
        supplierName: e.supplierName,
        location: isActivo ? "Activos & Maquinaria" : isUtil ? "Zona Limpieza / Empaque" : "Almacén Seco",
        lastRestockedDate: e.date,
        status: "optimal"
      };
      h = [re, ...h];
      finalCostForRecipes = G;
      const pId = String(re.id);
      updatedItemCosts.set(pId, { cost: finalCostForRecipes, unit: re.unit });
      updatedItemCosts.set(localCleanId(pId), { cost: finalCostForRecipes, unit: re.unit });
      if (normName) updatedItemCosts.set(normName, { cost: finalCostForRecipes, unit: re.unit });

      dN({
        id: `kardex-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        timestamp: Date.now(),
        date: e.date,
        branchId: u,
        originType: "factura_compra",
        referenceDocumentId: e.id,
        referenceDocumentNumber: e.invoiceNumber || e.purchaseNumber,
        productId: re.id,
        productName: re.name,
        movementType: "entrada",
        quantity: purchaseQty,
        unit: re.unit,
        unitCostFifo: G,
        totalValue: +(purchaseQty * G).toFixed(2),
        stockBefore: 0,
        stockAfter: purchaseQty,
        operatorName: e.registeredBy || "Administración",
        details: "Alta de nuevo producto por factura de compra con lote FIFO y costeo ponderado"
      });
    }

    // Actualizar catálogo de materias primas / ingredientes (x)
    let ingIdx = x.findIndex(Z =>
      (R.matchedIngredientId && Z.id === R.matchedIngredientId) ||
      (R.id && (Z.id === R.id || localCleanId(Z.id) === localCleanId(R.id))) ||
      localNorm(Z.name) === normName
    );
    if (ingIdx >= 0) {
      const Z = x[ingIdx];
      const wasteFactor = Number(Z.wasteFactorPct || 5);
      const effCost = +(finalCostForRecipes / Math.max(0.01, 1 - wasteFactor / 100)).toFixed(5);
      x[ingIdx] = Object.assign({}, Z, {
        packageCost: +(finalCostForRecipes * (Z.packageSize || 1000)).toFixed(2),
        unitCost: +finalCostForRecipes.toFixed(5),
        effectiveUnitCost: effCost,
        supplierName: e.supplierName || Z.supplierName
      });
      const ingId = String(Z.id);
      updatedItemCosts.set(ingId, { cost: finalCostForRecipes, unit: Z.purchaseUnit || Z.unit });
      updatedItemCosts.set(localCleanId(ingId), { cost: finalCostForRecipes, unit: Z.purchaseUnit || Z.unit });
    } else if (R.itemType === "ingrediente" || e.categoryType === "materia_prima") {
      const Z = R.unit === "g" || R.unit === "ml" ? 1000 : 1;
      const z = 5;
      const effCost = +(finalCostForRecipes / (1 - z / 100)).toFixed(5);
      const oe = {
        id: `ing-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        name: R.name,
        category: "Jarabes, Salsas y Secos",
        purchaseUnit: R.unit || "kg",
        packageCost: +(finalCostForRecipes * Z).toFixed(2),
        packageSize: Z,
        unitCost: +finalCostForRecipes.toFixed(5),
        wasteFactorPct: z,
        effectiveUnitCost: effCost,
        supplierName: e.supplierName
      };
      x.push(oe);
      const ingId = String(oe.id);
      updatedItemCosts.set(ingId, { cost: finalCostForRecipes, unit: oe.purchaseUnit });
      updatedItemCosts.set(localCleanId(ingId), { cost: finalCostForRecipes, unit: oe.purchaseUnit });
    }
  }

  // Recálculo en cascada para TODAS las elaboraciones y sub-recetas
  let y = [...n];
  let V = 0;

  for (let pass = 0; pass < 3; pass++) {
    let anyChanged = false;
    y = y.map(R => {
      if (!R || !Array.isArray(R.ingredients) || R.ingredients.length === 0) return R;
      let recipeChanged = false;
      const updatedIngs = R.ingredients.map(F => {
        if (!F) return F;
        const fId = String(F.ingredientId || F.inventoryId || F.id || "");
        const fCid = localCleanId(fId);
        const fNorm = localNorm(F.ingredientName || F.name || "");

        const match = updatedItemCosts.get(fId) || updatedItemCosts.get(fCid) || (fNorm ? updatedItemCosts.get(fNorm) : null);
        if (match) {
          const factor = typeof getSafeUnitFactor === "function" ? getSafeUnitFactor(F.unit, match.unit) : 1;
          const wastePct = Number(F.wastePct || F.wasteFactorPct || 0);
          const baseCostPerUnit = (match.cost * factor) / Math.max(0.01, 1 - (wastePct / 100));
          const effCost = +(Number(F.quantity || 1) * baseCostPerUnit).toFixed(4);

          if (Math.abs(Number(F.effectiveCost || 0) - effCost) > 0.0001 || Math.abs(Number(F.costPerUnit || F.unit_cost || 0) - baseCostPerUnit) > 0.0001) {
            recipeChanged = true;
            anyChanged = true;
            return Object.assign({}, F, {
              unit_cost: +baseCostPerUnit.toFixed(4),
              costPerUnit: +baseCostPerUnit.toFixed(4),
              effectiveCost: effCost
            });
          }
        }
        return F;
      });

      if (recipeChanged) {
        V++;
        const sumIngsCost = updatedIngs.reduce((acc, it) => acc + Number(it.effectiveCost || it.cost || 0), 0);
        const packaging = Number(R.packagingCost || 0);
        const indirect = Number(R.indirectCosts || R.totalIndirectCost || 0);
        const labor = Number(R.laborCost || 0);
        const totalCost = +(sumIngsCost + packaging + indirect + labor).toFixed(4);
        const portionYield = Math.max(1e-4, Number(R.portionYield || R.portions || R.default_batch_yield || 1));
        const costPerPortion = +(totalCost / portionYield).toFixed(4);
        const sellingPrice = Number(R.sellingPrice || R.selling_price || R.sellingPriceCUP || R.selling_price_cup || 0);
        const foodCostPct = sellingPrice > 0 ? +((totalCost / sellingPrice) * 100).toFixed(1) : 0;
        const grossProfitPerUnit = +(sellingPrice - costPerPortion).toFixed(2);
        const marginPct = sellingPrice > 0 ? +(((sellingPrice - costPerPortion) / sellingPrice) * 100).toFixed(1) : 0;
        const suggestedPrice = R.targetFoodCostPct > 0 ? +(totalCost / (R.targetFoodCostPct / 100)).toFixed(2) : sellingPrice;

        const updatedR = Object.assign({}, R, {
          ingredients: updatedIngs,
          totalCost: totalCost,
          total_cost: totalCost,
          total_cost_cup: totalCost,
          costPerPortion: costPerPortion,
          cost_per_portion: costPerPortion,
          costPerUnit: costPerPortion,
          foodCostPct: foodCostPct,
          food_cost_pct: foodCostPct,
          grossProfitPerUnit: grossProfitPerUnit,
          marginPct: marginPct,
          margin_pct: marginPct,
          suggestedPrice: suggestedPrice
        });

        // Registrar costo de esta receta para sub-recetas
        const rId = String(R.id);
        updatedItemCosts.set(rId, { cost: costPerPortion, unit: R.unit || "porciones" });
        updatedItemCosts.set(localCleanId(rId), { cost: costPerPortion, unit: R.unit || "porciones" });
        if (R.name) updatedItemCosts.set(localNorm(R.name), { cost: costPerPortion, unit: R.unit || "porciones" });

        return updatedR;
      }
      return R;
    });

    if (!anyChanged) break;
  }

  // Actualizar los productos de tipo Elaboración en el inventario (h) para reflejar los nuevos costos
  y.forEach(rec => {
    const rCost = Number(rec.costPerPortion || rec.totalCost || 0);
    if (rCost <= 0) return;
    const rNorm = localNorm(rec.name);

    const elabIdx = h.findIndex(it =>
      it.id === rec.id ||
      localCleanId(it.id) === localCleanId(rec.id) ||
      it.recipe_id === rec.id ||
      localCleanId(it.recipe_id) === localCleanId(rec.id) ||
      ((it.productType === "elaborated" || it.category === "Elaboraciones" || it.is_produced_internally) && localNorm(it.name) === rNorm)
    );

    if (elabIdx >= 0) {
      const curElab = h[elabIdx];
      const elabStock = Number(curElab.currentStock ?? curElab.stock ?? 0);
      h[elabIdx] = Object.assign({}, curElab, {
        costPerUnit: rCost,
        cost_cup: rCost,
        costCUP: rCost,
        cost_per_unit: rCost,
        cost_per_portion: rCost,
        weightedCostCUP: rCost,
        totalCost: Number(rec.totalCost || rCost),
        total_cost: Number(rec.totalCost || rCost),
        totalValue: +(elabStock * rCost).toFixed(2),
        foodCostPct: rec.foodCostPct,
        grossProfitPerUnit: rec.grossProfitPerUnit
      });
    }
  });

  let j = "Costo de Bienes Vendidos (COGS / Insumos)";
  e.categoryType === "utiles_suministros" ? (j = "Suministros de Limpieza & Operativos") : e.categoryType === "activo_fijo" ? (j = "Mantenimiento & Reparación de Maquinaria") : e.categoryType === "servicios_mantenimiento" ? (j = "Servicios Públicos (Luz, Agua, Gas, Internet)") : e.categoryType === "otros_gastos" && (j = "Otros Gastos Operativos");
  const D = (e.items || []).map(R => `${R.name} (${R.quantity} ${R.unit})`).join(", ");
  const I = e.hasInvoice ? `Factura Fiscal: ${e.invoiceNumber || "S/N"}` : `Compra Informal / ${e.documentType === "vale_efectivo" ? "Vale Efectivo" : "Sin Factura"}`;
  const _ = `exp-purch-${Date.now()}`;
  const P = [
    {
      id: _,
      expenseNumber: e.purchaseNumber,
      date: e.date,
      category: j,
      payee: e.supplierName || "Proveedor Directo",
      concept: `[${I}] ${D.slice(0, 120)}`,
      amount: e.totalAmount,
      currencyCode: "CUP",
      amountCUP: e.totalAmount,
      amountUSD: +(e.totalAmount / d).toFixed(2),
      paymentMethod: e.paymentMethod,
      registeredBy: e.registeredBy || "Administración",
      status: e.paymentStatus,
      receiptUrl: e.receiptUrl,
      notes: `${e.notes || ""} | Modalidad: ${e.hasInvoice ? "Con Factura" : "Sin Factura"} | Categoría: ${e.categoryType}${e.shippingFreightCost ? ` | Flete Prorrateado: $${e.shippingFreightCost}` : ""}`
    },
    ...s
  ];
  let W = [...o];
  if (e.paymentStatus === "Pendiente" || e.paymentMethod === "Crédito Proveedor") {
    W = [
      {
        id: `inv-${Date.now()}`,
        supplierName: e.supplierName || "Proveedor",
        invoiceNumber: e.invoiceNumber || `COMP-${e.purchaseNumber}`,
        category: e.categoryType === "materia_prima" ? "Materia Prima / Alimentos" : e.categoryType === "activo_fijo" ? "Activos & Maquinaria" : "Insumos & Útiles",
        issueDate: e.date,
        dueDate: e.dueDate || e.date,
        amount: e.totalAmount,
        status: "Pendiente",
        notes: `Compra ${e.hasInvoice ? "con Factura" : "sin Factura"}: ${D}`
      },
      ...W
    ];
  }

  return {
    updatedInventory: h,
    updatedIngredients: x,
    updatedRecipes: y,
    updatedExpenses: P,
    updatedInvoices: W,
    affectedRecipesCount: V,
    newExpenseId: _
  };
}"""

text = text[:idx_t9e_start] + clean_t9e + text[idx_t9e_end:]
print("T9e replaced cleanly!")

# 2. Locate and enhance nn
idx_nn = text.find('nn=Te=>{')
assert idx_nn != -1, "nn start not found"

idx_nn_call_end = text.find('aa.registerPurchaseWithBranch({purchase:Te,branchId:He,branchName:$?.name||"Sucursal Destino",tenantId:aa.tenantId}).catch(pt=>console.warn("[App] registerPurchaseWithBranch error:",pt));', idx_nn)
assert idx_nn_call_end != -1, "registerPurchaseWithBranch in nn not found"
idx_nn_call_end += len('aa.registerPurchaseWithBranch({purchase:Te,branchId:He,branchName:$?.name||"Sucursal Destino",tenantId:aa.tenantId}).catch(pt=>console.warn("[App] registerPurchaseWithBranch error:",pt));')

enhanced_nn_core = """nn=Te=>{
  const He = Te.destinationWarehouseId || Te.branchId || N[0]?.id || "branch-main",
    $ = N.find(pt => pt.id === He),
    Me = T9e(Te, Ge, dt, ze, Dt, nt, He);
  it(Me.updatedInventory);
  Je(Me.updatedIngredients);
  mt(Me.updatedRecipes);
  Kt(Me.updatedExpenses);
  fe(Me.updatedInvoices);

  try {
    const invSer = JSON.stringify(Me.updatedInventory);
    localStorage.setItem("bistro_inventory", invSer);
    localStorage.setItem("cache_inventory", invSer);
    localStorage.setItem("contaresto_inventory_" + He, invSer);
    localStorage.setItem("contaresto_inventory_branch-1792458194300-3i4l", invSer);
    localStorage.setItem("contaresto_inventory_branch-main", invSer);
    localStorage.setItem("bistro_local_catalog_" + He, invSer);
    localStorage.setItem("bistro_local_catalog_branch-1792458194300-3i4l", invSer);
    localStorage.setItem("bistro_local_catalog_branch-main", invSer);
    localStorage.setItem("contaresto_catalog_items", invSer);

    const updatedBranchStock = {};
    Me.updatedInventory.forEach(it => {
      const rawId = String(it.id || it.item_id || "");
      const cid = cleanId(rawId);
      const st = Number(it.branchStock?.[He] ?? it.currentStock ?? it.current_stock ?? 0);
      updatedBranchStock[rawId] = st;
      updatedBranchStock[cid] = st;
      updatedBranchStock[`${He}_${rawId}`] = st;
      updatedBranchStock[`${He}_${cid}`] = st;
      updatedBranchStock[`branch-1792458194300-3i4l_${rawId}`] = st;
      updatedBranchStock[`branch-1792458194300-3i4l_${cid}`] = st;
    });
    localStorage.setItem("contaresto_branch_stock_" + He, JSON.stringify(updatedBranchStock));
    localStorage.setItem("contaresto_branch_stock_branch-1792458194300-3i4l", JSON.stringify(updatedBranchStock));

    const recSer = JSON.stringify(Me.updatedRecipes);
    localStorage.setItem("bistro_recipes", recSer);
    localStorage.setItem("cache_recipes", recSer);
    localStorage.setItem("local_recipes", recSer);

    const ingSer = JSON.stringify(Me.updatedIngredients);
    localStorage.setItem("bistro_ingredients", ingSer);

    if (typeof window !== "undefined" && window.__BISTRO_LOCAL_STORE__) {
      try { window.__BISTRO_LOCAL_STORE__.saveLocalInventory(He, Me.updatedInventory); } catch(e) {}
    }

    window.dispatchEvent(new CustomEvent("bistro_inventory_updated", { detail: Me.updatedInventory }));
    window.dispatchEvent(new CustomEvent("bistro_recipes_updated", { detail: Me.updatedRecipes }));
    window.dispatchEvent(new CustomEvent("bistro_branch_stock_updated", { detail: updatedBranchStock }));
    window.dispatchEvent(new CustomEvent("bistro_catalog_updated", { detail: { branchId: He, count: Me.updatedInventory.length } }));
  } catch(e) {
    console.warn("[App] Error persistiendo compra localmente:", e);
  }

  aa.registerPurchaseWithBranch({
    purchase: Te,
    branchId: He,
    branchName: $?.name || "Sucursal Destino",
    tenantId: aa.tenantId
  }).catch(pt => console.warn("[App] registerPurchaseWithBranch error:", pt));

  try {
    aa.saveProductsBatch(Me.updatedInventory).catch(pt => console.warn("[Supabase] inventory purchase sync:", pt));
    if (typeof aa.saveRecipesBatch === "function") {
      aa.saveRecipesBatch(Me.updatedRecipes).catch(pt => console.warn("[Supabase] recipes purchase sync:", pt));
    }
  } catch(e) {}
"""

text = text[:idx_nn] + enhanced_nn_core + text[idx_nn_call_end:]
print("nn replaced cleanly!")

with open(BUNDLE_PATH, 'w', encoding='utf-8') as f:
    f.write(text)

print("Saved updated assets/index-DCC2oYkl.js successfully!")
