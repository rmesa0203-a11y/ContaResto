#!/usr/bin/env python3
"""
Surgical patch for BistroConta POS (`assets/index-DCC2oYkl.js`):
Fixes branch unit conversion cost recalculation & self-healing when a product's
branch unit/conversion factor (e.g. 1 unidad = 15 tragos) is configured AFTER
stock transfers or entries have already been recorded at base-unit (bottle) cost.
"""

from pathlib import Path

BUNDLE = Path("assets/index-DCC2oYkl.js")
src = BUNDLE.read_text(encoding="utf-8")
orig_len = len(src)

def replace_exact(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 match, found {count}")
    return text.replace(old, new, 1)

# ---------------------------------------------------------------------------
# 1. Core Branch Unit Conversion Cost Helpers + Upgraded Resolvers
#    Replaces __BISTRO_RESOLVE_BRANCH_UNIT_COST__ and __BISTRO_SANITIZE_FIFO_BATCH_COST__
# ---------------------------------------------------------------------------
old_resolvers = (
    'window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=function(p,f){'
    'if(!p||typeof p!="object")return 0;'
    'var y=f&&f!=="all"?String(f):"";'
    'if(y){'
    'var N=Number(p.branchCosts&&p.branchCosts[y]);'
    'if(Number.isFinite(N)&&N>0)return N;'
    'var E=Number(p.branchWeightedCosts&&p.branchWeightedCosts[y]);'
    'if(Number.isFinite(E)&&E>0)return E;'
    'var g=Number(p.branchLastCosts&&p.branchLastCosts[y]);'
    'if(Number.isFinite(g)&&g>0)return g;'
    'var k=Number(p.branchUnitConversions&&p.branchUnitConversions[y]||p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].unitConversion||1),'
    'C=Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??0)||0;'
    'if(Number.isFinite(k)&&k>1&&C>0)return+(C/k).toFixed(4)}'
    'return Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??0)||0},'
    'window.__BISTRO_SANITIZE_FIFO_BATCH_COST__=function(p,f,y,N){'
    'var E=Number(p),g=Number(N)||0;'
    'if(!Number.isFinite(E)||E<=0)return g;'
    'var k=y&&y!=="all"?String(y):"";'
    'if(k&&f&&typeof f=="object"){'
    'var C=Number(f.branchUnitConversions&&f.branchUnitConversions[k]||f.warehousePrices&&f.warehousePrices[k]&&f.warehousePrices[k].unitConversion||1);'
    'if(Number.isFinite(C)&&C>1&&g>0&&E>g*Math.max(2,C*.4))return+(E/C).toFixed(4);'
    'if((!Number.isFinite(C)||C<=1)&&g>0&&f.branchUnitConversions&&typeof f.branchUnitConversions=="object"){'
    'var D=1;'
    'if(Object.keys(f.branchUnitConversions).forEach(function($){var I=Number(f.branchUnitConversions[$]||1);Number.isFinite(I)&&I>D&&(D=I)}),D>1&&E<g/Math.max(2,D*.4))return g}}'
    'return E},'
)

new_resolvers = (
    'window.__BISTRO_CANON_UNIT_SIMPLE__=function(u){'
    'if(window.__BISTRO_ELAB_ENGINE__&&typeof window.__BISTRO_ELAB_ENGINE__.canonUnit=="function")return window.__BISTRO_ELAB_ENGINE__.canonUnit(u);'
    'return String(u||"").toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").trim().replace(/s$/,"")},'
    'window.__BISTRO_GET_BRANCH_CONV_FACTOR__=function(p,f){'
    'if(!p||typeof p!="object"||!f||f==="all")return 1;'
    'var y=String(f);'
    'var bu=(p.branchUnits&&p.branchUnits[y])||(p.branch_units&&p.branch_units[y])||(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].unit)||"";'
    'var baseU=String(p.unit||"unidades");'
    'if(bu&&window.__BISTRO_CANON_UNIT_SIMPLE__(bu)===window.__BISTRO_CANON_UNIT_SIMPLE__(baseU))return 1;'
    'var raw=Number((p.branchUnitConversions&&p.branchUnitConversions[y])??(p.branch_unit_conversions&&p.branch_unit_conversions[y])??(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].unitConversion)??1);'
    'return Number.isFinite(raw)&&raw>0?raw:1},'
    'window.__BISTRO_RESOLVE_BASE_UNIT_COST__=function(p){'
    'if(!p||typeof p!="object")return{cost:0,fromFactor1Branch:!1};'
    'var bSet={};'
    '[p.branchCosts,p.branchWeightedCosts,p.branchLastCosts,p.branchStock,p.branchUnits,p.branchUnitConversions,p.branchFifoBatches].forEach(function(m){'
    'if(m&&typeof m=="object")Object.keys(m).forEach(function(k){if(k&&k!=="all"&&k!=="undefined"&&k!=="null")bSet[k]=1})});'
    'var f1StockCosts=[],f1AnyCosts=[];'
    'Object.keys(bSet).forEach(function(bk){'
    'var cf=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,bk);'
    'if(cf<=1.0001){'
    'var c=Number((p.branchCosts&&p.branchCosts[bk])??(p.branchWeightedCosts&&p.branchWeightedCosts[bk])??(p.branchLastCosts&&p.branchLastCosts[bk])??0);'
    'if(!(Number.isFinite(c)&&c>0)&&p.branchFifoBatches&&Array.isArray(p.branchFifoBatches[bk])){'
    'for(var bi=0;bi<p.branchFifoBatches[bk].length;bi++){'
    'var bt=p.branchFifoBatches[bk][bi];var bc=Number(bt&&(bt.unitCostCUP??bt.costPerUnit));'
    'if(Number.isFinite(bc)&&bc>0){c=bc;break}}}'
    'if(Number.isFinite(c)&&c>0){'
    'f1AnyCosts.push(c);'
    'if(Number(p.branchStock&&p.branchStock[bk]||0)>0)f1StockCosts.push(c)}}});'
    'if(f1StockCosts.length>0)return{cost:Math.max.apply(null,f1StockCosts),fromFactor1Branch:!0};'
    'if(f1AnyCosts.length>0)return{cost:Math.max.apply(null,f1AnyCosts),fromFactor1Branch:!0};'
    'var cands=[p.lastPurchaseCost,p.lastCost,p.costPerUnit,p.cost_per_unit,p.costCUP,p.cost_cup,p.weightedCostCUP].map(function(v){var n=Number(v);return Number.isFinite(n)&&n>0?n:0});'
    'var mx=Math.max.apply(null,cands.concat([0]));'
    'return{cost:mx,fromFactor1Branch:!1}},'
    'window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__=function(val,p,f,factorOpt){'
    'var c=Number(val);if(!Number.isFinite(c)||c<=0||!p||typeof p!="object"||!f||f==="all")return!1;'
    'var y=String(f);'
    'var k=Number.isFinite(Number(factorOpt))&&Number(factorOpt)>0?Number(factorOpt):window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,y);'
    'if(!(k>1.0001))return!1;'
    'var base=window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p);'
    'if(!(base.cost>0))return!1;'
    'var exp=base.cost/k;'
    'if(base.fromFactor1Branch){return c>=base.cost*.55&&c>exp*Math.max(1.8,k*.35)}'
    'var applied=p._branchCostConvApplied&&Number(p._branchCostConvApplied[y]);'
    'if(Number.isFinite(applied)&&Math.abs(applied-k)<1e-4)return!1;'
    'if(!(c>=base.cost*.65&&c>exp*Math.max(1.8,k*.35)))return!1;'
    'var sp=Number((p.branchPrices&&p.branchPrices[y])??(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].retailPriceCUP)??p.sellingPriceCUP??p.selling_price_cup??p.selling_price??0);'
    'if(Number.isFinite(sp)&&sp>0&&c>sp*1.15)return!0;'
    'var lp=Number(p.lastPurchaseCost??p.lastCost??0);'
    'if(Number.isFinite(lp)&&lp>0&&c>=lp*.65&&lp>exp*Math.max(1.8,k*.35))return!0;'
    'var bu=String((p.branchUnits&&p.branchUnits[y])||(p.warehousePrices&&p.warehousePrices[y]&&p.warehousePrices[y].unit)||"");'
    'var baseU=String(p.unit||"");'
    'var isBig=/unidad|botella|caja|paquete|bolsa|^kg$|^l$|litro/i.test(baseU);'
    'var isSmall=/trago|porci|gramo|^g$|^ml$|onza|^oz$|cigarro|suelto|vaso|copa|taza/i.test(bu);'
    'if(isBig&&isSmall&&Math.abs(c-base.cost)/base.cost<0.25)return!0;'
    'return!1},'
    'window.__BISTRO_CORRECT_BRANCH_COST__=function(val,p,f){'
    'var c=Number(val);if(!Number.isFinite(c)||c<=0)return 0;'
    'if(!p||typeof p!="object"||!f||f==="all")return c;'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,f);'
    'if(k>1.0001&&window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c,p,f,k)){return+(c/k).toFixed(4)}'
    'return c},'
    'window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__=function(p){'
    'if(!p||typeof p!="object")return p;'
    'var bSet={};'
    '[p.branchUnitConversions,p.branch_unit_conversions,p.warehousePrices,p.branchCosts,p.branchWeightedCosts,p.branchLastCosts,p.branchFifoBatches].forEach(function(m){'
    'if(m&&typeof m=="object")Object.keys(m).forEach(function(k){if(k&&k!=="all"&&k!=="undefined"&&k!=="null")bSet[k]=1})});'
    'var changed=!1;'
    'var nextCosts=p.branchCosts&&typeof p.branchCosts=="object"?Object.assign({},p.branchCosts):null;'
    'var nextWCosts=p.branchWeightedCosts&&typeof p.branchWeightedCosts=="object"?Object.assign({},p.branchWeightedCosts):null;'
    'var nextLCosts=p.branchLastCosts&&typeof p.branchLastCosts=="object"?Object.assign({},p.branchLastCosts):null;'
    'var nextBFifo=p.branchFifoBatches&&typeof p.branchFifoBatches=="object"?Object.assign({},p.branchFifoBatches):null;'
    'var nextFifo=Array.isArray(p.fifoBatches)?p.fifoBatches.slice():null;'
    'var nextApplied=Object.assign({},p._branchCostConvApplied||{});'
    'Object.keys(bSet).forEach(function(bk){'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,bk);'
    'if(!(k>1.0001))return;'
    'var brChanged=!1;'
    'if(nextCosts&&nextCosts[bk]!==void 0){var c1=Number(nextCosts[bk]);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c1,p,bk,k)){nextCosts[bk]=+(c1/k).toFixed(4);brChanged=!0}}'
    'if(nextWCosts&&nextWCosts[bk]!==void 0){var c2=Number(nextWCosts[bk]);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c2,p,bk,k)){nextWCosts[bk]=+(c2/k).toFixed(4);brChanged=!0}}'
    'if(nextLCosts&&nextLCosts[bk]!==void 0){var c3=Number(nextLCosts[bk]);if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(c3,p,bk,k)){nextLCosts[bk]=+(c3/k).toFixed(4);brChanged=!0}}'
    'if(nextBFifo&&Array.isArray(nextBFifo[bk])){'
    'var bMod=!1;'
    'var nb=nextBFifo[bk].map(function(b){'
    'if(!b||typeof b!="object")return b;'
    'var bc=Number(b.unitCostCUP??b.costPerUnit??0);'
    'if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(bc,p,bk,k)){'
    'bMod=!0;var nc=+(bc/k).toFixed(4);var bu=Number(b.unitCostUSD||0);'
    'return Object.assign({},b,{unitCostCUP:nc,costPerUnit:nc,unitCostUSD:bu>0?+(bu/k).toFixed(4):b.unitCostUSD})}'
    'return b});'
    'if(bMod){nextBFifo[bk]=nb;brChanged=!0}}'
    'if(nextFifo){'
    'for(var fi=0;fi<nextFifo.length;fi++){'
    'var fb=nextFifo[fi];'
    'if(fb&&typeof fb=="object"&&String(fb.branchId||"")===bk){'
    'var fbc=Number(fb.unitCostCUP??fb.costPerUnit??0);'
    'if(window.__BISTRO_IS_UNCONVERTED_BRANCH_COST__(fbc,p,bk,k)){'
    'var nfc=+(fbc/k).toFixed(4);var fbu=Number(fb.unitCostUSD||0);'
    'nextFifo[fi]=Object.assign({},fb,{unitCostCUP:nfc,costPerUnit:nfc,unitCostUSD:fbu>0?+(fbu/k).toFixed(4):fb.unitCostUSD});brChanged=!0}}}}'
    'if(brChanged){nextApplied[bk]=k;changed=!0}});'
    'if(!changed)return p;'
    'var out=Object.assign({},p,{_branchCostConvApplied:nextApplied});'
    'if(nextCosts)out.branchCosts=nextCosts;'
    'if(nextWCosts)out.branchWeightedCosts=nextWCosts;'
    'if(nextLCosts)out.branchLastCosts=nextLCosts;'
    'if(nextBFifo)out.branchFifoBatches=nextBFifo;'
    'if(nextFifo)out.fifoBatches=nextFifo;'
    'if(typeof window.__BISTRO_CALC_ITEM_VALUATION__=="function"){out.totalValue=window.__BISTRO_CALC_ITEM_VALUATION__(out,"all")}'
    'return out},'
    'window.__BISTRO_SANITIZE_INV_LIST__=function(list){'
    'if(!Array.isArray(list))return[];'
    'return list.filter(function(it){return it&&typeof it=="object"}).map(function(it){return window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__(it)})},'
    'window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=function(p,f){'
    'if(!p||typeof p!="object")return 0;'
    'var y=f&&f!=="all"?String(f):"";'
    'if(y){'
    'var N=Number(p.branchCosts&&p.branchCosts[y]);'
    'if(Number.isFinite(N)&&N>0)return window.__BISTRO_CORRECT_BRANCH_COST__(N,p,y);'
    'var E=Number(p.branchWeightedCosts&&p.branchWeightedCosts[y]);'
    'if(Number.isFinite(E)&&E>0)return window.__BISTRO_CORRECT_BRANCH_COST__(E,p,y);'
    'var g=Number(p.branchLastCosts&&p.branchLastCosts[y]);'
    'if(Number.isFinite(g)&&g>0)return window.__BISTRO_CORRECT_BRANCH_COST__(g,p,y);'
    'var k=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,y),'
    'C=window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p).cost||Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??0)||0;'
    'if(Number.isFinite(k)&&k>1&&C>0)return+(C/k).toFixed(4)}'
    'return Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??0)||0},'
    'window.__BISTRO_SANITIZE_FIFO_BATCH_COST__=function(p,f,y,N){'
    'var E=Number(p),g=Number(N)||0;'
    'if(!Number.isFinite(E)||E<=0)return g;'
    'var k=y&&y!=="all"?String(y):"";'
    'if(k&&f&&typeof f=="object"){'
    'var C=window.__BISTRO_GET_BRANCH_CONV_FACTOR__(f,k);'
    'if(Number.isFinite(C)&&C>1){'
    'var Ecorr=window.__BISTRO_CORRECT_BRANCH_COST__(E,f,k);'
    'if(Ecorr!==E)return Ecorr;'
    'var gCorr=g>0?window.__BISTRO_CORRECT_BRANCH_COST__(g,f,k):0;'
    'if(gCorr>0&&E>gCorr*Math.max(2,C*.4))return+(E/C).toFixed(4)}'
    'if((!Number.isFinite(C)||C<=1)&&g>0&&f.branchUnitConversions&&typeof f.branchUnitConversions=="object"){'
    'var D=1;'
    'if(Object.keys(f.branchUnitConversions).forEach(function($){var I=Number(f.branchUnitConversions[$]||1);Number.isFinite(I)&&I>D&&(D=I)}),D>1&&E<g/Math.max(2,D*.4))return g}}'
    'return E},'
)

src = replace_exact(src, old_resolvers, new_resolvers, "1. Core Helpers & Resolvers")

# ---------------------------------------------------------------------------
# 2. Upgrade window.__BISTRO_CALC_VALUATION__ single-branch cost & batch resolution
# ---------------------------------------------------------------------------
old_calc_val_single = (
    '// Single-branch (or zero-branch-stock fallback) valuation\n'
    '  var N=window.__BISTRO_GET_BRANCH_BATCHES__?window.__BISTRO_GET_BRANCH_BATCHES__(p,f):[];\n'
    '  var E=N.filter(function(ce){return Number(ce.quantityRemaining!=null?ce.quantityRemaining:ce.quantity||0)>0&&Number(ce.unitCostCUP!=null?ce.unitCostCUP:ce.costPerUnit||0)>0});\n'
    '  var g=N.filter(function(ce){return Number(ce.unitCostCUP!=null?ce.unitCostCUP:ce.costPerUnit||0)>0});\n\n'
    '  var brCost=!isAll&&p&&p.branchCosts&&p.branchCosts[f]!==void 0?_n(p.branchCosts[f]):0;\n'
    '  var brWCost=!isAll&&p&&p.branchWeightedCosts&&p.branchWeightedCosts[f]!==void 0?_n(p.branchWeightedCosts[f]):0;\n'
    '  var brLCost=!isAll&&p&&p.branchLastCosts&&p.branchLastCosts[f]!==void 0?_n(p.branchLastCosts[f]):0;\n'
    '  var globCost=_n(p&&(p.costPerUnit||p.cost_cup||p.costCUP||p.weightedCostCUP));\n'
    '  var k=brCost||brWCost||globCost;\n\n'
    '  // Batch weighted average & distinct costs\n'
    '  var D=0,$=0,I={},T=E.length>0?E:g;\n'
    '  for(var L=0;L<T.length;L++){\n'
    '    var M=Math.max(0,Number(T[L].quantityRemaining!=null?T[L].quantityRemaining:T[L].originalQuantity!=null?T[L].originalQuantity:T[L].quantity||0));\n'
    '    var H=Number(T[L].unitCostCUP!=null?T[L].unitCostCUP:T[L].costPerUnit||0);\n'
    '    if(H>0){I[H.toFixed(4)]=1;if(M>0){D+=M;$+=M*H}}\n'
    '  }\n'
    '  var batchW=D>0?_r4($/D):0;\n'
    '  var P=Object.keys(I).length;\n\n'
    '  // 1. Ponderado (CPP) unit cost\n'
    '  var wUnit=0;\n'
    '  if(E.length>0&&batchW>0){\n'
    '    wUnit=batchW;\n'
    '  }else if(brWCost>0){\n'
    '    wUnit=brWCost;\n'
    '  }else if(brCost>0){\n'
    '    wUnit=brCost;\n'
    '  }else if(isAll&&_n(p&&p.weightedCostCUP)>0){\n'
    '    wUnit=_n(p.weightedCostCUP);\n'
    '  }else if(batchW>0){\n'
    '    wUnit=batchW;\n'
    '  }else{\n'
    '    wUnit=k;\n'
    '  }\n\n'
    '  // 2. FIFO (PEPS) unit cost (oldest active batch cost)\n'
    '  var fUnit=k;\n'
    '  if(E.length>0){\n'
    '    fUnit=_n(E[0].unitCostCUP!=null?E[0].unitCostCUP:E[0].costPerUnit)||k;\n'
    '  }else if(g.length>0){\n'
    '    fUnit=_n(g[0].unitCostCUP!=null?g[0].unitCostCUP:g[0].costPerUnit)||k;\n'
    '  }else if(!isAll&&(brCost>0||brWCost>0)){\n'
    '    fUnit=brCost||brWCost;\n'
    '  }else if(isAll&&_n(p&&p.fifoCostCUP)>0){\n'
    '    fUnit=_n(p.fifoCostCUP);\n'
    '  }else{\n'
    '    fUnit=wUnit;\n'
    '  }\n\n'
    '  // 3. Último Costo (Last purchase / replacement cost)\n'
    '  var newestBatchCost=E.length>0?_n(E[E.length-1].unitCostCUP!=null?E[E.length-1].unitCostCUP:E[E.length-1].costPerUnit):(g.length>0?_n(g[g.length-1].unitCostCUP!=null?g[g.length-1].unitCostCUP:g[g.length-1].costPerUnit):0);\n'
    '  var realBatches=(E.length>0?E:g).filter(function(b){return b&&b.invoiceRef!=="AUTO-SYNC"&&String(b.id||"").indexOf("lote-guard-")!==0});\n'
    '  var realNewestBatchCost=realBatches.length>0?_n(realBatches[realBatches.length-1].unitCostCUP!=null?realBatches[realBatches.length-1].unitCostCUP:realBatches[realBatches.length-1].costPerUnit):0;\n'
    '  var globLast=_n(p&&(p.lastPurchaseCost||p.lastCost));\n'
    '  var lUnit=0;\n'
    '  if(brLCost>0){\n'
    '    lUnit=brLCost;\n'
    '  }else if(realNewestBatchCost>0){\n'
    '    lUnit=realNewestBatchCost;\n'
    '  }else if(!isAll&&(brCost>0||brWCost>0)){\n'
    '    // Only use globLast for a specific branch if branch does NOT have a different unit conversion/cost scale\n'
    '    var baseBr=brCost||brWCost;\n'
    '    if(globLast>0&&baseBr>0&&Math.abs(globLast-baseBr)/Math.max(globLast,baseBr)<0.35){\n'
    '      lUnit=globLast;\n'
    '    }else{\n'
    '      lUnit=baseBr;\n'
    '    }\n'
    '  }else if(globLast>0){\n'
    '    lUnit=globLast;\n'
    '  }else{\n'
    '    lUnit=wUnit;\n'
    '  }\n\n'
    '  var B=Math.max(0,Number(y??0)||0);\n'
    '  var wVal=_r2(B*wUnit);\n'
    '  var lVal=_r2(B*lUnit);\n'
    '  var fVal=_r2(B*fUnit);\n'
    '  if(B>0&&E.length>0){\n'
    '    var he=B,we=0;\n'
    '    for(var te=0;te<E.length&&he>0;te++){\n'
    '      var se=Math.max(0,Number(E[te].quantityRemaining!=null?E[te].quantityRemaining:E[te].quantity||0));\n'
    '      var z=_n(E[te].unitCostCUP!=null?E[te].unitCostCUP:E[te].costPerUnit)||fUnit;\n'
    '      var Z=Math.min(he,se);\n'
    '      we+=Z*z;he-=Z;\n'
    '    }\n'
    '    if(he>0)we+=he*(newestBatchCost||fUnit);\n'
    '    fVal=_r2(we);\n'
    '  }'
)

new_calc_val_single = (
    '// Single-branch (or zero-branch-stock fallback) valuation\n'
    '  var _cf=!isAll&&window.__BISTRO_GET_BRANCH_CONV_FACTOR__?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(p,f):1;\n'
    '  var _fixC=function(v){var x=_n(v);if(x<=0)return 0;return !isAll&&_cf>1.0001&&window.__BISTRO_CORRECT_BRANCH_COST__?window.__BISTRO_CORRECT_BRANCH_COST__(x,p,f):x};\n'
    '  var N=window.__BISTRO_GET_BRANCH_BATCHES__?window.__BISTRO_GET_BRANCH_BATCHES__(p,f):[];\n'
    '  var E=N.filter(function(ce){return Number(ce.quantityRemaining!=null?ce.quantityRemaining:ce.quantity||0)>0&&Number(ce.unitCostCUP!=null?ce.unitCostCUP:ce.costPerUnit||0)>0});\n'
    '  var g=N.filter(function(ce){return Number(ce.unitCostCUP!=null?ce.unitCostCUP:ce.costPerUnit||0)>0});\n\n'
    '  var brCost=!isAll&&p&&p.branchCosts&&p.branchCosts[f]!==void 0?_fixC(p.branchCosts[f]):0;\n'
    '  var brWCost=!isAll&&p&&p.branchWeightedCosts&&p.branchWeightedCosts[f]!==void 0?_fixC(p.branchWeightedCosts[f]):0;\n'
    '  var brLCost=!isAll&&p&&p.branchLastCosts&&p.branchLastCosts[f]!==void 0?_fixC(p.branchLastCosts[f]):0;\n'
    '  var globBase=!isAll&&_cf>1.0001&&window.__BISTRO_RESOLVE_BASE_UNIT_COST__?window.__BISTRO_RESOLVE_BASE_UNIT_COST__(p).cost:0;\n'
    '  var globCost=_n(p&&(p.costPerUnit||p.cost_cup||p.costCUP||p.weightedCostCUP));\n'
    '  var globScaled=!isAll&&_cf>1.0001?(globBase>0?_r4(globBase/_cf):(globCost>0?_fixC(globCost):0)):globCost;\n'
    '  var k=brCost||brWCost||globScaled;\n\n'
    '  // Batch weighted average & distinct costs\n'
    '  var D=0,$=0,I={},T=E.length>0?E:g;\n'
    '  for(var L=0;L<T.length;L++){\n'
    '    var M=Math.max(0,Number(T[L].quantityRemaining!=null?T[L].quantityRemaining:T[L].originalQuantity!=null?T[L].originalQuantity:T[L].quantity||0));\n'
    '    var H=_fixC(T[L].unitCostCUP!=null?T[L].unitCostCUP:T[L].costPerUnit||0);\n'
    '    if(H>0){I[H.toFixed(4)]=1;if(M>0){D+=M;$+=M*H}}\n'
    '  }\n'
    '  var batchW=D>0?_r4($/D):0;\n'
    '  var P=Object.keys(I).length;\n\n'
    '  // 1. Ponderado (CPP) unit cost\n'
    '  var wUnit=0;\n'
    '  if(E.length>0&&batchW>0){\n'
    '    wUnit=batchW;\n'
    '  }else if(brWCost>0){\n'
    '    wUnit=brWCost;\n'
    '  }else if(brCost>0){\n'
    '    wUnit=brCost;\n'
    '  }else if(isAll&&_n(p&&p.weightedCostCUP)>0){\n'
    '    wUnit=_n(p.weightedCostCUP);\n'
    '  }else if(batchW>0){\n'
    '    wUnit=batchW;\n'
    '  }else{\n'
    '    wUnit=k;\n'
    '  }\n\n'
    '  // 2. FIFO (PEPS) unit cost (oldest active batch cost)\n'
    '  var fUnit=k;\n'
    '  if(E.length>0){\n'
    '    fUnit=_fixC(E[0].unitCostCUP!=null?E[0].unitCostCUP:E[0].costPerUnit)||k;\n'
    '  }else if(g.length>0){\n'
    '    fUnit=_fixC(g[0].unitCostCUP!=null?g[0].unitCostCUP:g[0].costPerUnit)||k;\n'
    '  }else if(!isAll&&(brCost>0||brWCost>0)){\n'
    '    fUnit=brCost||brWCost;\n'
    '  }else if(isAll&&_n(p&&p.fifoCostCUP)>0){\n'
    '    fUnit=_n(p.fifoCostCUP);\n'
    '  }else{\n'
    '    fUnit=wUnit;\n'
    '  }\n\n'
    '  // 3. Último Costo (Last purchase / replacement cost)\n'
    '  var newestBatchCost=E.length>0?_fixC(E[E.length-1].unitCostCUP!=null?E[E.length-1].unitCostCUP:E[E.length-1].costPerUnit):(g.length>0?_fixC(g[g.length-1].unitCostCUP!=null?g[g.length-1].unitCostCUP:g[g.length-1].costPerUnit):0);\n'
    '  var realBatches=(E.length>0?E:g).filter(function(b){return b&&b.invoiceRef!=="AUTO-SYNC"&&String(b.id||"").indexOf("lote-guard-")!==0});\n'
    '  var realNewestBatchCost=realBatches.length>0?_fixC(realBatches[realBatches.length-1].unitCostCUP!=null?realBatches[realBatches.length-1].unitCostCUP:realBatches[realBatches.length-1].costPerUnit):0;\n'
    '  var globLast=_fixC(p&&(p.lastPurchaseCost||p.lastCost));\n'
    '  var lUnit=0;\n'
    '  if(brLCost>0){\n'
    '    lUnit=brLCost;\n'
    '  }else if(realNewestBatchCost>0){\n'
    '    lUnit=realNewestBatchCost;\n'
    '  }else if(!isAll&&(brCost>0||brWCost>0)){\n'
    '    var baseBr=brCost||brWCost;\n'
    '    if(globLast>0&&baseBr>0&&Math.abs(globLast-baseBr)/Math.max(globLast,baseBr)<0.35){\n'
    '      lUnit=globLast;\n'
    '    }else{\n'
    '      lUnit=baseBr;\n'
    '    }\n'
    '  }else if(globLast>0){\n'
    '    lUnit=globLast;\n'
    '  }else{\n'
    '    lUnit=wUnit;\n'
    '  }\n\n'
    '  var B=Math.max(0,Number(y??0)||0);\n'
    '  var wVal=_r2(B*wUnit);\n'
    '  var lVal=_r2(B*lUnit);\n'
    '  var fVal=_r2(B*fUnit);\n'
    '  if(B>0&&E.length>0){\n'
    '    var he=B,we=0;\n'
    '    for(var te=0;te<E.length&&he>0;te++){\n'
    '      var se=Math.max(0,Number(E[te].quantityRemaining!=null?E[te].quantityRemaining:E[te].quantity||0));\n'
    '      var z=_fixC(E[te].unitCostCUP!=null?E[te].unitCostCUP:E[te].costPerUnit)||fUnit;\n'
    '      var Z=Math.min(he,se);\n'
    '      we+=Z*z;he-=Z;\n'
    '    }\n'
    '    if(he>0)we+=he*(newestBatchCost||fUnit);\n'
    '    fVal=_r2(we);\n'
    '  }'
)

src = replace_exact(src, old_calc_val_single, new_calc_val_single, "2. __BISTRO_CALC_VALUATION__ single-branch")

# ---------------------------------------------------------------------------
# 3. Upgrade window.__BISTRO_CALC_ITEM_VALUATION__ cost lookup k(O)
# ---------------------------------------------------------------------------
old_item_val_k = (
    'k=function(O){'
    'if(O&&O!=="all"){'
    'var P=Number(p.branchCosts?.[O]??0);if(Number.isFinite(P)&&P>0)return P;'
    'var q=Number(p.branchWeightedCosts?.[O]??0);if(Number.isFinite(q)&&q>0)return q}'
    'var A=Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??p.weightedCostCUP??p.unitCost??0);'
    'return Number.isFinite(A)&&A>0?A:0}'
)

new_item_val_k = (
    'k=function(O){'
    'if(O&&O!=="all"&&typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"){'
    'var _rc=Number(window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(p,O));'
    'if(Number.isFinite(_rc)&&_rc>0)return _rc}'
    'if(O&&O!=="all"){'
    'var P=Number(p.branchCosts?.[O]??0);if(Number.isFinite(P)&&P>0)return P;'
    'var q=Number(p.branchWeightedCosts?.[O]??0);if(Number.isFinite(q)&&q>0)return q}'
    'var A=Number(p.costPerUnit??p.cost_per_unit??p.costCUP??p.cost_cup??p.weightedCostCUP??p.unitCost??0);'
    'return Number.isFinite(A)&&A>0?A:0}'
)

src = replace_exact(src, old_item_val_k, new_item_val_k, "3. __BISTRO_CALC_ITEM_VALUATION__")

# ---------------------------------------------------------------------------
# 4. Upgrade __BISTRO_ACCOUNTING_GUARDS__ inventory payload guard o(N, E)
# ---------------------------------------------------------------------------
old_guard_conv = (
    'if(k.branchUnits&&typeof k.branchUnits=="object"&&O>0){'
    'const P=Object.assign({},k.branchUnitConversions||{});'
    'Object.keys(k.branchUnits).forEach(q=>{'
    'const A=String(k.branchUnits[q]||""),B=Number(k.branchCosts?.[q]??k.branchWeightedCosts?.[q]??0)||0,Q=Number(P[q]||1);'
    'if(a.test(H)&&t.test(A)&&Q<=1&&B>0&&B<O*.5){const ee=Math.round(O/B);ee>=2&&ee<=1e4&&(P[q]=ee)}}),'
    'k.branchUnitConversions=P}'
    'if(M.size>0){const P={},q={},A=[];let B=0,Q=0;'
    'if(M.forEach(ee=>{'
    'let he=Number(T[ee]??0);Number.isFinite(he)||(he=0),!D&&he<0&&(he=0),he=+he.toFixed(4),P[ee]=he;'
    'const we=Number(k.branchCosts?.[ee]??k.branchWeightedCosts?.[ee]??O)||0;'
    'B+=he,Q+=he*we;'
    'let se=(Array.isArray(L[ee])?L[ee]:[]).filter(z=>z&&typeof z=="object").map(z=>{'
    'const Z=Number(z.quantityRemaining??z.quantity??0),ce=Number(z.unitCostCUP??z.costPerUnit??we)||we;'
)

new_guard_conv = (
    'if(k.branchUnits&&typeof k.branchUnits=="object"&&O>0){'
    'const P=Object.assign({},k.branchUnitConversions||{});'
    'Object.keys(k.branchUnits).forEach(q=>{'
    'const A=String(k.branchUnits[q]||""),B=Number(k.branchCosts?.[q]??k.branchWeightedCosts?.[q]??0)||0,Q=Number(P[q]||1);'
    'if(a.test(H)&&t.test(A)&&Q<=1&&B>0&&B<O*.5){const ee=Math.round(O/B);ee>=2&&ee<=1e4&&(P[q]=ee)}}),'
    'k.branchUnitConversions=P}'
    'if(typeof window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__=="function"){'
    'const _normK=window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__(k);'
    'if(_normK&&_normK!==k){Object.assign(k,_normK);if(_normK.branchFifoBatches)Object.assign(L,_normK.branchFifoBatches)}}'
    'if(M.size>0){const P={},q={},A=[];let B=0,Q=0;'
    'if(M.forEach(ee=>{'
    'let he=Number(T[ee]??0);Number.isFinite(he)||(he=0),!D&&he<0&&(he=0),he=+he.toFixed(4),P[ee]=he;'
    'const we=(typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(k,ee):0)||Number(k.branchCosts?.[ee]??k.branchWeightedCosts?.[ee]??O)||0;'
    'B+=he,Q+=he*we;'
    'let se=(Array.isArray(L[ee])?L[ee]:[]).filter(z=>z&&typeof z=="object").map(z=>{'
    'const Z=Number(z.quantityRemaining??z.quantity??0),_rawCe=Number(z.unitCostCUP??z.costPerUnit??we)||we,ce=(typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"?window.__BISTRO_CORRECT_BRANCH_COST__(_rawCe,k,ee):_rawCe)||we;'
)

src = replace_exact(src, old_guard_conv, new_guard_conv, "4. __BISTRO_ACCOUNTING_GUARDS__ o(N,E)")

# ---------------------------------------------------------------------------
# 5. Upgrade SupabaseService.getInventory to normalize items immediately on pull
# ---------------------------------------------------------------------------
old_getinv_return = (
    'try{r&&r!=="all"&&window.__BISTRO_LOCAL_STORE__&&window.__BISTRO_LOCAL_STORE__.saveLocalInventory(r,y),'
    'typeof localStorage<"u"&&Object.entries(f).forEach(([N,E])=>{try{const g=JSON.parse(localStorage.getItem(`contaresto_branch_stock_${N}`)||"{}");localStorage.setItem(`contaresto_branch_stock_${N}`,JSON.stringify({...g,...E}))}catch{}})}catch{}'
    'return this._markTableFetch("inventory",!0),this.setLocalCache("inventory",y),y}'
)

new_getinv_return = (
    'if(typeof window<"u"&&typeof window.__BISTRO_SANITIZE_INV_LIST__=="function"){y=window.__BISTRO_SANITIZE_INV_LIST__(y)}'
    'try{r&&r!=="all"&&window.__BISTRO_LOCAL_STORE__&&window.__BISTRO_LOCAL_STORE__.saveLocalInventory(r,y),'
    'typeof localStorage<"u"&&Object.entries(f).forEach(([N,E])=>{try{const g=JSON.parse(localStorage.getItem(`contaresto_branch_stock_${N}`)||"{}");localStorage.setItem(`contaresto_branch_stock_${N}`,JSON.stringify({...g,...E}))}catch{}})}catch{}'
    'return this._markTableFetch("inventory",!0),this.setLocalCache("inventory",y),y}'
)

src = replace_exact(src, old_getinv_return, new_getinv_return, "5. SupabaseService.getInventory normalize")

# ---------------------------------------------------------------------------
# 6. Upgrade InventoryView.tsx Edit Open (use corrected branch cost resolver)
# ---------------------------------------------------------------------------
old_edit_open_cost = (
    'costPerUnit:Me!=="all"&&Ye.branchCosts?.[ra]!==void 0?Ye.branchCosts[ra]:Ye.costPerUnit!==void 0&&Ye.costPerUnit!==null?Ye.costPerUnit:""'
)

new_edit_open_cost = (
    'costPerUnit:Me!=="all"?(typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(Ye,ra):(Ye.branchCosts?.[ra]!==void 0?Ye.branchCosts[ra]:Ye.costPerUnit??"")):(Ye.costPerUnit!==void 0&&Ye.costPerUnit!==null?Ye.costPerUnit:"")'
)

src = replace_exact(src, old_edit_open_cost, new_edit_open_cost, "6. InventoryView Edit Open cost")

# ---------------------------------------------------------------------------
# 7. Upgrade InventoryView.tsx Save Edit (rescale branchCosts, branchWeightedCosts,
#    branchLastCosts, branchFifoBatches, fifoBatches on conversion factor change,
#    preserve base-unit costPerUnit, and self-heal already-stale costs)
# ---------------------------------------------------------------------------
old_edit_save = (
    'const ba=Object.assign({},st.branchCosts||{}),dt=Object.assign({},st.branchUnits||st.branch_units||{}),Qt=Object.assign({},st.branchUnitConversions||st.branch_unit_conversions||{}),ca=Mr=>window.__BISTRO_ELAB_ENGINE__?.canonUnit?window.__BISTRO_ELAB_ENGINE__.canonUnit(Mr):String(Mr||"").toLowerCase().trim(),K=String(le.unit||"unidades").trim();'
    'if((A&&A.length>0?A:c||[]).forEach(Mr=>{'
    'if(!Mr||!Mr.id)return;'
    'const Br=le.branchUnits?.[Mr.id],fn=Br&&String(Br).trim()?String(Br).trim():dt[Mr.id]||K,Or=Number(le.branchUnitConversions?.[Mr.id]??Qt[Mr.id]??1),Mn=ca(fn)===ca(K)?1:Number.isFinite(Or)&&Or>0?+Or.toFixed(6):1;'
    'dt[Mr.id]=fn,Qt[Mr.id]=Mn;'
    'const tn=le.branchPrices?.[Mr.id],bn=tn!==void 0&&tn!==""&&!isNaN(Number(tn))?Number(tn):Mr.id===Me?Fe:Ta[Mr.id]!==void 0?Number(Ta[Mr.id]):Fe;'
    'Ta[Mr.id]=bn,Me==="all"?ba[Mr.id]===void 0&&(ba[Mr.id]=He):Mr.id===Me&&(ba[Mr.id]=He),Ht[Mr.id]={...Ht[Mr.id]||{},retailPriceCUP:bn,sellingPriceCUP:bn,unit:fn,unitConversion:Mn}}),Me&&Me!=="all"){'
    'const Mr=le.branchUnits?.[Me],Br=Mr&&String(Mr).trim()?String(Mr).trim():dt[Me]||K,fn=Number(le.branchUnitConversions?.[Me]??Qt[Me]??1),Or=ca(Br)===ca(K)?1:Number.isFinite(fn)&&fn>0?+fn.toFixed(6):1;'
    'Ta[Me]=Fe,ba[Me]=He,dt[Me]=Br,Qt[Me]=Or,Ht[Me]={...Ht[Me]||{},retailPriceCUP:Fe,sellingPriceCUP:Fe,unit:Br,unitConversion:Or}}'
    'const _e=Me!=="all"?Me:typeof localStorage<"u"&&(localStorage.getItem("selected_branch_id")||localStorage.getItem("active_branch_id"))||A[0]?.id||"branch-1792458194300-3i4l",'
    'Ze=window.__BISTRO_NORM_BRANCH_STOCK__(st.branchStock,null,null);'
    'A.forEach(Mr=>{const Br=String(Mr.id),fn=String(sa).replace(/^(inv_|ing_)/,"");Ze[Br]===void 0&&Z[`${Br}_${sa}`]!==void 0?Ze[Br]=Number(Z[`${Br}_${sa}`]):Ze[Br]===void 0&&Z[`${Br}_${fn}`]!==void 0&&(Ze[Br]=Number(Z[`${Br}_${fn}`]))});'
    'const Nt=Math.max(0,Number(Ze[_e]??0)),Et=st.branchCosts?.[_e]!==void 0?Number(st.branchCosts[_e]):Number(st.costPerUnit??st.cost_cup??st.costCUP??0),St=st.branchWeightedCosts?.[_e]!==void 0&&Number(st.branchWeightedCosts[_e])>0?Number(st.branchWeightedCosts[_e]):Et;'
    'Ze[_e]=Math.max(0,Number(Er));'
    'const vt=window.__BISTRO_CALC_CONSOLIDATED__(Ze,A.map(Mr=>String(Mr.id))),'
    'Ca=window.__BISTRO_GET_BRANCH_BATCHES__?window.__BISTRO_GET_BRANCH_BATCHES__(st,_e).map(Mr=>({...Mr})):[],'
    'Xt=(Array.isArray(st.fifoBatches)?st.fifoBatches:[]).filter(Mr=>Mr&&Mr.branchId&&Mr.branchId!==_e);'
    'let la=Object.assign({},st.branchFifoBatches||{}),Sa=Array.isArray(st.fifoBatches)?[...st.fifoBatches]:[],Zt=Object.assign({},st.branchWeightedCosts||{}),Da=Object.assign({},st.branchLastCosts||{}),hr=He;'
    'if(Er>Nt&&He>0&&Nt>0&&Math.abs(He-Et)>=.01){'
    'const Mr=+(Er-Nt).toFixed(4);'
    'Ca.reduce((Or,Mn)=>Or+Math.max(0,Number(Mn.quantityRemaining??Mn.quantity??0)),0)<=1e-4&&Et>0&&Ca.push({id:`lote-init-${_e}-${Date.now()-1}`,date:st.lastRestockedDate||"2020-01-01",entryTimestamp:Date.parse(st.lastRestockedDate||"")||Date.now()-864e5,originalQuantity:Nt,quantityRemaining:Nt,quantity:Nt,unitCostUSD:+(Et/(Yt||970)).toFixed(4),unitCostCUP:Et,costPerUnit:Et,supplierName:st.supplierName||"Stock Inicial",branchId:_e}),'
    'Ca.push({id:`lote-edit-${Date.now()}-${Math.random().toString(36).slice(2,6)}`,date:le.lastRestockedDate||(typeof window<"u"&&window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__():new Date().toISOString().split("T")[0]),entryTimestamp:Date.now(),originalQuantity:Mr,quantityRemaining:Mr,quantity:Mr,unitCostUSD:+(He/(Yt||970)).toFixed(4),unitCostCUP:He,costPerUnit:He,supplierName:le.supplierName.trim()||st.supplierName||"Entrada Stock",branchId:_e});'
    'const fn=window.__BISTRO_SORT_FIFO_ASC__?window.__BISTRO_SORT_FIFO_ASC__(Ca):Ca;'
    'la[_e]=fn,Sa=window.__BISTRO_SORT_FIFO_ASC__?window.__BISTRO_SORT_FIFO_ASC__([...Xt,...fn]):[...Xt,...fn],'
    'hr=+((Nt*(St>0?St:He)+Mr*He)/Er).toFixed(4),Zt[_e]=hr,Da[_e]=+He.toFixed(4),ba[_e]=hr}'
    'else He>0&&(Da[_e]=+He.toFixed(4),Ca.length<=1&&(Zt[_e]=+He.toFixed(4)));'
    'const mr=window.__BISTRO_CALC_VALUATION__?window.__BISTRO_CALC_VALUATION__({...st,branchFifoBatches:la,fifoBatches:Sa,branchWeightedCosts:Zt,branchCosts:ba},"all",vt):{weightedUnitCost:hr,fifoUnitCost:hr},'
    'mn={...st,sku:Ia,barcode:le.barcode.trim()||void 0,name:le.name.trim(),category:le.category,productType:le.productType,currentStock:vt,current_stock:vt,branchPrices:Ta,branch_prices:Ta,branchCosts:ba,branchWeightedCosts:Zt,branchLastCosts:Da,branchFifoBatches:la,fifoBatches:Sa,branchUnits:dt,branchUnitConversions:Qt,branchStock:Ze,minStock:ra,optimalStock:ka,unit:le.unit,cost_per_unit:mr.weightedUnitCost,costPerUnit:mr.weightedUnitCost,costCUP:mr.weightedUnitCost,weightedCostCUP:mr.weightedUnitCost,fifoCostCUP:mr.fifoUnitCost,costUSD:me,selling_price:Fe,price:Fe,sellingPriceCUP:Fe,sellingPrice:Fe,selling_price_cup:Fe>0?Fe:null,sellingPriceUSD:Le>0?Le:void 0,wholesalePriceCUP:Bt,wholesalePriceUSD:$a,wholesale_price:Bt,tax_rate:ea,taxPct:ea,taxIncluded:!0,finalPriceWithTax:Fe,totalValue:window.__BISTRO_CALC_ITEM_VALUATION__?window.__BISTRO_CALC_ITEM_VALUATION__({id:st.id,branchStock:Ze,branchCosts:ba,branchWeightedCosts:Zt,costPerUnit:mr.weightedUnitCost,costCUP:mr.weightedUnitCost},"all"):+(vt*He).toFixed(2),'
)

# Notice the prefix in bundle might be `,ba=Object.assign` (part of a multi-const declaration)
old_edit_save_actual = old_edit_save.replace("const ba=", ",ba=", 1)
if old_edit_save in src:
    target_edit_save = old_edit_save
    prefix_ba = "const ba="
elif old_edit_save_actual in src:
    target_edit_save = old_edit_save_actual
    prefix_ba = ",ba="
else:
    raise RuntimeError("Could not locate exact InventoryView edit save anchor")

new_edit_save = (
    prefix_ba + 'Object.assign({},st.branchCosts||{}),'
    'dt=Object.assign({},st.branchUnits||st.branch_units||{}),'
    'Qt=Object.assign({},st.branchUnitConversions||st.branch_unit_conversions||{}),'
    '_prevQt=Object.assign({},Qt),'
    '_appliedConvMap=Object.assign({},st._branchCostConvApplied||{}),'
    '_convRatios={},'
    '_origHeForMe=Me&&Me!=="all"?(typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(st,Me):Number(st.branchCosts?.[Me]??st.costPerUnit??0)):Number(st.costPerUnit??0),'
    '_rawPrevBrCostMe=Me&&Me!=="all"?Number(st.branchCosts?.[Me]??st.costPerUnit??0):Number(st.costPerUnit??0),'
    '_baseCostOrig=(typeof window.__BISTRO_RESOLVE_BASE_UNIT_COST__=="function"?window.__BISTRO_RESOLVE_BASE_UNIT_COST__(st).cost:0)||Number(st.costPerUnit??st.cost_cup??st.costCUP??0)||0,'
    'ca=Mr=>window.__BISTRO_ELAB_ENGINE__?.canonUnit?window.__BISTRO_ELAB_ENGINE__.canonUnit(Mr):String(Mr||"").toLowerCase().trim(),'
    'K=String(le.unit||"unidades").trim();'
    'let _effHe=He;'
    'if((A&&A.length>0?A:c||[]).forEach(Mr=>{'
    'if(!Mr||!Mr.id)return;'
    'const _oldF=Number(_prevQt[Mr.id]??st.warehousePrices?.[Mr.id]?.unitConversion??1)||1;'
    'const Br=le.branchUnits?.[Mr.id],fn=Br&&String(Br).trim()?String(Br).trim():dt[Mr.id]||K,Or=Number(le.branchUnitConversions?.[Mr.id]??Qt[Mr.id]??1),Mn=ca(fn)===ca(K)?1:Number.isFinite(Or)&&Or>0?+Or.toFixed(6):1;'
    'dt[Mr.id]=fn,Qt[Mr.id]=Mn;'
    'const _fChanged=Math.abs(Mn-_oldF)>1e-6&&_oldF>0&&Mn>0;'
    'if(_fChanged){const _rat=_oldF/Mn;_convRatios[Mr.id]=_rat;_appliedConvMap[Mr.id]=Mn;'
    'const _curBrC=Number(ba[Mr.id]??(_baseCostOrig>0?_baseCostOrig/_oldF:He));'
    'if(Mr.id===Me){if(Math.abs(He-_origHeForMe)<0.01||Math.abs(He-_rawPrevBrCostMe)<0.01){_effHe=+(He*_rat).toFixed(4)}ba[Mr.id]=_effHe}'
    'else if(Number.isFinite(_curBrC)&&_curBrC>0){ba[Mr.id]=+(_curBrC*_rat).toFixed(4)}}'
    'const tn=le.branchPrices?.[Mr.id],bn=tn!==void 0&&tn!==""&&!isNaN(Number(tn))?Number(tn):Mr.id===Me?Fe:Ta[Mr.id]!==void 0?Number(Ta[Mr.id]):Fe;'
    'Ta[Mr.id]=bn;'
    'if(!_fChanged){Me==="all"?ba[Mr.id]===void 0&&(ba[Mr.id]=Mn>1.0001&&_baseCostOrig>0?+(_baseCostOrig/Mn).toFixed(4):He):Mr.id===Me&&(ba[Mr.id]=_effHe)}'
    'Ht[Mr.id]={...Ht[Mr.id]||{},retailPriceCUP:bn,sellingPriceCUP:bn,unit:fn,unitConversion:Mn}}),Me&&Me!=="all"){'
    'const _oldFMe=Number(_prevQt[Me]??st.warehousePrices?.[Me]?.unitConversion??1)||1;'
    'const Mr=le.branchUnits?.[Me],Br=Mr&&String(Mr).trim()?String(Mr).trim():dt[Me]||K,fn=Number(le.branchUnitConversions?.[Me]??Qt[Me]??1),Or=ca(Br)===ca(K)?1:Number.isFinite(fn)&&fn>0?+fn.toFixed(6):1;'
    'if(!_convRatios[Me]&&Math.abs(Or-_oldFMe)>1e-6&&_oldFMe>0&&Or>0){const _rat=_oldFMe/Or;_convRatios[Me]=_rat;_appliedConvMap[Me]=Or;if(Math.abs(He-_origHeForMe)<0.01||Math.abs(He-_rawPrevBrCostMe)<0.01){_effHe=+(He*_rat).toFixed(4)}}'
    'Ta[Me]=Fe,ba[Me]=_effHe,dt[Me]=Br,Qt[Me]=Or,Ht[Me]={...Ht[Me]||{},retailPriceCUP:Fe,sellingPriceCUP:Fe,unit:Br,unitConversion:Or}}'
    'const _e=Me!=="all"?Me:typeof localStorage<"u"&&(localStorage.getItem("selected_branch_id")||localStorage.getItem("active_branch_id"))||A[0]?.id||"branch-1792458194300-3i4l",'
    'Ze=window.__BISTRO_NORM_BRANCH_STOCK__(st.branchStock,null,null);'
    'A.forEach(Mr=>{const Br=String(Mr.id),fn=String(sa).replace(/^(inv_|ing_)/,"");Ze[Br]===void 0&&Z[`${Br}_${sa}`]!==void 0?Ze[Br]=Number(Z[`${Br}_${sa}`]):Ze[Br]===void 0&&Z[`${Br}_${fn}`]!==void 0&&(Ze[Br]=Number(Z[`${Br}_${fn}`]))});'
    'let la=Object.assign({},st.branchFifoBatches||{}),Sa=Array.isArray(st.fifoBatches)?[...st.fifoBatches]:[],Zt=Object.assign({},st.branchWeightedCosts||{}),Da=Object.assign({},st.branchLastCosts||{});'
    'Object.keys(_convRatios).forEach(_cbId=>{'
    'const _rat=_convRatios[_cbId];'
    'if(Zt[_cbId]!==void 0&&Number(Zt[_cbId])>0)Zt[_cbId]=+(Number(Zt[_cbId])*_rat).toFixed(4);'
    'if(Da[_cbId]!==void 0&&Number(Da[_cbId])>0)Da[_cbId]=+(Number(Da[_cbId])*_rat).toFixed(4);'
    'if(Array.isArray(la[_cbId])){la[_cbId]=la[_cbId].map(_b=>{if(!_b||typeof _b!="object")return _b;const _bc=Number(_b.unitCostCUP??_b.costPerUnit??0);const _bu=Number(_b.unitCostUSD||0);return _bc>0?{..._b,unitCostCUP:+(_bc*_rat).toFixed(4),costPerUnit:+(_bc*_rat).toFixed(4),unitCostUSD:_bu>0?+(_bu*_rat).toFixed(4):_b.unitCostUSD}:_b})}'
    'Sa=Sa.map(_b=>{if(!_b||typeof _b!="object"||String(_b.branchId||"")!==String(_cbId))return _b;const _bc=Number(_b.unitCostCUP??_b.costPerUnit??0);const _bu=Number(_b.unitCostUSD||0);return _bc>0?{..._b,unitCostCUP:+(_bc*_rat).toFixed(4),costPerUnit:+(_bc*_rat).toFixed(4),unitCostUSD:_bu>0?+(_bu*_rat).toFixed(4):_b.unitCostUSD}:_b})});'
    'const Nt=Math.max(0,Number(Ze[_e]??0)),Et=ba[_e]!==void 0?Number(ba[_e]):Number(st.costPerUnit??st.cost_cup??st.costCUP??0),St=Zt[_e]!==void 0&&Number(Zt[_e])>0?Number(Zt[_e]):Et;'
    'Ze[_e]=Math.max(0,Number(Er));'
    'const vt=window.__BISTRO_CALC_CONSOLIDATED__(Ze,A.map(Mr=>String(Mr.id))),'
    '_stForBatches={...st,branchFifoBatches:la,fifoBatches:Sa,branchCosts:ba,branchWeightedCosts:Zt,branchLastCosts:Da,branchUnits:dt,branchUnitConversions:Qt,_branchCostConvApplied:_appliedConvMap},'
    'Ca=window.__BISTRO_GET_BRANCH_BATCHES__?window.__BISTRO_GET_BRANCH_BATCHES__(_stForBatches,_e).map(Mr=>({...Mr})):[],'
    'Xt=Sa.filter(Mr=>Mr&&Mr.branchId&&Mr.branchId!==_e);'
    'let hr=_effHe;'
    'if(Er>Nt&&_effHe>0&&Nt>0&&Math.abs(_effHe-Et)>=.01){'
    'const Mr=+(Er-Nt).toFixed(4);'
    'Ca.reduce((Or,Mn)=>Or+Math.max(0,Number(Mn.quantityRemaining??Mn.quantity??0)),0)<=1e-4&&Et>0&&Ca.push({id:`lote-init-${_e}-${Date.now()-1}`,date:st.lastRestockedDate||"2020-01-01",entryTimestamp:Date.parse(st.lastRestockedDate||"")||Date.now()-864e5,originalQuantity:Nt,quantityRemaining:Nt,quantity:Nt,unitCostUSD:+(Et/(Yt||970)).toFixed(4),unitCostCUP:Et,costPerUnit:Et,supplierName:st.supplierName||"Stock Inicial",branchId:_e}),'
    'Ca.push({id:`lote-edit-${Date.now()}-${Math.random().toString(36).slice(2,6)}`,date:le.lastRestockedDate||(typeof window<"u"&&window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__():new Date().toISOString().split("T")[0]),entryTimestamp:Date.now(),originalQuantity:Mr,quantityRemaining:Mr,quantity:Mr,unitCostUSD:+(_effHe/(Yt||970)).toFixed(4),unitCostCUP:_effHe,costPerUnit:_effHe,supplierName:le.supplierName.trim()||st.supplierName||"Entrada Stock",branchId:_e});'
    'const fn=window.__BISTRO_SORT_FIFO_ASC__?window.__BISTRO_SORT_FIFO_ASC__(Ca):Ca;'
    'la[_e]=fn,Sa=window.__BISTRO_SORT_FIFO_ASC__?window.__BISTRO_SORT_FIFO_ASC__([...Xt,...fn]):[...Xt,...fn],'
    'hr=+((Nt*(St>0?St:_effHe)+Mr*_effHe)/Er).toFixed(4),Zt[_e]=hr,Da[_e]=+_effHe.toFixed(4),ba[_e]=hr}'
    'else if(_effHe>0&&Me!=="all"){Da[_e]=+_effHe.toFixed(4),Ca.length<=1&&(Zt[_e]=+_effHe.toFixed(4));if(Ca.length===1&&_convRatios[_e]){la[_e]=Ca.map(Mr=>({...Mr,unitCostCUP:+_effHe.toFixed(4),costPerUnit:+_effHe.toFixed(4),unitCostUSD:+(_effHe/(Yt||970)).toFixed(4)}));Sa=window.__BISTRO_SORT_FIFO_ASC__?window.__BISTRO_SORT_FIFO_ASC__([...Xt,...la[_e]]):[...Xt,...la[_e]]}}'
    'else if(He>0&&Me==="all"&&!_convRatios[_e]&&Number(Qt[_e]||1)<=1.0001){Da[_e]=+He.toFixed(4),Ca.length<=1&&(Zt[_e]=+He.toFixed(4))}'
    'const _preNorm={...st,branchFifoBatches:la,fifoBatches:Sa,branchWeightedCosts:Zt,branchLastCosts:Da,branchCosts:ba,branchUnits:dt,branchUnitConversions:Qt,branchStock:Ze,_branchCostConvApplied:_appliedConvMap};'
    'const _healed=typeof window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__=="function"?window.__BISTRO_NORMALIZE_BRANCH_UNIT_COSTS__(_preNorm):_preNorm;'
    'la=_healed.branchFifoBatches||la,Sa=_healed.fifoBatches||Sa,Zt=_healed.branchWeightedCosts||Zt,Da=_healed.branchLastCosts||Da,ba=_healed.branchCosts||ba;'
    'const _appliedFinal=_healed._branchCostConvApplied||_appliedConvMap;'
    'const mr=window.__BISTRO_CALC_VALUATION__?window.__BISTRO_CALC_VALUATION__({..._healed,branchFifoBatches:la,fifoBatches:Sa,branchWeightedCosts:Zt,branchCosts:ba},"all",vt):{weightedUnitCost:hr,fifoUnitCost:hr};'
    'const _hasAnyFrac=Object.values(Qt).some(_f=>Number(_f)>1.0001);'
    'const _f1Base=(()=>{if(!_hasAnyFrac)return 0;const _rb=window.__BISTRO_RESOLVE_BASE_UNIT_COST__?window.__BISTRO_RESOLVE_BASE_UNIT_COST__({...st,branchCosts:ba,branchWeightedCosts:Zt,branchLastCosts:Da,branchUnits:dt,branchUnitConversions:Qt,branchStock:Ze}):null;return _rb&&_rb.fromFactor1Branch&&_rb.cost>0?_rb.cost:0})();'
    'const _savedBaseCost=Me==="all"&&He>0?+He.toFixed(4):(_f1Base>0?_f1Base:(_hasAnyFrac&&_baseCostOrig>0?_baseCostOrig:mr.weightedUnitCost));'
    'const mn={...st,sku:Ia,barcode:le.barcode.trim()||void 0,name:le.name.trim(),category:le.category,productType:le.productType,currentStock:vt,current_stock:vt,branchPrices:Ta,branch_prices:Ta,branchCosts:ba,branchWeightedCosts:Zt,branchLastCosts:Da,branchFifoBatches:la,fifoBatches:Sa,branchUnits:dt,branchUnitConversions:Qt,_branchCostConvApplied:_appliedFinal,branchStock:Ze,minStock:ra,optimalStock:ka,unit:le.unit,cost_per_unit:_savedBaseCost,costPerUnit:_savedBaseCost,costCUP:_savedBaseCost,weightedCostCUP:_savedBaseCost,fifoCostCUP:_hasAnyFrac?_savedBaseCost:mr.fifoUnitCost,costUSD:+(_savedBaseCost/(Yt||970)).toFixed(4),selling_price:Fe,price:Fe,sellingPriceCUP:Fe,sellingPrice:Fe,selling_price_cup:Fe>0?Fe:null,sellingPriceUSD:Le>0?Le:void 0,wholesalePriceCUP:Bt,wholesalePriceUSD:$a,wholesale_price:Bt,tax_rate:ea,taxPct:ea,taxIncluded:!0,finalPriceWithTax:Fe,totalValue:window.__BISTRO_CALC_ITEM_VALUATION__?window.__BISTRO_CALC_ITEM_VALUATION__({id:st.id,unit:le.unit,branchStock:Ze,branchCosts:ba,branchWeightedCosts:Zt,branchUnits:dt,branchUnitConversions:Qt,_branchCostConvApplied:_appliedFinal,costPerUnit:_savedBaseCost,costCUP:_savedBaseCost},"all"):+(vt*_effHe).toFixed(2),'
)

src = replace_exact(src, target_edit_save, new_edit_save, "7. InventoryView Save Edit rescale & base cost preservation")

# ---------------------------------------------------------------------------
# 8. Upgrade TransfersView Execution (prevent origin batch leak, use resolved
#    dest branch cost, preserve base-unit costPerUnit when dest is fractional)
# ---------------------------------------------------------------------------
old_transfer_exec = (
    'jr=Number(vr.branchCosts?.[J]??(Ra>0?Number(vr.costPerUnit??vr.costCUP??st)/Ra:rt));'
    'let Sr="dual";try{const xr=localStorage.getItem("bistro_inventory_valuation_method")||localStorage.getItem("inventory_valuation_method");if(xr)Sr=xr;else{const Vr=localStorage.getItem("bistro_settings");if(Vr){const Aa=JSON.parse(Vr);Aa.inventoryValuation&&(Sr=Aa.inventoryValuation)}}}catch{}'
    'const Gr=Xa+pa>0?+((Xa*jr+pa*rt)/(Xa+pa)).toFixed(4):rt,'
    'Sn=(Array.isArray(vr.branchFifoBatches?.[J])?[...vr.branchFifoBatches[J]]:Array.isArray(vr.fifoBatches)?[...vr.fifoBatches]:[]).filter(xr=>xr&&typeof xr=="object"),'
)

new_transfer_exec = (
    'jr=(typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(vr,J):0)||Number(vr.branchCosts?.[J]??(Ra>0?Number(vr.costPerUnit??vr.costCUP??st)/Ra:rt));'
    'let Sr="dual";try{const xr=localStorage.getItem("bistro_inventory_valuation_method")||localStorage.getItem("inventory_valuation_method");if(xr)Sr=xr;else{const Vr=localStorage.getItem("bistro_settings");if(Vr){const Aa=JSON.parse(Vr);Aa.inventoryValuation&&(Sr=Aa.inventoryValuation)}}}catch{}'
    'const Gr=Xa+pa>0?+((Xa*jr+pa*rt)/(Xa+pa)).toFixed(4):rt,'
    'Sn=(Array.isArray(vr.branchFifoBatches?.[J])?[...vr.branchFifoBatches[J]]:Array.isArray(vr.fifoBatches)?vr.fifoBatches.filter(xr=>xr&&String(xr.branchId||"")===String(J)):[]).filter(xr=>xr&&typeof xr=="object").map(xr=>{const _xc=Number(xr.unitCostCUP??xr.costPerUnit??0);const _fx=typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"&&_xc>0?window.__BISTRO_CORRECT_BRANCH_COST__(_xc,vr,J):_xc;return _fx!==_xc?{...xr,unitCostCUP:_fx,costPerUnit:_fx}:xr}),'
)

src = replace_exact(src, old_transfer_exec, new_transfer_exec, "8a. TransfersView dest batch isolation & cost resolution")

old_transfer_ret = (
    ',sr=localStorage.getItem("selected_branch_id")||"branch-1792458194300-3i4l",lr=J===sr,ar=J==="branch-main";'
    'return{...vr,branchStock:qe,branchCosts:et,branchPrices:Rt,branchFifoBatches:ga,currentStock:Object.values(qe).reduce((xr,Vr)=>xr+(Number(Vr)||0),0),costPerUnit:lr||ar?tt:vr.costPerUnit??tt,cost_cup:lr||ar?tt:vr.cost_cup??tt,costCUP:lr||ar?tt:vr.costCUP??tt'
)

new_transfer_ret = (
    ',sr=localStorage.getItem("selected_branch_id")||"branch-1792458194300-3i4l",_destCf=typeof window.__BISTRO_GET_BRANCH_CONV_FACTOR__=="function"?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(vr,J):1,lr=J===sr&&_destCf<=1.0001,ar=J==="branch-main"&&_destCf<=1.0001,'
    '_nextWCosts=Object.assign({},vr.branchWeightedCosts||{},{[J]:Gr}),_nextLCosts=Object.assign({},vr.branchLastCosts||{},{[J]:rt});'
    'return{...vr,branchStock:qe,branchCosts:et,branchWeightedCosts:_nextWCosts,branchLastCosts:_nextLCosts,branchPrices:Rt,branchFifoBatches:ga,currentStock:Object.values(qe).reduce((xr,Vr)=>xr+(Number(Vr)||0),0),costPerUnit:lr||ar?tt:vr.costPerUnit??tt,cost_cup:lr||ar?tt:vr.cost_cup??tt,costCUP:lr||ar?tt:vr.costCUP??tt'
)

src = replace_exact(src, old_transfer_ret, new_transfer_ret, "8b. TransfersView preserve base costPerUnit for fractional dest")

# ---------------------------------------------------------------------------
# 9. Upgrade InventoryView Stock Adjustment (preserve base costPerUnit when ra is fractional)
# ---------------------------------------------------------------------------
old_stock_adj = (
    'dt=window.__BISTRO_CALC_VALUATION__?window.__BISTRO_CALC_VALUATION__({..._t,branchFifoBatches:He,fifoBatches:ea,branchWeightedCosts:Ht,branchCosts:Ta},"all",me):{weightedUnitCost:nn,fifoUnitCost:Fe},'
    'Qt={..._t,currentStock:me,current_stock:me,stock:me,branchStock:Ia,branchFifoBatches:He,fifoBatches:ea,branchWeightedCosts:Ht,branchCosts:Ta,branchLastCosts:ba,costPerUnit:dt.weightedUnitCost,cost_cup:dt.weightedUnitCost,costCUP:dt.weightedUnitCost,weightedCostCUP:dt.weightedUnitCost,fifoCostCUP:dt.fifoUnitCost,costUSD:+(dt.weightedUnitCost/(window.__BISTRO_GET_USD_RATE__?window.__BISTRO_GET_USD_RATE__(Yt):970)).toFixed(4),totalValue:window.__BISTRO_CALC_ITEM_VALUATION__?window.__BISTRO_CALC_ITEM_VALUATION__({id:_t.id,branchStock:Ia,branchCosts:Ta,branchWeightedCosts:Ht,costPerUnit:dt.weightedUnitCost,costCUP:dt.weightedUnitCost},"all"):+(me*dt.weightedUnitCost'
)

new_stock_adj = (
    'dt=window.__BISTRO_CALC_VALUATION__?window.__BISTRO_CALC_VALUATION__({..._t,branchFifoBatches:He,fifoBatches:ea,branchWeightedCosts:Ht,branchCosts:Ta},"all",me):{weightedUnitCost:nn,fifoUnitCost:Fe},'
    '_adjRaCf=typeof window.__BISTRO_GET_BRANCH_CONV_FACTOR__=="function"?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(_t,ra):1,'
    '_adjBaseCost=_adjRaCf>1.0001?(typeof window.__BISTRO_RESOLVE_BASE_UNIT_COST__=="function"&&window.__BISTRO_RESOLVE_BASE_UNIT_COST__(_t).cost>0?window.__BISTRO_RESOLVE_BASE_UNIT_COST__(_t).cost:Number(_t.costPerUnit??_t.costCUP??dt.weightedUnitCost)):dt.weightedUnitCost,'
    'Qt={..._t,currentStock:me,current_stock:me,stock:me,branchStock:Ia,branchFifoBatches:He,fifoBatches:ea,branchWeightedCosts:Ht,branchCosts:Ta,branchLastCosts:ba,costPerUnit:_adjBaseCost,cost_cup:_adjBaseCost,costCUP:_adjBaseCost,weightedCostCUP:_adjBaseCost,fifoCostCUP:_adjRaCf>1.0001?_adjBaseCost:dt.fifoUnitCost,costUSD:+(_adjBaseCost/(window.__BISTRO_GET_USD_RATE__?window.__BISTRO_GET_USD_RATE__(Yt):970)).toFixed(4),totalValue:window.__BISTRO_CALC_ITEM_VALUATION__?window.__BISTRO_CALC_ITEM_VALUATION__({..._t,branchStock:Ia,branchCosts:Ta,branchWeightedCosts:Ht,costPerUnit:_adjBaseCost,costCUP:_adjBaseCost},"all"):+(me*dt.weightedUnitCost'
)

src = replace_exact(src, old_stock_adj, new_stock_adj, "9. InventoryView Stock Adjustment base cost preservation")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
