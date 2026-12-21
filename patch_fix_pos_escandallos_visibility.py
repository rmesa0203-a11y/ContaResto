#!/usr/bin/env python3
"""
Fix escandallos assigned to a branch not appearing in their assigned categories in that branch's POS (TPV):
  1. RecipeCostingView.Vr:
     - Save the recipe's chosen menu category (`String(re || "Elaboraciones")`) on `Ca` (local inventory twin),
       `Qr` (Supabase inventory row), and `Mn` (`__BISTRO_LOCAL_STORE__`) instead of hardcoding "Elaboraciones".
     - Explicitly set `showInPOS: true, show_in_pos: true, visible_in_pos: true` on `Ca` and `Xt`.
  2. window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__:
     - Normalize branch IDs with `String(...).trim()` when matching `visibleBranches` so string/whitespace
       mismatches never falsely hide an elaboration.
  3. PosView.tsx `invRes` background sync:
     - Preserve `visibleBranches` from `Zr`/`Rr` and avoid overwriting a real menu category in `Zr.category`
       when Supabase `inventory.category` still holds legacy `"Elaboraciones"`.
  4. PosView.tsx `Zt` (category chips) & `bo` (product cards):
     - Also scan `(t || [])` (recipes) for any active, branch-visible escandallo not already represented in `J`
       so newly created or synced escandallos ALWAYS appear in their assigned category in that branch's POS.
     - Do NOT hide branch-assigned escandallos from `bo` when `Ws(xa, br).isExhausted` is true (the card UI
       already renders the clear "Agotado" badge and `qn` enforces stock on tap; hiding them caused category
       tabs to appear empty).
     - In `Ws`, when a recipe has ingredients exclusively from the Biblioteca (0 tracked inventory rows found,
       `ao === 0`), treat it as "Elaboración a pedido" (`isExhausted = false`) instead of permanently exhausted.
     - Match selected category `T` accent- and case-insensitively (`la(os) === la(T)`).
"""

PATH = "assets/index-DCC2oYkl.js"
with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

orig_len = len(src)

def replace_exact(text, old, new, label, expected=1):
    cnt = text.count(old)
    if cnt != expected:
        raise RuntimeError(f"[{label}] expected {expected} occurrence(s), found {cnt}")
    out = text.replace(old, new)
    print(f"OK [{label}]: replaced {cnt} occurrence(s) (delta {(len(new)-len(old))*cnt:+d})")
    return out

# ---------------------------------------------------------------------------
# 1. Normalize branch ID comparison in __BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__
# ---------------------------------------------------------------------------
old_vis_fn = (
    'window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__=function(p,f){if(!p||!f||f==="all")return!0;'
    'var y=p.visibleBranches!==void 0?p.visibleBranches:p.visible_branches!==void 0?p.visible_branches:p.raw_data&&p.raw_data.visibleBranches!==void 0?p.raw_data.visibleBranches:p.data&&p.data.visibleBranches!==void 0?p.data.visibleBranches:null;'
    'return Array.isArray(y)?y.includes(f):!0}'
)
new_vis_fn = (
    'window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__=function(p,f){if(!p||!f||f==="all")return!0;'
    'var y=p.visibleBranches!==void 0?p.visibleBranches:p.visible_branches!==void 0?p.visible_branches:p.raw_data&&p.raw_data.visibleBranches!==void 0?p.raw_data.visibleBranches:p.data&&p.data.visibleBranches!==void 0?p.data.visibleBranches:null;'
    'var tf=String(f).trim();return Array.isArray(y)?y.some(function(b){return String(b||"").trim()===tf}):!0}'
)
src = replace_exact(src, old_vis_fn, new_vis_fn, "1. __BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__ normalized ID match")

# ---------------------------------------------------------------------------
# 2. RecipeCostingView.Vr: preserve chosen menu category `re` & showInPOS: true
#    on Ca, Xt, Qr, and Mn
# ---------------------------------------------------------------------------
old_ca = (
    'Ca={...dt||{},id:Qt,sku:dt?.sku||"ELAB-"+Ia.slice(-6).toUpperCase(),name:ea,category:"Elaboraciones",productType:"elaborated",product_type:"elaborated",is_produced_internally:!0,recipe_id:Ia,branchId:Qa,costingBranchId:te,'
)
new_ca = (
    'Ca={...dt||{},id:Qt,sku:dt?.sku||"ELAB-"+Ia.slice(-6).toUpperCase(),name:ea,category:String(re||"Elaboraciones"),showInPOS:!0,show_in_pos:!0,visible_in_pos:!0,productType:"elaborated",product_type:"elaborated",is_produced_internally:!0,recipe_id:Ia,branchId:Qa,costingBranchId:te,'
)
src = replace_exact(src, old_ca, new_ca, "2a. RecipeCostingView Ca menu category & showInPOS")

old_xt_active = 'totalIndirectCost:+mt.toFixed(4),active:!0,updatedAt:Ta,'
new_xt_active = 'totalIndirectCost:+mt.toFixed(4),active:!0,showInPOS:!0,show_in_pos:!0,visible_in_pos:!0,updatedAt:Ta,'
src = replace_exact(src, old_xt_active, new_xt_active, "2b. RecipeCostingView Xt showInPOS flags")

old_mn = 'Mn={id:Qt,item_id:Qt,name:ea,category:"Elaboraciones",unit:Ht||"porciones",'
new_mn = 'Mn={id:Qt,item_id:Qt,name:ea,category:String(re||"Elaboraciones"),showInPOS:!0,productType:"elaborated",is_produced_internally:!0,recipe_id:Ia,visibleBranches:sa,unit:Ht||"porciones",'
src = replace_exact(src, old_mn, new_mn, "2c. RecipeCostingView Mn local store category & flags")

old_qr = 'Qr={id:Qt,sku:Ca.sku,name:ea,category:"Elaboraciones",product_type:"elaborated",unit:Ht||"porciones",'
new_qr = 'Qr={id:Qt,sku:Ca.sku,name:ea,category:String(re||"Elaboraciones"),product_type:"elaborated",unit:Ht||"porciones",'
src = replace_exact(src, old_qr, new_qr, "2d. RecipeCostingView Qr Supabase inventory category")

# ---------------------------------------------------------------------------
# 3. PosView invRes background sync: preserve visibleBranches & non-generic category
# ---------------------------------------------------------------------------
old_inv_rd = (
    'category:Rr.category||Zr.category||(Xi?"Elaboraciones":"General"),productType:Xi?"elaborated":Rr.product_type||Zr.productType||"simple",is_produced_internally:Xi||!!Zr.is_produced_internally,recipe_id:Rr.recipe_id||Zr.recipe_id||(Ln.startsWith("rec-")?Ln:void 0),'
)
new_inv_rd = (
    'category:(Zr.category&&Zr.category!=="Elaboraciones"&&(!Rr.category||Rr.category==="Elaboraciones"))?Zr.category:(Rr.category||Zr.category||(Xi?"Elaboraciones":"General")),visibleBranches:Zr.visibleBranches!==void 0?Zr.visibleBranches:Rr.visible_branches!==void 0?Rr.visible_branches:void 0,productType:Xi?"elaborated":Rr.product_type||Zr.productType||"simple",is_produced_internally:Xi||!!Zr.is_produced_internally,recipe_id:Rr.recipe_id||Zr.recipe_id||(Ln.startsWith("rec-")?Ln:void 0),'
)
src = replace_exact(src, old_inv_rd, new_inv_rd, "3. PosView invRes preserve category & visibleBranches", expected=2)

# ---------------------------------------------------------------------------
# 4. PosView Zt (category chips): also include active branch-visible recipes from `t`
# ---------------------------------------------------------------------------
old_zt_end = (
    'const Ir=String(sn?.category||pt.category||"").trim();Ir&&de.add(Ir)}),Array.from(de)},[J,t,z])'
)
new_zt_end = (
    'const Ir=String(sn?.category||pt.category||"").trim();Ir&&de.add(Ir)}),'
    '(t||[]).forEach(sn=>{if(!sn||sn.active===!1||sn.showInPOS===!1||sn.show_in_pos===!1||sn.visible_in_pos===!1)return;'
    'if(window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__&&!window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__(sn,z))return;'
    'const Ir=String(sn.category||"Elaboraciones").trim();Ir&&de.add(Ir)}),'
    'Array.from(de)},[J,t,z])'
)
src = replace_exact(src, old_zt_end, new_zt_end, "4. PosView Zt include branch-visible recipes categories")

# ---------------------------------------------------------------------------
# 5. PosView Ws: if recipe has no tracked inventory ingredients (ao === 0),
#    don't falsely mark it exhausted (treat as on-demand elaboration)
# ---------------------------------------------------------------------------
old_ws_ret = (
    'return ao>0&&As<1/0?Math.max(0,As):0};pt&&Array.isArray(pt.ingredients)&&pt.ingredients.length>0&&(dn=Ir(pt),pt.name);const br=sn+dn,Xr=!fe&&sn<=0&&dn<=0;'
)
new_ws_ret = (
    'return ao>0&&As<1/0?Math.max(0,As):ao===0?-1:0};pt&&Array.isArray(pt.ingredients)&&pt.ingredients.length>0&&(dn=Ir(pt),pt.name);'
    'const _untrackedElab=dn===-1;if(_untrackedElab)dn=0;'
    'const br=sn+dn,Xr=!fe&&!_untrackedElab&&sn<=0&&dn<=0;'
)
src = replace_exact(src, old_ws_ret, new_ws_ret, "5. PosView Ws handle untracked/library ingredients cleanly")

# ---------------------------------------------------------------------------
# 6. PosView bo (product grid):
#    - Match category accent- and case-insensitively (`la(os) === la(T)`)
#    - Show branch-visible escandallos even when `isExhausted` (card shows "Agotado" badge
#      and tap enforces stock via `qn`), instead of silently dropping them from the category
#    - Also scan `(t || [])` (recipes) for any active branch-visible escandallo not already in `J`
# ---------------------------------------------------------------------------
old_bo_filter = (
    'const Ss=String(xa.category||"").trim(),Xn=String(br?.category||"").trim(),os=Xn||Ss||"General";'
    'if(!(T==="all"||os.toLowerCase()===T.toLowerCase())||!(!de||dr.includes(de)||xa.sku&&la(xa.sku).includes(de)))return;'
    'if(Xr){if(xa.active===!1||xa.showInPOS===!1||xa.show_in_pos===!1||xa.visible_in_pos===!1||br&&(br.active===!1||br.showInPOS===!1||br.show_in_pos===!1||br.visible_in_pos===!1)||window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__&&!window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__(br||xa,z)||!fe&&Ws(xa,br).isExhausted)return}'
)
new_bo_filter = (
    'const Ss=String(xa.category||"").trim(),Xn=String(br?.category||"").trim(),os=(Xn&&Xn!=="Elaboraciones")?Xn:(Ss&&Ss!=="Elaboraciones")?Ss:(Xn||Ss||"General");'
    'if(!(T==="all"||la(os)===la(T))||!(!de||dr.includes(de)||xa.sku&&la(xa.sku).includes(de)))return;'
    'if(Xr){if(xa.active===!1||xa.showInPOS===!1||xa.show_in_pos===!1||xa.visible_in_pos===!1||br&&(br.active===!1||br.showInPOS===!1||br.show_in_pos===!1||br.visible_in_pos===!1)||window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__&&!window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__(br||xa,z))return}'
)
src = replace_exact(src, old_bo_filter, new_bo_filter, "6a. PosView bo keep branch-visible escandallos visible & accent-safe category match")

old_bo_end = (
    'Gt.push({rawItem:xa,matchedRecipe:br,id:xa.id,recipe_id:Xr&&(br?.id||xa.recipe_id)||null,name:xa.name,category:os,unit:Xr?xa.unit||"porciones":window.__BISTRO_GET_ITEM_UNIT__?window.__BISTRO_GET_ITEM_UNIT__(xa,z):xa.unit||"unidades",price:$n,sku:xa.sku||"",isElab:Xr})}),T==="all"&&Gt.sort('
)
new_bo_end = (
    'Gt.push({rawItem:xa,matchedRecipe:br,id:xa.id,recipe_id:Xr&&(br?.id||xa.recipe_id)||null,name:xa.name,category:os,unit:Xr?xa.unit||"porciones":window.__BISTRO_GET_ITEM_UNIT__?window.__BISTRO_GET_ITEM_UNIT__(xa,z):xa.unit||"unidades",price:$n,sku:xa.sku||"",isElab:Xr})}),'
    '$!=="sealed_canned"&&$!=="presentations"&&(t||[]).forEach(br=>{'
    'if(!br||br.active===!1||br.showInPOS===!1||br.show_in_pos===!1||br.visible_in_pos===!1)return;'
    'const ha=Xt(br.id),dr=la(br.name),invId=br.inventory_item_id?Xt(br.inventory_item_id):"";'
    'if(pt.has(ha)||(invId&&pt.has(invId))||(dr&&Wt.has(dr)))return;'
    'if(window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__&&!window.__BISTRO_IS_ELAB_VISIBLE_IN_BRANCH__(br,z))return;'
    'const os=String(br.category||"Elaboraciones").trim()||"Elaboraciones";'
    'if(!(T==="all"||la(os)===la(T))||!(!de||dr.includes(de)))return;'
    'pt.add(ha),invId&&pt.add(invId),dr&&Wt.add(dr);'
    'const $n=window.__BISTRO_RESOLVE_POS_ITEM_PRICE__?window.__BISTRO_RESOLVE_POS_ITEM_PRICE__(br,z,br):Number(br.branchPrices?.[z]??br.branch_prices?.[z]??br.sellingPriceCUP??br.selling_price_cup??br.sellingPrice??br.selling_price??0),'
    'xa={id:br.inventory_item_id||br.id,recipe_id:br.id,name:br.name,category:os,unit:br.unit||"porciones",productType:"elaborated",product_type:"elaborated",is_produced_internally:!0,active:!0,showInPOS:!0,visibleBranches:br.visibleBranches,branchPrices:br.branchPrices||br.branch_prices||{},sellingPriceCUP:$n,selling_price_cup:$n,sellingPrice:$n,price:$n,branchStock:{[z]:0}};'
    'Gt.push({rawItem:xa,matchedRecipe:br,id:xa.id,recipe_id:br.id,name:br.name,category:os,unit:xa.unit,price:$n,sku:"",isElab:!0})'
    '}),T==="all"&&Gt.sort('
)
src = replace_exact(src, old_bo_end, new_bo_end, "6b. PosView bo include active branch-visible recipes directly from `t`")

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print(f"DONE! Bundle updated: {orig_len} -> {len(src)} chars ({len(src)-orig_len:+d})")
