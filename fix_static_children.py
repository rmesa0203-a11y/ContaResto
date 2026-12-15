#!/usr/bin/env python3
import os

def main():
    target_file = "assets/index-DCC2oYkl.js"
    with open(target_file, "r", encoding="utf-8") as f:
        code = f.read()

    print(f"Original file length: {len(code)}")

    # -------------------------------------------------------------------------
    # 1. Violation 1: InventoryView action buttons div
    # -------------------------------------------------------------------------
    old_snippet_0 = 'children:N?[a.jsxDEV("button",{type:"button",onClick:()=>{nt($),ft(1),Ue("in_purchase")},className:"p-1.5 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 text-emerald-600 rounded-lg transition",title:"Ajuste rápido de existencias (Entrada / Merma)",children:a.jsxDEV(os,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2370,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2360,columnNumber:27},void 0),a.jsxDEV("button",{type:"button",onClick:()=>ba($),className:"p-1.5 hover:bg-blue-50 dark:hover:bg-blue-950/50 text-blue-600 rounded-lg transition",title:"Editar artículo",children:a.jsxDEV(dd,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2378,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2372,columnNumber:27},void 0),a.jsxDEV("button",{type:"button",onClick:()=>rr($.id,$.name),className:"p-1.5 hover:bg-rose-50 dark:hover:bg-rose-950/50 text-rose-600 rounded-lg transition",title:"Eliminar artículo",children:a.jsxDEV(Cn,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2386,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2380,columnNumber:27},void 0)]:[]},void 0,!0,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2359,columnNumber:25},void 0)'
    
    new_snippet_0 = 'children:N?[a.jsxDEV("button",{type:"button",onClick:()=>{nt($),ft(1),Ue("in_purchase")},className:"p-1.5 hover:bg-emerald-50 dark:hover:bg-emerald-950/50 text-emerald-600 rounded-lg transition",title:"Ajuste rápido de existencias (Entrada / Merma)",children:a.jsxDEV(os,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2370,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2360,columnNumber:27},void 0),a.jsxDEV("button",{type:"button",onClick:()=>ba($),className:"p-1.5 hover:bg-blue-50 dark:hover:bg-blue-950/50 text-blue-600 rounded-lg transition",title:"Editar artículo",children:a.jsxDEV(dd,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2378,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2372,columnNumber:27},void 0),a.jsxDEV("button",{type:"button",onClick:()=>rr($.id,$.name),className:"p-1.5 hover:bg-rose-50 dark:hover:bg-rose-950/50 text-rose-600 rounded-lg transition",title:"Eliminar artículo",children:a.jsxDEV(Cn,{className:"w-3.5 h-3.5"},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2386,columnNumber:29},void 0)},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2380,columnNumber:27},void 0)]:null},void 0,!1,{fileName:"/app/applet/src/components/InventoryView.tsx",lineNumber:2359,columnNumber:25},void 0)'

    assert old_snippet_0 in code, "old_snippet_0 not found"
    code = code.replace(old_snippet_0, new_snippet_0, 1)
    print("1. Violation 0 (InventoryView div) patched to dynamic !1")

    # -------------------------------------------------------------------------
    # 2. Violation 2: AdminSettingsView clear local button
    # -------------------------------------------------------------------------
    old_snippet_1 = 'a.jsxDEV("button",{type:"button",disabled:bistroIsClearingLocal,onClick:handleBistroClearLocal,className:"px-5 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold text-xs flex items-center gap-2 transition shadow-xs cursor-pointer disabled:opacity-50",children:bistroIsClearingLocal?a.jsxDEV(a.Fragment,{children:[a.jsxDEV(os,{className:"w-4 h-4 animate-spin"},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3543,columnNumber:19},void 0),a.jsxDEV("span",{children:"Limpiando..."},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3544,columnNumber:19},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3542,columnNumber:17},void 0):a.jsxDEV(a.Fragment,{children:[a.jsxDEV(qi,{className:"w-4 h-4"},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3547,columnNumber:19},void 0),a.jsxDEV("span",{children:"Confirmar Limpieza Local"},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3548,columnNumber:19},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3546,columnNumber:17},void 0)},void 0,!0,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3541,columnNumber:15},void 0)'

    new_snippet_1 = 'a.jsxDEV("button",{type:"button",disabled:bistroIsClearingLocal,onClick:handleBistroClearLocal,className:"px-5 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold text-xs flex items-center gap-2 transition shadow-xs cursor-pointer disabled:opacity-50",children:bistroIsClearingLocal?a.jsxDEV(a.Fragment,{children:[a.jsxDEV(os,{className:"w-4 h-4 animate-spin"},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3543,columnNumber:19},void 0),a.jsxDEV("span",{children:"Limpiando..."},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3544,columnNumber:19},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3542,columnNumber:17},void 0):a.jsxDEV(a.Fragment,{children:[a.jsxDEV(qi,{className:"w-4 h-4"},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3547,columnNumber:19},void 0),a.jsxDEV("span",{children:"Confirmar Limpieza Local"},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3548,columnNumber:19},void 0)]},void 0,!0,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3546,columnNumber:17},void 0)},void 0,!1,{fileName:"/app/applet/src/components/AdminSettingsView.tsx",lineNumber:3541,columnNumber:15},void 0)'

    assert old_snippet_1 in code, "old_snippet_1 not found"
    code = code.replace(old_snippet_1, new_snippet_1, 1)
    print("2. Violation 1 (AdminSettingsView button) patched to dynamic !1")

    # -------------------------------------------------------------------------
    # 3. Violation 3: IPVSheetView button span
    # -------------------------------------------------------------------------
    old_snippet_2 = 'a.jsxDEV("span",{children:hasOpenShiftForBranch?["Turno Abierto en Sucursal (No se puede imputar)"]:["Cerrar e Imputar IPV (",R,Ct.toLocaleString("es-ES"),")"]},void 0,!0,{fileName:"/app/applet/src/components/IpvSheetView.tsx",lineNumber:1930,columnNumber:17},void 0)'

    new_snippet_2 = 'a.jsxDEV("span",{children:hasOpenShiftForBranch?"Turno Abierto en Sucursal (No se puede imputar)":`Cerrar e Imputar IPV (${R}${Ct.toLocaleString("es-ES")})`},void 0,!1,{fileName:"/app/applet/src/components/IpvSheetView.tsx",lineNumber:1930,columnNumber:17},void 0)'

    assert old_snippet_2 in code, "old_snippet_2 not found"
    code = code.replace(old_snippet_2, new_snippet_2, 1)
    print("3. Violation 2 (IpvSheetView span) patched to string with dynamic !1")

    with open(target_file, "w", encoding="utf-8") as f:
        f.write(code)

    print("All fixes applied successfully!")

if __name__ == "__main__":
    main()
