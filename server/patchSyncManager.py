import os
import subprocess

bundle_path = 'assets/index-DCC2oYkl.js'
with open(bundle_path, 'r', encoding='utf-8') as f:
    content = f.read()

start_key = 'if(d&&d.includes("Could not find the")&&d.includes("column"))'
end_key = 'finally{this.isProcessing=!1}'

s_idx = content.find(start_key)
e_idx = content.find(end_key)
if s_idx == -1 or e_idx == -1:
    print("Cannot find keys", s_idx, e_idx)
    exit(1)

original_chunk = content[s_idx:e_idx]
print("Found original chunk length:", len(original_chunk))

new_chunk = (
    'if(d&&d.includes("Could not find the")&&d.includes("column")){console.warn(`[SupabaseSyncManager] Descartando ítem corrupto con columnas inválidas (${o.table} ${o.recordId}): ${d}`),this.removerPrimerElementoDeCola(o.id);continue}'
    'const isNet=d&&(d.includes("Failed to fetch")||d.includes("network")||d.includes("NetworkError")||d.includes("fetch")||d.includes("abort")||d.includes("timeout")||d.includes("Load failed")||d.includes("offline"));'
    'if(isNet){console.warn(`[SupabaseSyncManager] Conexión no disponible temporalmente (${o.table} ${o.recordId}): ${d}. Pausando reintento.`);o.retryCount=(o.retryCount||0)+1;if(o.retryCount>4){console.warn(`[SupabaseSyncManager] Reintentos superados para ${o.table} ${o.recordId}. Retirando de cola FIFO.`);this.removerPrimerElementoDeCola(o.id)}else{this.guardarCola(t.slice(s))}break}'
    'else if((o.retryCount||0)>=4){console.warn(`[SupabaseSyncManager] Error persistente al sincronizar (${o.table} ${o.recordId}): ${d}. Descartando ítem tras reintentos.`);this.removerPrimerElementoDeCola(o.id);continue}'
    'else{console.warn(`[SupabaseSyncManager] Aviso al sincronizar (${o.table} ${o.recordId}): ${d}. Pausando envío.`);o.retryCount=(o.retryCount||0)+1;this.guardarCola(t.slice(s));break}}'
    '}catch(l){const em=(l&&(l.message||String(l)))||"";console.warn(`[SupabaseSyncManager] Conexión interrumpida al procesar ítem FIFO (${o?.table} ${o?.recordId}):`,em);break}}'
)

new_content = content[:s_idx] + new_chunk + content[e_idx:]
with open(bundle_path, 'w', encoding='utf-8') as f:
    f.write(new_content)

print("Updated bundle.")
