import os
import subprocess

bundle_path = 'assets/index-DCC2oYkl.js'
with open(bundle_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Patch I and ve initialization in InventoryView
orig_chunk1 = (
    ',[I,_]=S.useState({}),[P,W]=S.useState(!0);S.useEffect(()=>{let $=!0;const Me=f!=="admin"?p.branch_id||p.assignedBranchId||"branch-1792458194300-3i4l":null;aa.getBranchInventory(Me).then(St=>{if(!$||!Array.isArray(St))return;const Xt={};St.forEach(ga=>{const Ba=`${ga.branch_id}_${ga.item_id}`;ga.branch_id&&ga.item_id&&Xt[Ba]===void 0&&(Xt[Ba]=Number(ga.current_stock)||0)}),_(Xt),W(!1)}).catch(St=>{console.warn("[InventoryView] getBranchInventory notice:",St),$&&W(!1)});const tt=aa.subscribeBranchInventory(St=>{$&&_(Xt=>({...Xt,[`${St.branch_id}_${St.item_id}`]:Number(St.current_stock)||0}))}),pt=St=>{$&&St?.detail&&typeof St.detail=="object"&&_(Xt=>({...Xt,...St.detail}))};return typeof window<"u"&&window.addEventListener("bistro_branch_stock_updated",pt),()=>{$=!1,tt(),typeof window<"u"&&window.removeEventListener("bistro_branch_stock_updated",pt)}},[f,p.branch_id,p.assignedBranchId]);const[R,B]=S.useState(null),[G,F]=S.useState(""),[Y,q]=S.useState("all"),[O,Z]=S.useState("all"),[z,re]=S.useState("all"),[ve,oe]=S.useState(()=>{const $=p.branch_id||p.assignedBranchId||"branch-main";return f!=="admin"?$:"all"});S.useEffect(()=>{if(f!=="admin"){const $=p.branch_id||p.assignedBranchId||"branch-main";oe($)}},[f,p.branch_id,p.assignedBranchId]);'
)

new_chunk1 = (
    ',[I,_]=S.useState(()=>{'
    'const initMap={};'
    'const activeBr=(typeof localStorage<"u"?(localStorage.getItem("selected_branch_id")||localStorage.getItem("active_branch_id")||localStorage.getItem("bistro_selected_branch_id")):null)||p.branch_id||p.assignedBranchId||"branch-1792458194300-3i4l";'
    'if(typeof window<"u"&&window.__BISTRO_LOCAL_STORE__){'
    'Object.assign(initMap,window.__BISTRO_LOCAL_STORE__.getBranchStockMap(activeBr));'
    '}'
    'try{'
    'const raw=localStorage.getItem(`contaresto_branch_stock_${activeBr}`)||localStorage.getItem("contaresto_branch_stock_branch-1792458194300-3i4l")||localStorage.getItem("contaresto_branch_stock_branch-main");'
    'if(raw)Object.assign(initMap,JSON.parse(raw));'
    '}catch{}'
    'return initMap;'
    '}),[P,W]=S.useState(!1);'
    'S.useEffect(()=>{'
    'let $=!0;'
    'const activeBr=(typeof localStorage<"u"?(localStorage.getItem("selected_branch_id")||localStorage.getItem("active_branch_id")):null)||p.branch_id||p.assignedBranchId||"branch-1792458194300-3i4l";'
    'aa.getBranchInventory(activeBr).then(St=>{'
    'if(!$||!Array.isArray(St))return;'
    'const Xt={};'
    'St.forEach(ga=>{'
    'const rawId=String(ga.item_id||""),cid=rawId.replace(/^(inv_|ing_)/,"").trim(),st=Number(ga.current_stock)||0;'
    'if(ga.branch_id&&rawId){'
    'Xt[`${ga.branch_id}_${rawId}`]=st;'
    'if(cid)Xt[`${ga.branch_id}_${cid}`]=st;'
    'Xt[rawId]=st;'
    'if(cid)Xt[cid]=st;'
    '}'
    '});'
    '_(prev=>({...prev,...Xt}));'
    'try{localStorage.setItem(`contaresto_branch_stock_${activeBr}`,JSON.stringify(Xt))}catch{}'
    '}).catch(St=>{console.warn("[InventoryView] getBranchInventory notice:",St)});'
    'const tt=aa.subscribeBranchInventory(St=>{'
    'if(!$||!St)return;'
    'const rawId=String(St.item_id||""),cid=rawId.replace(/^(inv_|ing_)/,"").trim(),st=Number(St.current_stock)||0;'
    '_((prev)=>({...prev,[`${St.branch_id}_${rawId}`]:st,[`${St.branch_id}_${cid}`]:st,[rawId]:st,[cid]:st}));'
    '}),'
    'pt=St=>{'
    'if(!$||!St?.detail||typeof St.detail!=="object")return;'
    '_((prev)=>({...prev,...St.detail}));'
    '},'
    'bc=St=>{'
    'if(!$||!St?.detail||typeof St.detail!=="string")return;'
    'oe(St.detail);'
    'if(typeof window<"u"&&window.__BISTRO_LOCAL_STORE__){'
    'const bMap=window.__BISTRO_LOCAL_STORE__.getBranchStockMap(St.detail);'
    'if(bMap)_((prev)=>({...prev,...bMap}));'
    '}'
    '};'
    'return typeof window<"u"&&(window.addEventListener("bistro_branch_stock_updated",pt),window.addEventListener("bistro_branch_changed",bc)),()=>{'
    '$=!1;tt();'
    'typeof window<"u"&&(window.removeEventListener("bistro_branch_stock_updated",pt),window.removeEventListener("bistro_branch_changed",bc));'
    '};'
    '},[f,p.branch_id,p.assignedBranchId]);'
    'const[R,B]=S.useState(null),[G,F]=S.useState(""),[Y,q]=S.useState("all"),[O,Z]=S.useState("all"),[z,re]=S.useState("all"),'
    '[ve,oe]=S.useState(()=>{'
    'const saved=typeof localStorage<"u"?(localStorage.getItem("selected_branch_id")||localStorage.getItem("active_branch_id")||localStorage.getItem("bistro_selected_branch_id")):null;'
    'if(saved)return saved;'
    'const prof=p.branch_id||p.assignedBranchId;'
    'if(prof)return prof;'
    'return"branch-1792458194300-3i4l";'
    '});'
    'S.useEffect(()=>{'
    'const saved=typeof localStorage<"u"?(localStorage.getItem("selected_branch_id")||localStorage.getItem("active_branch_id")):null;'
    'if(saved){oe(saved);return}'
    'const prof=p.branch_id||p.assignedBranchId;'
    'if(prof)oe(prof);'
    '},[p.branch_id,p.assignedBranchId]);'
)

if orig_chunk1 not in content:
    print("ERROR: orig_chunk1 not found")
    exit(1)

content = content.replace(orig_chunk1, new_chunk1, 1)

# 2. Patch ia stock calculation in InventoryView
orig_chunk2 = (
    'ia=S.useMemo(()=>{const $=new Date;return $.setHours(0,0,0,0),ot.map(Me=>{let tt=0;if(ve==="all"){let _a=0,kr=!1;D.forEach(an=>{const Pa=`${an.id}_${Me.id}`;Pa in I?(_a+=I[Pa],kr=!0):Me.branchStock&&typeof Me.branchStock[an.id]=="number"&&(_a+=Me.branchStock[an.id],kr=!0)}),tt=kr?_a:Me.currentStock||0}else{const _a=`${ve}_${Me.id}`;tt=_a in I?I[_a]:Me.branchStock&&typeof Me.branchStock[ve]=="number"?Me.branchStock[ve]:0}const pt=Me.minStock||0;let St="optimal";pt>0&&(tt<=pt*.5?St="critical":tt<=pt&&(St="low"));'
)

new_chunk2 = (
    'ia=S.useMemo(()=>{'
    'const $=new Date;'
    'return $.setHours(0,0,0,0),ot.map(Me=>{'
    'const rawId=String(Me.id||Me.item_id||""),cid=rawId.replace(/^(inv_|ing_)/,"").trim();'
    'let tt=0;'
    'if(ve==="all"){'
    'let _a=0,kr=!1;'
    'D.forEach(an=>{'
    'const val=I[`${an.id}_${rawId}`]??I[`${an.id}_${cid}`]??Me.branchStock?.[an.id];'
    'if(val!==void 0&&val!==null){_a+=Number(val);kr=!0}'
    '});'
    'tt=kr?_a:Number(I[rawId]??I[cid]??Me.current_stock??Me.currentStock??Me.stock??0);'
    '}else{'
    'const val=I[`${ve}_${rawId}`]??I[`${ve}_${cid}`]??Me.branchStock?.[ve]??I[rawId]??I[cid]??Me.current_stock??Me.currentStock??Me.stock??0;'
    'tt=Number(val);'
    '}'
    'const pt=Me.minStock||0;let St="optimal";pt>0&&(tt<=pt*.5?St="critical":tt<=pt&&(St="low"));'
)

if orig_chunk2 not in content:
    print("ERROR: orig_chunk2 not found")
    exit(1)

content = content.replace(orig_chunk2, new_chunk2, 1)

# 3. Patch return mapping of Me in ia so current_stock and currentStock are set to tt
orig_chunk3 = 'return Object.keys(Pa).forEach(sa=>{Pa[sa]=mr}),{..._a,...Ra||{},currentStock:mr,current_stock:mr,branchStock:Pa,totalValue:+(mr*(_a.costPerUnit||_a.costCUP||0)).toFixed(2),status:an}}return _a});yt(Or),d(Or),u?.("inventory",'
new_chunk3 = (
    'return Object.keys(Pa).forEach(sa=>{Pa[sa]=mr}),{..._a,...Ra||{},currentStock:mr,current_stock:mr,branchStock:Pa,totalValue:+(mr*(_a.costPerUnit||_a.costCUP||0)).toFixed(2),status:an}}return _a});'
    'yt(Or);d(Or);'
    'try{'
    'const activeBr=ve==="all"?(localStorage.getItem("selected_branch_id")||"branch-1792458194300-3i4l"):ve;'
    'const rawSt=String(St),cidSt=rawSt.replace(/^(inv_|ing_)/,"").trim();'
    'const upMap={[`${activeBr}_${rawSt}`]:mr,[`${activeBr}_${cidSt}`]:mr,[`branch-1792458194300-3i4l_${rawSt}`]:mr,[`branch-1792458194300-3i4l_${cidSt}`]:mr,[`branch-main_${rawSt}`]:mr,[`branch-main_${cidSt}`]:mr,[rawSt]:mr,[cidSt]:mr};'
    '_((prev)=>({...prev,...upMap}));'
    'localStorage.setItem(`contaresto_branch_stock_${activeBr}`,JSON.stringify(upMap));'
    'localStorage.setItem("contaresto_branch_stock_branch-1792458194300-3i4l",JSON.stringify(upMap));'
    'localStorage.setItem("bistro_inventory",JSON.stringify(Or));'
    'localStorage.setItem("cache_inventory",JSON.stringify(Or));'
    'if(typeof window!=="undefined"&&window.__BISTRO_LOCAL_STORE__){'
    'window.__BISTRO_LOCAL_STORE__.saveLocalInventory(activeBr,Or);'
    '}'
    'if(typeof window!=="undefined"){'
    'window.dispatchEvent(new CustomEvent("bistro_branch_stock_updated",{detail:upMap}));'
    'window.dispatchEvent(new CustomEvent("bistro_inventory_updated",{detail:Or}));'
    '}'
    'Xt.from("branch_inventory").upsert({branch_id:activeBr,item_id:St,current_stock:mr,updated_at:new Date().toISOString()},{onConflict:"branch_id,item_id"});'
    '}catch(adjSyncErr){console.warn("[InventoryView] Adjustment sync notice:",adjSyncErr);}'
    'u?.("inventory",'
)

if orig_chunk3 not in content:
    print("ERROR: orig_chunk3 not found")
    exit(1)

content = content.replace(orig_chunk3, new_chunk3, 1)

# 4. Patch branch select in InventoryView
orig_chunk4 = 'a.jsxDEV("select",{value:ve,onChange:$=>oe($.target.value),className:"bg-transparent text-xs font-bold text-blue-900 dark:text-blue-200 focus:outline-none cursor-pointer"'
new_chunk4 = (
    'a.jsxDEV("select",{value:ve,onChange:$=>{'
    'const newBr=$.target.value;oe(newBr);'
    'try{'
    'if(newBr!=="all"){'
    'localStorage.setItem("selected_branch_id",newBr);'
    'localStorage.setItem("active_branch_id",newBr);'
    'localStorage.setItem("bistro_selected_branch_id",newBr);'
    'window.dispatchEvent(new CustomEvent("bistro_branch_changed",{detail:newBr}));'
    '}'
    '}catch{}'
    '},className:"bg-transparent text-xs font-bold text-blue-900 dark:text-blue-200 focus:outline-none cursor-pointer"'
)

if orig_chunk4 not in content:
    print("ERROR: orig_chunk4 not found")
    exit(1)

content = content.replace(orig_chunk4, new_chunk4, 1)

# 5. Patch branch select in PosView so it updates localStorage and dispatches bistro_branch_changed
orig_chunk5 = 'a.jsxDEV("select",{value:oe,onChange:Ee=>be(Ee.target.value),className:"bg-transparent font-bold text-xs text-blue-700 dark:text-blue-300 focus:outline-none cursor-pointer"'
new_chunk5 = (
    'a.jsxDEV("select",{value:oe,onChange:Ee=>{'
    'const newBr=Ee.target.value;be(newBr);'
    'try{'
    'localStorage.setItem("selected_branch_id",newBr);'
    'localStorage.setItem("active_branch_id",newBr);'
    'localStorage.setItem("bistro_selected_branch_id",newBr);'
    'localStorage.setItem("bistro_active_branch_id",newBr);'
    'window.dispatchEvent(new CustomEvent("bistro_branch_changed",{detail:newBr}));'
    '}catch{}'
    '},className:"bg-transparent font-bold text-xs text-blue-700 dark:text-blue-300 focus:outline-none cursor-pointer"'
)

if orig_chunk5 not in content:
    print("ERROR: orig_chunk5 not found")
    exit(1)

content = content.replace(orig_chunk5, new_chunk5, 1)

# 6. PosView listening to bistro_branch_changed
orig_chunk6 = 'const onBranchStockUpdated=(ev)=>{if(mounted&&ev?.detail&&typeof ev.detail==="object"){setBranchStockMap(prev=>({...prev,...ev.detail}))}};window.addEventListener("bistro_branch_stock_updated",onBranchStockUpdated);return()=>{mounted=false;window.removeEventListener("bistro_branch_stock_updated",onBranchStockUpdated)}}'
new_chunk6 = (
    'const onBranchStockUpdated=(ev)=>{if(mounted&&ev?.detail&&typeof ev.detail==="object"){setBranchStockMap(prev=>({...prev,...ev.detail}))}},'
    'onBranchChanged=(ev)=>{if(mounted&&ev?.detail&&typeof ev.detail==="string"){be(ev.detail)}};'
    'window.addEventListener("bistro_branch_stock_updated",onBranchStockUpdated);'
    'window.addEventListener("bistro_branch_changed",onBranchChanged);'
    'return()=>{mounted=false;window.removeEventListener("bistro_branch_stock_updated",onBranchStockUpdated);window.removeEventListener("bistro_branch_changed",onBranchChanged)}}'
)

if orig_chunk6 not in content:
    print("ERROR: orig_chunk6 not found")
    exit(1)

content = content.replace(orig_chunk6, new_chunk6, 1)

with open(bundle_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("SUCCESS: All 6 synchronization patches applied to", bundle_path)
