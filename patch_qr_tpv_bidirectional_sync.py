#!/usr/bin/env python3
"""
patch_qr_tpv_bidirectional_sync.py

Implements full TPV -> Supabase -> Menú 3D Web bidirectional item sync:
1. Adds local-edit shield (`__BISTRO_MARK_QR_LOCAL_EDIT__`, `__BISTRO_IS_QR_LOCAL_EDIT_ACTIVE__`,
   `__BISTRO_UNSETTLE_QR__`, `__BISTRO_SYNC_QR_SESSION__`) so TPV edits never get reverted by
   in-flight 5s poll responses.
2. Hooks `Gr` (add item, add presentation, toggle modifier, clear cart) so any change on a
   Menú 3D note automatically calls `vn(_next)` to push updates live to Supabase.
3. Upgrades `vn(de)` for `isQrOrder` tabs:
   - When items are added/edited/partially removed (`items.length > 0`): writes the authoritative
     full item list into BOTH `raw_data.items` and `raw_data.noteItems` (plus `totalAmount`,
     `noteTotalAmount`, `lastModifiedBy: "tpv"`, `updatedAt`) on the primary `kitchen_orders` row,
     supersedes older merged round rows (`items: []`, `status: "cancelada"`), and updates
     `qr_table_sessions.order_ids` so BOTH snapshot-based and round-aggregating web clients
     immediately show the exact updated items.
   - When ALL items are removed (`items.length === 0`): marks all linked `kitchen_orders` rows
     as emptied/cancelled (`items: []`, `noteItems: []`, `totalAmount: 0`, `status: "cancelada"`,
     `isCancelled: true`) and closes `qr_table_sessions` (`status: "closed"`, `order_ids: []`).
4. Allows dependientes in `bs` to directly decrement/delete items from Menú 3D notes while the
   order is still `recibida` (not yet cooking in KDS), syncing deletions immediately to the web.
5. Guards `mutatedSameRow` in the PosView QR hydrator against stale poll echoes during local edits.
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

    if "__BISTRO_QR_BIDIR_SYNC_V1__" in src:
        print("Patch already applied (__BISTRO_QR_BIDIR_SYNC_V1__ found).")
        return

    # -------------------------------------------------------------------------
    # PATCH 1: Add local-edit shield, unsettle helper, and qr_table_sessions sync helper
    # -------------------------------------------------------------------------
    anchor_helper = 'window.__BISTRO_CLOSE_QR_SESSION__=async function(sessionId,status){'
    assert_once(src, anchor_helper, "anchor_helper")

    bidir_helpers = r"""window.__BISTRO_QR_BIDIR_SYNC_V1__=!0,window.__BISTRO_QR_LOCAL_EDITS__=window.__BISTRO_QR_LOCAL_EDITS__||new Map,window.__BISTRO_MARK_QR_LOCAL_EDIT__=function(ids,updatedIso,sig){try{var arr=Array.isArray(ids)?ids:[ids],exp=Date.now()+15e3,ts=updatedIso?new Date(updatedIso).getTime():Date.now();arr.forEach(function(id){id&&window.__BISTRO_QR_LOCAL_EDITS__.set(String(id),{exp:exp,ts:ts,sig:sig||""})})}catch{}},window.__BISTRO_IS_QR_LOCAL_EDIT_ACTIVE__=function(id,remoteUpdatedIso,remoteSig){if(!id)return!1;try{var rec=window.__BISTRO_QR_LOCAL_EDITS__.get(String(id));if(!rec)return!1;if(Date.now()>rec.exp){window.__BISTRO_QR_LOCAL_EDITS__.delete(String(id));return!1}if(remoteSig&&rec.sig&&remoteSig===rec.sig)return!0;var rTs=remoteUpdatedIso?new Date(remoteUpdatedIso).getTime():0;return !rTs||rTs<=rec.ts+1e3}catch{return!1}},window.__BISTRO_UNSETTLE_QR__=function(ids){try{var arr=Array.isArray(ids)?ids:[ids];arr.forEach(function(id){id&&window.__BISTRO_SETTLED_QR_IDS__&&window.__BISTRO_SETTLED_QR_IDS__.delete(String(id))});if(typeof localStorage<"u"){var raw=localStorage.getItem("bistro_settled_qr_orders");if(raw){var parsed=JSON.parse(raw);arr.forEach(function(id){id&&delete parsed[String(id)]});localStorage.setItem("bistro_settled_qr_orders",JSON.stringify(parsed))}}}catch{}},window.__BISTRO_SYNC_QR_SESSION__=async function(sessionId,patch){if(!sessionId||!patch)return;try{var client=window.__BISTRO_SUPABASE_CLIENT__;if(!client)return;await client.from("qr_table_sessions").update(Object.assign({updated_at:new Date().toISOString()},patch)).eq("id",String(sessionId))}catch{}},"""

    src = src.replace(anchor_helper, bidir_helpers + anchor_helper, 1)

    # -------------------------------------------------------------------------
    # PATCH 2: Hook Gr(...) so any add/modify/clear on a QR 3D tab triggers vn(_next)
    # -------------------------------------------------------------------------
    old_gr = 'Gr=de=>{rt&&We(pt=>pt.map(Wt=>{if(Wt.id===rt.id){const Gt=typeof de=="function"?de(Wt.items):de;return{...Wt,items:Gt,updatedAt:new Date().toISOString()}}return Wt}))}'
    assert_once(src, old_gr, "old_gr")

    new_gr = 'Gr=de=>{if(!rt)return;let _qrNext=null;We(pt=>pt.map(Wt=>{if(Wt.id===rt.id){const Gt=typeof de=="function"?de(Wt.items):de;const _nx={...Wt,items:Gt,updatedAt:new Date().toISOString()};if(_nx.isQrOrder&&_nx.paymentStatus!=="paid")_qrNext=_nx;return _nx}return Wt}));setTimeout(()=>{_qrNext&&vn(_qrNext)},0)}'
    src = src.replace(old_gr, new_gr, 1)

    # -------------------------------------------------------------------------
    # PATCH 3: Upgrade vn(de) to push authoritative TPV item adds/edits/deletes
    # to Supabase kitchen_orders + qr_table_sessions
    # -------------------------------------------------------------------------
    old_vn = 'vn=de=>{if(!de||de.paymentStatus==="paid")return;const pt=+(de.items||[]).reduce((Gt,xa)=>Gt+(Number(xa.subtotal)||0),0).toFixed(2),Wt=(de.items||[]).reduce((Gt,xa)=>Gt+(Number(xa.quantity)||0),0);if(de.saleId){const Gt=(b||[]).find(xa=>xa&&xa.id===de.saleId);Gt&&!Gt.isPaid&&f?.({...Gt,itemsList:de.items,itemsCount:Wt,totalAmount:pt,amountCUP:pt,subtotal:pt})}if(de.kitchenOrderId){const Gt=(v||[]).find(xa=>xa&&xa.id===de.kitchenOrderId);Gt&&Gt.status!=="entregada"&&Gt.status!=="cancelada"&&p?.({...Gt,items:(de.items||[]).filter(Dn)})}}'
    assert_once(src, old_vn, "old_vn")

    new_vn = r"""vn=de=>{if(!de||de.paymentStatus==="paid")return;const _items=Array.isArray(de.items)?de.items:[];const pt=+_items.reduce((Gt,xa)=>Gt+(Number(xa.subtotal)||0),0).toFixed(2),Wt=_items.reduce((Gt,xa)=>Gt+(Number(xa.quantity)||0),0);if(de.saleId){const Gt=(b||[]).find(xa=>xa&&xa.id===de.saleId);Gt&&!Gt.isPaid&&f?.({...Gt,itemsList:_items,itemsCount:Wt,totalAmount:pt,amountCUP:pt,subtotal:pt})}if(de.isQrOrder){const _allIds=Array.from(new Set([...(Array.isArray(de.kitchenOrderIds)?de.kitchenOrderIds:[]),de.kitchenOrderId].filter(Boolean)));const _primaryId=de.kitchenOrderId||_allIds[_allIds.length-1]||`k-ord-qr-tpv-${Date.now()}`;const _nowIso=new Date().toISOString();const _sig=_items.map(x=>`${x.id||x.recipeId||x.name}:${Number(x.quantity||x.qty||1)}`).sort().join("|");window.__BISTRO_MARK_QR_LOCAL_EDIT__&&window.__BISTRO_MARK_QR_LOCAL_EDIT__([_primaryId,..._allIds],_nowIso,_sig);const _findOrd=cid=>(v||[]).find(xa=>xa&&xa.id===cid)||(qrLiveOrders||[]).find(xa=>xa&&xa.id===cid)||null;if(_items.length===0){window.__BISTRO_MARK_QR_SETTLED__&&window.__BISTRO_MARK_QR_SETTLED__(_allIds.length?_allIds:[_primaryId]);(_allIds.length?_allIds:[_primaryId]).forEach(cid=>{const _base=_findOrd(cid)||{id:cid,branchId:de.branchId||z,tableNumber:de.tableNumber||"Mesa 1",tabId:de.qrSessionId||de.id,source:de.source||"menu_qr_3d"};const _cleared={..._base,id:cid,branchId:de.branchId||z,tableNumber:de.tableNumber||_base.tableNumber||"Mesa 1",tabId:de.qrSessionId||_base.tabId||de.id,items:[],noteItems:[],totalAmount:0,noteTotalAmount:0,status:"cancelada",isCancelled:!0,isPaid:!1,lastModifiedBy:"tpv",tpvModifiedBy:D.name,notes:`[VACIADA EN TPV] Productos eliminados por ${D.name}`,updatedAt:_nowIso};p?.(_cleared);No.enqueue("kitchen_order",_cleared,z)});window.__BISTRO_SYNC_QR_SESSION__&&window.__BISTRO_SYNC_QR_SESSION__(de.qrSessionId||de.id,{status:"closed",order_ids:[],updated_at:_nowIso});return}window.__BISTRO_UNSETTLE_QR__&&window.__BISTRO_UNSETTLE_QR__([_primaryId]);const _base=_findOrd(_primaryId)||{};const _hasElab=_items.some(it=>it.isElaboration||it.is_elaboration||Dn(it));const _nextStatus=_base.status&&_base.status!=="cancelada"?_base.status:(_hasElab?"recibida":"entregada");const _cleanItems=_items.map(it=>({...it}));const _updated={..._base,id:_primaryId,tenant_id:_base.tenant_id||Va.tenantId||"biz-main",branchId:de.branchId||z,branch_id:de.branchId||z,branchName:_base.branchName||pe?.name||"Sede Principal",tabId:de.qrSessionId||_base.tabId||de.id,tabNumber:de.tabNumber||_base.tabNumber||_base.orderNumber||"QR-NOTA",orderNumber:_base.orderNumber||de.tabNumber||"QR-NOTA",destination:de.destination||_base.destination||"Mesa",tableNumber:de.tableNumber||_base.tableNumber||"Mesa 1",customerName:de.customerName||_base.customerName||"",serverName:_base.serverName||de.serverName||"Menú QR 3D",source:_base.source||de.source||"menu_qr_3d",timestamp:_base.timestamp||new Date().toLocaleTimeString("es-ES",{hour:"2-digit",minute:"2-digit",hour12:!1}),items:_cleanItems,noteItems:_cleanItems,hasKitchenItems:_hasElab,totalAmount:pt,noteTotalAmount:pt,isPaid:!1,paymentStatus:"pending",isCancelled:!1,status:_nextStatus,lastModifiedBy:"tpv",tpvModifiedBy:D.name,updatedAt:_nowIso};p?.(_updated);No.enqueue("kitchen_order",_updated,z);const _supersededIds=[];_allIds.forEach(cid=>{if(cid===_primaryId)return;const _old=_findOrd(cid);if(_old&&!(_old.status==="cancelada"&&(!_old.items||_old.items.length===0))){const _sup={..._old,items:[],noteItems:[],totalAmount:0,noteTotalAmount:0,status:"cancelada",isCancelled:!0,supersededBy:_primaryId,lastModifiedBy:"tpv",updatedAt:_nowIso};p?.(_sup);No.enqueue("kitchen_order",_sup,z)}_supersededIds.push(cid)});if(_supersededIds.length>0){window.__BISTRO_MARK_QR_SETTLED__&&window.__BISTRO_MARK_QR_SETTLED__(_supersededIds);We(prev=>prev.map(tb=>tb.id===de.id?{...tb,kitchenOrderId:_primaryId,kitchenOrderIds:[_primaryId],qrOrderSigs:{[_primaryId]:_sig}}:tb))}else{We(prev=>prev.map(tb=>tb.id===de.id?{...tb,qrOrderSigs:{...(tb.qrOrderSigs||{}),[_primaryId]:_sig}}:tb))}window.__BISTRO_SYNC_QR_SESSION__&&window.__BISTRO_SYNC_QR_SESSION__(de.qrSessionId||de.id,{status:de.billRequested?"bill_requested":"open",order_ids:[_primaryId],updated_at:_nowIso});return}if(de.kitchenOrderId){const Gt=(v||[]).find(xa=>xa&&xa.id===de.kitchenOrderId);Gt&&Gt.status!=="entregada"&&Gt.status!=="cancelada"&&p?.({...Gt,items:_items.filter(Dn)})}}"""

    src = src.replace(old_vn, new_vn, 1)

    # -------------------------------------------------------------------------
    # PATCH 4: Allow dependientes in bs(...) to directly delete/decrement QR 3D
    # items while the kitchen order is still "recibida" (not yet cooking)
    # -------------------------------------------------------------------------
    old_bs_guard1 = 'if(dr<=0){if(!Gt&&(ha.sentToKitchenQty||0)>0){$e(`"${ha.name}" ya tiene ${ha.sentToKitchenQty} porción(es) en cocina. Mantén presionada la mesa o cancela la comanda.`,"warning");return}'
    assert_once(src, old_bs_guard1, "old_bs_guard1")

    new_bs_guard1 = 'const _qrOrdBs=xa.isQrOrder&&xa.kitchenOrderId?((v||[]).find(o=>o.id===xa.kitchenOrderId)||(qrLiveOrders||[]).find(o=>o.id===xa.kitchenOrderId)):null;const _allowDirectQrEdit=Boolean(xa.isQrOrder&&(!_qrOrdBs||_qrOrdBs.status==="recibida"));if(dr<=0){if(!Gt&&!_allowDirectQrEdit&&(ha.sentToKitchenQty||0)>0){$e(`"${ha.name}" ya tiene ${ha.sentToKitchenQty} porción(es) en cocina. Mantén presionada la mesa o cancela la comanda.`,"warning");return}'
    src = src.replace(old_bs_guard1, new_bs_guard1, 1)

    old_bs_guard2 = 'if(!Gt&&(ha.sentToKitchenQty||0)>0&&dr<ha.sentToKitchenQty){$e(`No puedes bajar de ${ha.sentToKitchenQty} en cocina desde aquí; mantén presionada la mesa para editar.`,"warning");return}'
    assert_once(src, old_bs_guard2, "old_bs_guard2")

    new_bs_guard2 = 'if(!Gt&&!_allowDirectQrEdit&&(ha.sentToKitchenQty||0)>0&&dr<ha.sentToKitchenQty){$e(`No puedes bajar de ${ha.sentToKitchenQty} en cocina desde aquí; mantén presionada la mesa para editar.`,"warning");return}'
    src = src.replace(old_bs_guard2, new_bs_guard2, 1)

    # -------------------------------------------------------------------------
    # PATCH 5: Guard PosView QR hydrator against overwriting fresh TPV edits
    # -------------------------------------------------------------------------
    old_mutated_check = 'const mutatedSameRow=unseen.length===0&&gOrders.length===1&&prevSigs[latest.id]&&prevSigs[latest.id]!==orderSigs[latest.id];'
    assert_once(src, old_mutated_check, "old_mutated_check")

    new_mutated_check = 'const _localShield=Boolean(latest.lastModifiedBy==="tpv"||(window.__BISTRO_IS_QR_LOCAL_EDIT_ACTIVE__&&window.__BISTRO_IS_QR_LOCAL_EDIT_ACTIVE__(latest.id,latest.updatedAt,orderSigs[latest.id])));const mutatedSameRow=!_localShield&&unseen.length===0&&gOrders.length===1&&prevSigs[latest.id]&&prevSigs[latest.id]!==orderSigs[latest.id];'
    src = src.replace(old_mutated_check, new_mutated_check, 1)

    # Also skip auto-removing an emptied QR tab while local edit is active if it still exists locally
    old_tab_cleanup = 'if(matched.length>0&&matched.every(o=>o.isPaid||o.paymentStatus==="paid"||o.status==="cancelada"||o.isCancelled)){changed=!0;return!1}'
    assert_once(src, old_tab_cleanup, "old_tab_cleanup")

    new_tab_cleanup = 'if(matched.length>0&&matched.every(o=>o.isPaid||o.paymentStatus==="paid"||((o.status==="cancelada"||o.isCancelled)&&!(window.__BISTRO_IS_QR_LOCAL_EDIT_ACTIVE__&&window.__BISTRO_IS_QR_LOCAL_EDIT_ACTIVE__(o.id,o.updatedAt))))){changed=!0;return!1}'
    src = src.replace(old_tab_cleanup, new_tab_cleanup, 1)

    with open(BUNDLE_PATH, "w", encoding="utf-8") as f:
        f.write(src)

    print("SUCCESS: Applied all 5 bidirectional QR sync patches to", BUNDLE_PATH)


if __name__ == "__main__":
    main()
