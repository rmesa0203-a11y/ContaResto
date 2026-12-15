#!/usr/bin/env python3
"""
patch_qr_alarm_and_confirm.py

Adds audible alarm, red shaking unconfirmed note state, and red tap-to-confirm
new items for incoming Menú 3D orders in BistroConta PosView:
1. Injects CSS keyframes (`@keyframes bistro-qr-shake`), `.bistro-qr-alert-card`,
   and `.bistro-qr-unconfirmed-item` directly into document.head (purge-proof).
2. Adds singleton Web Audio API alarm (`__BISTRO_PLAY_QR_ALARM__`) with automatic
   gesture unlock for Chrome / Android WebView + vibration, plus a short confirmation
   chime (`__BISTRO_PLAY_QR_CONFIRM_BEEP__`).
3. Marks every newly arrived Menú 3D item (both new table notes AND new rounds /
   additions to existing table notes) with `qrUnconfirmed: true` and `qrAddedQty`,
   firing the alarm sound immediately (both in PosView and in App Realtime listener).
4. Renders unconfirmed Menú 3D note cards in PosView with a red border, continuous
   shaking animation, and vivid red banner (`🔔 NUEVO PEDIDO 3D — N SIN CONFIRMAR`)
   until every newly added item inside that note is tapped to confirm receipt.
5. Highlights unconfirmed items inside the note in red with tap-to-confirm on each
   item (plus a "✓ Confirmar todo" button) and stops the red border + shake the
   instant all new items are confirmed.
6. Strips internal UI flags (`qrUnconfirmed`, `qrAddedQty`) when pushing TPV edits
   back to Supabase so kitchen_orders payloads stay clean.
"""

BUNDLE_PATH = "assets/index-DCC2oYkl.js"


def assert_once(src: str, needle: str, label: str) -> int:
    cnt = src.count(needle)
    if cnt != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 occurrence, found {cnt}: {needle[:120]!r}")
    return src.index(needle)


def main():
    with open(BUNDLE_PATH, "r", encoding="utf-8") as f:
        src = f.read()

    if "__BISTRO_QR_ALARM_V1__" in src:
        print("Patch already applied (__BISTRO_QR_ALARM_V1__ found).")
        return

    # -------------------------------------------------------------------------
    # PATCH 1: Inject global CSS keyframes + AudioContext alarm & confirm chime
    # -------------------------------------------------------------------------
    anchor_global = 'window.__BISTRO_QR_BIDIR_SYNC_V1__=!0,'
    assert_once(src, anchor_global, "anchor_global")

    alarm_helpers = r"""window.__BISTRO_QR_ALARM_V1__=!0,(function(){try{if(typeof document<"u"&&!document.getElementById("bistro-qr-alert-styles")){var st=document.createElement("style");st.id="bistro-qr-alert-styles";st.textContent="@keyframes bistro-qr-shake{0%,100%{transform:translate3d(0,0,0) rotate(0deg)}10%{transform:translate3d(-3px,0,0) rotate(-1deg)}20%{transform:translate3d(3px,0,0) rotate(1deg)}30%{transform:translate3d(-3px,0,0) rotate(-0.9deg)}40%{transform:translate3d(3px,0,0) rotate(0.9deg)}50%{transform:translate3d(-2px,0,0) rotate(-0.5deg)}60%{transform:translate3d(2px,0,0) rotate(0.5deg)}72%{transform:translate3d(0,0,0) rotate(0deg)}}.bistro-qr-alert-card{animation:bistro-qr-shake 1.05s cubic-bezier(.36,.07,.19,.97) infinite !important;border:2px solid #dc2626 !important;background-color:rgba(254,226,226,0.92) !important;box-shadow:0 0 0 2px rgba(220,38,38,0.85),0 6px 18px -2px rgba(220,38,38,0.4) !important}.dark .bistro-qr-alert-card{background-color:rgba(127,29,29,0.55) !important;border-color:#ef4444 !important}.bistro-qr-unconfirmed-item{border:2px solid #dc2626 !important;background-color:rgba(254,226,226,0.88) !important;border-radius:0.75rem !important;padding:0.65rem 0.7rem !important;margin:0.35rem 0 !important;box-shadow:0 2px 10px -2px rgba(220,38,38,0.28) !important;cursor:pointer !important;transition:all .15s ease}.bistro-qr-unconfirmed-item:hover{background-color:rgba(254,202,202,0.95) !important}.dark .bistro-qr-unconfirmed-item{background-color:rgba(127,29,29,0.48) !important;border-color:#ef4444 !important}.bistro-qr-unconfirmed-name{color:#b91c1c !important;font-weight:800 !important}.dark .bistro-qr-unconfirmed-name{color:#fca5a5 !important}";document.head.appendChild(st)}if(typeof window<"u"&&!window.__BISTRO_AUDIO_UNLOCKED__){var unlock=function(){try{var AC=window.AudioContext||window.webkitAudioContext;if(!AC)return;if(!window.__BISTRO_AUDIO_CTX__)window.__BISTRO_AUDIO_CTX__=new AC;if(window.__BISTRO_AUDIO_CTX__.state==="suspended")window.__BISTRO_AUDIO_CTX__.resume().catch(function(){});window.__BISTRO_AUDIO_UNLOCKED__=!0}catch{}};window.addEventListener("pointerdown",unlock,{passive:!0});window.addEventListener("touchstart",unlock,{passive:!0});window.addEventListener("keydown",unlock,{passive:!0})}}catch{}})(),window.__BISTRO_LAST_QR_ALARM_TS__=0,window.__BISTRO_PLAY_QR_ALARM__=function(){try{var now=Date.now();if(now-(window.__BISTRO_LAST_QR_ALARM_TS__||0)<2200)return!1;window.__BISTRO_LAST_QR_ALARM_TS__=now;try{typeof navigator<"u"&&navigator.vibrate&&navigator.vibrate([180,80,180,80,260])}catch{}var AC=typeof window<"u"&&(window.AudioContext||window.webkitAudioContext);if(!AC)return!1;var ctx=window.__BISTRO_AUDIO_CTX__||new AC;window.__BISTRO_AUDIO_CTX__=ctx;if(ctx.state==="suspended")ctx.resume().catch(function(){});var t0=ctx.currentTime+0.02;var notes=[{f:880,d:0,len:0.16,g:0.26},{f:1174.66,d:0.16,len:0.16,g:0.28},{f:1318.51,d:0.32,len:0.26,g:0.3},{f:880,d:0.68,len:0.15,g:0.24},{f:1318.51,d:0.84,len:0.32,g:0.3}];notes.forEach(function(n){var osc=ctx.createOscillator(),gain=ctx.createGain();osc.type="triangle";osc.frequency.setValueAtTime(n.f,t0+n.d);gain.gain.setValueAtTime(0.001,t0+n.d);gain.gain.linearRampToValueAtTime(n.g,t0+n.d+0.02);gain.gain.exponentialRampToValueAtTime(0.001,t0+n.d+n.len);osc.connect(gain);gain.connect(ctx.destination);osc.start(t0+n.d);osc.stop(t0+n.d+n.len+0.02)});return!0}catch{return!1}},window.__BISTRO_PLAY_QR_CONFIRM_BEEP__=function(){try{var AC=typeof window<"u"&&(window.AudioContext||window.webkitAudioContext);if(!AC)return!1;var ctx=window.__BISTRO_AUDIO_CTX__||new AC;window.__BISTRO_AUDIO_CTX__=ctx;if(ctx.state==="suspended")ctx.resume().catch(function(){});var t0=ctx.currentTime+0.01;[[659.25,0,0.09,0.16],[987.77,0.08,0.14,0.18]].forEach(function(pair){var osc=ctx.createOscillator(),gain=ctx.createGain();osc.type="sine";osc.frequency.setValueAtTime(pair[0],t0+pair[1]);gain.gain.setValueAtTime(0.001,t0+pair[1]);gain.gain.linearRampToValueAtTime(pair[3],t0+pair[1]+0.015);gain.gain.exponentialRampToValueAtTime(0.001,t0+pair[1]+pair[2]);osc.connect(gain);gain.connect(ctx.destination);osc.start(t0+pair[1]);osc.stop(t0+pair[1]+pair[2]+0.02)});return!0}catch{return!1}},"""

    src = src.replace(anchor_global, alarm_helpers + anchor_global, 1)

    # -------------------------------------------------------------------------
    # PATCH 2: Mark newly arrived QR 3D items as qrUnconfirmed + qrAddedQty and
    # fire __BISTRO_PLAY_QR_ALARM__() inside PosView's QR hydrator
    # -------------------------------------------------------------------------
    old_merge_fn = 'const mergeItems=(base,incoming)=>{const next=base.map(x=>({...x}));incoming.forEach(it=>{if(!it)return;const idx=next.findIndex(x=>((it.id&&x.id===it.id)||(it.recipeId&&x.recipeId===it.recipeId))&&String(x.notes||"")===String(it.notes||""));if(idx>=0){const cur=next[idx],nq=+(Number(cur.quantity||0)+Number(it.quantity||0)).toFixed(3);next[idx]={...cur,quantity:nq,subtotal:+(nq*Number(cur.unitPrice||it.unitPrice||0)).toFixed(2),sentToKitchenQty:cur.isElaboration?+(Number(cur.sentToKitchenQty||0)+Number(it.sentToKitchenQty||0)).toFixed(3):0}}else next.push(it)});return next};'
    assert_once(src, old_merge_fn, "old_merge_fn")

    new_merge_fn = 'const mergeItems=(base,incoming,markUnconfirmed=!1)=>{const next=base.map(x=>({...x}));incoming.forEach(it=>{if(!it)return;const addQty=Number(it.quantity||0);const idx=next.findIndex(x=>((it.id&&x.id===it.id)||(it.recipeId&&x.recipeId===it.recipeId))&&String(x.notes||"")===String(it.notes||""));if(idx>=0){const cur=next[idx],nq=+(Number(cur.quantity||0)+addQty).toFixed(3);const prevAdded=cur.qrUnconfirmed?Number(cur.qrAddedQty||0):0;next[idx]={...cur,quantity:nq,subtotal:+(nq*Number(cur.unitPrice||it.unitPrice||0)).toFixed(2),sentToKitchenQty:cur.isElaboration?+(Number(cur.sentToKitchenQty||0)+Number(it.sentToKitchenQty||0)).toFixed(3):0,...(markUnconfirmed&&addQty>0?{qrUnconfirmed:!0,qrAddedQty:+(prevAdded+addQty).toFixed(3)}:{})}}else next.push(markUnconfirmed?{...it,qrUnconfirmed:!0,qrAddedQty:addQty}:it)});return next};'
    src = src.replace(old_merge_fn, new_merge_fn, 1)

    # Track shouldAlarm inside We(prev => ...)
    old_we_vars = 'We(prev=>{let changed=!1,selectTabId=null,notifyKey=null,notifyMsg=null;'
    assert_once(src, old_we_vars, "old_we_vars")
    new_we_vars = 'We(prev=>{let changed=!1,selectTabId=null,notifyKey=null,notifyMsg=null,shouldAlarm=!1;'
    src = src.replace(old_we_vars, new_we_vars, 1)

    # Mark all items on a brand-new QR note as qrUnconfirmed: true & trigger alarm
    old_new_tab_items = 'if(items.length===0)return;const hasElab=items.some(it=>it.isElaboration||it.is_elaboration);'
    assert_once(src, old_new_tab_items, "old_new_tab_items")
    new_new_tab_items = 'if(items.length===0)return;items=items.map(it=>({...it,qrUnconfirmed:!0,qrAddedQty:Number(it.quantity||1)}));shouldAlarm=!0;const hasElab=items.some(it=>it.isElaboration||it.is_elaboration);'
    src = src.replace(old_new_tab_items, new_new_tab_items, 1)

    # Mark newly arrived round items (unseen.length > 0) as qrUnconfirmed: true & trigger alarm
    old_unseen_merge = 'nextItems=mergeItems(nextItems,normList)});const nextIds=Array.from(new Set([...knownIds,...orderIds]));'
    assert_once(src, old_unseen_merge, "old_unseen_merge")
    new_unseen_merge = 'nextItems=mergeItems(nextItems,normList,!0)});shouldAlarm=!0;const nextIds=Array.from(new Set([...knownIds,...orderIds]));'
    src = src.replace(old_unseen_merge, new_unseen_merge, 1)

    # Mark newly added/increased items on mutatedSameRow as qrUnconfirmed: true & trigger alarm
    old_mutated_block = 'else if(mutatedSameRow){const rawList=Array.isArray(latest.noteItems)&&latest.noteItems.length>0?latest.noteItems:(Array.isArray(latest.items)?latest.items:[]);const freshItems=rawList.map(raw=>window.__BISTRO_RESOLVE_QR_POS_ITEM__(raw,a,t,z)).filter(Boolean);if(freshItems.length>0){const hasElab=cur.isSentToKitchen||freshItems.some(it=>it.isElaboration||it.is_elaboration);tabs[matchIdx]={...cur,isQrOrder:!0,qrOrderSigs:{...prevSigs,...orderSigs},items:freshItems,isSentToKitchen:hasElab,billRequested:Boolean(cur.billRequested||anyBill),updatedAt:latest.updatedAt||new Date().toISOString()};changed=!0;notifyKey=`upd:${latest.id}:${orderSigs[latest.id]}`;notifyMsg=`📱 Nota Menú 3D actualizada en ${cur.tableNumber}`}}'
    assert_once(src, old_mutated_block, "old_mutated_block")
    new_mutated_block = 'else if(mutatedSameRow){const rawList=Array.isArray(latest.noteItems)&&latest.noteItems.length>0?latest.noteItems:(Array.isArray(latest.items)?latest.items:[]);const freshItems=rawList.map(raw=>window.__BISTRO_RESOLVE_QR_POS_ITEM__(raw,a,t,z)).filter(Boolean);if(freshItems.length>0){let addedNew=!1;const prevItems=Array.isArray(cur.items)?cur.items:[];const markedFresh=freshItems.map(fi=>{const old=prevItems.find(pi=>((fi.id&&pi.id===fi.id)||(fi.recipeId&&pi.recipeId===fi.recipeId))&&String(pi.notes||"")===String(fi.notes||""));if(!old){addedNew=!0;return{...fi,qrUnconfirmed:!0,qrAddedQty:Number(fi.quantity||1)}}const delta=+(Number(fi.quantity||0)-Number(old.quantity||0)).toFixed(3);if(delta>0){addedNew=!0;const prevAdded=old.qrUnconfirmed?Number(old.qrAddedQty||0):0;return{...fi,qrUnconfirmed:!0,qrAddedQty:+(prevAdded+delta).toFixed(3)}}return old.qrUnconfirmed?{...fi,qrUnconfirmed:!0,qrAddedQty:old.qrAddedQty}:fi});if(addedNew)shouldAlarm=!0;const hasElab=cur.isSentToKitchen||markedFresh.some(it=>it.isElaboration||it.is_elaboration);tabs[matchIdx]={...cur,isQrOrder:!0,qrOrderSigs:{...prevSigs,...orderSigs},items:markedFresh,isSentToKitchen:hasElab,billRequested:Boolean(cur.billRequested||anyBill),updatedAt:latest.updatedAt||new Date().toISOString()};changed=!0;notifyKey=`upd:${latest.id}:${orderSigs[latest.id]}`;notifyMsg=addedNew?`🔔 Nuevo producto Menú 3D en ${cur.tableNumber}`:`📱 Nota Menú 3D actualizada en ${cur.tableNumber}`}}'
    src = src.replace(old_mutated_block, new_mutated_block, 1)

    # Fire alarm in setTimeout alongside toast notification (deduped by notifyKey)
    old_notify_block = 'if(changed){setTimeout(()=>{selectTabId&&it(selectTabId);if(notifyMsg&&notifyKey&&!qrNotifiedRef.current.has(notifyKey)){qrNotifiedRef.current.add(notifyKey);$e(notifyMsg,"info")}},0)}'
    assert_once(src, old_notify_block, "old_notify_block")
    new_notify_block = 'if(changed){setTimeout(()=>{selectTabId&&it(selectTabId);if(notifyMsg&&notifyKey&&!qrNotifiedRef.current.has(notifyKey)){qrNotifiedRef.current.add(notifyKey);if(shouldAlarm&&window.__BISTRO_PLAY_QR_ALARM__)window.__BISTRO_PLAY_QR_ALARM__();$e(notifyMsg,shouldAlarm?"warning":"info")}},0)}'
    src = src.replace(old_notify_block, new_notify_block, 1)

    # Strip internal UI confirmation flags when writing back to Supabase in vn(de)
    old_clean_items = 'const _cleanItems=_items.map(it=>({...it}));'
    assert_once(src, old_clean_items, "old_clean_items")
    new_clean_items = 'const _cleanItems=_items.map(({qrUnconfirmed:_u,qrAddedQty:_q,...rest})=>rest);'
    src = src.replace(old_clean_items, new_clean_items, 1)

    # -------------------------------------------------------------------------
    # PATCH 3: Also sound alarm in App.tsx subscribeKitchenOrders when a brand-new
    # unpaid Menú 3D order arrives while user is on any screen
    # -------------------------------------------------------------------------
    old_app_sub = 'const It=zr.get(Ue.id);if(!It)zr.set(Ue.id,Ue);else{'
    assert_once(src, old_app_sub, "old_app_sub")
    new_app_sub = 'const It=zr.get(Ue.id);if(!It){zr.set(Ue.id,Ue);if(gr.length>0&&!Ue.isPaid&&Ue.status!=="cancelada"&&window.__BISTRO_IS_QR_KITCHEN_ORDER__&&window.__BISTRO_IS_QR_KITCHEN_ORDER__(Ue)&&window.__BISTRO_PLAY_QR_ALARM__)window.__BISTRO_PLAY_QR_ALARM__()}else{'
    src = src.replace(old_app_sub, new_app_sub, 1)

    # -------------------------------------------------------------------------
    # PATCH 4: Add confirmQrItem(idx) and confirmAllQrItems() helpers inside PosView
    # -------------------------------------------------------------------------
    anchor_pos_confirm = 'const Gr=de=>{'
    # Gr is declared in a `const ... ,Gr=de=>{` chain, let's anchor right before `,Sn=de=>{`
    anchor_after_gr = ',Sn=de=>{rt&&We(pt=>pt.map(Wt=>Wt.id===rt.id?{...Wt,destination:de,'
    assert_once(src, anchor_after_gr, "anchor_after_gr")

    confirm_helpers = r""",confirmQrItem=idx=>{if(!rt)return;const target=rt.items?.[idx];if(!target||!target.qrUnconfirmed)return;let remaining=0;We(prev=>prev.map(tb=>{if(tb.id!==rt.id)return tb;const nextItems=(tb.items||[]).map((it,i)=>i===idx?{...it,qrUnconfirmed:!1,qrAddedQty:0}:it);remaining=nextItems.filter(it=>it&&it.qrUnconfirmed).length;return{...tb,items:nextItems,updatedAt:new Date().toISOString()}}));window.__BISTRO_PLAY_QR_CONFIRM_BEEP__&&window.__BISTRO_PLAY_QR_CONFIRM_BEEP__();setTimeout(()=>{$e(remaining===0?`✅ Nota ${rt.tableNumber} confirmada por completo`:`✓ Recibo confirmado: ${target.qrAddedQty||target.quantity}x ${target.name}`,"success")},0)},confirmAllQrItems=()=>{if(!rt)return;const cnt=(rt.items||[]).filter(it=>it&&it.qrUnconfirmed).length;if(cnt===0)return;We(prev=>prev.map(tb=>tb.id===rt.id?{...tb,items:(tb.items||[]).map(it=>it&&it.qrUnconfirmed?{...it,qrUnconfirmed:!1,qrAddedQty:0}:it),updatedAt:new Date().toISOString()}:tb));window.__BISTRO_PLAY_QR_CONFIRM_BEEP__&&window.__BISTRO_PLAY_QR_CONFIRM_BEEP__();$e(`✅ ${cnt} producto(s) nuevo(s) de ${rt.tableNumber} confirmados`,"success")}"""

    src = src.replace(anchor_after_gr, confirm_helpers + anchor_after_gr, 1)

    # -------------------------------------------------------------------------
    # PATCH 5: Red border + continuous shaking + red alert banner on open Note cards
    # while ANY item in the note has qrUnconfirmed === true
    # -------------------------------------------------------------------------
    old_tab_card_head = 'dr=ha?.status==="lista";return e.jsxDEV("div",{onClick:()=>{if(lt.current===de.id){lt.current=null;return}it(de.id)},'
    assert_once(src, old_tab_card_head, "old_tab_card_head")

    new_tab_card_head = 'dr=ha?.status==="lista",_qrUnconfCnt=(de.items||[]).filter(Ar=>Ar&&Ar.qrUnconfirmed).length,_hasQrAlert=_qrUnconfCnt>0;return e.jsxDEV("div",{onClick:()=>{if(lt.current===de.id){lt.current=null;return}it(de.id)},'
    src = src.replace(old_tab_card_head, new_tab_card_head, 1)

    old_tab_card_cls = 'className:`group relative shrink-0 min-w-[210px] max-w-[270px] p-3 rounded-xl border transition cursor-pointer select-none ${dr?"bg-purple-50 dark:bg-purple-950/70 border-purple-500 dark:border-purple-400 ring-2 ring-purple-500 shadow-md shadow-purple-500/25 animate-pulse":pt?"bg-indigo-50/80 dark:bg-indigo-950/40 border-indigo-400 dark:border-indigo-600 shadow-xs ring-2 ring-indigo-500/20":"bg-slate-50/70 dark:bg-slate-800/60 hover:bg-slate-100 dark:hover:bg-slate-800 border-slate-200 dark:border-slate-700"}`,children:[dr&&e.jsxDEV("div",{'
    assert_once(src, old_tab_card_cls, "old_tab_card_cls")

    new_tab_card_cls = 'className:`group relative shrink-0 min-w-[210px] max-w-[270px] p-3 rounded-xl border transition cursor-pointer select-none ${_hasQrAlert?"bistro-qr-alert-card":dr?"bg-purple-50 dark:bg-purple-950/70 border-purple-500 dark:border-purple-400 ring-2 ring-purple-500 shadow-md shadow-purple-500/25 animate-pulse":pt?"bg-indigo-50/80 dark:bg-indigo-950/40 border-indigo-400 dark:border-indigo-600 shadow-xs ring-2 ring-indigo-500/20":"bg-slate-50/70 dark:bg-slate-800/60 hover:bg-slate-100 dark:hover:bg-slate-800 border-slate-200 dark:border-slate-700"}`,children:[_hasQrAlert&&e.jsxDEV("div",{style:{backgroundColor:"#dc2626",color:"#ffffff"},className:"mb-2 px-2 py-1 rounded-lg text-[10px] font-black tracking-wide flex items-center justify-between shadow-xs",children:[e.jsxDEV("span",{className:"flex items-center gap-1",children:`🔔 NUEVO MENÚ 3D (${_qrUnconfCnt})`},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3054,columnNumber:21},void 0),e.jsxDEV("span",{style:{backgroundColor:"rgba(255,255,255,0.22)"},className:"text-[9px] px-1.5 py-0.5 rounded font-extrabold",children:"CONFIRMAR"},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3055,columnNumber:21},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3053,columnNumber:19},void 0),dr&&e.jsxDEV("div",{'
    src = src.replace(old_tab_card_cls, new_tab_card_cls, 1)

    # -------------------------------------------------------------------------
    # PATCH 6: Highlight newly added items in RED inside the comanda +
    # tap-to-confirm on each red item + "Confirmar todo" header banner
    # -------------------------------------------------------------------------
    old_ka_map = ':Ka.map((de,pt)=>{const Wt=Dn(de),Gt=de.sentToKitchenQty||0,xa=Math.max(0,de.quantity-Gt);return e.jsxDEV("div",{className:"py-2.5 space-y-1.5",children:[e.jsxDEV("div",{className:"flex items-center justify-between text-xs",children:[e.jsxDEV("div",{className:"font-bold text-slate-900 dark:text-white flex-1 pr-2 flex items-center flex-wrap gap-1.5",children:[de.isPresentation&&e.jsxDEV("span",{className:"px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500 text-white flex items-center gap-0.5",children:[e.jsxDEV(wl,{className:"w-2.5 h-2.5"},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3675,columnNumber:27},void 0),de.presentationType==="combo_bundle"?"Combo":"Mayoreo"]},void 0,!0,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3674,columnNumber:25},void 0),e.jsxDEV("span",{children:de.name},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3679,columnNumber:23},void 0),'
    assert_once(src, old_ka_map, "old_ka_map")

    new_ka_map = ':e.jsxDEV(e.Fragment,{children:[Ka.some(it=>it&&it.qrUnconfirmed)&&e.jsxDEV("div",{style:{backgroundColor:"#fef2f2",border:"1.5px solid #dc2626",color:"#991b1b"},className:"mb-2 p-2 rounded-xl flex items-center justify-between gap-2 text-[11px] font-bold",children:[e.jsxDEV("span",{className:"flex-1 leading-tight",children:`🔔 ${Ka.filter(it=>it&&it.qrUnconfirmed).length} producto(s) nuevo(s) del Menú 3D — Toca lo rojo para confirmar`},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3661,columnNumber:17},void 0),e.jsxDEV("button",{type:"button",onClick:confirmAllQrItems,style:{backgroundColor:"#dc2626",color:"#ffffff"},className:"px-2.5 py-1 rounded-lg text-[10px] font-black uppercase tracking-wide shrink-0 cursor-pointer shadow-xs",children:"✓ Confirmar todo"},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3662,columnNumber:17},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3660,columnNumber:15},void 0),Ka.map((de,pt)=>{const Wt=Dn(de),Gt=de.sentToKitchenQty||0,xa=Math.max(0,de.quantity-Gt),_isQrNew=Boolean(de&&de.qrUnconfirmed);return e.jsxDEV("div",{onClick:ev=>{if(!_isQrNew)return;const tag=(ev.target&&ev.target.tagName||"").toLowerCase();if(tag==="input"||ev.target.closest("button[data-qr-ignore]"))return;if(tag==="button"&&!ev.target.closest("[data-qr-confirm]"))return;confirmQrItem(pt)},title:_isQrNew?"Tocar para confirmar recibo de este producto nuevo":void 0,className:_isQrNew?"bistro-qr-unconfirmed-item space-y-1.5":"py-2.5 space-y-1.5",children:[e.jsxDEV("div",{className:"flex items-center justify-between text-xs",children:[e.jsxDEV("div",{className:"font-bold text-slate-900 dark:text-white flex-1 pr-2 flex items-center flex-wrap gap-1.5",children:[de.isPresentation&&e.jsxDEV("span",{className:"px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500 text-white flex items-center gap-0.5",children:[e.jsxDEV(wl,{className:"w-2.5 h-2.5"},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3675,columnNumber:27},void 0),de.presentationType==="combo_bundle"?"Combo":"Mayoreo"]},void 0,!0,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3674,columnNumber:25},void 0),e.jsxDEV("span",{className:_isQrNew?"bistro-qr-unconfirmed-name":void 0,children:de.name},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3679,columnNumber:23},void 0),_isQrNew&&e.jsxDEV("button",{type:"button","data-qr-confirm":"1",onClick:ev=>{ev.stopPropagation(),confirmQrItem(pt)},style:{backgroundColor:"#dc2626",color:"#ffffff"},className:"px-2 py-0.5 rounded-md text-[9px] font-black tracking-wide uppercase cursor-pointer shadow-xs",children:`🔔 +${de.qrAddedQty||de.quantity} NUEVO • Tocar para confirmar`},void 0,!1,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3680,columnNumber:23},void 0),'

    # Wait: we wrapped `:Ka.map(...)` in `:e.jsxDEV(e.Fragment,{children:[..., Ka.map(...)]},...)` so we MUST close the Fragment right after `Ka.map(...)` ends!
    # Let's locate the exact closing of Ka.map(...) right before applying.
    idx_ka_start = src.index(old_ka_map)
    # Find the end of Ka.map((de,pt)=>{ ... })
    # Scan balanced parentheses starting at `Ka.map(`
    map_paren_start = src.index("(", idx_ka_start + 1)
    depth = 0
    in_str = None
    esc = False
    i = map_paren_start
    while i < len(src):
        ch = src[i]
        if esc:
            esc = False
        elif in_str:
            if ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ("'", '"', "`"):
                in_str = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    map_paren_end = i
                    break
        i += 1
    else:
        raise RuntimeError("Could not find balanced closing paren for Ka.map(...)")

    print("Found Ka.map end context:", repr(src[map_paren_end - 40 : map_paren_end + 40]))

    # Build replacement spanning from idx_ka_start to map_paren_end + 1
    ka_map_body = src[idx_ka_start + len(old_ka_map) : map_paren_end + 1]
    full_replacement = (
        new_ka_map
        + ka_map_body
        + ']},void 0,!0,{fileName:"/app/applet/src/components/PosView.tsx",lineNumber:3659,columnNumber:15},void 0)'
    )

    src = src[:idx_ka_start] + full_replacement + src[map_paren_end + 1 :]

    with open(BUNDLE_PATH, "w", encoding="utf-8") as f:
        f.write(src)

    print("SUCCESS: Applied all 6 QR alarm + red shaking note + tap-to-confirm patches to", BUNDLE_PATH)


if __name__ == "__main__":
    main()
