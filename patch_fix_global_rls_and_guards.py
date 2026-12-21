import sys

JS_PATH = "assets/index-DCC2oYkl.js"

with open(JS_PATH, "r", encoding="utf-8") as f:
    code = f.read()

orig_len = len(code)

def replace_exact(src, old, new, label):
    c = src.count(old)
    if c != 1:
        print(f"ERROR [{label}]: expected 1 occurrence, found {c}")
        sys.exit(1)
    print(f"OK [{label}]: replaced 1 occurrence (delta {len(new) - len(old):+d})")
    return src.replace(old, new, 1)

# 1. Global RLS-without-JWT short-circuit inside z$ (prevents ALL unauthenticated 401 network errors across all views)
old_z = (
    'const z$=(t,a)=>{const r=a?{...a}:{},n=String(r.method||"GET").toUpperCase(),s=n==="GET"||n==="HEAD",_u=String(t||""),'
    '_isAuth=_u.includes("/auth/v1/"),_isProbe=n==="HEAD"&&_u.includes("limit=1");'
    'if(typeof navigator<"u"&&navigator.onLine===!1)return Promise.reject(new Error("Offline: modo local activo"));'
)
new_z = (
    'const z$=(t,a)=>{const r=a?{...a}:{},n=String(r.method||"GET").toUpperCase(),s=n==="GET"||n==="HEAD",_u=String(t||""),'
    '_isAuth=_u.includes("/auth/v1/"),_isProbe=n==="HEAD"&&_u.includes("limit=1");'
    'if(typeof navigator<"u"&&navigator.onLine===!1)return Promise.reject(new Error("Offline: modo local activo"));'
    'if(_u.includes("/rest/v1/")){const _tm=_u.match(/\\/rest\\/v1\\/([a-zA-Z0-9_]+)/),_tbl=_tm?_tm[1]:"";'
    'if(/^(closed_accounting_periods|branch_stock_ledger|accounting_audit_log|work_shifts|ipv_reports|cash_reports|expenses|stock_movements|pnl_reports|profiles|users|waste_records|financial_reports|purchases|settings|payroll|terminals|company_members|companies)$/.test(_tbl)){'
    'let _ah="";try{if(typeof Headers<"u"&&r.headers instanceof Headers)_ah=r.headers.get("authorization")||r.headers.get("Authorization")||"";'
    'else if(Array.isArray(r.headers)){const _p=r.headers.find(x=>String(x&&x[0]||"").toLowerCase()==="authorization");_ah=_p?String(_p[1]||""):""}'
    'else if(r.headers&&typeof r.headers=="object")_ah=String(r.headers.Authorization||r.headers.authorization||"")}catch{}'
    'if(!/^Bearer\\s+eyJ[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+/.test(String(_ah).trim())){'
    'return Promise.resolve(new Response(JSON.stringify({code:"42501",message:"Sesión autenticada en la nube requerida",details:null,hint:null}),{status:401,statusText:"Unauthorized",headers:{"Content-Type":"application/json"}}))}}}'
)
code = replace_exact(code, old_z, new_z, "z$ global unauthenticated RLS guard")

# 2. Wrap unprotected JSON.parse(mt) for bistro_settings in App.tsx state init
old_set_init = (
    '[f,y]=S.useState(()=>{const Ve=typeof localStorage<"u"?localStorage.getItem("bistro_usd_rate"):null,'
    'mt=typeof localStorage<"u"?localStorage.getItem("bistro_settings"):null;'
    'let $e=mt?JSON.parse(mt):VV;'
    'return Ve&&$e?.exchangeRate?$e.exchangeRate.usdRateCUP=parseFloat(Ve)||$e.exchangeRate.usdRateCUP:'
    '!Ve&&(!$e?.exchangeRate?.usdRateCUP||$e.exchangeRate.usdRateCUP===350)&&($e.exchangeRate=$e.exchangeRate||{},$e.exchangeRate.usdRateCUP=970),$e})'
)
new_set_init = (
    '[f,y]=S.useState(()=>{try{const Ve=typeof localStorage<"u"?localStorage.getItem("bistro_usd_rate"):null,'
    'mt=typeof localStorage<"u"?localStorage.getItem("bistro_settings"):null;'
    'let $e=mt&&mt!=="undefined"&&mt!=="null"?JSON.parse(mt):VV;if(!$e||typeof $e!=="object")$e=VV;'
    'return Ve&&$e?.exchangeRate?$e.exchangeRate.usdRateCUP=parseFloat(Ve)||$e.exchangeRate.usdRateCUP:'
    '!Ve&&(!$e?.exchangeRate?.usdRateCUP||$e.exchangeRate.usdRateCUP===350)&&($e.exchangeRate=$e.exchangeRate||{},$e.exchangeRate.usdRateCUP=970),$e}catch{return VV}})'
)
code = replace_exact(code, old_set_init, new_set_init, "App.tsx safe bistro_settings JSON.parse")

# 3. Downgrade pc.getMemberForUser catch error for auth/offline errors
old_gm = 'catch(n){return console.error("[SupabaseCompany] getMemberForUser exception:",n),null}'
new_gm = 'catch(n){return console.warn("[SupabaseCompany] getMemberForUser notice:",n?.message||n),null}'
code = replace_exact(code, old_gm, new_gm, "pc.getMemberForUser warn downgrade")

with open(JS_PATH, "w", encoding="utf-8") as f:
    f.write(code)

print(f"DONE! Bundle updated: {orig_len} -> {len(code)} bytes ({len(code) - orig_len:+d})")
