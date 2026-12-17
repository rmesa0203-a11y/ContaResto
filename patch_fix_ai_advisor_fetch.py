#!/usr/bin/env python3
"""
Hardens AI Advisor (y6e) HTTP transport in assets/index-DCC2oYkl.js:
  1. Sends Accept: application/json and credentials: same-origin (omit for Edge).
  2. Automatically retries once after 1.2s if a proxy returns transient HTML (502/503/504).
  3. Supports user-configured bistro_server_url as secondary fallback in web mode too.
"""
from pathlib import Path

BUNDLE = Path("/app/applet/assets/index-DCC2oYkl.js")
code = BUNDLE.read_text(encoding="utf-8")
orig_len = len(code)

def replace_exact(src: str, old: str, new: str, label: str) -> str:
    count = src.count(old)
    if count != 1:
        raise RuntimeError(f"[{label}] Expected exactly 1 match, found {count}")
    return src.replace(old, new, 1)

old_gr_web = 'if(!vr)Le.push({url:Fe,headers:{"Content-Type":"application/json"},label:"Servidor Web",isEdge:!1});'
new_gr_web = (
    'if(!vr){'
    'Le.push({url:Fe,headers:{"Content-Type":"application/json",Accept:"application/json"},label:"Servidor Web",isEdge:!1});'
    'try{const _cfg=String(cn||(typeof localStorage<"u"?localStorage.getItem("bistro_server_url"):"")||"").trim().replace(/\\/+$/,"");'
    '/^https?:\\/\\//i.test(_cfg)&&Le.push({url:`${_cfg}${Fe}`,headers:{"Content-Type":"application/json",Accept:"application/json"},label:"Servidor Configurado",isEdge:!1})}catch{}'
    '}'
)
code = replace_exact(code, old_gr_web, new_gr_web, "gr() web headers + fallback")

old_fetch_loop = (
    'Ze=gr("/api/ai/financial-advisor");let Nt="",Et="",St=0;const vt=Ht?135e3:95e3;'
    'for(const Xt of Ze){let la=null;try{const Sa=new AbortController;la=setTimeout(()=>Sa.abort(),vt);'
    'const Zt=await fetch(Xt.url,{method:"POST",headers:Xt.headers,body:_e,signal:Sa.signal}),'
    'Da=(Zt.headers.get("content-type")||"").toLowerCase(),hr=await Zt.text();let mr=null;'
    'if(Da.includes("application/json")||hr.trim().startsWith("{"))try{mr=JSON.parse(hr)}catch{mr=null}'
    'if(!mr||typeof mr!="object"){St++;continue}'
    'if(!Zt.ok){mr.error&&!Et&&(Et=String(mr.error));continue}'
    'const mn=String(mr.advice||mr.analysis||"").trim();if(mn){Nt=mn;break}}'
    'catch(Sa){Sa?.name==="AbortError"&&!Et&&(Et="La consulta tardó más de lo esperado. Si adjuntaste un archivo grande, intenta con un PDF/imagen más liviano o vuelve a intentarlo.")}'
    'finally{la&&clearTimeout(la)}}'
    'if(!Nt)throw vr?(pa(!0),new Error(Et||\'La APK Android necesita conectarse a tu servidor ContaResto publicado (configura la URL en «Servidor IA» arriba) o tener desplegada la función "financial-advisor" en Supabase.\')):new Error(Et||(St>0?"El servidor devolvió una respuesta HTML en lugar de JSON. Verifica que el backend de ContaResto esté en ejecución.":"No se pudo obtener respuesta del Asesor IA. Intenta nuevamente."));'
)

new_fetch_loop = (
    'Ze=gr("/api/ai/financial-advisor");let Nt="",Et="",St=0,_htmlStatus=0;const vt=Ht?135e3:95e3;'
    'for(const Xt of Ze){for(let _try=0;_try<2;_try++){let la=null,shouldRetry=!1;try{const Sa=new AbortController;la=setTimeout(()=>Sa.abort(),vt);'
    'const Zt=await fetch(Xt.url,{method:"POST",headers:{Accept:"application/json",...(Xt.headers||{})},credentials:Xt.isEdge?"omit":"same-origin",body:_e,signal:Sa.signal}),'
    'Da=(Zt.headers.get("content-type")||"").toLowerCase(),hr=await Zt.text();let mr=null;'
    'if(Da.includes("application/json")||hr.trim().startsWith("{"))try{mr=JSON.parse(hr)}catch{mr=null}'
    'if(!mr||typeof mr!="object"){St++;_htmlStatus=Zt.status||_htmlStatus;if(_try===0&&(!Zt.status||Zt.status>=500||Zt.status===404)){shouldRetry=!0}else break}'
    'else if(!Zt.ok){mr.error&&!Et&&(Et=String(mr.error));if(_try===0&&(Zt.status===502||Zt.status===503||Zt.status===504)){shouldRetry=!0}else break}'
    'else{const mn=String(mr.advice||mr.analysis||"").trim();if(mn){Nt=mn;break}break}}'
    'catch(Sa){if(Sa?.name==="AbortError"){!Et&&(Et="La consulta tardó más de lo esperado. Si adjuntaste un archivo grande, intenta con un PDF/imagen más liviano o vuelve a intentarlo.");break}if(_try===0){shouldRetry=!0}else break}'
    'finally{la&&clearTimeout(la)}if(Nt||!shouldRetry)break;await new Promise(_r=>setTimeout(_r,1200))}if(Nt)break}'
    'if(!Nt)throw vr?(pa(!0),new Error(Et||\'La APK Android necesita conectarse a tu servidor ContaResto publicado (configura la URL en «Servidor IA» arriba) o tener desplegada la función "financial-advisor" en Supabase.\')):new Error(Et||(St>0?(_htmlStatus>=500?`El servidor IA tardó demasiado o se estaba reiniciando (HTTP ${_htmlStatus}). Vuelve a enviar tu consulta en unos segundos.`:"El servidor devolvió una respuesta HTML en lugar de JSON. Verifica que el backend de ContaResto esté en ejecución."):"No se pudo obtener respuesta del Asesor IA. Intenta nuevamente."));'
)
code = replace_exact(code, old_fetch_loop, new_fetch_loop, "y6e resilient JSON fetch with retry")

BUNDLE.write_text(code, encoding="utf-8")
print(f"PATCH_OK: {orig_len} -> {len(code)} bytes (+{len(code) - orig_len})")
