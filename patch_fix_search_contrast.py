import sys

CSS_PATH = "assets/index-mOFHgdPC.css"
JS_PATH = "assets/index-DCC2oYkl.js"

# ---------------------------------------------------------------------------
# 1. Patch assets/index-mOFHgdPC.css
# ---------------------------------------------------------------------------
with open(CSS_PATH, "r", encoding="utf-8") as f:
    css = f.read()

MARKER = "/* BISTRO_SEARCH_CONTRAST_FIX_V1 */"

contrast_css = """
/* BISTRO_SEARCH_CONTRAST_FIX_V1 */
/* Native select/option & autofill contrast in both light and dark themes */
html:not(.dark) select option,
html:not(.dark) select optgroup {
  background-color: #ffffff;
  color: #0f172a;
}
html.dark select option,
html.dark select optgroup {
  background-color: #0f172a;
  color: #f1f5f9;
}
html:not(.dark) input:-webkit-autofill,
html:not(.dark) textarea:-webkit-autofill,
html:not(.dark) select:-webkit-autofill {
  -webkit-text-fill-color: #0f172a !important;
  box-shadow: 0 0 0 1000px #ffffff inset !important;
  caret-color: #0f172a;
}
html.dark input:-webkit-autofill,
html.dark textarea:-webkit-autofill,
html.dark select:-webkit-autofill {
  -webkit-text-fill-color: #f1f5f9 !important;
  box-shadow: 0 0 0 1000px #0f172a inset !important;
  caret-color: #f1f5f9;
}

/* Search autocomplete dropdowns: guaranteed high-contrast surface + text in Light & Dark modes */
html:not(.dark) .bistro-search-dropdown,
html:not(.dark) [data-purchase-branch-dropdown="true"],
html:not(.dark) #pres-search-dropdown {
  background-color: #ffffff !important;
  color: #0f172a !important;
}
html:not(.dark) .bistro-search-dropdown button:not([class*="bg-amber-500"]):not([class*="bg-emerald-600"]):not([class*="bg-indigo-"]):not([class*="bg-slate-900"]):hover,
html:not(.dark) [data-purchase-branch-dropdown="true"] button[data-purchase-branch-option]:hover,
html:not(.dark) [data-purchase-branch-dropdown="true"] button[data-purchase-other-option]:hover {
  background-color: #f1f5f9 !important;
  color: #0f172a !important;
}
html.dark .bistro-search-dropdown,
html.dark [data-purchase-branch-dropdown="true"],
html.dark #pres-search-dropdown {
  background-color: #1e293b !important;
  color: #f1f5f9 !important;
  border-color: #334155 !important;
}
html.dark .bistro-search-dropdown button:not([class*="bg-amber-500"]):not([class*="bg-emerald-600"]):not([class*="bg-slate-700"]):not([class*="bg-indigo-950"]):not([class*="bg-emerald-950"]),
html.dark [data-purchase-branch-dropdown="true"] button[data-purchase-branch-option],
html.dark [data-purchase-branch-dropdown="true"] button[data-purchase-other-option] {
  background-color: transparent;
  color: #f1f5f9;
}
html.dark .bistro-search-dropdown button:not([class*="bg-amber-500"]):not([class*="bg-emerald-600"]):hover,
html.dark .bistro-search-dropdown button:not([class*="bg-amber-500"]):not([class*="bg-emerald-600"]):focus-visible,
html.dark [data-purchase-branch-dropdown="true"] button[data-purchase-branch-option]:hover,
html.dark [data-purchase-branch-dropdown="true"] button[data-purchase-branch-option]:focus-visible,
html.dark [data-purchase-branch-dropdown="true"] button[data-purchase-other-option]:hover,
html.dark [data-purchase-branch-dropdown="true"] button[data-purchase-other-option]:focus-visible {
  background-color: #334155 !important;
  color: #f8fafc !important;
}
html.dark .bistro-search-dropdown > div:hover {
  background-color: #334155;
}

/* Missing utility classes referenced in JSX bundle (prevents light-bg + dark-text white-on-white fallback) */
.bg-rose-50\\/90 { background-color: rgba(255, 241, 242, 0.9); }
html.dark .dark\\:bg-slate-700\\/70 { background-color: rgba(51, 65, 85, 0.7); }
html.dark .dark\\:bg-slate-900\\/70 { background-color: rgba(15, 23, 42, 0.7); }
html.dark .dark\\:bg-slate-950\\/70 { background-color: rgba(2, 6, 23, 0.7); }
html.dark .dark\\:bg-amber-900\\/70 { background-color: rgba(120, 53, 15, 0.7); }
html.dark .dark\\:bg-amber-950\\/25 { background-color: rgba(69, 26, 3, 0.25); }
html.dark .dark\\:bg-amber-950\\/35 { background-color: rgba(69, 26, 3, 0.35); }
html.dark .dark\\:bg-cyan-600 { background-color: #0891b2; }
html.dark .dark\\:bg-cyan-950\\/40 { background-color: rgba(8, 51, 68, 0.4); }
html.dark .dark\\:bg-emerald-950\\/35 { background-color: rgba(2, 44, 34, 0.35); }
html.dark .dark\\:bg-emerald-950\\/70 { background-color: rgba(2, 44, 34, 0.7); }
html.dark .dark\\:bg-fuchsia-900\\/50 { background-color: rgba(112, 26, 117, 0.5); }
html.dark .dark\\:bg-fuchsia-950\\/10 { background-color: rgba(74, 4, 78, 0.1); }
html.dark .dark\\:bg-indigo-600 { background-color: #4f46e5; }
html.dark .dark\\:bg-indigo-950\\/25 { background-color: rgba(30, 27, 75, 0.25); }
html.dark .dark\\:bg-indigo-950\\/70 { background-color: rgba(30, 27, 75, 0.7); }
html.dark .dark\\:bg-orange-900\\/50 { background-color: rgba(124, 45, 18, 0.5); }
html.dark .dark\\:bg-orange-900\\/60 { background-color: rgba(124, 45, 18, 0.6); }
html.dark .dark\\:bg-rose-700 { background-color: #be123c; }
html.dark .dark\\:bg-rose-900\\/70 { background-color: rgba(136, 19, 55, 0.7); }
html.dark .dark\\:bg-rose-950\\/25 { background-color: rgba(76, 5, 25, 0.25); }
html.dark .dark\\:bg-rose-950\\/70 { background-color: rgba(76, 5, 25, 0.7); }
html.dark .dark\\:bg-sky-900\\/50 { background-color: rgba(12, 74, 110, 0.5); }
html.dark .dark\\:bg-sky-900\\/60 { background-color: rgba(12, 74, 110, 0.6); }
html.dark .dark\\:bg-sky-950\\/25 { background-color: rgba(8, 47, 73, 0.25); }
html.dark .dark\\:bg-sky-950\\/35 { background-color: rgba(8, 47, 73, 0.35); }
html.dark .dark\\:bg-sky-950\\/50 { background-color: rgba(8, 47, 73, 0.5); }
html.dark .dark\\:bg-sky-950\\/60 { background-color: rgba(8, 47, 73, 0.6); }
html.dark .dark\\:bg-sky-950\\/70 { background-color: rgba(8, 47, 73, 0.7); }
html.dark .dark\\:bg-teal-950\\/60 { background-color: rgba(4, 47, 46, 0.6); }
html.dark .dark\\:bg-violet-900\\/60 { background-color: rgba(76, 29, 149, 0.6); }
html.dark .dark\\:bg-violet-950 { background-color: #2e1065; }
html.dark .dark\\:bg-violet-950\\/70 { background-color: rgba(46, 16, 101, 0.7); }
html.dark .dark\\:hover\\:bg-emerald-900\\/40:hover { background-color: rgba(6, 78, 59, 0.4); }
html.dark .dark\\:hover\\:bg-emerald-950\\/20:hover { background-color: rgba(2, 44, 34, 0.2); }
html.dark .dark\\:hover\\:bg-emerald-500:hover { background-color: #10b981; }
html.dark .dark\\:hover\\:bg-slate-700\\/70:hover { background-color: rgba(51, 65, 85, 0.7); }
html.dark .dark\\:hover\\:bg-slate-750:hover { background-color: #293548; }
html.dark .dark\\:hover\\:bg-amber-900\\/40:hover { background-color: rgba(120, 53, 15, 0.4); }
html.dark .dark\\:hover\\:bg-amber-900\\/50:hover { background-color: rgba(120, 53, 15, 0.5); }
html.dark .dark\\:hover\\:bg-indigo-500:hover { background-color: #6366f1; }
html.dark .dark\\:hover\\:bg-indigo-900\\/50:hover { background-color: rgba(49, 46, 129, 0.5); }
html.dark .dark\\:hover\\:bg-rose-900\\/50:hover { background-color: rgba(136, 19, 55, 0.5); }
html.dark .dark\\:hover\\:bg-rose-900\\/60:hover { background-color: rgba(136, 19, 55, 0.6); }
html.dark .dark\\:hover\\:bg-rose-900\\/70:hover { background-color: rgba(136, 19, 55, 0.7); }
html.dark .dark\\:hover\\:bg-rose-950\\/70:hover { background-color: rgba(76, 5, 25, 0.7); }
html.dark .dark\\:hover\\:bg-sky-900\\/70:hover { background-color: rgba(12, 74, 110, 0.7); }
html.dark .dark\\:divide-slate-700\\/60 > :not(:last-child) { border-color: rgba(51, 65, 85, 0.6); }
html.dark .dark\\:divide-slate-800\\/70 > :not(:last-child) { border-color: rgba(30, 41, 59, 0.7); }
html.dark .dark\\:text-amber-300\\/80 { color: rgba(252, 211, 77, 0.8); }
html.dark .dark\\:text-fuchsia-300 { color: #f0abfc; }
html.dark .dark\\:text-indigo-100 { color: #e0e7ff; }
html.dark .dark\\:text-indigo-300\\/80 { color: rgba(165, 180, 252, 0.8); }
html.dark .dark\\:text-orange-200 { color: #fed7aa; }
html.dark .dark\\:text-sky-200 { color: #bae6fd; }
html.dark .dark\\:text-teal-300 { color: #5eead4; }
html.dark .dark\\:text-teal-400 { color: #2dd4bf; }
html.dark .dark\\:text-violet-200 { color: #ddd6fe; }
html.dark .dark\\:text-violet-300 { color: #c4b5fd; }
html.dark .dark\\:hover\\:text-emerald-200:hover { color: #a7f3d0; }
html.dark .dark\\:hover\\:text-emerald-300:hover { color: #6ee7b7; }
html.dark .dark\\:hover\\:text-emerald-400:hover { color: #34d399; }
"""

if MARKER in css:
    css = css[:css.index(MARKER)] + contrast_css.lstrip("\n")
else:
    css = css + "\n" + contrast_css.lstrip("\n")

with open(CSS_PATH, "w", encoding="utf-8") as f:
    f.write(css)
print(f"OK [CSS]: wrote {len(contrast_css)} bytes of contrast rules to {CSS_PATH}")

# ---------------------------------------------------------------------------
# 2. Patch assets/index-DCC2oYkl.js search inputs & dropdown containers
# ---------------------------------------------------------------------------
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

# 2a. DynamicPurchaseModal search input & dropdown container
code = replace_exact(
    code,
    'placeholder:"Ej. Café Grano Huila, Vasos 8oz...",value:ht.name,onChange:Xe=>it(ht.id,"name",Xe.target.value),className:"w-full px-2.5 py-1.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-xs font-medium"',
    'placeholder:"Ej. Café Grano Huila, Vasos 8oz...",value:ht.name,onChange:Xe=>it(ht.id,"name",Xe.target.value),className:"w-full px-2.5 py-1.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-xs font-medium text-slate-900 dark:text-slate-100 placeholder:text-slate-400"',
    "DynamicPurchaseModal search input contrast"
)

code = replace_exact(
    code,
    '"data-purchase-branch-dropdown":"true",className:"max-h-52 overflow-y-auto space-y-1 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-600 rounded-lg p-1.5 shadow-lg z-20 text-[10px]"',
    '"data-purchase-branch-dropdown":"true",className:"bistro-search-dropdown max-h-52 overflow-y-auto space-y-1 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-600 rounded-lg p-1.5 shadow-lg z-20 text-[10px]"',
    "DynamicPurchaseModal dropdown container contrast"
)

# 2b. WasteView search input & dropdown container
code = replace_exact(
    code,
    'className:"w-full pl-8 pr-8 py-2 rounded-lg bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 font-medium focus:ring-2 focus:ring-rose-500/20 focus:border-rose-500"',
    'className:"w-full pl-8 pr-8 py-2 rounded-lg bg-slate-50 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 font-medium text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:ring-2 focus:ring-rose-500/20 focus:border-rose-500"',
    "WasteView search input contrast"
)

code = replace_exact(
    code,
    'className:"absolute z-30 top-full left-0 right-0 mt-1 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl shadow-2xl max-h-56 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-700/60"',
    'className:"bistro-search-dropdown absolute z-30 top-full left-0 right-0 mt-1 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-200 dark:border-slate-700 rounded-xl shadow-2xl max-h-56 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-700/60"',
    "WasteView dropdown container contrast"
)

# 2c. BranchesTransfersView search input & dropdown container
code = replace_exact(
    code,
    'className:"w-full bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-xs font-semibold focus:outline-hidden focus:ring-2 focus:ring-blue-500 pr-7"',
    'className:"w-full bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-xs font-semibold text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-hidden focus:ring-2 focus:ring-blue-500 pr-7"',
    "BranchesTransfersView search input contrast"
)

code = replace_exact(
    code,
    'className:"absolute z-30 top-full left-0 right-0 mt-1 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg shadow-xl max-h-48 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-700/50"',
    'className:"bistro-search-dropdown absolute z-30 top-full left-0 right-0 mt-1 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 border border-slate-200 dark:border-slate-700 rounded-lg shadow-xl max-h-48 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-700/50"',
    "BranchesTransfersView dropdown container contrast"
)

# 2d. Submayor / Kardex search dropdown container
code = replace_exact(
    code,
    'className:"absolute z-30 left-0 right-0 mt-1 max-h-72 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg divide-y divide-slate-100 dark:divide-slate-800"',
    'className:"bistro-search-dropdown absolute z-30 left-0 right-0 mt-1 max-h-72 overflow-y-auto rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-lg divide-y divide-slate-100 dark:divide-slate-800"',
    "Submayor/Kardex dropdown container contrast"
)

# 2e. Combos / Presentations search dropdown container
code = replace_exact(
    code,
    'id:"pres-search-dropdown",className:"bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl shadow-lg overflow-hidden"',
    'id:"pres-search-dropdown",className:"bistro-search-dropdown bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 border border-slate-200 dark:border-slate-700 rounded-xl shadow-lg overflow-hidden"',
    "Combos/Presentations dropdown container contrast"
)

# 2f. Explicit text contrast on remaining search inputs missing text-slate-*
code = replace_exact(
    code,
    'className:"w-full pl-9 pr-4 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-xs"',
    'className:"w-full pl-9 pr-4 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400"',
    "SuppliersView search input contrast"
)

code = replace_exact(
    code,
    'className:"w-full pl-9 pr-3 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl text-xs focus:ring-2 focus:ring-indigo-500 focus:outline-none"',
    'className:"w-full pl-9 pr-3 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:ring-2 focus:ring-indigo-500 focus:outline-none"',
    "NomenclatorsConfigView search input contrast"
)

code = replace_exact(
    code,
    'className:"w-full pl-9 pr-3 py-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-emerald-500"',
    'className:"w-full pl-9 pr-3 py-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl text-xs font-semibold text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500"',
    "PayrollView search input contrast"
)

old_ipv_in = 'className:"w-full pl-9 pr-3 py-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500"'
new_ipv_in = 'className:"w-full pl-9 pr-3 py-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl text-xs font-semibold text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-blue-500"'
cnt_ipv = code.count(old_ipv_in)
assert cnt_ipv == 2, f"Expected 2 occurrences of IpvSheetView search input, got {cnt_ipv}"
code = code.replace(old_ipv_in, new_ipv_in)
print(f"OK [IpvSheetView search inputs contrast]: replaced {cnt_ipv} occurrences")

with open(JS_PATH, "w", encoding="utf-8") as f:
    f.write(code)

print(f"DONE! JS bundle updated: {orig_len} -> {len(code)} bytes ({len(code) - orig_len:+d})")
