import sys

BUNDLE = "assets/index-DCC2oYkl.js"

with open(BUNDLE, "r", encoding="utf-8") as f:
    code = f.read()

orig_len = len(code)

def replace_exact(src, old, new, label):
    count = src.count(old)
    if count != 1:
        print(f"ERROR [{label}]: expected 1 occurrence, found {count}")
        sys.exit(1)
    print(f"OK [{label}]: replaced 1 occurrence (delta {len(new) - len(old):+d})")
    return src.replace(old, new, 1)

# ---------------------------------------------------------------------------
# 1. Add Va._hasCloudJwt() and Va._isAuthOrNetErr(e) helpers right before getStockMovements
# ---------------------------------------------------------------------------
old_stock_mov = (
    'static async getStockMovements(t){if(Nr())try{let r=wr().from("stock_movements").select("*").order("created_at",{ascending:!1}).limit(2000);'
    't&&(r=r.eq("item_id",t));let{data:n,error:s}=await r;if(s){let o=wr().from("stock_movements").select("*").order("date",{ascending:!1}).limit(2000);'
    't&&(o=o.eq("item_id",t));const l=await o;!l.error&&Array.isArray(l.data)&&(n=l.data,s=null)}if(!s&&Array.isArray(n)){const o=window.__BISTRO_SORT_CHRONO__(n.map(l=>typeof Zn<"u"&&Zn.mapearRegistro?Zn.mapearRegistro("stock_movements",l):l));'
    'return!t&&this.setLocalCache("stock_movements",o),o}}catch(r){console.error("[SupabaseService] Error fetching stock movements:",r)}'
    'const a=window.__BISTRO_SORT_CHRONO__(this.getLocalCache("stock_movements"));return t?a.filter(r=>r.itemId===t):a}'
)
new_stock_mov = (
    'static async _hasCloudJwt(){if(!Nr())return!1;if(typeof window<"u"&&window.__BISTRO_HAS_CLOUD_SESSION__)return!0;'
    'try{const _sb=wr(),_res=await _sb.auth?.getSession?.(),_ok=!!(_res?.data?.session?.access_token);'
    'if(typeof window<"u")window.__BISTRO_HAS_CLOUD_SESSION__=_ok;return _ok}catch{return!1}}'
    'static _isAuthOrNetErr(e){if(!e)return!1;const c=String(e.code||"").toUpperCase(),st=Number(e.status||e.statusCode||0),m=String(e.message||e.details||e||"");'
    'return c==="42501"||c==="PGRST301"||c==="PGRST302"||c==="PGRST303"||st===401||st===403||/permission denied|row-level security|not authenticated|jwt|AbortError|aborted|Offline:|modo local|nube en espera|Failed to fetch|NetworkError|Load failed|timeout/i.test(m)}'
    'static async getStockMovements(t){if(Nr()&&await this._hasCloudJwt())try{let r=wr().from("stock_movements").select("*").order("created_at",{ascending:!1}).limit(2000);'
    't&&(r=r.eq("item_id",t));let{data:n,error:s}=await r;if(s&&!this._isAuthOrNetErr(s)){let o=wr().from("stock_movements").select("*").order("date",{ascending:!1}).limit(2000);'
    't&&(o=o.eq("item_id",t));const l=await o;!l.error&&Array.isArray(l.data)&&(n=l.data,s=null)}if(!s&&Array.isArray(n)){const o=window.__BISTRO_SORT_CHRONO__(n.map(l=>typeof Zn<"u"&&Zn.mapearRegistro?Zn.mapearRegistro("stock_movements",l):l));'
    'return!t&&this.setLocalCache("stock_movements",o),o}}catch(r){this._isAuthOrNetErr(r)?console.warn("[SupabaseService] Stock movements local cache:",r?.message||r):console.error("[SupabaseService] Error fetching stock movements:",r)}'
    'const a=window.__BISTRO_SORT_CHRONO__(this.getLocalCache("stock_movements"));return t?a.filter(r=>r.itemId===t):a}'
)
code = replace_exact(code, old_stock_mov, new_stock_mov, "Va._hasCloudJwt + getStockMovements")

# ---------------------------------------------------------------------------
# 2. Guard getCashReports
# ---------------------------------------------------------------------------
old_cash_start = 'static async getCashReports(t){if(Nr())try{let a=wr();'
new_cash_start = (
    'static async getCashReports(t){if(!Nr()||!(await this._hasCloudJwt()))'
    'return window.__BISTRO_SORT_CHRONO__((this.getLocalCache("cash_reports")||[]).filter(a=>!(typeof window<"u"&&window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__&&window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__(a))));'
    'if(Nr())try{let a=wr();'
)
code = replace_exact(code, old_cash_start, new_cash_start, "getCashReports JWT guard")

old_cash_retry = (
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});!l.error&&Array.isArray(l.data)&&(s=l.data,o=null)}'
    'if(!o&&Array.isArray(s)){const l=window.__BISTRO_SORT_CHRONO__(s.filter(c=>!c?.is_cancelled&&c?.status!=="cancelled").map(c=>{let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return u&&typeof u=="object"?{...u,id:c.id||u.id,isCancelled:!!(c.is_cancelled||u.isCancelled||u.status==="cancelled"),createdAt:u.createdAt||u.created_at||c.created_at||c.updated_at||null,created_at:c.created_at||u.created_at||u.createdAt||null}:{...c,isCancelled:!!c.is_cancelled,createdAt:c.created_at||c.updated_at||null}}).filter(c=>!c.isCancelled&&c.status!=="cancelled"&&!(typeof window<"u"&&window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__&&window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__(c))));return this._markTableFetch("cashReports",!0),this.setLocalCache("cash_reports",l),l}}catch(a){this._markTableFetch("cashReports",!1,a?.message||"Error cargando Arqueos"),console.error("[SupabaseService] Error fetching cash reports:",a)}'
)
new_cash_retry = (
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o&&!this._isAuthOrNetErr(o)){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});!l.error&&Array.isArray(l.data)&&(s=l.data,o=null)}'
    'if(!o&&Array.isArray(s)){const l=window.__BISTRO_SORT_CHRONO__(s.filter(c=>!c?.is_cancelled&&c?.status!=="cancelled").map(c=>{let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return u&&typeof u=="object"?{...u,id:c.id||u.id,isCancelled:!!(c.is_cancelled||u.isCancelled||u.status==="cancelled"),createdAt:u.createdAt||u.created_at||c.created_at||c.updated_at||null,created_at:c.created_at||u.created_at||u.createdAt||null}:{...c,isCancelled:!!c.is_cancelled,createdAt:c.created_at||c.updated_at||null}}).filter(c=>!c.isCancelled&&c.status!=="cancelled"&&!(typeof window<"u"&&window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__&&window.__BISTRO_IS_PHANTOM_PURCHASE_CASH_REPORT__(c))));return this._markTableFetch("cashReports",!0),this.setLocalCache("cash_reports",l),l}}catch(a){this._markTableFetch("cashReports",!1,a?.message||"Error cargando Arqueos"),this._isAuthOrNetErr(a)?console.warn("[SupabaseService] Cash reports local cache:",a?.message||a):console.error("[SupabaseService] Error fetching cash reports:",a)}'
)
code = replace_exact(code, old_cash_retry, new_cash_retry, "getCashReports retry/error guard")

# ---------------------------------------------------------------------------
# 3. Guard getWorkShifts
# ---------------------------------------------------------------------------
old_shifts = (
    'static async getWorkShifts(t){if(Nr())try{let r=wr();const n=(l,c)=>{let u=l.from("work_shifts").select("*");'
    'return t&&(u=u.eq("branch_id",t)),c?u.order("date",{ascending:!1}):u};let{data:s,error:o}=await n(r,!0);'
    'if(o){r=Is();const l=await n(r,!0);if(!l.error&&Array.isArray(l.data))s=l.data,o=null;else{const c=await n(r,!1);!c.error&&Array.isArray(c.data)&&(s=c.data,o=null)}}'
)
new_shifts = (
    'static async getWorkShifts(t){if(!Nr()||!(await this._hasCloudJwt())){const _loc=this.getLocalCache("work_shifts")||[];'
    'return typeof window<"u"&&window.__BISTRO_MERGE_WORK_SHIFTS__?window.__BISTRO_MERGE_WORK_SHIFTS__(_loc,_loc):_loc}'
    'if(Nr())try{let r=wr();const n=(l,c)=>{let u=l.from("work_shifts").select("*");'
    'return t&&(u=u.eq("branch_id",t)),c?u.order("date",{ascending:!1}):u};let{data:s,error:o}=await n(r,!0);'
    'if(o&&!this._isAuthOrNetErr(o)){r=Is();const l=await n(r,!0);if(!l.error&&Array.isArray(l.data))s=l.data,o=null;else{const c=await n(r,!1);!c.error&&Array.isArray(c.data)&&(s=c.data,o=null)}}'
)
code = replace_exact(code, old_shifts, new_shifts, "getWorkShifts JWT & retry guard")

# ---------------------------------------------------------------------------
# 4. Guard getIpvReports
# ---------------------------------------------------------------------------
old_ipv_start = 'static async getIpvReports(t){if(Nr())try{let a=wr();'
new_ipv_start = (
    'static async getIpvReports(t){if(!Nr()||!(await this._hasCloudJwt()))'
    'return window.__BISTRO_SORT_CHRONO__(this.getLocalCache("ipv_reports"));'
    'if(Nr())try{let a=wr();'
)
code = replace_exact(code, old_ipv_start, new_ipv_start, "getIpvReports JWT guard")

old_ipv_retry = (
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});!l.error&&Array.isArray(l.data)&&(s=l.data,o=null)}'
    'if(!o&&Array.isArray(s)){const l=window.__BISTRO_SORT_CHRONO__(s.filter(c=>!c?.is_cancelled&&c?.status!=="cancelled").map(c=>{let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return u&&typeof u=="object"?{...u,id:c.id||u.id,isCancelled:!!(c.is_cancelled||u.isCancelled||u.status==="cancelled"),createdAt:u.createdAt||u.created_at||c.created_at||c.updated_at||null,closedAt:u.closedAt||c.closed_at||null}:{...c,isCancelled:!!c.is_cancelled,createdAt:c.created_at||c.updated_at||null,closedAt:c.closed_at||null}}).filter(c=>!c.isCancelled&&c.status!=="cancelled"));return this._markTableFetch("ipvSheets",!0),this.setLocalCache("ipv_reports",l),l}}catch(a){this._markTableFetch("ipvSheets",!1,a?.message||"Error cargando IPV"),console.error("[SupabaseService] Error fetching IPV reports:",a)}'
)
new_ipv_retry = (
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o&&!this._isAuthOrNetErr(o)){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});!l.error&&Array.isArray(l.data)&&(s=l.data,o=null)}'
    'if(!o&&Array.isArray(s)){const l=window.__BISTRO_SORT_CHRONO__(s.filter(c=>!c?.is_cancelled&&c?.status!=="cancelled").map(c=>{let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return u&&typeof u=="object"?{...u,id:c.id||u.id,isCancelled:!!(c.is_cancelled||u.isCancelled||u.status==="cancelled"),createdAt:u.createdAt||u.created_at||c.created_at||c.updated_at||null,closedAt:u.closedAt||c.closed_at||null}:{...c,isCancelled:!!c.is_cancelled,createdAt:c.created_at||c.updated_at||null,closedAt:c.closed_at||null}}).filter(c=>!c.isCancelled&&c.status!=="cancelled"));return this._markTableFetch("ipvSheets",!0),this.setLocalCache("ipv_reports",l),l}}catch(a){this._markTableFetch("ipvSheets",!1,a?.message||"Error cargando IPV"),this._isAuthOrNetErr(a)?console.warn("[SupabaseService] IPV reports local cache:",a?.message||a):console.error("[SupabaseService] Error fetching IPV reports:",a)}'
)
code = replace_exact(code, old_ipv_retry, new_ipv_retry, "getIpvReports retry/error guard")

# ---------------------------------------------------------------------------
# 5. Guard getWasteRecords
# ---------------------------------------------------------------------------
old_waste_start = 'static async getWasteRecords(t){if(Nr())try{let a=wr();'
new_waste_start = (
    'static async getWasteRecords(t){if(!Nr()||!(await this._hasCloudJwt()))'
    'return window.__BISTRO_SORT_CHRONO__(this.getLocalCache("waste_records"));'
    'if(Nr())try{let a=wr();'
)
code = replace_exact(code, old_waste_start, new_waste_start, "getWasteRecords JWT guard")

old_waste_retry = (
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});!l.error&&Array.isArray(l.data)&&(s=l.data,o=null)}'
    'if(!o&&Array.isArray(s)){const l=window.__BISTRO_SORT_CHRONO__(s.filter(c=>{if(!c||c.is_cancelled)return!1;let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return!(u&&typeof u=="object"&&(u.isCancelled||u.status==="cancelled"))}).map(c=>{let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return u&&typeof u=="object"?{...u,id:c.id||u.id,branchId:u.branchId||c.branch_id||"branch-main",branchName:u.branchName||c.branch_name||void 0,createdAt:u.createdAt||u.created_at||c.created_at||c.updated_at||null,created_at:c.created_at||u.created_at||u.createdAt||null,timestamp:u.timestamp||u.createdAt||c.created_at||null}:{...c,branchId:c.branch_id||"branch-main",branchName:c.branch_name||void 0,createdAt:c.created_at||c.updated_at||null}}));return this.setLocalCache("waste_records",l),l}}catch(a){console.error("[SupabaseService] Error fetching waste records:",a)}'
)
new_waste_retry = (
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o&&!this._isAuthOrNetErr(o)){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});!l.error&&Array.isArray(l.data)&&(s=l.data,o=null)}'
    'if(!o&&Array.isArray(s)){const l=window.__BISTRO_SORT_CHRONO__(s.filter(c=>{if(!c||c.is_cancelled)return!1;let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return!(u&&typeof u=="object"&&(u.isCancelled||u.status==="cancelled"))}).map(c=>{let u=c.data||c.raw_data;if(typeof u=="string")try{u=JSON.parse(u)}catch{}return u&&typeof u=="object"?{...u,id:c.id||u.id,branchId:u.branchId||c.branch_id||"branch-main",branchName:u.branchName||c.branch_name||void 0,createdAt:u.createdAt||u.created_at||c.created_at||c.updated_at||null,created_at:c.created_at||u.created_at||u.createdAt||null,timestamp:u.timestamp||u.createdAt||c.created_at||null}:{...c,branchId:c.branch_id||"branch-main",branchName:c.branch_name||void 0,createdAt:c.created_at||c.updated_at||null}}));return this.setLocalCache("waste_records",l),l}}catch(a){this._isAuthOrNetErr(a)?console.warn("[SupabaseService] Waste records local cache:",a?.message||a):console.error("[SupabaseService] Error fetching waste records:",a)}'
)
code = replace_exact(code, old_waste_retry, new_waste_retry, "getWasteRecords retry/error guard")

# ---------------------------------------------------------------------------
# 6. Guard getPnLReports
# ---------------------------------------------------------------------------
old_pnl = (
    'static async getPnLReports(){if(Nr())try{const t=wr();let{data:a,error:r}=await t.from("pnl_reports").select("*").order("month",{ascending:!0});'
    'if(r){const n=await t.from("pnl_reports").select("*");!n.error&&Array.isArray(n.data)&&(a=n.data,r=null)}'
    'if(!r&&Array.isArray(a)){const n=a.filter(o=>o.tenant_id===this.tenantId),s=(n.length>0?n:a).map(o=>{let l=o.data;if(typeof l=="string")try{l=JSON.parse(l)}catch{}return l&&typeof l=="object"?{...l,month:o.month||l.month}:o});return this.setLocalCache("pnl_reports",s),s}}catch(t){console.error("[SupabaseService] Error fetching P&L reports:",t)}return this.getLocalCache("pnl_reports")}'
)
new_pnl = (
    'static async getPnLReports(){if(Nr()&&await this._hasCloudJwt())try{const t=wr();let{data:a,error:r}=await t.from("pnl_reports").select("*").order("month",{ascending:!0});'
    'if(r&&!this._isAuthOrNetErr(r)){const n=await t.from("pnl_reports").select("*");!n.error&&Array.isArray(n.data)&&(a=n.data,r=null)}'
    'if(!r&&Array.isArray(a)){const n=a.filter(o=>o.tenant_id===this.tenantId),s=(n.length>0?n:a).map(o=>{let l=o.data;if(typeof l=="string")try{l=JSON.parse(l)}catch{}return l&&typeof l=="object"?{...l,month:o.month||l.month}:o});return this.setLocalCache("pnl_reports",s),s}}catch(t){this._isAuthOrNetErr(t)?console.warn("[SupabaseService] P&L local cache:",t?.message||t):console.error("[SupabaseService] Error fetching P&L reports:",t)}return this.getLocalCache("pnl_reports")}'
)
code = replace_exact(code, old_pnl, new_pnl, "getPnLReports JWT & retry guard")

# ---------------------------------------------------------------------------
# 7. Guard getExpenses
# ---------------------------------------------------------------------------
old_exp = (
    'static async getExpenses(t){if(!Nr())return window.__BISTRO_SORT_CHRONO__(this.getLocalCache("expenses"));'
    'try{let a=wr();const r=this.tenantId,n=(l,c)=>{let u=l.from("expenses").select("*");'
    'return u=window.__BISTRO_APPLY_TENANT_FILTER__?window.__BISTRO_APPLY_TENANT_FILTER__(u,r):u,t&&t!=="all"&&(u=u.eq("branch_id",t)),c?u.order("date",{ascending:!1}):u};'
    'let{data:s,error:o}=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});'
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
)
new_exp = (
    'static async getExpenses(t){if(!Nr()||!(await this._hasCloudJwt()))return window.__BISTRO_SORT_CHRONO__(this.getLocalCache("expenses"));'
    'try{let a=wr();const r=this.tenantId,n=(l,c)=>{let u=l.from("expenses").select("*");'
    'return u=window.__BISTRO_APPLY_TENANT_FILTER__?window.__BISTRO_APPLY_TENANT_FILTER__(u,r):u,t&&t!=="all"&&(u=u.eq("branch_id",t)),c?u.order("date",{ascending:!1}):u};'
    'let{data:s,error:o}=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});'
    'if(o&&ks(o)){a=Is();const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!0),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
    'if(o&&!this._isAuthOrNetErr(o)){const l=await window.__BISTRO_FETCH_ALL_PAGES__(()=>n(a,!1),{pageSize:1e3,maxPages:20});s=l.data,o=l.error}'
)
code = replace_exact(code, old_exp, new_exp, "getExpenses JWT & retry guard")

# ---------------------------------------------------------------------------
# 8. Guard getPurchases, getPayrollEmployees, getAppSettings, getUsers
# ---------------------------------------------------------------------------
old_pur = 'static async getPurchases(t){const a=()=>this.getLocalCache("purchases").map(r=>this.mapPurchaseRecord(r));if(!Nr())return a();'
new_pur = 'static async getPurchases(t){const a=()=>this.getLocalCache("purchases").map(r=>this.mapPurchaseRecord(r));if(!Nr()||!(await this._hasCloudJwt()))return a();'
code = replace_exact(code, old_pur, new_pur, "getPurchases JWT guard")

old_pay = 'static async getPayrollEmployees(){const t=()=>{try{const a=typeof localStorage<"u"&&localStorage.getItem("bistro_payroll"),r=a?JSON.parse(a):this.getLocalCache("payroll");return window.__BISTRO_FILTER_PAYROLL__(Array.isArray(r)?r:[])}catch{return[]}};if(!Nr())return t();'
new_pay = 'static async getPayrollEmployees(){const t=()=>{try{const a=typeof localStorage<"u"&&localStorage.getItem("bistro_payroll"),r=a?JSON.parse(a):this.getLocalCache("payroll");return window.__BISTRO_FILTER_PAYROLL__(Array.isArray(r)?r:[])}catch{return[]}};if(!Nr()||!(await this._hasCloudJwt()))return t();'
code = replace_exact(code, old_pay, new_pay, "getPayrollEmployees JWT guard")

old_set = 'static async getAppSettings(){const t=()=>{try{const a=typeof localStorage<"u"?localStorage.getItem("bistro_settings"):null,r=a?JSON.parse(a):null,n=typeof localStorage<"u"?localStorage.getItem("bistro_product_presentations"):null,s=n?JSON.parse(n):null;if(r&&typeof r=="object")return(!Array.isArray(r.productPresentations)||r.productPresentations.length===0)&&Array.isArray(s)&&s.length>0?{...r,productPresentations:s}:r;if(Array.isArray(s)&&s.length>0)return{productPresentations:s}}catch{}return null};if(!Nr())return t();'
new_set = 'static async getAppSettings(){const t=()=>{try{const a=typeof localStorage<"u"?localStorage.getItem("bistro_settings"):null,r=a?JSON.parse(a):null,n=typeof localStorage<"u"?localStorage.getItem("bistro_product_presentations"):null,s=n?JSON.parse(n):null;if(r&&typeof r=="object")return(!Array.isArray(r.productPresentations)||r.productPresentations.length===0)&&Array.isArray(s)&&s.length>0?{...r,productPresentations:s}:r;if(Array.isArray(s)&&s.length>0)return{productPresentations:s}}catch{}return null};if(!Nr()||!(await this._hasCloudJwt()))return t();'
code = replace_exact(code, old_set, new_set, "getAppSettings JWT guard")

old_usr = 'static async getUsers(){const t=this.getLocalCache("users");if(!Nr())return t;'
new_usr = 'static async getUsers(){const t=this.getLocalCache("users");if(!Nr()||!(await this._hasCloudJwt()))return t;'
code = replace_exact(code, old_usr, new_usr, "getUsers JWT guard")

# ---------------------------------------------------------------------------
# 9. Guard pullUniversalHydration (JWT check + downgrade RLS/401 console.error -> console.warn)
# ---------------------------------------------------------------------------
old_puh_start = 'try{const r=wr();console.log("[SupabaseHydration] Iniciando hidratación universal en paralelo...");'
new_puh_start = (
    'if(!(await this._hasCloudJwt()))return console.warn("[SupabaseHydration] Esperando sesión autenticada en la nube; usando caché local."),{success:!0,isOnline:!0,totalRecordsFetched:0,tables:{inventory:this.getLocalCache("inventory"),sales:this.getLocalCache("sales"),cashReports:this.getLocalCache("cash_reports"),expenses:this.getLocalCache("expenses"),purchases:this.getLocalCache("purchases"),workShifts:this.getLocalCache("work_shifts"),ipvSheets:this.getLocalCache("ipv_reports"),wasteLogs:this.getLocalCache("waste_records"),pnlData:this.getLocalCache("pnl_reports"),recipes:this.getLocalCache("recipes"),branches:this.getLocalCache("branches"),users:this.getLocalCache("users"),stockMovements:this.getLocalCache("stock_movements"),kitchenOrders:this.getLocalCache("kitchen_orders")},errors:[]};'
    'try{const r=wr();console.log("[SupabaseHydration] Iniciando hidratación universal en paralelo...");'
)
code = replace_exact(code, old_puh_start, new_puh_start, "pullUniversalHydration JWT guard")

old_puh_err = (
    'D=(re,ue)=>{if(ue.error){const _off=/AbortError|aborted|Offline:|modo local|nube en espera|Failed to fetch|NetworkError|Load failed|timeout/i.test(String(ue.error.message||"")+" "+String(ue.error.details||""));'
    'const Pe=`[SupabaseHydration: ${re}] Error ${ue.error.code||""}: ${ue.error.message||"Error en consulta"}`;'
    'return _off?(console.warn(`[SupabaseHydration: ${re}] Modo local/offline; usando caché local.`),!1):(console.error(Pe,{code:ue.error.code,message:ue.error.message,details:ue.error.details,hint:ue.error.hint}),a.push(Pe),!1)}'
)
new_puh_err = (
    'D=(re,ue)=>{if(ue.error){const _off=/AbortError|aborted|Offline:|modo local|nube en espera|Failed to fetch|NetworkError|Load failed|timeout/i.test(String(ue.error.message||"")+" "+String(ue.error.details||""));'
    'const _rls=String(ue.error.code||"")==="42501"||String(ue.error.code||"")==="PGRST303"||/permission denied|row-level security|not authenticated|jwt/i.test(String(ue.error.message||""));'
    'const Pe=`[SupabaseHydration: ${re}] Error ${ue.error.code||""}: ${ue.error.message||"Error en consulta"}`;'
    'return (_off||_rls)?(console.warn(`[SupabaseHydration: ${re}] Usando caché local (${ue.error.code||"offline/auth"}).`),!1):(console.error(Pe,{code:ue.error.code,message:ue.error.message,details:ue.error.details,hint:ue.error.hint}),a.push(Pe),!1)}'
)
code = replace_exact(code, old_puh_err, new_puh_err, "pullUniversalHydration RLS error downgrade")

# ---------------------------------------------------------------------------
# 10. Guard _syncUsers and pc.getCompanyMembers (users & company_members require auth JWT!)
# ---------------------------------------------------------------------------
old_sync_users = 'const[_pR,_uR,_mR]=await Promise.allSettled([_hasAuthU?_sb.from("profiles").select("*").order("created_at",{ascending:!1}):Promise.resolve({data:[],error:null}),_sb.from("users").select("*"),_sb.from("company_members").select("*")]);'
new_sync_users = 'const[_pR,_uR,_mR]=await Promise.allSettled([_hasAuthU?_sb.from("profiles").select("*").order("created_at",{ascending:!1}):Promise.resolve({data:[],error:null}),_hasAuthU?_sb.from("users").select("*"):Promise.resolve({data:[],error:null}),_hasAuthU?_sb.from("company_members").select("*"):Promise.resolve({data:[],error:null})]);'
code = replace_exact(code, old_sync_users, new_sync_users, "_syncUsers JWT guard")

old_get_members = 'const[_pRes,_uRes,_mRes]=await Promise.allSettled([_hasAuth?r.from("profiles").select("*").order("created_at",{ascending:!1}):Promise.resolve({data:[],error:null}),r.from("users").select("*"),r.from("company_members").select("*")]);'
new_get_members = 'const[_pRes,_uRes,_mRes]=await Promise.allSettled([_hasAuth?r.from("profiles").select("*").order("created_at",{ascending:!1}):Promise.resolve({data:[],error:null}),_hasAuth?r.from("users").select("*"):Promise.resolve({data:[],error:null}),_hasAuth?r.from("company_members").select("*"):Promise.resolve({data:[],error:null})]);'
code = replace_exact(code, old_get_members, new_get_members, "pc.getCompanyMembers JWT guard")

# ---------------------------------------------------------------------------
# 11. App.tsx: Re-pull full state on cloud session login + fix listener leak
# ---------------------------------------------------------------------------
old_app_listeners = (
    'window.addEventListener("focus",et),document.addEventListener("visibilitychange",et),'
    'tt=setInterval(()=>{if(!navigator.onLine||_isEditingField())return;(document.visibilityState==="visible"||!document.hidden)&&qe()},15e3)}'
    'return()=>{Ve&&Ve(),mt&&mt(),$e&&$e(),le&&le(),tt&&clearInterval(tt)}},[t])'
)
new_app_listeners = (
    'const _onCloudSess=ev=>{if(ev?.detail?.authenticated){_lastFocusSyncTs=Date.now();qe()}};'
    'window.addEventListener("focus",et),document.addEventListener("visibilitychange",et),window.addEventListener("bistro_cloud_session_changed",_onCloudSess),'
    'tt=setInterval(()=>{if(!navigator.onLine||_isEditingField())return;(document.visibilityState==="visible"||!document.hidden)&&qe()},15e3)}'
    'return()=>{Ve&&Ve(),mt&&mt(),$e&&$e(),le&&le(),tt&&clearInterval(tt),'
    'typeof window<"u"&&(window.removeEventListener("focus",et),window.removeEventListener("bistro_cloud_session_changed",_onCloudSess)),'
    'typeof document<"u"&&document.removeEventListener("visibilitychange",et)}},[t])'
)
# Wait: `et` and `_onCloudSess` are declared inside `if(Nr()){...}`, so hoist their refs so cleanup can always reference them safely!
old_app_block = (
    'let _lastFocusSyncTs=0;const _isEditingField=()=>{try{const _ae=document.activeElement;if(!_ae)return!1;const _t=String(_ae.tagName||"").toUpperCase();return _t==="INPUT"||_t==="SELECT"||_t==="TEXTAREA"||!!_ae.isContentEditable}catch{return!1}};'
    'const et=()=>{if(_isEditingField())return;const _now=Date.now();if(_now-_lastFocusSyncTs<12000)return;if(document.visibilityState==="visible"||document.hasFocus()){_lastFocusSyncTs=_now,qe(),Zn.procesarColaDeSubida()}};'
    'window.addEventListener("focus",et),document.addEventListener("visibilitychange",et),'
    'tt=setInterval(()=>{if(!navigator.onLine||_isEditingField())return;(document.visibilityState==="visible"||!document.hidden)&&qe()},15e3)}'
    'return()=>{Ve&&Ve(),mt&&mt(),$e&&$e(),le&&le(),tt&&clearInterval(tt)}},[t])'
)
new_app_block = (
    'let _lastFocusSyncTs=0;const _isEditingField=()=>{try{const _ae=document.activeElement;if(!_ae)return!1;const _t=String(_ae.tagName||"").toUpperCase();return _t==="INPUT"||_t==="SELECT"||_t==="TEXTAREA"||!!_ae.isContentEditable}catch{return!1}};'
    'const et=()=>{if(_isEditingField())return;const _now=Date.now();if(_now-_lastFocusSyncTs<12000)return;if(document.visibilityState==="visible"||document.hasFocus()){_lastFocusSyncTs=_now,qe(),Zn.procesarColaDeSubida()}};'
    'const _onCloudSess=ev=>{if(ev?.detail?.authenticated){_lastFocusSyncTs=Date.now();qe()}};'
    'window.addEventListener("focus",et),document.addEventListener("visibilitychange",et),window.addEventListener("bistro_cloud_session_changed",_onCloudSess),'
    'const _prevLe=le;le=()=>{try{_prevLe&&_prevLe()}catch{}try{window.removeEventListener("focus",et),window.removeEventListener("bistro_cloud_session_changed",_onCloudSess),document.removeEventListener("visibilitychange",et)}catch{}};'
    'tt=setInterval(()=>{if(!navigator.onLine||_isEditingField())return;(document.visibilityState==="visible"||!document.hidden)&&qe()},15e3)}'
    'return()=>{Ve&&Ve(),mt&&mt(),$e&&$e(),le&&le(),tt&&clearInterval(tt)}},[t])'
)
code = replace_exact(code, old_app_block, new_app_block, "App.tsx cloud session re-pull & listener cleanup")

with open(BUNDLE, "w", encoding="utf-8") as f:
    f.write(code)

print(f"DONE! Bundle updated: {orig_len} -> {len(code)} bytes ({len(code) - orig_len:+d})")
