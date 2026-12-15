#!/usr/bin/env python3
"""
Adds the full 'Submayor por Producto' (Product Subledger / Kardex Contable)
module to BistroConta POS (`assets/index-DCC2oYkl.js`), wired into:
  1. Core data engine: window.__BISTRO_BUILD_PRODUCT_SUBLEDGER__
  2. Responsive React component: __BISTRO_PRODUCT_SUBLEDGER_VIEW__ (SubmayorPorProductoView)
  3. Navbar.tsx (desktop sidebar)
  4. RightSideMenu.tsx (right drawer)
  5. Mobile APK quick-launcher grid menu
  6. InventoryView.tsx (header shortcut + per-row 'Ver Submayor' button)
  7. App.tsx route (r === "product-subledger")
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
# 1. Submayor Data Engine + React View Component (injected right before `const zQ=`)
# ---------------------------------------------------------------------------
SUBLEDGER_CODE = r'''
window.__BISTRO_BUILD_PRODUCT_SUBLEDGER__=function(params){
  var p=params||{};
  var inventory=Array.isArray(p.inventory)?p.inventory:[];
  var invoices=Array.isArray(p.invoices)?p.invoices:[];
  var transfers=Array.isArray(p.transfers)?p.transfers:[];
  var sales=Array.isArray(p.sales)?p.sales:[];
  var wasteLogs=Array.isArray(p.wasteLogs)?p.wasteLogs:[];
  var stockMovements=Array.isArray(p.stockMovements)?p.stockMovements:[];
  var recipes=Array.isArray(p.recipes)?p.recipes:[];
  var branches=Array.isArray(p.branches)?p.branches:[];
  var resolveUser=typeof p.resolveUser=="function"?p.resolveUser:function(u){return u?String(u):"Sistema"};
  var targetProductId=p.productId&&p.productId!=="all"?String(p.productId):"";

  var r2=function(v){var n=Number(v);return Number.isFinite(n)?Math.round((n+Number.EPSILON)*100)/100:0};
  var r4=function(v){var n=Number(v);return Number.isFinite(n)?Math.round((n+Number.EPSILON)*10000)/10000:0};
  var normTxt=function(s){return String(s||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim()};
  var cleanId=function(id){return String(id||"").replace(/^(row-inv-|row-bi-|row-rec-|inv_|ing_|rec_|elab-)+/,"").trim()};

  var branchNameMap={};
  branches.forEach(function(b){if(b&&b.id)branchNameMap[String(b.id)]=b.name||String(b.id)});
  var getBranchName=function(bid,fallback){
    var k=String(bid||"").trim();
    if(k&&branchNameMap[k])return branchNameMap[k];
    return fallback||k||"Sucursal Principal";
  };

  // Build product lookup indexes by id, cleanId, recipe_id, and normalized name
  var prodById=new Map(),prodByClean=new Map(),prodByName=new Map();
  inventory.forEach(function(item){
    if(!item||typeof item!="object")return;
    var id=String(item.id||"");
    if(id)prodById.set(id,item);
    var cid=cleanId(id);
    if(cid&&!prodByClean.has(cid))prodByClean.set(cid,item);
    if(item.recipe_id){
      prodById.set(String(item.recipe_id),item);
      var rcid=cleanId(item.recipe_id);
      if(rcid&&!prodByClean.has(rcid))prodByClean.set(rcid,item);
    }
    var nm=normTxt(item.name);
    if(nm&&!prodByName.has(nm))prodByName.set(nm,item);
  });

  var resolveProduct=function(idCand,nameCand){
    if(idCand){
      var sId=String(idCand);
      if(prodById.has(sId))return prodById.get(sId);
      var cId=cleanId(sId);
      if(cId&&prodByClean.has(cId))return prodByClean.get(cId);
    }
    if(nameCand){
      var nm=normTxt(nameCand);
      if(nm&&prodByName.has(nm))return prodByName.get(nm);
    }
    return null;
  };

  var targetProd=targetProductId?resolveProduct(targetProductId,""):null;
  var matchesTarget=function(prod,idCand,nameCand){
    if(!targetProductId)return true;
    if(prod&&String(prod.id)===targetProductId)return true;
    if(targetProd&&prod&&String(prod.id)===String(targetProd.id))return true;
    if(idCand&&(String(idCand)===targetProductId||cleanId(idCand)===cleanId(targetProductId)))return true;
    if(targetProd&&nameCand&&normTxt(nameCand)===normTxt(targetProd.name))return true;
    return false;
  };

  var getUnit=function(prod,branchId,fallbackUnit){
    if(fallbackUnit&&String(fallbackUnit).trim())return String(fallbackUnit).trim();
    if(prod){
      if(branchId&&typeof window.__BISTRO_GET_ITEM_UNIT__=="function")return window.__BISTRO_GET_ITEM_UNIT__(prod,branchId);
      if(branchId&&prod.branchUnits&&prod.branchUnits[branchId])return String(prod.branchUnits[branchId]);
      if(prod.unit)return String(prod.unit);
    }
    return "unidades";
  };

  var getBranchCost=function(prod,branchId,rawCost){
    var c=Number(rawCost);
    if(Number.isFinite(c)&&c>0){
      if(prod&&branchId&&typeof window.__BISTRO_CORRECT_BRANCH_COST__=="function"){
        return r4(window.__BISTRO_CORRECT_BRANCH_COST__(c,prod,branchId));
      }
      return r4(c);
    }
    if(prod&&typeof window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__=="function"){
      return r4(window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(prod,branchId||"all"));
    }
    return r4(prod?(prod.costPerUnit||prod.costCUP||prod.cost_cup||0):0);
  };

  var extractTimeInfo=function(obj,fallbackDate,preferFields){
    var ms=typeof window.__BISTRO_OP_EPOCH_MS__=="function"?window.__BISTRO_OP_EPOCH_MS__(obj,{preferFields:preferFields||[]}):0;
    if(!(ms>0)){
      var rawTs=obj&&(obj.timestamp||obj.createdAt||obj.created_at||obj.completedAt||obj.date||fallbackDate);
      if(typeof rawTs=="number"&&Number.isFinite(rawTs))ms=rawTs;
      else if(rawTs){var parsed=Date.parse(String(rawTs));if(Number.isFinite(parsed))ms=parsed}
    }
    var dateStr=fallbackDate?String(fallbackDate).slice(0,10):"";
    if(!dateStr&&ms>0){
      dateStr=typeof window.__BISTRO_LOCAL_DATE_STR__=="function"?window.__BISTRO_LOCAL_DATE_STR__(ms):new Date(ms).toISOString().slice(0,10);
    }
    var timeStr="--:--";
    if(obj&&obj.time&&typeof window.__BISTRO_LOCAL_TIME_24__=="function")timeStr=window.__BISTRO_LOCAL_TIME_24__(obj.time);
    else if(ms>0&&typeof window.__BISTRO_LOCAL_TIME_24__=="function")timeStr=window.__BISTRO_LOCAL_TIME_24__(ms);
    if(!(ms>0)&&dateStr){var dp=Date.parse(dateStr+"T00:00:00");if(Number.isFinite(dp))ms=dp}
    return{ms:ms||0,date:dateStr||"",time:timeStr||"--:--"};
  };

  var rows=[];
  var seenSigs=new Set();
  var seenRefKeys=new Set();
  var makeSig=function(date,branchId,prodKey,group,qty){
    return String(date||"").slice(0,10)+"|"+String(branchId||"")+"|"+String(prodKey||"")+"|"+String(group||"")+"|"+r4(Math.abs(Number(qty)||0)).toFixed(3);
  };

  // Recipe index for ingredient breakdown on POS sales
  var recipeById=new Map(),recipeByName=new Map();
  recipes.forEach(function(rc){
    if(!rc||typeof rc!="object")return;
    if(rc.id)recipeById.set(String(rc.id),rc);
    if(rc.name)recipeByName.set(normTxt(rc.name),rc);
  });

  // 1. PURCHASES / INVOICES -> ENTRADAS
  invoices.forEach(function(inv,invIdx){
    if(!inv||inv.isCancelled||inv.deletedFromDailyLog||String(inv.status||"").toLowerCase()==="cancelada")return;
    var items=Array.isArray(inv.items)?inv.items:[];
    if(items.length===0)return;
    var tInfo=extractTimeInfo(inv,inv.issueDate||inv.date||"",["createdAt","created_at"]);
    var brId=String(inv.branchId||inv.destinationWarehouseId||inv.branch_id||(branches[0]&&branches[0].id)||"branch-main");
    var brName=getBranchName(brId,inv.branchName);
    var user=resolveUser(inv.registeredBy||inv.createdBy||inv.receivedBy||inv.userName||"Administrador");
    var docNo=inv.invoiceNumber||inv.purchaseNumber||("FAC-"+String(inv.id||invIdx).slice(-5).toUpperCase());
    var supplier=inv.supplierName||"Proveedor";
    items.forEach(function(it,itIdx){
      if(!it||typeof it!="object")return;
      var pid=it.inventoryItemId||it.itemId||it.productId||it.id||"";
      var pName=it.name||it.productName||it.itemName||"Producto";
      var prod=resolveProduct(pid,pName);
      if(!matchesTarget(prod,pid,pName))return;
      var qty=r4(Number(it.quantity??it.qty??0));
      if(!(qty>0))return;
      var rawUC=Number(it.unitCostCUP??it.costCUP??it.unitCost??it.costPerUnit??it.price??0);
      var rawTot=Number(it.totalCUP??it.totalCostCUP??it.subtotal??it.total??0);
      if(!(rawUC>0)&&rawTot>0)rawUC=rawTot/qty;
      var uCost=getBranchCost(prod,brId,rawUC);
      var totCost=rawTot>0&&Math.abs(rawTot-qty*uCost)<Math.max(1,qty*uCost*0.05)?r2(rawTot):r2(qty*uCost);
      var finalPid=prod?String(prod.id):String(pid||normTxt(pName));
      var unit=getUnit(prod,brId,it.unit);
      seenSigs.add(makeSig(tInfo.date,brId,finalPid,"entry",qty));
      if(docNo)seenRefKeys.add("pur|"+String(docNo).toLowerCase()+"|"+finalPid+"|"+brId);
      rows.push({
        id:"sub-pur-"+String(inv.id||invIdx)+"-"+itIdx,
        sortMs:tInfo.ms,
        date:tInfo.date,
        time:tInfo.time,
        productId:finalPid,
        productName:prod?prod.name:pName,
        productSku:prod?(prod.sku||""):"",
        category:"entry",
        subType:"Compra",
        docNumber:docNo,
        branchId:brId,
        branchName:brName,
        counterBranchId:"",
        counterBranchName:"",
        userName:user,
        qtyIn:qty,
        qtyOut:0,
        signedQty:qty,
        unit:unit,
        unitCost:uCost,
        totalCost:totCost,
        detail:"Compra a "+supplier+(it.notes?" · "+it.notes:"")
      });
    });
  });

  // 2. TRANSFERS -> TRASLADO SALIDA (Origen) + TRASLADO ENTRADA (Destino)
  transfers.forEach(function(tr,trIdx){
    if(!tr||tr.isCancelled||tr.deletedFromDailyLog||String(tr.status||"").toLowerCase()==="cancelled"||String(tr.status||"").toLowerCase()==="cancelado")return;
    var items=Array.isArray(tr.items)?tr.items:[];
    if(items.length===0)return;
    var tInfo=extractTimeInfo(tr,tr.date||"",["completedAt","completed_at","createdAt","created_at"]);
    var origId=String(tr.originBranchId||"");
    var destId=String(tr.destinationBranchId||"");
    var origName=getBranchName(origId,tr.originBranchName||"Bodega Origen");
    var destName=getBranchName(destId,tr.destinationBranchName||"Bodega Destino");
    var docNo=tr.transferNumber||("TRS-"+String(tr.id||trIdx).slice(-5).toUpperCase());
    var dispUser=resolveUser(tr.dispatchedBy||tr.createdBy||tr.userName||"Encargado de Bodega");
    var recvUser=resolveUser(tr.receivedBy||tr.dispatchedBy||tr.createdBy||"Encargado de Bodega");
    var isCompleted=tr.status==="completed"||tr.status==="received"||!tr.status;

    items.forEach(function(it,itIdx){
      if(!it||typeof it!="object")return;
      var pid=it.itemId||it.productId||it.inventoryItemId||"";
      var pName=it.itemName||it.name||"Producto";
      var prod=resolveProduct(pid,pName);
      if(!matchesTarget(prod,pid,pName))return;
      var finalPid=prod?String(prod.id):String(pid||normTxt(pName));
      var qtyOrig=r4(Number(it.quantity||0));
      if(!(qtyOrig>0))return;
      var conv=Number(it.conversionFactor||1);
      if(!Number.isFinite(conv)||conv<=0)conv=1;
      var qtyDest=r4(Number(it.destQuantity!=null?it.destQuantity:qtyOrig*conv));
      var rawOrigUC=Number(it.costUnitCUP??it.unitCost??0);
      var rawTotal=Number(it.totalCostCUP??0);
      if(!(rawOrigUC>0)&&rawTotal>0)rawOrigUC=rawTotal/qtyOrig;
      var origUC=getBranchCost(prod,origId,rawOrigUC);
      var origTotal=r2(qtyOrig*origUC);
      var origUnit=getUnit(prod,origId,it.originUnit||it.unit);

      // Origin branch: Traslado Salida
      if(origId){
        seenSigs.add(makeSig(tInfo.date,origId,finalPid,"transfer_out",qtyOrig));
        seenSigs.add(makeSig(tInfo.date,origId,finalPid,"exit",qtyOrig));
        if(docNo)seenRefKeys.add("tr|"+String(docNo).toLowerCase()+"|"+finalPid+"|"+origId);
        rows.push({
          id:"sub-trout-"+String(tr.id||trIdx)+"-"+itIdx,
          sortMs:tInfo.ms,
          date:tInfo.date,
          time:tInfo.time,
          productId:finalPid,
          productName:prod?prod.name:pName,
          productSku:prod?(prod.sku||""):"",
          category:"transfer",
          transferDir:"out",
          subType:"Traslado (Salida)",
          docNumber:docNo,
          branchId:origId,
          branchName:origName,
          counterBranchId:destId,
          counterBranchName:destName,
          userName:dispUser,
          qtyIn:0,
          qtyOut:qtyOrig,
          signedQty:-qtyOrig,
          unit:origUnit,
          unitCost:origUC,
          totalCost:origTotal,
          detail:"Enviado hacia "+destName+(tr.driverName?" · Chofer: "+tr.driverName:"")+(tr.notes?" · "+tr.notes:"")
        });
      }

      // Destination branch: Traslado Entrada
      if(destId&&isCompleted&&qtyDest>0){
        var rawDestUC=conv>1?r4(origUC/conv):origUC;
        var destUC=getBranchCost(prod,destId,rawDestUC);
        var destTotal=r2(qtyDest*destUC);
        var destUnit=getUnit(prod,destId,it.destUnit||it.unit);
        seenSigs.add(makeSig(tInfo.date,destId,finalPid,"transfer_in",qtyDest));
        seenSigs.add(makeSig(tInfo.date,destId,finalPid,"entry",qtyDest));
        if(docNo)seenRefKeys.add("tr|"+String(docNo).toLowerCase()+"|"+finalPid+"|"+destId);
        rows.push({
          id:"sub-trin-"+String(tr.id||trIdx)+"-"+itIdx,
          sortMs:tInfo.ms+1,
          date:tInfo.date,
          time:tInfo.time,
          productId:finalPid,
          productName:prod?prod.name:pName,
          productSku:prod?(prod.sku||""):"",
          category:"transfer",
          transferDir:"in",
          subType:"Traslado (Entrada)",
          docNumber:docNo,
          branchId:destId,
          branchName:destName,
          counterBranchId:origId,
          counterBranchName:origName,
          userName:recvUser,
          qtyIn:qtyDest,
          qtyOut:0,
          signedQty:qtyDest,
          unit:destUnit,
          unitCost:destUC,
          totalCost:destTotal,
          detail:"Recibido desde "+origName+(conv>1?" (×"+conv+" "+destUnit+")":"")+(tr.notes?" · "+tr.notes:"")
        });
      }
    });
  });

  // 3. POS SALES -> SALIDAS (Direct Products + Recipe Ingredient Deductions)
  sales.forEach(function(s,sIdx){
    if(!s||s.deletedFromDailyLog)return;
    if(typeof window.__BISTRO_IS_SALE_CANCELLED__=="function"&&window.__BISTRO_IS_SALE_CANCELLED__(s))return;
    if(s.isCancelled===true||String(s.status||"").toLowerCase()==="cancelled"||String(s.status||"").toLowerCase()==="anulada")return;
    var items=Array.isArray(s.itemsList)&&s.itemsList.length>0?s.itemsList:(Array.isArray(s.items)?s.items:[]);
    if(items.length===0)return;
    var tInfo=extractTimeInfo(s,s.date?String(s.date).slice(0,10):"",["createdAt","created_at"]);
    var brId=String(s.branchId||s.branch_id||(branches[0]&&branches[0].id)||"branch-main");
    var brName=getBranchName(brId,s.branchName);
    var user=resolveUser(s.employeeName||s.employee_name||s.cashierName||s.waiterName||s.userName||s.user_id||s.userId||s.employeeId||"Cajero POS");
    var docNo=s.saleNumber||("VTA-"+String(s.id||sIdx).slice(-5).toUpperCase());

    items.forEach(function(it,itIdx){
      if(!it||typeof it!="object")return;
      var saleQty=r4(Number(it.quantity??it.qty??1));
      if(!(saleQty>0))return;
      var pid=it.productId||it.itemId||it.inventoryItemId||it.id||"";
      var pName=it.name||it.productName||"Producto";
      var directProd=resolveProduct(pid,pName);

      // Check direct inventory product match
      if(directProd&&matchesTarget(directProd,pid,pName)){
        var finalPid=String(directProd.id);
        var rawUC=Number(it.unitCostAtSale??it.costAtSale??it.unitCost??it.costPerUnit??it.costCUP??0);
        var uCost=getBranchCost(directProd,brId,rawUC);
        var totCost=r2(saleQty*uCost);
        var unit=getUnit(directProd,brId,it.unit);
        seenSigs.add(makeSig(tInfo.date,brId,finalPid,"exit",saleQty));
        if(docNo)seenRefKeys.add("sale|"+String(docNo).toLowerCase()+"|"+finalPid+"|"+brId);
        rows.push({
          id:"sub-sale-"+String(s.id||sIdx)+"-"+itIdx,
          sortMs:tInfo.ms,
          date:tInfo.date,
          time:tInfo.time,
          productId:finalPid,
          productName:directProd.name,
          productSku:directProd.sku||"",
          category:"exit",
          subType:"Venta POS",
          docNumber:docNo,
          branchId:brId,
          branchName:brName,
          counterBranchId:"",
          counterBranchName:"",
          userName:user,
          qtyIn:0,
          qtyOut:saleQty,
          signedQty:-saleQty,
          unit:unit,
          unitCost:uCost,
          totalCost:totCost,
          detail:"Venta "+(s.paymentMethod||"POS")+(s.tableNumber?" · Mesa "+s.tableNumber:"")
        });
        return;
      }

      // Check if sold item is a recipe whose ingredients include a matching inventory product
      var rec=(it.recipeId&&recipeById.get(String(it.recipeId)))||(pid&&recipeById.get(String(pid)))||recipeByName.get(normTxt(pName));
      if(rec&&Array.isArray(rec.ingredients)&&rec.ingredients.length>0){
        rec.ingredients.forEach(function(ing,ingIdx){
          if(!ing||typeof ing!="object")return;
          var ingId=ing.ingredientId||ing.inventoryItemId||ing.itemId||ing.id||"";
          var ingName=ing.name||ing.ingredientName||"";
          var ingProd=resolveProduct(ingId,ingName);
          if(!ingProd||!matchesTarget(ingProd,ingId,ingName))return;
          var perUnit=Number(ing.quantity??ing.amount??0);
          if(!(perUnit>0))return;
          var brUnit=getUnit(ingProd,brId,"");
          var factor=1;
          if(ing.unit&&brUnit&&window.__BISTRO_ELAB_ENGINE__&&typeof window.__BISTRO_ELAB_ENGINE__.getUnitFactor=="function"){
            var uf=window.__BISTRO_ELAB_ENGINE__.getUnitFactor(ing.unit,brUnit,ingProd,brId);
            if(Number.isFinite(uf)&&uf>0)factor=uf;
          }
          var dedQty=r4(perUnit*saleQty*factor);
          if(!(dedQty>0))return;
          var uCost=getBranchCost(ingProd,brId,0);
          var totCost=r2(dedQty*uCost);
          var finalPid=String(ingProd.id);
          seenSigs.add(makeSig(tInfo.date,brId,finalPid,"exit",dedQty));
          rows.push({
            id:"sub-srec-"+String(s.id||sIdx)+"-"+itIdx+"-"+ingIdx,
            sortMs:tInfo.ms,
            date:tInfo.date,
            time:tInfo.time,
            productId:finalPid,
            productName:ingProd.name,
            productSku:ingProd.sku||"",
            category:"exit",
            subType:"Consumo Receta",
            docNumber:docNo,
            branchId:brId,
            branchName:brName,
            counterBranchId:"",
            counterBranchName:"",
            userName:user,
            qtyIn:0,
            qtyOut:dedQty,
            signedQty:-dedQty,
            unit:brUnit,
            unitCost:uCost,
            totalCost:totCost,
            detail:"Receta: "+rec.name+" (×"+saleQty+")"
          });
        });
      }
    });
  });

  // 4. WASTE / BREAKAGE LOGS -> SALIDAS
  wasteLogs.forEach(function(w,wIdx){
    if(!w||w.isCancelled||w.deletedFromDailyLog)return;
    var pid=w.itemId||w.productId||w.inventoryItemId||"";
    var pName=w.itemName||w.productName||w.name||"Producto";
    var prod=resolveProduct(pid,pName);
    if(!matchesTarget(prod,pid,pName))return;
    var qty=r4(Number(w.quantity||0));
    if(!(qty>0))return;
    var tInfo=extractTimeInfo(w,w.date||"",["createdAt","created_at"]);
    var brId=String(w.branchId||w.branch_id||(branches[0]&&branches[0].id)||"branch-main");
    var brName=getBranchName(brId,w.branchName);
    var user=resolveUser(w.responsible||w.reportedBy||w.userName||"Personal de Turno");
    var docNo="ROT-"+String(w.id||wIdx).slice(-5).toUpperCase();
    var finalPid=prod?String(prod.id):String(pid||normTxt(pName));
    var rawLoss=Number(w.costLoss??w.totalLoss??0);
    var rawUC=Number(w.unitCost??0)||(rawLoss>0?rawLoss/qty:0);
    var uCost=getBranchCost(prod,brId,rawUC);
    var totCost=rawLoss>0?r2(rawLoss):r2(qty*uCost);
    var unit=getUnit(prod,brId,w.unit);
    seenSigs.add(makeSig(tInfo.date,brId,finalPid,"exit",qty));
    rows.push({
      id:"sub-wst-"+String(w.id||wIdx),
      sortMs:tInfo.ms,
      date:tInfo.date,
      time:tInfo.time,
      productId:finalPid,
      productName:prod?prod.name:pName,
      productSku:prod?(prod.sku||""):"",
      category:"exit",
      subType:"Merma / Rotura",
      docNumber:docNo,
      branchId:brId,
      branchName:brName,
      counterBranchId:"",
      counterBranchName:"",
      userName:user,
      qtyIn:0,
      qtyOut:qty,
      signedQty:-qty,
      unit:unit,
      unitCost:uCost,
      totalCost:totCost,
      detail:w.reason||"Merma / Rotura registrada"
    });
  });

  // 5. STOCK MOVEMENTS (Adjustments, Production, Manual Entries/Exits — deduplicated!)
  stockMovements.forEach(function(sm,smIdx){
    if(!sm||typeof sm!="object")return;
    var pid=sm.itemId||sm.item_id||sm.productId||sm.inventoryItemId||"";
    var pName=sm.itemName||sm.item_name||sm.productName||sm.name||"Producto";
    var prod=resolveProduct(pid,pName);
    if(!matchesTarget(prod,pid,pName))return;
    var rawQty=Number(sm.quantity??sm.delta??0);
    var absQty=r4(Math.abs(rawQty));
    if(!(absQty>0))return;

    var rawType=normTxt(sm.movementType||sm.type||sm.movement_type||"");
    var reasonTxt=String(sm.reason||sm.notes||sm.reference||"");
    var normReason=normTxt(reasonTxt);
    var brId=String(sm.branchId||sm.branch_id||(branches[0]&&branches[0].id)||"branch-main");
    var finalPid=prod?String(prod.id):String(pid||normTxt(pName));
    var tInfo=extractTimeInfo(sm,sm.date?String(sm.date).slice(0,10):"",["createdAt","created_at"]);

    var isTransfer=rawType.indexOf("transfer")!==-1||rawType.indexOf("traslad")!==-1||normReason.indexOf("traslado")!==-1;
    var isOut=rawQty<0||rawType==="out"||rawType==="salida"||rawType==="sale"||rawType==="venta"||rawType==="out_waste"||rawType==="waste"||rawType==="merma"||rawType==="transfer_out"||rawType==="adjustment_out"||rawType==="production_out";
    var cat=isTransfer?"transfer":(isOut?"exit":"entry");
    var sigGroup=isTransfer?(isOut?"transfer_out":"transfer_in"):cat;

    // Deduplicate against already emitted purchases/transfers/sales/waste
    var refId=String(sm.referenceId||sm.reference_id||sm.transferRef||sm.invoiceNumber||"").toLowerCase();
    if(refId&&(seenRefKeys.has("pur|"+refId+"|"+finalPid+"|"+brId)||seenRefKeys.has("tr|"+refId+"|"+finalPid+"|"+brId)||seenRefKeys.has("sale|"+refId+"|"+finalPid+"|"+brId)))return;
    var sig=makeSig(tInfo.date,brId,finalPid,sigGroup,absQty);
    if(seenSigs.has(sig))return;
    if(isTransfer&&seenSigs.has(makeSig(tInfo.date,brId,finalPid,isOut?"exit":"entry",absQty)))return;
    seenSigs.add(sig);

    var brName=getBranchName(brId,sm.branchName);
    var user=resolveUser(sm.userName||sm.responsible||sm.operatorName||sm.createdBy||sm.userId||"Operador");
    var docNo=sm.referenceDocumentNumber||sm.reference||("MOV-"+String(sm.id||smIdx).slice(-5).toUpperCase());
    var rawUC=Number(sm.unitCost??sm.cost??sm.unitCostFifo??0);
    var rawTot=Number(sm.costTotalCUP??sm.totalCost??sm.totalValue??0);
    if(!(rawUC>0)&&rawTot>0)rawUC=rawTot/absQty;
    var uCost=getBranchCost(prod,brId,rawUC);
    var totCost=rawTot>0&&Math.abs(rawTot-absQty*uCost)<Math.max(1,absQty*uCost*0.1)?r2(rawTot):r2(absQty*uCost);
    var unit=getUnit(prod,brId,sm.unit);
    var subType=isTransfer?(isOut?"Traslado (Salida)":"Traslado (Entrada)"):(rawType.indexOf("prod")!==-1?(isOut?"Consumo Producción":"Entrada Producción"):(isOut?"Ajuste Salida":"Ajuste Entrada"));

    rows.push({
      id:"sub-sm-"+String(sm.id||smIdx),
      sortMs:tInfo.ms,
      date:tInfo.date,
      time:tInfo.time,
      productId:finalPid,
      productName:prod?prod.name:pName,
      productSku:prod?(prod.sku||""):"",
      category:cat,
      transferDir:isTransfer?(isOut?"out":"in"):undefined,
      subType:subType,
      docNumber:docNo,
      branchId:brId,
      branchName:brName,
      counterBranchId:"",
      counterBranchName:"",
      userName:user,
      qtyIn:isOut?0:absQty,
      qtyOut:isOut?absQty:0,
      signedQty:isOut?-absQty:absQty,
      unit:unit,
      unitCost:uCost,
      totalCost:totCost,
      detail:reasonTxt||subType
    });
  });

  // 6. INITIAL / MANUAL FIFO BATCHES (only when not already covered by purchases/transfers/movements)
  var invToScan=targetProd?[targetProd]:inventory;
  invToScan.forEach(function(prod){
    if(!prod||typeof prod!="object"||!prod.id)return;
    var bMap=prod.branchFifoBatches&&typeof prod.branchFifoBatches=="object"?prod.branchFifoBatches:{};
    Object.keys(bMap).forEach(function(brId){
      var list=Array.isArray(bMap[brId])?bMap[brId]:[];
      list.forEach(function(bt,bIdx){
        if(!bt||typeof bt!="object")return;
        var bid=String(bt.id||"");
        // Skip transfer lots (already captured in transfers) and auto-sync guard lots unless no other entry exists for this branch
        if(bid.indexOf("lote-tr-")===0||bt.transferRef)return;
        if(bid.indexOf("lote-guard-")===0||bt.invoiceRef==="AUTO-SYNC")return;
        var qty=r4(Number(bt.originalQuantity??bt.quantity??bt.quantityRemaining??0));
        if(!(qty>0))return;
        var tInfo=extractTimeInfo(bt,bt.date||"",["entryTimestamp","createdAt"]);
        var sig=makeSig(tInfo.date,brId,String(prod.id),"entry",qty);
        if(seenSigs.has(sig))return;
        if(bt.invoiceRef&&seenRefKeys.has("pur|"+String(bt.invoiceRef).toLowerCase()+"|"+String(prod.id)+"|"+brId))return;
        seenSigs.add(sig);
        var uCost=getBranchCost(prod,brId,bt.unitCostCUP??bt.costPerUnit??0);
        var unit=getUnit(prod,brId,"");
        rows.push({
          id:"sub-lot-"+String(prod.id)+"-"+brId+"-"+(bid||bIdx),
          sortMs:tInfo.ms,
          date:tInfo.date,
          time:tInfo.time,
          productId:String(prod.id),
          productName:prod.name,
          productSku:prod.sku||"",
          category:"entry",
          subType:bid.indexOf("lote-init-")===0?"Stock Inicial":"Entrada Directa",
          docNumber:bt.invoiceRef||("LOT-"+String(bid||bIdx).slice(-5).toUpperCase()),
          branchId:brId,
          branchName:getBranchName(brId,""),
          counterBranchId:"",
          counterBranchName:"",
          userName:resolveUser(bt.createdBy||bt.supplierName||"Inventario"),
          qtyIn:qty,
          qtyOut:0,
          signedQty:qty,
          unit:unit,
          unitCost:uCost,
          totalCost:r2(qty*uCost),
          detail:bt.supplierName||"Entrada en lote FIFO"
        });
      });
    });
  });

  // Sort chronologically ASC to compute exact per-(product, branch) running balance
  rows.sort(function(a,b){
    if(a.sortMs!==b.sortMs)return a.sortMs-b.sortMs;
    return String(a.id).localeCompare(String(b.id));
  });

  var runningQty={},runningVal={};
  rows.forEach(function(row){
    var key=row.productId+"||"+row.branchId;
    var prevQ=runningQty[key]||0;
    var prevV=runningVal[key]||0;
    var nextQ=r4(prevQ+row.signedQty);
    var deltaV=row.signedQty>=0?row.totalCost:-row.totalCost;
    var nextV=r2(prevV+deltaV);
    runningQty[key]=nextQ;
    runningVal[key]=nextV;
    row.balanceQty=nextQ;
    row.balanceValue=nextV;
  });

  return rows;
};

const __BISTRO_PRODUCT_SUBLEDGER_VIEW__=({inventory:invProp=[],invoices:invcsProp=[],transfers:trProp=[],sales:salesProp=[],wasteLogs:wasteProp=[],recipes:recProp=[],branches:brProp=[],users:usersProp=[],currentUser:curUser,currency:curObj,settings:settingsProp,onNavigate:onNav})=>{
  const[profiles,setProfiles]=S.useState(()=>{try{return JSON.parse(localStorage.getItem("bistro_profiles_cache")||localStorage.getItem("bistro_users_list")||"[]")}catch{return[]}});
  const[stockMoves,setStockMoves]=S.useState(()=>{try{const c=Zn.obtenerCache("stock_movements");if(Array.isArray(c)&&c.length>0)return c;const l=JSON.parse(localStorage.getItem("bistro_stock_movements")||localStorage.getItem("cache_stock_movements")||"[]");return Array.isArray(l)?l:[]}catch{return[]}});
  const[isSyncing,setIsSyncing]=S.useState(!1);

  const navHint=S.useMemo(()=>{try{const h=window.__BISTRO_SUBLEDGER_NAV_HINT__;if(h&&Date.now()-Number(h.ts||0)<12e4){delete window.__BISTRO_SUBLEDGER_NAV_HINT__;return h}}catch{}return null},[]);
  const[selectedProductId,setSelectedProductId]=S.useState(()=>navHint?.productId||"all");
  const[productQuery,setProductQuery]=S.useState("");
  const[showPicker,setShowPicker]=S.useState(!1);
  const[selectedBranchId,setSelectedBranchId]=S.useState(()=>navHint?.branchId||"all");
  const[typeFilter,setTypeFilter]=S.useState("all");
  const[userFilter,setUserFilter]=S.useState("all");
  const[periodMode,setPeriodMode]=S.useState("all");
  const todayStr=S.useMemo(()=>window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__():new Date().toISOString().slice(0,10),[]);
  const[rangeFrom,setRangeFrom]=S.useState(()=>{const d=new Date;d.setDate(d.getDate()-30);return window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__(d):d.toISOString().slice(0,10)});
  const[rangeTo,setRangeTo]=S.useState(todayStr);
  const[sortDesc,setSortDesc]=S.useState(!0);
  const[visibleCount,setVisibleCount]=S.useState(60);

  // Sync hint if user clicks another product's Submayor shortcut while already mounted
  S.useEffect(()=>{
    const onOpenSub=ev=>{
      const d=ev?.detail;
      if(d&&typeof d=="object"){
        if(d.productId)setSelectedProductId(String(d.productId));
        if(d.branchId)setSelectedBranchId(String(d.branchId));
        setVisibleCount(60);
      }
    };
    window.addEventListener("bistro_subledger_select",onOpenSub);
    return()=>window.removeEventListener("bistro_subledger_select",onOpenSub);
  },[]);

  // Non-blocking background refresh of stock_movements & profiles (offline-safe with timeout)
  const fetchCloudData=S.useCallback(async()=>{
    if(typeof Nr!="function"||!Nr()||(typeof navigator<"u"&&navigator.onLine===!1))return;
    setIsSyncing(!0);
    const ac=new AbortController();
    const timer=setTimeout(()=>{try{ac.abort()}catch{}},10000);
    try{
      const[pRes,mRes]=await Promise.allSettled([
        wr().from("profiles").select("id, email, full_name, role, status, branch_id").abortSignal(ac.signal).order("full_name",{ascending:!0}),
        wr().from("stock_movements").select("*").abortSignal(ac.signal).order("created_at",{ascending:!1}).limit(2000).then(res=>res.error?wr().from("stock_movements").select("*").abortSignal(ac.signal).order("date",{ascending:!1}).limit(2000):res)
      ]);
      if(pRes.status==="fulfilled"&&!pRes.value.error&&Array.isArray(pRes.value.data)){
        const mapped=pRes.value.data.filter(x=>x&&x.status!=="rejected").map(x=>({id:x.id,email:x.email||"",full_name:x.full_name||x.email||"Usuario",name:x.full_name||x.email||"Usuario",role:x.role||"cajero"}));
        setProfiles(mapped);
        try{localStorage.setItem("bistro_profiles_cache",JSON.stringify(mapped))}catch{}
      }
      if(mRes.status==="fulfilled"&&!mRes.value.error&&Array.isArray(mRes.value.data)){
        const mapped=mRes.value.data.map(x=>typeof Zn<"u"&&Zn.mapearRegistro?Zn.mapearRegistro("stock_movements",x):x);
        setStockMoves(mapped);
        try{Zn.guardarCache("stock_movements",mapped)}catch{}
      }
    }catch{}finally{clearTimeout(timer);setIsSyncing(!1)}
  },[]);

  S.useEffect(()=>{
    fetchCloudData();
    const onSm=ev=>{Array.isArray(ev?.detail)&&setStockMoves(ev.detail)};
    const onPr=ev=>{Array.isArray(ev?.detail)&&setProfiles(ev.detail)};
    const unsub=typeof Zn<"u"&&Zn.onTableUpdated?Zn.onTableUpdated((tbl,data)=>{if(tbl==="stock_movements"&&Array.isArray(data))setStockMoves(data)}):()=>{};
    window.addEventListener("bistro_stock_movements_updated",onSm);
    window.addEventListener("bistro_profiles_updated",onPr);
    return()=>{window.removeEventListener("bistro_stock_movements_updated",onSm);window.removeEventListener("bistro_profiles_updated",onPr);unsub()};
  },[fetchCloudData]);

  const activeBranches=S.useMemo(()=>(Array.isArray(brProp)?brProp:[]).filter(b=>b&&b.active!==!1),[brProp]);
  const currencyObj=curObj||{symbol:"$",code:"CUP",position:"prefix"};
  const fmtMoney=S.useCallback(val=>typeof kt=="function"?kt(Number(val)||0,currencyObj):`$ ${(Number(val)||0).toFixed(2)}`,[currencyObj]);
  const fmtQty=S.useCallback(val=>{const n=Number(val)||0;return Number.isInteger(n)?String(n):String(Math.round((n+Number.EPSILON)*10000)/10000)},[]);

  const resolveUser=S.useMemo(()=>{
    const map=new Map();
    const add=u=>{
      if(!u||typeof u!="object")return;
      const nm=String(u.full_name||u.name||u.email||"").trim();
      if(!nm)return;
      if(u.id)map.set(String(u.id).toLowerCase(),nm);
      if(u.email)map.set(String(u.email).toLowerCase(),nm);
      map.set(nm.toLowerCase(),nm);
    };
    (profiles||[]).forEach(add);
    (usersProp||[]).forEach(add);
    if(curUser)add(curUser);
    return raw=>{
      if(!raw)return"Sistema";
      const s=String(raw).trim();
      if(!s)return"Sistema";
      const hit=map.get(s.toLowerCase());
      if(hit)return hit;
      if(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(s))return"Personal de Turno";
      return s;
    };
  },[profiles,usersProp,curUser]);

  const sortedProducts=S.useMemo(()=>{
    return (Array.isArray(invProp)?invProp:[]).filter(it=>it&&it.id&&it.name).slice().sort((a,b)=>String(a.name||"").localeCompare(String(b.name||""),"es"));
  },[invProp]);

  const filteredPickerProducts=S.useMemo(()=>{
    const q=String(productQuery||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim();
    if(!q)return sortedProducts.slice(0,80);
    return sortedProducts.filter(it=>{
      const hay=(String(it.name||"")+" "+String(it.sku||"")+" "+String(it.category||"")).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
      return hay.indexOf(q)!==-1;
    }).slice(0,80);
  },[sortedProducts,productQuery]);

  const selectedProduct=S.useMemo(()=>{
    if(!selectedProductId||selectedProductId==="all")return null;
    return sortedProducts.find(it=>String(it.id)===String(selectedProductId))||null;
  },[sortedProducts,selectedProductId]);

  const allLedgerRows=S.useMemo(()=>{
    return window.__BISTRO_BUILD_PRODUCT_SUBLEDGER__({
      inventory:invProp,
      invoices:invcsProp,
      transfers:trProp,
      sales:salesProp,
      wasteLogs:wasteProp,
      stockMovements:stockMoves,
      recipes:recProp,
      branches:activeBranches,
      resolveUser:resolveUser,
      productId:selectedProductId
    });
  },[invProp,invcsProp,trProp,salesProp,wasteProp,stockMoves,recProp,activeBranches,resolveUser,selectedProductId]);

  const availableUsers=S.useMemo(()=>{
    const set=new Set();
    allLedgerRows.forEach(r=>{if(r.userName)set.add(r.userName)});
    return Array.from(set).sort((a,b)=>a.localeCompare(b,"es"));
  },[allLedgerRows]);

  const dateBounds=S.useMemo(()=>{
    if(periodMode==="all")return{start:"",end:""};
    if(periodMode==="today")return{start:todayStr,end:todayStr};
    if(periodMode==="week"){const d=new Date;d.setDate(d.getDate()-7);const s=window.__BISTRO_LOCAL_DATE_STR__?window.__BISTRO_LOCAL_DATE_STR__(d):d.toISOString().slice(0,10);return{start:s,end:todayStr}}
    if(periodMode==="month"){const d=new Date;const s=d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-01";return{start:s,end:todayStr}}
    return{start:rangeFrom||"",end:rangeTo||""};
  },[periodMode,todayStr,rangeFrom,rangeTo]);

  const filteredRows=S.useMemo(()=>{
    const q=selectedProductId==="all"?String(productQuery||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim():"";
    const list=allLedgerRows.filter(r=>{
      if(selectedBranchId!=="all"&&String(r.branchId)!==String(selectedBranchId))return!1;
      if(typeFilter==="entries"&&r.category!=="entry")return!1;
      if(typeFilter==="exits"&&r.category!=="exit")return!1;
      if(typeFilter==="transfers"&&r.category!=="transfer")return!1;
      if(userFilter!=="all"&&r.userName!==userFilter)return!1;
      if(dateBounds.start&&r.date&&r.date<dateBounds.start)return!1;
      if(dateBounds.end&&r.date&&r.date>dateBounds.end)return!1;
      if(q){
        const hay=(String(r.productName||"")+" "+String(r.docNumber||"")+" "+String(r.userName||"")+" "+String(r.branchName||"")+" "+String(r.detail||"")).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
        if(hay.indexOf(q)===-1)return!1;
      }
      return!0;
    });
    return sortDesc?list.slice().reverse():list;
  },[allLedgerRows,selectedBranchId,typeFilter,userFilter,dateBounds,sortDesc,selectedProductId,productQuery]);

  // Summary metrics
  const summary=S.useMemo(()=>{
    let entQty=0,entVal=0,entCount=0,salQty=0,salVal=0,salCount=0,trInQty=0,trOutQty=0,trVal=0,trCount=0;
    filteredRows.forEach(r=>{
      if(r.category==="entry"){entQty+=r.qtyIn;entVal+=r.totalCost;entCount++}
      else if(r.category==="exit"){salQty+=r.qtyOut;salVal+=r.totalCost;salCount++}
      else if(r.category==="transfer"){
        trCount++;
        if(r.transferDir==="in"){trInQty+=r.qtyIn;trVal+=r.totalCost}
        else{trOutQty+=r.qtyOut;trVal+=r.totalCost}
      }
    });
    let curStock=0,curValue=0,curUnitCost=0,curUnit="";
    if(selectedProduct){
      const brStockMap=selectedProduct.branchStock&&typeof selectedProduct.branchStock=="object"?selectedProduct.branchStock:{};
      if(selectedBranchId!=="all"){
        curStock=Math.max(0,Number(brStockMap[selectedBranchId]??0)||0);
        curUnit=window.__BISTRO_GET_ITEM_UNIT__?window.__BISTRO_GET_ITEM_UNIT__(selectedProduct,selectedBranchId):(selectedProduct.branchUnits?.[selectedBranchId]||selectedProduct.unit||"unidades");
        const vObj=window.__BISTRO_CALC_VALUATION__?window.__BISTRO_CALC_VALUATION__(selectedProduct,selectedBranchId,curStock):null;
        curUnitCost=vObj?vObj.weightedUnitCost:(window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(selectedProduct,selectedBranchId):Number(selectedProduct.costPerUnit||0));
        curValue=vObj?vObj.weightedTotalValue:Math.round(curStock*curUnitCost*100)/100;
      }else{
        curStock=Math.max(0,Number(selectedProduct.currentStock??selectedProduct.current_stock??0)||0);
        curUnit=selectedProduct.unit||"unidades";
        const vObj=window.__BISTRO_CALC_VALUATION__?window.__BISTRO_CALC_VALUATION__(selectedProduct,"all",curStock,brStockMap):null;
        curUnitCost=vObj?vObj.weightedUnitCost:Number(selectedProduct.costPerUnit||0);
        curValue=vObj?vObj.weightedTotalValue:Math.round(curStock*curUnitCost*100)/100;
      }
    }
    return{
      entQty:Math.round(entQty*10000)/10000,entVal:Math.round(entVal*100)/100,entCount,
      salQty:Math.round(salQty*10000)/10000,salVal:Math.round(salVal*100)/100,salCount,
      trInQty:Math.round(trInQty*10000)/10000,trOutQty:Math.round(trOutQty*10000)/10000,trVal:Math.round(trVal*100)/100,trCount,
      curStock:Math.round(curStock*10000)/10000,curValue:Math.round(curValue*100)/100,curUnitCost:Math.round(curUnitCost*10000)/10000,curUnit
    };
  },[filteredRows,selectedProduct,selectedBranchId]);

  // Per-branch breakdown when a single product is selected
  const branchBreakdown=S.useMemo(()=>{
    if(!selectedProduct)return[];
    const bIds=new Set(activeBranches.map(b=>String(b.id)));
    if(selectedProduct.branchStock&&typeof selectedProduct.branchStock=="object")Object.keys(selectedProduct.branchStock).forEach(k=>{if(k&&k!=="all")bIds.add(String(k))});
    allLedgerRows.forEach(r=>{if(r.branchId)bIds.add(String(r.branchId))});
    return Array.from(bIds).map(bid=>{
      const brObj=activeBranches.find(b=>String(b.id)===bid);
      const brName=brObj?brObj.name:bid;
      const unit=window.__BISTRO_GET_ITEM_UNIT__?window.__BISTRO_GET_ITEM_UNIT__(selectedProduct,bid):(selectedProduct.branchUnits?.[bid]||selectedProduct.unit||"unidades");
      const factor=window.__BISTRO_GET_BRANCH_CONV_FACTOR__?window.__BISTRO_GET_BRANCH_CONV_FACTOR__(selectedProduct,bid):1;
      const stock=Math.max(0,Number(selectedProduct.branchStock?.[bid]??0)||0);
      const vObj=window.__BISTRO_CALC_VALUATION__?window.__BISTRO_CALC_VALUATION__(selectedProduct,bid,stock):null;
      const unitCost=vObj&&vObj.weightedUnitCost>0?vObj.weightedUnitCost:(window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(selectedProduct,bid):0);
      const totalVal=vObj?vObj.weightedTotalValue:Math.round(stock*unitCost*100)/100;
      let qIn=0,qOut=0,trIn=0,trOut=0,movCount=0;
      allLedgerRows.forEach(r=>{
        if(String(r.branchId)!==bid)return;
        if(dateBounds.start&&r.date&&r.date<dateBounds.start)return;
        if(dateBounds.end&&r.date&&r.date>dateBounds.end)return;
        movCount++;
        if(r.category==="entry")qIn+=r.qtyIn;
        else if(r.category==="exit")qOut+=r.qtyOut;
        else if(r.category==="transfer"){if(r.transferDir==="in")trIn+=r.qtyIn;else trOut+=r.qtyOut}
      });
      return{branchId:bid,branchName:brName,unit,factor,stock:Math.round(stock*10000)/10000,unitCost,totalVal,qIn:Math.round(qIn*10000)/10000,qOut:Math.round(qOut*10000)/10000,trIn:Math.round(trIn*10000)/10000,trOut:Math.round(trOut*10000)/10000,movCount};
    }).filter(x=>x.stock>0||x.movCount>0||selectedBranchId===x.branchId);
  },[selectedProduct,activeBranches,allLedgerRows,dateBounds,selectedBranchId]);

  const exportCsv=S.useCallback(()=>{
    const esc=v=>'"'+String(v??"").replace(/"/g,'""')+'"';
    const headers=["Fecha","Hora","Tipo","Documento","Producto","Sucursal","Usuario","Entrada","Salida","Unidad","Costo Unitario","Importe Total","Saldo Sucursal","Detalle"];
    const lines=[headers.map(esc).join(",")];
    filteredRows.forEach(r=>{
      lines.push([r.date,r.time,r.subType,r.docNumber,r.productName,r.branchName,r.userName,r.qtyIn||0,r.qtyOut||0,r.unit,r.unitCost,r.totalCost,r.balanceQty,r.detail].map(esc).join(","));
    });
    const blob=new Blob(["\uFEFF"+lines.join("\n")],{type:"text/csv;charset=utf-8;"});
    const url=URL.createObjectURL(blob);
    const a=document.createElement("a");
    a.href=url;
    a.download="Submayor_"+(selectedProduct?selectedProduct.name.replace(/[^a-zA-Z0-9_-]+/g,"_").slice(0,30):"Productos")+"_"+todayStr+".csv";
    document.body.appendChild(a);a.click();document.body.removeChild(a);
    setTimeout(()=>URL.revokeObjectURL(url),1500);
  },[filteredRows,selectedProduct,todayStr]);

  const displayedRows=S.useMemo(()=>filteredRows.slice(0,visibleCount),[filteredRows,visibleCount]);

  return e.jsxDEV("div",{className:"max-w-7xl mx-auto px-3 sm:px-6 py-4 sm:py-6 space-y-5 text-slate-900 dark:text-slate-100",children:[
    /* Header bar */
    e.jsxDEV("div",{className:"flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-slate-200 dark:border-slate-800",children:[
      e.jsxDEV("div",{className:"min-w-0",children:[
        e.jsxDEV("div",{className:"flex items-center gap-2",children:[
          e.jsxDEV("h1",{className:"text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white truncate",children:"Submayor por Producto"},void 0,!1,{},void 0)
        ]},void 0,!1,{},void 0),
        e.jsxDEV("p",{className:"text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-0.5",children:"Entradas, salidas y traslados con costos unitarios por sucursal, fecha y usuario"},void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0),
      e.jsxDEV("div",{className:"flex items-center gap-2 shrink-0",children:[
        e.jsxDEV("button",{type:"button",onClick:()=>fetchCloudData(),disabled:isSyncing,className:"min-h-[40px] px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition whitespace-nowrap shrink-0 flex items-center gap-1.5 cursor-pointer disabled:opacity-50",children:[
          e.jsxDEV(go,{className:"w-3.5 h-3.5"+(isSyncing?" animate-spin":"")},void 0,!1,{},void 0),
          e.jsxDEV("span",{children:isSyncing?"Actualizando...":"Actualizar"},void 0,!1,{},void 0)
        ]},void 0,!0,{},void 0),
        e.jsxDEV("button",{type:"button",onClick:exportCsv,disabled:filteredRows.length===0,className:"min-h-[40px] px-3.5 py-2 text-xs font-semibold rounded-lg bg-slate-900 dark:bg-emerald-600 text-white hover:bg-slate-800 dark:hover:bg-emerald-500 transition whitespace-nowrap shrink-0 cursor-pointer disabled:opacity-40",children:"Exportar CSV"},void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0)
    ]},void 0,!0,{},void 0),

    /* Product selector + Filters (single flat surface, no nested card sandwiches) */
    e.jsxDEV("div",{className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 space-y-3.5",children:[
      e.jsxDEV("div",{className:"grid grid-cols-1 lg:grid-cols-12 gap-3",children:[
        /* Product picker */
        e.jsxDEV("div",{className:"lg:col-span-5 relative",children:[
          e.jsxDEV("label",{className:"block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1",children:"Producto"},void 0,!1,{},void 0),
          e.jsxDEV("div",{className:"flex items-center gap-2",children:[
            e.jsxDEV("input",{type:"text",value:showPicker?productQuery:(selectedProduct?selectedProduct.name:productQuery),placeholder:"Buscar producto o ver todos...",onFocus:()=>{setShowPicker(!0);if(selectedProduct)setProductQuery("")},onChange:ev=>{setProductQuery(ev.target.value);setShowPicker(!0);setVisibleCount(60)},className:"w-full min-h-[42px] px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-emerald-500"},void 0,!1,{},void 0),
            selectedProduct&&e.jsxDEV("button",{type:"button",onClick:()=>{setSelectedProductId("all");setProductQuery("");setShowPicker(!1);setVisibleCount(60)},className:"min-h-[42px] px-3 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap shrink-0 cursor-pointer",children:"Ver todos"},void 0,!1,{},void 0)
          ]},void 0,!0,{},void 0),
          showPicker&&e.jsxDEV("div",{className:"absolute z-30 left-0 right-0 mt-1 max-h-72 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg divide-y divide-slate-100 dark:divide-slate-800",children:[
            e.jsxDEV("button",{type:"button",onClick:()=>{setSelectedProductId("all");setProductQuery("");setShowPicker(!1);setVisibleCount(60)},className:"w-full text-left px-3 py-2.5 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center justify-between cursor-pointer"+(selectedProductId==="all"?" bg-emerald-50/70 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300":" text-slate-700 dark:text-slate-200"),children:[
              e.jsxDEV("span",{children:"Todos los productos (Submayor General)"},void 0,!1,{},void 0),
              e.jsxDEV("span",{className:"font-mono tabular-nums text-slate-400",children:sortedProducts.length+" ítems"},void 0,!1,{},void 0)
            ]},"pick-all",!0,{},void 0),
            filteredPickerProducts.map(prod=>{
              const stBr=selectedBranchId!=="all"?Math.max(0,Number(prod.branchStock?.[selectedBranchId]??0)||0):Math.max(0,Number(prod.currentStock??prod.current_stock??0)||0);
              const uBr=selectedBranchId!=="all"&&window.__BISTRO_GET_ITEM_UNIT__?window.__BISTRO_GET_ITEM_UNIT__(prod,selectedBranchId):(prod.unit||"u");
              const cBr=window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__?window.__BISTRO_RESOLVE_BRANCH_UNIT_COST__(prod,selectedBranchId):Number(prod.costPerUnit||0);
              return e.jsxDEV("button",{type:"button",onClick:()=>{setSelectedProductId(String(prod.id));setProductQuery("");setShowPicker(!1);setVisibleCount(60)},className:"w-full text-left px-3 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800 flex items-center justify-between gap-2 cursor-pointer"+(String(prod.id)===String(selectedProductId)?" bg-emerald-50/70 dark:bg-emerald-950/40":""),children:[
                e.jsxDEV("div",{className:"min-w-0",children:[
                  e.jsxDEV("div",{className:"text-xs font-semibold text-slate-900 dark:text-white truncate",children:prod.name},void 0,!1,{},void 0),
                  e.jsxDEV("div",{className:"text-[11px] text-slate-500 dark:text-slate-400 truncate",children:[prod.category||"General",prod.sku?" · "+prod.sku:""]},void 0,!0,{},void 0)
                ]},void 0,!0,{},void 0),
                e.jsxDEV("div",{className:"text-right shrink-0 font-mono tabular-nums",children:[
                  e.jsxDEV("div",{className:"text-xs font-semibold text-slate-800 dark:text-slate-100",children:fmtQty(stBr)+" "+uBr},void 0,!1,{},void 0),
                  e.jsxDEV("div",{className:"text-[11px] text-slate-500 dark:text-slate-400",children:fmtMoney(cBr)+" / "+uBr},void 0,!1,{},void 0)
                ]},void 0,!0,{},void 0)
              ]},prod.id,!0,{},void 0);
            }),
            e.jsxDEV("button",{type:"button",onClick:()=>setShowPicker(!1),className:"w-full text-center py-2 text-xs font-medium text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 bg-slate-50 dark:bg-slate-950 cursor-pointer",children:"Cerrar lista"},"pick-close",!1,{},void 0)
          ]},void 0,!0,{},void 0)
        ]},void 0,!0,{},void 0),

        /* Branch filter */
        e.jsxDEV("div",{className:"lg:col-span-3",children:[
          e.jsxDEV("label",{className:"block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1",children:"Sucursal"},void 0,!1,{},void 0),
          e.jsxDEV("select",{value:selectedBranchId,onChange:ev=>{setSelectedBranchId(ev.target.value);setVisibleCount(60)},className:"w-full min-h-[42px] px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-emerald-500 cursor-pointer",children:[
            e.jsxDEV("option",{value:"all",children:"Todas las sucursales"},void 0,!1,{},void 0),
            activeBranches.map(b=>e.jsxDEV("option",{value:b.id,children:b.name},b.id,!1,{},void 0))
          ]},void 0,!0,{},void 0)
        ]},void 0,!0,{},void 0),

        /* User filter */
        e.jsxDEV("div",{className:"lg:col-span-2",children:[
          e.jsxDEV("label",{className:"block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1",children:"Usuario"},void 0,!1,{},void 0),
          e.jsxDEV("select",{value:userFilter,onChange:ev=>{setUserFilter(ev.target.value);setVisibleCount(60)},className:"w-full min-h-[42px] px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-emerald-500 cursor-pointer",children:[
            e.jsxDEV("option",{value:"all",children:"Todos los usuarios"},void 0,!1,{},void 0),
            availableUsers.map(u=>e.jsxDEV("option",{value:u,children:u},u,!1,{},void 0))
          ]},void 0,!0,{},void 0)
        ]},void 0,!0,{},void 0),

        /* Period filter */
        e.jsxDEV("div",{className:"lg:col-span-2",children:[
          e.jsxDEV("label",{className:"block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1",children:"Fecha / Período"},void 0,!1,{},void 0),
          e.jsxDEV("select",{value:periodMode,onChange:ev=>{setPeriodMode(ev.target.value);setVisibleCount(60)},className:"w-full min-h-[42px] px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-emerald-500 cursor-pointer",children:[
            e.jsxDEV("option",{value:"all",children:"Todo el historial"},void 0,!1,{},void 0),
            e.jsxDEV("option",{value:"today",children:"Hoy"},void 0,!1,{},void 0),
            e.jsxDEV("option",{value:"week",children:"Últimos 7 días"},void 0,!1,{},void 0),
            e.jsxDEV("option",{value:"month",children:"Este mes"},void 0,!1,{},void 0),
            e.jsxDEV("option",{value:"custom",children:"Rango personalizado"},void 0,!1,{},void 0)
          ]},void 0,!0,{},void 0)
        ]},void 0,!0,{},void 0)
      ]},void 0,!0,{},void 0),

      /* Custom date range inputs */
      periodMode==="custom"&&e.jsxDEV("div",{className:"grid grid-cols-2 sm:flex sm:items-center gap-2.5 pt-1",children:[
        e.jsxDEV("div",{className:"flex items-center gap-2",children:[
          e.jsxDEV("label",{className:"text-xs font-medium text-slate-500 dark:text-slate-400 whitespace-nowrap",children:"Desde"},void 0,!1,{},void 0),
          e.jsxDEV("input",{type:"date",value:rangeFrom,onChange:ev=>setRangeFrom(ev.target.value),className:"w-full sm:w-auto min-h-[38px] px-2.5 py-1.5 text-xs font-mono rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white"},void 0,!1,{},void 0)
        ]},void 0,!0,{},void 0),
        e.jsxDEV("div",{className:"flex items-center gap-2",children:[
          e.jsxDEV("label",{className:"text-xs font-medium text-slate-500 dark:text-slate-400 whitespace-nowrap",children:"Hasta"},void 0,!1,{},void 0),
          e.jsxDEV("input",{type:"date",value:rangeTo,onChange:ev=>setRangeTo(ev.target.value),className:"w-full sm:w-auto min-h-[38px] px-2.5 py-1.5 text-xs font-mono rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white"},void 0,!1,{},void 0)
        ]},void 0,!0,{},void 0)
      ]},void 0,!0,{},void 0),

      /* Segmented Movement Type Control + Chronological Sort Toggle */
      e.jsxDEV("div",{className:"flex flex-wrap items-center justify-between gap-2.5 pt-2 border-t border-slate-100 dark:border-slate-800",children:[
        e.jsxDEV("div",{className:"inline-flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800/80 rounded-lg overflow-x-auto max-w-full",children:[
          [["all","Todos"],["entries","Entradas"],["exits","Salidas"],["transfers","Traslados"]].map(([id,lbl])=>
            e.jsxDEV("button",{type:"button",onClick:()=>{setTypeFilter(id);setVisibleCount(60)},className:"px-3 py-1.5 text-xs font-semibold rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"+(typeFilter===id?" bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm":" text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white"),children:lbl},id,!1,{},void 0)
          )
        ]},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400",children:[
          e.jsxDEV("span",{className:"font-mono tabular-nums",children:filteredRows.length+" movimiento(s)"},void 0,!1,{},void 0),
          e.jsxDEV("span",{"aria-hidden":"true",children:"·"},void 0,!1,{},void 0),
          e.jsxDEV("button",{type:"button",onClick:()=>setSortDesc(v=>!v),className:"font-semibold text-slate-700 dark:text-slate-200 hover:text-emerald-600 dark:hover:text-emerald-400 whitespace-nowrap cursor-pointer",children:sortDesc?"Orden: Más reciente":"Orden: Cronológico"},void 0,!1,{},void 0)
        ]},void 0,!0,{},void 0)
      ]},void 0,!0,{},void 0)
    ]},void 0,!0,{},void 0),

    /* 4-Column Accounting Summary Strip */
    e.jsxDEV("div",{className:"grid grid-cols-2 lg:grid-cols-4 gap-3",children:[
      e.jsxDEV("div",{className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-3.5",children:[
        e.jsxDEV("div",{className:"text-xs font-medium text-slate-500 dark:text-slate-400",children:"Entradas ("+summary.entCount+")"},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-1 text-lg sm:text-xl font-bold font-mono tabular-nums text-emerald-700 dark:text-emerald-400",children:fmtMoney(summary.entVal)},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-0.5 text-xs font-mono tabular-nums text-slate-500 dark:text-slate-400",children:"+"+fmtQty(summary.entQty)+(selectedProduct?" "+summary.curUnit:" uds.")},void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0),
      e.jsxDEV("div",{className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-3.5",children:[
        e.jsxDEV("div",{className:"text-xs font-medium text-slate-500 dark:text-slate-400",children:"Salidas ("+summary.salCount+")"},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-1 text-lg sm:text-xl font-bold font-mono tabular-nums text-rose-700 dark:text-rose-400",children:fmtMoney(summary.salVal)},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-0.5 text-xs font-mono tabular-nums text-slate-500 dark:text-slate-400",children:"-"+fmtQty(summary.salQty)+(selectedProduct?" "+summary.curUnit:" uds.")},void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0),
      e.jsxDEV("div",{className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-3.5",children:[
        e.jsxDEV("div",{className:"text-xs font-medium text-slate-500 dark:text-slate-400",children:"Traslados ("+summary.trCount+")"},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-1 text-lg sm:text-xl font-bold font-mono tabular-nums text-sky-700 dark:text-sky-400",children:fmtMoney(summary.trVal)},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-0.5 text-xs font-mono tabular-nums text-slate-500 dark:text-slate-400",children:"+"+fmtQty(summary.trInQty)+" / -"+fmtQty(summary.trOutQty)},void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0),
      e.jsxDEV("div",{className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-3.5",children:[
        e.jsxDEV("div",{className:"text-xs font-medium text-slate-500 dark:text-slate-400",children:selectedProduct?"Existencia actual":"Movimientos totales"},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-1 text-lg sm:text-xl font-bold font-mono tabular-nums text-slate-900 dark:text-white",children:selectedProduct?fmtMoney(summary.curValue):String(filteredRows.length)},void 0,!1,{},void 0),
        e.jsxDEV("div",{className:"mt-0.5 text-xs font-mono tabular-nums text-slate-500 dark:text-slate-400 truncate",children:selectedProduct?(fmtQty(summary.curStock)+" "+summary.curUnit+" · "+fmtMoney(summary.curUnitCost)+"/u"):(activeBranches.length+" sucursal(es)")},void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0)
    ]},void 0,!0,{},void 0),

    /* Per-Branch Cost & Stock Breakdown when a specific product is selected */
    selectedProduct&&branchBreakdown.length>0&&e.jsxDEV("div",{className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden",children:[
      e.jsxDEV("div",{className:"px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2",children:[
        e.jsxDEV("h2",{className:"text-sm font-semibold text-slate-900 dark:text-white",children:"Resumen por Sucursal · "+selectedProduct.name},void 0,!1,{},void 0),
        selectedBranchId!=="all"&&e.jsxDEV("button",{type:"button",onClick:()=>setSelectedBranchId("all"),className:"text-xs font-semibold text-emerald-600 dark:text-emerald-400 hover:underline cursor-pointer",children:"Mostrar todas"},void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0),
      e.jsxDEV("div",{className:"overflow-x-auto",children:
        e.jsxDEV("table",{className:"w-full text-left border-collapse text-xs",children:[
          e.jsxDEV("thead",{className:"bg-slate-50 dark:bg-slate-950/60 text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800",children:
            e.jsxDEV("tr",{children:[
              e.jsxDEV("th",{className:"py-2.5 px-4 font-semibold",children:"Sucursal"},void 0,!1,{},void 0),
              e.jsxDEV("th",{className:"py-2.5 px-3 font-semibold",children:"Unidad"},void 0,!1,{},void 0),
              e.jsxDEV("th",{className:"py-2.5 px-3 font-semibold text-right",children:"Entradas"},void 0,!1,{},void 0),
              e.jsxDEV("th",{className:"py-2.5 px-3 font-semibold text-right",children:"Salidas"},void 0,!1,{},void 0),
              e.jsxDEV("th",{className:"py-2.5 px-3 font-semibold text-right",children:"Traslados (+/-)"},void 0,!1,{},void 0),
              e.jsxDEV("th",{className:"py-2.5 px-3 font-semibold text-right",children:"Stock Actual"},void 0,!1,{},void 0),
              e.jsxDEV("th",{className:"py-2.5 px-3 font-semibold text-right",children:"Costo Unit."},void 0,!1,{},void 0),
              e.jsxDEV("th",{className:"py-2.5 px-4 font-semibold text-right",children:"Valor Stock"},void 0,!1,{},void 0)
            ]},void 0,!0,{},void 0)
          },void 0,!1,{},void 0),
          e.jsxDEV("tbody",{className:"divide-y divide-slate-100 dark:divide-slate-800",children:
            branchBreakdown.map(br=>
              e.jsxDEV("tr",{onClick:()=>setSelectedBranchId(selectedBranchId===br.branchId?"all":br.branchId),className:"hover:bg-slate-50 dark:hover:bg-slate-800/60 cursor-pointer transition-colors"+(selectedBranchId===br.branchId?" bg-emerald-50/50 dark:bg-emerald-950/30":""),children:[
                e.jsxDEV("td",{className:"py-2.5 px-4 font-semibold text-slate-900 dark:text-white whitespace-nowrap",children:br.branchName},void 0,!1,{},void 0),
                e.jsxDEV("td",{className:"py-2.5 px-3 text-slate-600 dark:text-slate-300 whitespace-nowrap",children:br.unit+(br.factor>1.0001?" (×"+br.factor+")":"")},void 0,!1,{},void 0),
                e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums text-emerald-700 dark:text-emerald-400",children:"+"+fmtQty(br.qIn)},void 0,!1,{},void 0),
                e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums text-rose-700 dark:text-rose-400",children:"-"+fmtQty(br.qOut)},void 0,!1,{},void 0),
                e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums text-sky-700 dark:text-sky-400 whitespace-nowrap",children:"+"+fmtQty(br.trIn)+" / -"+fmtQty(br.trOut)},void 0,!1,{},void 0),
                e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums font-bold text-slate-900 dark:text-white",children:fmtQty(br.stock)},void 0,!1,{},void 0),
                e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums text-slate-700 dark:text-slate-200",children:fmtMoney(br.unitCost)},void 0,!1,{},void 0),
                e.jsxDEV("td",{className:"py-2.5 px-4 text-right font-mono tabular-nums font-bold text-slate-900 dark:text-white",children:fmtMoney(br.totalVal)},void 0,!1,{},void 0)
              ]},br.branchId,!0,{},void 0)
            )
          },void 0,!1,{},void 0)
        ]},void 0,!0,{},void 0)
      },void 0,!1,{},void 0)
    ]},void 0,!0,{},void 0),

    /* Main Subledger Movements Container */
    e.jsxDEV("div",{className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden",children:[
      filteredRows.length===0?
        e.jsxDEV("div",{className:"px-6 py-12 text-center space-y-2",children:[
          e.jsxDEV("p",{className:"text-sm font-semibold text-slate-700 dark:text-slate-200",children:"No hay movimientos registrados para los filtros seleccionados"},void 0,!1,{},void 0),
          e.jsxDEV("p",{className:"text-xs text-slate-500 dark:text-slate-400",children:"Prueba cambiando el producto, la sucursal o el rango de fechas para ver entradas, salidas y traslados."},void 0,!1,{},void 0),
          (selectedBranchId!=="all"||typeFilter!=="all"||userFilter!=="all"||periodMode!=="all")&&e.jsxDEV("button",{type:"button",onClick:()=>{setSelectedBranchId("all");setTypeFilter("all");setUserFilter("all");setPeriodMode("all")},className:"mt-2 px-4 py-2 text-xs font-semibold rounded-lg border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer",children:"Limpiar filtros"},void 0,!1,{},void 0)
        ]},void 0,!0,{},void 0)
      :e.jsxDEV(S.Fragment,{children:[
        /* Desktop High-Density Ledger Table */
        e.jsxDEV("div",{className:"hidden md:block overflow-x-auto",children:
          e.jsxDEV("table",{className:"w-full text-left border-collapse text-xs",children:[
            e.jsxDEV("thead",{className:"bg-slate-50 dark:bg-slate-950/60 text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800",children:
              e.jsxDEV("tr",{children:[
                e.jsxDEV("th",{className:"py-3 px-4 font-semibold whitespace-nowrap",children:"Fecha / Hora"},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-3 font-semibold whitespace-nowrap",children:"Operación / Doc."},void 0,!1,{},void 0),
                !selectedProduct&&e.jsxDEV("th",{className:"py-3 px-3 font-semibold",children:"Producto"},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-3 font-semibold whitespace-nowrap",children:"Sucursal"},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-3 font-semibold whitespace-nowrap",children:"Usuario"},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-3 font-semibold text-right whitespace-nowrap",children:"Entrada"},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-3 font-semibold text-right whitespace-nowrap",children:"Salida"},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-3 font-semibold text-right whitespace-nowrap",children:"Costo Unit."},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-3 font-semibold text-right whitespace-nowrap",children:"Importe"},void 0,!1,{},void 0),
                e.jsxDEV("th",{className:"py-3 px-4 font-semibold text-right whitespace-nowrap",children:"Saldo"},void 0,!1,{},void 0)
              ]},void 0,!0,{},void 0)
            },void 0,!1,{},void 0),
            e.jsxDEV("tbody",{className:"divide-y divide-slate-100 dark:divide-slate-800",children:
              displayedRows.map(r=>{
                const typeColor=r.category==="entry"?"text-emerald-700 dark:text-emerald-400":r.category==="exit"?"text-rose-700 dark:text-rose-400":"text-sky-700 dark:text-sky-400";
                return e.jsxDEV("tr",{onClick:()=>{if(!selectedProduct&&r.productId){setSelectedProductId(r.productId);setVisibleCount(60)}},className:"hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"+(!selectedProduct?" cursor-pointer":""),children:[
                  e.jsxDEV("td",{className:"py-2.5 px-4 whitespace-nowrap font-mono tabular-nums",children:[
                    e.jsxDEV("div",{className:"font-semibold text-slate-900 dark:text-slate-100",children:r.date||"—"},void 0,!1,{},void 0),
                    e.jsxDEV("div",{className:"text-[11px] text-slate-400",children:r.time},void 0,!1,{},void 0)
                  ]},void 0,!0,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-3 max-w-[230px]",children:[
                    e.jsxDEV("div",{className:"font-semibold "+typeColor,children:r.subType},void 0,!1,{},void 0),
                    e.jsxDEV("div",{className:"text-[11px] text-slate-500 dark:text-slate-400 truncate",title:r.docNumber+" · "+r.detail,children:[r.docNumber," · ",r.detail]},void 0,!0,{},void 0)
                  ]},void 0,!0,{},void 0),
                  !selectedProduct&&e.jsxDEV("td",{className:"py-2.5 px-3 max-w-[180px]",children:[
                    e.jsxDEV("div",{className:"font-semibold text-slate-900 dark:text-white truncate",children:r.productName},void 0,!1,{},void 0),
                    r.productSku&&e.jsxDEV("div",{className:"text-[11px] font-mono text-slate-400",children:r.productSku},void 0,!1,{},void 0)
                  ]},void 0,!0,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-3 whitespace-nowrap text-slate-700 dark:text-slate-300",children:r.branchName},void 0,!1,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-3 whitespace-nowrap text-slate-700 dark:text-slate-300",children:r.userName},void 0,!1,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums whitespace-nowrap font-semibold text-emerald-700 dark:text-emerald-400",children:r.qtyIn>0?"+"+fmtQty(r.qtyIn)+" "+r.unit:"—"},void 0,!1,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums whitespace-nowrap font-semibold text-rose-700 dark:text-rose-400",children:r.qtyOut>0?"-"+fmtQty(r.qtyOut)+" "+r.unit:"—"},void 0,!1,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums whitespace-nowrap text-slate-700 dark:text-slate-200",children:fmtMoney(r.unitCost)},void 0,!1,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-3 text-right font-mono tabular-nums whitespace-nowrap font-semibold text-slate-900 dark:text-white",children:fmtMoney(r.totalCost)},void 0,!1,{},void 0),
                  e.jsxDEV("td",{className:"py-2.5 px-4 text-right font-mono tabular-nums whitespace-nowrap font-semibold text-slate-700 dark:text-slate-200",children:fmtQty(r.balanceQty)+" "+r.unit},void 0,!1,{},void 0)
                ]},r.id,!0,{},void 0);
              })
            },void 0,!1,{},void 0)
          ]},void 0,!0,{},void 0)
        },void 0,!1,{},void 0),

        /* Mobile APK Touch-Friendly Ledger Rows (Zero Horizontal Overflow) */
        e.jsxDEV("div",{className:"md:hidden divide-y divide-slate-100 dark:divide-slate-800",children:
          displayedRows.map(r=>{
            const typeColor=r.category==="entry"?"text-emerald-700 dark:text-emerald-400":r.category==="exit"?"text-rose-700 dark:text-rose-400":"text-sky-700 dark:text-sky-400";
            const qtyText=r.qtyIn>0?"+"+fmtQty(r.qtyIn)+" "+r.unit:"-"+fmtQty(r.qtyOut)+" "+r.unit;
            return e.jsxDEV("div",{onClick:()=>{if(!selectedProduct&&r.productId){setSelectedProductId(r.productId);setVisibleCount(60)}},className:"p-3.5 space-y-1.5 active:bg-slate-50 dark:active:bg-slate-800/70",children:[
              e.jsxDEV("div",{className:"flex items-start justify-between gap-2",children:[
                e.jsxDEV("div",{className:"min-w-0",children:[
                  !selectedProduct&&e.jsxDEV("div",{className:"text-sm font-bold text-slate-900 dark:text-white truncate",children:r.productName},void 0,!1,{},void 0),
                  e.jsxDEV("div",{className:"text-xs font-semibold "+typeColor,children:[r.subType," · ",r.docNumber]},void 0,!0,{},void 0)
                ]},void 0,!0,{},void 0),
                e.jsxDEV("div",{className:"text-right shrink-0 font-mono tabular-nums",children:[
                  e.jsxDEV("div",{className:"text-sm font-bold "+typeColor,children:qtyText},void 0,!1,{},void 0),
                  e.jsxDEV("div",{className:"text-xs font-semibold text-slate-900 dark:text-white",children:fmtMoney(r.totalCost)},void 0,!1,{},void 0)
                ]},void 0,!0,{},void 0)
              ]},void 0,!0,{},void 0),
              e.jsxDEV("div",{className:"text-xs text-slate-500 dark:text-slate-400 flex flex-wrap items-center gap-x-1.5 gap-y-0.5",children:[
                e.jsxDEV("span",{className:"font-mono tabular-nums",children:r.date+" "+r.time},void 0,!1,{},void 0),
                e.jsxDEV("span",{"aria-hidden":"true",children:"·"},void 0,!1,{},void 0),
                e.jsxDEV("span",{className:"font-medium text-slate-700 dark:text-slate-300",children:r.branchName},void 0,!1,{},void 0),
                e.jsxDEV("span",{"aria-hidden":"true",children:"·"},void 0,!1,{},void 0),
                e.jsxDEV("span",{children:r.userName},void 0,!1,{},void 0)
              ]},void 0,!0,{},void 0),
              e.jsxDEV("div",{className:"text-[11px] text-slate-500 dark:text-slate-400 flex items-center justify-between gap-2 pt-0.5",children:[
                e.jsxDEV("span",{className:"truncate",children:r.detail},void 0,!1,{},void 0),
                e.jsxDEV("span",{className:"font-mono tabular-nums shrink-0 text-slate-600 dark:text-slate-300",children:"C/U "+fmtMoney(r.unitCost)+" · Saldo "+fmtQty(r.balanceQty)},void 0,!1,{},void 0)
              ]},void 0,!0,{},void 0)
            ]},r.id,!0,{},void 0);
          })
        },void 0,!1,{},void 0),

        /* Load More pagination button for smooth 60FPS mobile scrolling */
        filteredRows.length>visibleCount&&e.jsxDEV("div",{className:"p-3 border-t border-slate-100 dark:border-slate-800 text-center",children:
          e.jsxDEV("button",{type:"button",onClick:()=>setVisibleCount(c=>c+60),className:"min-h-[40px] px-4 py-2 text-xs font-semibold rounded-lg border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer",children:"Mostrar más movimientos ("+displayedRows.length+" de "+filteredRows.length+")"},void 0,!1,{},void 0)
        },void 0,!1,{},void 0)
      ]},void 0,!0,{},void 0)
    ]},void 0,!1,{},void 0)
  ]},void 0,!0,{},void 0);
};
'''

anchor_zq = 'const zQ=({workShifts:t=[],sales:a=[],expenses:r=[],invoices:n=[],wasteLogs:s=[],transfers:o=[],cashClosings:l=[],ipvSheets:c=[],branches:u=[],users:m=[],inventory:b=[],currency:v,currentUser:p,onNavigate:f,initialDate:y,initialBranchId:N,initialShiftId:E})=>{'
src = replace_exact(src, anchor_zq, SUBLEDGER_CODE + "\n" + anchor_zq, "1. Inject Submayor engine & component")

# ---------------------------------------------------------------------------
# 2. Wire into Navbar.tsx (desktop sidebar right below Inventario & Stock)
# ---------------------------------------------------------------------------
old_nav_inv = (
    '{id:"inventory",label:"Inventario & Stock",icon:e.jsxDEV(wl,{className:"w-4 h-4"},void 0,!1,{fileName:"/app/applet/src/components/Navbar.tsx",lineNumber:228,columnNumber:13},void 0),badge:I>0?`Alerta (${I})`:void 0,badgeColor:"bg-amber-500 text-slate-950 font-bold",allowedRoles:["admin","manager","clerk","kitchen"]},'
)
new_nav_inv = (
    old_nav_inv
    + '{id:"product-subledger",label:"Submayor por Producto",icon:e.jsxDEV(C0,{className:"w-4 h-4 text-indigo-400"},void 0,!1,{fileName:"/app/applet/src/components/Navbar.tsx",lineNumber:232,columnNumber:13},void 0),allowedRoles:["admin","manager","clerk","kitchen"]},'
)
src = replace_exact(src, old_nav_inv, new_nav_inv, "2. Navbar.tsx entry")

# ---------------------------------------------------------------------------
# 3. Wire into RightSideMenu.tsx (right drawer under category: "inventario")
# ---------------------------------------------------------------------------
old_rsm_inv = (
    '{id:"inventory",viewId:"inventory",label:"Inventario & Stock",description:"Existencias, costos de compra, mínimos y código QR",icon:e.jsxDEV(wl,{className:"w-4 h-4 text-indigo-400"},void 0,!1,{fileName:"/app/applet/src/components/RightSideMenu.tsx",lineNumber:279,columnNumber:15},void 0),badge:f>0?`Bajo Stock (${f})`:void 0,badgeColor:"bg-amber-500 text-slate-950 font-bold",category:"inventario",allowedRoles:["admin","manager","clerk","kitchen"]},'
)
new_rsm_inv = (
    old_rsm_inv
    + '{id:"product-subledger",viewId:"product-subledger",label:"Submayor por Producto",description:"Entradas, salidas y traslados con costos por sucursal, fecha y usuario",icon:e.jsxDEV(C0,{className:"w-4 h-4 text-indigo-400"},void 0,!1,{fileName:"/app/applet/src/components/RightSideMenu.tsx",lineNumber:285,columnNumber:15},void 0),category:"inventario",allowedRoles:["admin","manager","clerk","kitchen","cajero","dependiente"]},'
)
src = replace_exact(src, old_rsm_inv, new_rsm_inv, "3. RightSideMenu.tsx entry")

# ---------------------------------------------------------------------------
# 4. Wire into Mobile APK Quick Launcher Menu
# ---------------------------------------------------------------------------
old_mob_menu = (
    '{id:"operations-log",label:"Libro Diario",shortLabel:"Diario",subtitle:"Bitácora de ventas",icon:e.jsxDEV(C0,{className:"w-5 h-5"},void 0,!1,{},void 0),bgClass:"bg-emerald-500/20 text-emerald-400",hoverClass:"hover:border-emerald-500/50 active:bg-emerald-600/30",allowedRoles:["admin","manager","clerk","kitchen","cajero","dependiente"]},'
)
new_mob_menu = (
    old_mob_menu
    + '{id:"product-subledger",label:"Submayor Producto",shortLabel:"Submayor",subtitle:"Entradas, salidas y traslados",icon:e.jsxDEV(C0,{className:"w-5 h-5"},void 0,!1,{},void 0),bgClass:"bg-indigo-500/20 text-indigo-400",hoverClass:"hover:border-indigo-500/50 active:bg-indigo-600/30",allowedRoles:["admin","manager","clerk","kitchen","cajero","dependiente"]},'
)
src = replace_exact(src, old_mob_menu, new_mob_menu, "4. Mobile APK quick menu entry")

# ---------------------------------------------------------------------------
# 5. Wire InventoryView.tsx header shortcut + per-row 'Ver Submayor' button
# ---------------------------------------------------------------------------
old_inv_row_edit = (
    'e.jsxDEV("button",{type:"button",onClick:()=>Be(Se),className:"p-1 hover:bg-blue-50 dark:hover:bg-blue-950/50 text-blue-600 rounded-lg transition",title:"Editar artículo",children:e.jsxDEV(ou,{className:"w-3 h-3"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2378,columnNumber:29},void 0)},"btn-edit-item",!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2372,columnNumber:27},void 0),'
)
new_inv_row_edit = (
    'e.jsxDEV("button",{type:"button",onClick:ja=>{ja.stopPropagation();try{window.__BISTRO_SUBLEDGER_NAV_HINT__={productId:String(Se.id||""),branchId:Me||"all",ts:Date.now()};window.dispatchEvent(new CustomEvent("bistro_subledger_select",{detail:{productId:String(Se.id||""),branchId:Me||"all"}}));window.dispatchEvent(new CustomEvent("bistro_navigate_view",{detail:"product-subledger"}))}catch{}},className:"p-1 hover:bg-indigo-50 dark:hover:bg-indigo-950/50 text-indigo-600 dark:text-indigo-400 rounded-lg transition cursor-pointer",title:"Ver Submayor del producto",children:e.jsxDEV(C0,{className:"w-3 h-3"},void 0,!1,{},void 0)},"btn-submayor-item",!1,{},void 0),'
    + old_inv_row_edit
)
src = replace_exact(src, old_inv_row_edit, new_inv_row_edit, "5a. InventoryView row Submayor button")

old_inv_hdr_btn = (
    'e.jsxDEV("button",{id:"add-inventory-item-btn",onClick:()=>It(),className:"flex items-center space-x-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm transition",children:[e.jsxDEV(to,{className:"w-4 h-4"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:1549,columnNumber:15},void 0),e.jsxDEV("span",{children:"Nuevo Artículo"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:1550,columnNumber:15},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:1544,columnNumber:13},void 0)'
)
if old_inv_hdr_btn in src:
    new_inv_hdr_btn = (
        'e.jsxDEV(S.Fragment,{children:['
        'e.jsxDEV("button",{type:"button",onClick:()=>{try{window.__BISTRO_SUBLEDGER_NAV_HINT__={productId:"all",branchId:Me||"all",ts:Date.now()};window.dispatchEvent(new CustomEvent("bistro_navigate_view",{detail:"product-subledger"}))}catch{}},className:"flex items-center space-x-1.5 px-3 py-2 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition cursor-pointer whitespace-nowrap",title:"Abrir Submayor por Producto",children:[e.jsxDEV(C0,{className:"w-4 h-4 text-indigo-500"},void 0,!1,{},void 0),e.jsxDEV("span",{children:"Submayor"},void 0,!1,{},void 0)]},void 0,!0,{},void 0),'
        + old_inv_hdr_btn
        + ']},void 0,!0,{},void 0)'
    )
    src = replace_exact(src, old_inv_hdr_btn, new_inv_hdr_btn, "5b. InventoryView header Submayor button")
else:
    print("NOTE: InventoryView header button anchor differed slightly; skipping 5b (Navbar + RightSideMenu + Mobile APK + row shortcut active)")

# ---------------------------------------------------------------------------
# 6. Mount route in App.tsx (`r==="product-subledger"`)
# ---------------------------------------------------------------------------
old_app_oplog = (
    'r==="operations-log"&&e.jsxDEV(zQ,{workShifts:Jt,sales:it,expenses:Ot,invoices:Oe,wasteLogs:ze,transfers:g,cashClosings:Lt,ipvSheets:ot,branches:N,users:v,inventory:We,currency:q,currentUser:b,onNavigate:Ve=>n(Ve)},void 0,!1,{fileName:"/app/applet/src/App.tsx",lineNumber:3006,columnNumber:11},this),'
)
new_app_oplog = (
    old_app_oplog
    + 'r==="product-subledger"&&e.jsxDEV(__BISTRO_PRODUCT_SUBLEDGER_VIEW__,{inventory:We,invoices:Oe,transfers:g,sales:it,wasteLogs:ze,recipes:Vt,branches:N,users:v,currentUser:l,currency:q,settings:f,onNavigate:Ve=>n(Ve)},void 0,!1,{fileName:"/app/applet/src/App.tsx",lineNumber:3015,columnNumber:11},this),'
)
src = replace_exact(src, old_app_oplog, new_app_oplog, "6. App.tsx route r===product-subledger")

BUNDLE.write_text(src, encoding="utf-8")
print(f"SUCCESS: Patched {BUNDLE} ({orig_len} -> {len(src)} bytes, delta {len(src)-orig_len:+d})")
