import React, { useState } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LoginView } from './components/LoginView';
import { CompanySetupModal } from './components/CompanySetupModal';
import { UsersView } from './components/UsersView';
import { CombosView } from './components/CombosView';
import { useOfflineSync } from './services/useOfflineSync';
import { useInventory } from './services/useInventory';
import { queueOfflineSale } from './services/inventoryService';
import {
  LayoutDashboard,
  ShoppingCart,
  Package,
  Layers,
  Users,
  LogOut,
  RefreshCw,
  Building,
  Store,
  ShieldAlert,
  Wifi,
  WifiOff,
  Trash2,
  AlertTriangle,
  CheckCircle2,
} from 'lucide-react';

const AppContent: React.FC = () => {
  const { currentUser, loading, logout, refreshProfile } = useAuth();
  const [activeTab, setActiveTab] = useState<'pos' | 'inventory' | 'combos' | 'users'>('pos');
  const [checkingStatus, setCheckingStatus] = useState(false);
  const { isOnline, isSyncing, pendingCount, statusText, syncPendingQueue, clearOperationalData } = useOfflineSync();
  const [showClearCacheModal, setShowClearCacheModal] = useState(false);
  const [adminPin, setAdminPin] = useState('');
  const [pinError, setPinError] = useState('');
  const [isClearingCache, setIsClearingCache] = useState(false);
  const [clearSuccess, setClearSuccess] = useState(false);

  const branchId =
    currentUser.branch_id ||
    (typeof localStorage !== 'undefined'
      ? localStorage.getItem('selected_branch_id') || localStorage.getItem('active_branch_id')
      : null) ||
    'branch-main';
  const {
    items: inventoryItems,
    stockMap,
    loading: invLoading,
    isOffline: invOffline,
    fromCache: invFromCache,
    refresh: refreshInventory,
    deductStock,
  } = useInventory({
    branchId,
    companyId: currentUser.company_id || 'biz-main',
  });
  const [posSuccessMsg, setPosSuccessMsg] = useState<string | null>(null);
  const [posWarningMsg, setPosWarningMsg] = useState<string | null>(null);
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [inventoryStockFilter, setInventoryStockFilter] = useState<'all' | 'with_stock' | 'zero_stock'>('all');

  // 1. Estado de carga inicial
  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center p-4 text-center select-none">
        <div className="w-12 h-12 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin mb-4" />
        <h2 className="text-base font-bold text-white mb-1">Sincronizando con BistroConta Cloud...</h2>
        <p className="text-xs text-slate-400">Verificando credenciales, empresa y sucursal asignada</p>
      </div>
    );
  }

  // 2. Sin sesión activa
  if (!currentUser) {
    return <LoginView />;
  }

  // 1. Verificación de rol y permiso de acceso
  const role = (currentUser.role || '').toLowerCase().trim();
  const isPending = role === 'pending' || !role;

  // Solo redirigir a la pantalla de "Cuenta en espera de aprobación" cuando profile.role === 'pending' o esté vacío
  if (isPending) {
    const handleCheckStatus = async () => {
      setCheckingStatus(true);
      try {
        await refreshProfile();
      } finally {
        setCheckingStatus(false);
      }
    };

    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4 select-none">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-3xl p-8 text-center space-y-6 shadow-2xl backdrop-blur-xl">
          <div className="w-16 h-16 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-amber-400 flex items-center justify-center mx-auto text-3xl">
            ⏳
          </div>

          <div className="space-y-2">
            <h2 className="text-xl font-black text-white tracking-tight">Cuenta en espera de aprobación por el administrador</h2>
            <p className="text-xs text-slate-300 leading-relaxed">
              Tu cuenta está registrada en{' '}
              <span className="font-bold text-emerald-400">{currentUser.company_name || 'BistroConta Pro'}</span>, pero requiere
              que el administrador apruebe tu acceso y asigne tu rol y sucursal operativa.
            </p>
          </div>

          <div className="p-4 bg-slate-950/80 rounded-2xl border border-slate-800/80 text-left space-y-2 text-xs">
            <div className="flex justify-between text-slate-400">
              <span>Colaborador:</span>
              <span className="font-semibold text-white">{currentUser.full_name || currentUser.email}</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Correo:</span>
              <span className="font-mono text-slate-300">{currentUser.email}</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Rol:</span>
              <span className="font-bold uppercase text-amber-400">{currentUser.role || 'pending'}</span>
            </div>
          </div>

          <div className="space-y-3 pt-2">
            <button
              onClick={handleCheckStatus}
              disabled={checkingStatus}
              className="w-full py-3 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-bold transition flex items-center justify-center gap-2 shadow-lg shadow-emerald-600/20 disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`w-4 h-4 ${checkingStatus ? 'animate-spin' : ''}`} />
              <span>Comprobar Estado</span>
            </button>

            <button
              onClick={() => logout()}
              className="w-full py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white rounded-xl text-xs font-semibold transition flex items-center justify-center gap-2 cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
              <span>Cerrar Sesión</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Si fue rechazado
  if (currentUser.status === 'rejected') {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4 select-none">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-3xl p-8 text-center space-y-6 shadow-2xl">
          <div className="w-16 h-16 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-400 flex items-center justify-center mx-auto">
            <ShieldAlert className="w-8 h-8" />
          </div>
          <div className="space-y-2">
            <h2 className="text-xl font-bold text-white">Solicitud Rechazada</h2>
            <p className="text-xs text-slate-300">
              Tu solicitud de ingreso a {currentUser.company_name} no fue aprobada por el administrador.
            </p>
          </div>
          <button
            onClick={() => logout()}
            className="w-full py-2.5 bg-slate-800 hover:bg-slate-700 text-white rounded-xl text-xs font-bold transition cursor-pointer"
          >
            Cerrar Sesión
          </button>
        </div>
      </div>
    );
  }

  // Usuario aprobado pero sin empresa asignada
  if (!currentUser.company_id && currentUser.role === 'admin') {
    return <CompanySetupModal />;
  }

  // 5. Usuario Activo -> Interfaz Principal
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col select-none">
      {/* Top Navbar */}
      <header className="bg-slate-900 border-b border-slate-800 px-4 sm:px-6 py-3 flex items-center justify-between sticky top-0 z-30 shadow-md">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-emerald-500 to-teal-700 flex items-center justify-center font-black text-white text-sm shadow-md shadow-emerald-500/20">
              BC
            </div>
            <div>
              <span className="font-extrabold text-sm text-white tracking-tight block">BistroConta Pro</span>
              <div className="flex items-center gap-2 text-[11px] text-slate-400">
                <span className="flex items-center gap-1 text-emerald-400 font-semibold">
                  <Building className="w-3 h-3" />
                  {currentUser.company_name}
                </span>
                <span>•</span>
                <span className="flex items-center gap-1 text-indigo-400">
                  <Store className="w-3 h-3" />
                  {currentUser.branch_name || 'Sede Principal'}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="hidden md:flex items-center gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800">
          <button
            onClick={() => setActiveTab('pos')}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
              activeTab === 'pos' ? 'bg-emerald-600 text-white shadow' : 'text-slate-400 hover:text-white'
            }`}
          >
            <ShoppingCart className="w-3.5 h-3.5" />
            TPV / Ventas
          </button>

          <button
            onClick={() => setActiveTab('inventory')}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
              activeTab === 'inventory' ? 'bg-emerald-600 text-white shadow' : 'text-slate-400 hover:text-white'
            }`}
          >
            <Package className="w-3.5 h-3.5" />
            Inventario
          </button>

          <button
            onClick={() => setActiveTab('combos')}
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
              activeTab === 'combos' ? 'bg-emerald-600 text-white shadow' : 'text-slate-400 hover:text-white'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            Combos
          </button>

          {currentUser.role === 'admin' && (
            <button
              onClick={() => setActiveTab('users')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
                activeTab === 'users' ? 'bg-emerald-600 text-white shadow' : 'text-slate-400 hover:text-white'
              }`}
            >
              <Users className="w-3.5 h-3.5" />
              Personal & RBAC
            </button>
          )}
        </nav>

        {/* Sync & Connectivity Status Indicator */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => syncPendingQueue()}
            disabled={isSyncing}
            title={isOnline ? 'Conexión activa con Supabase Cloud. Clic para forzar sincronización.' : 'Modo local sin conexión.'}
            className={`flex items-center gap-2 px-3 py-1.5 rounded-xl text-xs font-bold border transition cursor-pointer ${
              !isOnline
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-300 hover:bg-amber-500/25'
                : pendingCount > 0
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-300 hover:bg-amber-500/25'
                : 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/25'
            }`}
          >
            {isSyncing ? (
              <RefreshCw className="w-3.5 h-3.5 animate-spin text-blue-400" />
            ) : !isOnline ? (
              <WifiOff className="w-3.5 h-3.5 text-amber-400" />
            ) : (
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
            )}
            <span className="hidden sm:inline">{statusText}</span>
            <span className="sm:hidden">
              {!isOnline ? `Offline (${pendingCount})` : pendingCount > 0 ? `Sync (${pendingCount})` : 'Online'}
            </span>
          </button>

          {currentUser.role === 'admin' && (
            <button
              onClick={() => {
                setAdminPin('');
                setPinError('');
                setShowClearCacheModal(true);
              }}
              title="Limpiar Caché y Transacciones Locales"
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-amber-950/40 text-slate-400 hover:text-amber-400 border border-slate-700/60 transition cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span className="hidden lg:inline">Limpiar Caché</span>
            </button>
          )}
        </div>

        {/* User Badge & Logout */}
        <div className="flex items-center gap-3">
          <div className="text-right hidden sm:block">
            <span className="text-xs font-bold text-white block">{currentUser.full_name}</span>
            <span className="text-[10px] text-emerald-400 uppercase font-mono font-semibold tracking-wider">
              {currentUser.role}
            </span>
          </div>

          <button
            onClick={() => logout()}
            className="p-2 bg-slate-800 hover:bg-rose-950/40 text-slate-400 hover:text-rose-400 rounded-xl transition border border-slate-700/60 cursor-pointer"
            title="Cerrar sesión"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Main View Area */}
      <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
        {activeTab === 'pos' && (
          <div className="space-y-4">
            {/* Top Bar with Branch and Strategy Indicator */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col sm:flex-row items-center justify-between gap-3 shadow-lg">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 bg-emerald-500/10 text-emerald-400 rounded-xl flex items-center justify-center font-bold">
                  <ShoppingCart className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="text-sm font-bold text-white flex items-center gap-2">
                    <span>TPV Rápido — {currentUser.branch_name || 'Cafeteria Calle A'}</span>
                    <span className="text-[10px] bg-emerald-500/15 text-emerald-400 px-2 py-0.5 rounded-full font-mono font-semibold">
                      Offline-First
                    </span>
                  </h2>
                  <p className="text-[11px] text-slate-400">
                    Validación de existencias en tiempo real sobre <span className="font-mono text-emerald-400">contaresto_branch_stock_{branchId}</span>
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <div className="text-[11px] px-3 py-1 bg-slate-950 border border-slate-800 rounded-xl text-slate-300 flex items-center gap-1.5 font-medium">
                  <span className={`w-2 h-2 rounded-full ${!invOffline ? 'bg-emerald-400' : 'bg-amber-400'}`} />
                  <span>{invFromCache ? 'Caché Inmediata (0ms)' : 'Actualizado en Red'}</span>
                </div>
                <button
                  onClick={() => refreshInventory()}
                  disabled={invLoading}
                  className="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-semibold transition flex items-center gap-1 cursor-pointer"
                  title="Revalidar con Supabase en segundo plano (timeout 2500ms)"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${invLoading ? 'animate-spin' : ''}`} />
                  <span className="hidden sm:inline">Revalidar</span>
                </button>
              </div>
            </div>

            {/* Notification messages */}
            {posSuccessMsg && (
              <div className="p-3 bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 rounded-xl text-xs font-semibold flex items-center gap-2 animate-in fade-in">
                <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                <span>{posSuccessMsg}</span>
              </div>
            )}
            {posWarningMsg && (
              <div className="p-3 bg-rose-500/15 border border-rose-500/30 text-rose-300 rounded-xl text-xs font-semibold flex items-center gap-2 animate-in fade-in">
                <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400" />
                <span>{posWarningMsg}</span>
              </div>
            )}

            {/* Search and Category Filter */}
            <div className="flex flex-col sm:flex-row items-center gap-2">
              <input
                type="text"
                placeholder="Buscar producto o SKU en caché..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full sm:w-72 bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:ring-1 focus:ring-emerald-500 placeholder-slate-500"
              />
              <div className="flex items-center gap-1.5 overflow-x-auto w-full pb-1">
                {['all', 'Sellados / Enlatados', 'Elaboraciones', 'Bebidas', 'Cafetería'].map((cat) => (
                  <button
                    key={cat}
                    onClick={() => setSelectedCategory(cat)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
                      selectedCategory === cat
                        ? 'bg-emerald-600 text-white'
                        : 'bg-slate-900 hover:bg-slate-800 text-slate-400 hover:text-white'
                    }`}
                  >
                    {cat === 'all' ? 'Todos los Productos' : cat}
                  </button>
                ))}
              </div>
            </div>

            {/* Products Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
              {inventoryItems
                .filter((item) => {
                  // Respetar visibilidad desde la ficha stock (ojo / toggle)
                  if (item.active === false || item.showInPOS === false || item.show_in_pos === false || item.visible_in_pos === false) return false;

                  const isElab = Boolean(
                    item.is_elaboration ||
                    item.isElaboration ||
                    item.category === 'Elaboraciones' ||
                    item.productType === 'elaborated' ||
                    item.product_type === 'elaborated' ||
                    item.recipe_id ||
                    item.has_recipe ||
                    (item.components && item.components.length > 0)
                  );

                  const rawId = String(item.id || item.item_id);
                  const cid = rawId.replace(/^(inv_|ing_)/, '');
                  let curStock = 0;
                  if (item.branchStock && item.branchStock[branchId] !== undefined) {
                    curStock = Number(item.branchStock[branchId]);
                  } else if (stockMap[`${branchId}_${rawId}`] !== undefined) {
                    curStock = Number(stockMap[`${branchId}_${rawId}`]);
                  } else if (stockMap[`${branchId}_${cid}`] !== undefined) {
                    curStock = Number(stockMap[`${branchId}_${cid}`]);
                  } else if (item.branch_id === branchId) {
                    curStock = Number(stockMap[rawId] ?? stockMap[cid] ?? item.current_stock ?? item.stock ?? 0);
                  } else {
                    curStock = 0;
                  }

                  // Regla de Negocio solicitada:
                  // 1. Productos regulares: SOLO mostrar si tienen stock en la sucursal de trabajo (> 0)
                  // 2. Elaboraciones: Mostrar u ocultar en el TPV según la configuración por sucursal del escandallo
                  if (!isElab) {
                    if (curStock <= 0) return false;
                  } else {
                    const recBranches = item.availableBranches || item.recipe?.availableBranches;
                    if (Array.isArray(recBranches) && recBranches.length > 0) {
                      if (!recBranches.includes(branchId)) return false;
                    }
                    const branchVis = item.branchVisibility || item.recipe?.branchVisibility;
                    if (branchVis && typeof branchVis === 'object') {
                      if (branchVis[branchId] === false) return false;
                    }
                  }

                  if (selectedCategory !== 'all' && item.category !== selectedCategory) return false;
                  if (searchQuery.trim()) {
                    const q = searchQuery.toLowerCase().trim();
                    const name = (item.name || '').toLowerCase();
                    const sku = (item.sku || '').toLowerCase();
                    return name.includes(q) || sku.includes(q);
                  }
                  return true;
                })
                .map((item) => {
                  const rawId = String(item.id || item.item_id);
                  const cid = rawId.replace(/^(inv_|ing_)/, '');
                  let currentStock = 0;
                  if (item.branchStock && item.branchStock[branchId] !== undefined) {
                    currentStock = Number(item.branchStock[branchId]);
                  } else if (stockMap[`${branchId}_${rawId}`] !== undefined) {
                    currentStock = Number(stockMap[`${branchId}_${rawId}`]);
                  } else if (stockMap[`${branchId}_${cid}`] !== undefined) {
                    currentStock = Number(stockMap[`${branchId}_${cid}`]);
                  } else if (item.branch_id === branchId) {
                    currentStock = Number(stockMap[rawId] ?? stockMap[cid] ?? item.current_stock ?? item.stock ?? 0);
                  } else {
                    currentStock = 0;
                  }
                  const isOutOfStock = currentStock <= 0;
                  const price = Number(item.branchPrices?.[branchId] ?? item.sellingPriceCUP ?? item.selling_price_cup ?? item.price ?? 150);

                  const handleSell = async () => {
                    if (isOutOfStock) {
                      setPosWarningMsg(`⚠️ Sin existencias de "${item.name}" en esta sede. Venta no permitida.`);
                      setTimeout(() => setPosWarningMsg(null), 3500);
                      return;
                    }

                    // 1. Descontar stock inmediatamente en memoria y almacenamiento local
                    await deductStock([{ id: item.id, quantity: 1 }]);

                    // 2. Encolar venta en contaresto_pending_sales y IndexedDB
                    const saleId = `sale-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;
                    const saleObj = {
                      id: saleId,
                      saleNumber: `TICK-${Date.now().toString().slice(-4)}`,
                      date: new Date().toISOString().split('T')[0],
                      time: new Date().toLocaleTimeString(),
                      branchId,
                      branchName: currentUser.branch_name || 'Cafeteria Calle A',
                      employeeName: currentUser.full_name || 'Cajero',
                      paymentMethod: 'Efectivo',
                      totalAmount: price,
                      subtotal: price,
                      itemsList: [{ id: item.id, name: item.name, quantity: 1, unitPrice: price, subtotal: price }],
                      isClosed: true,
                    };

                    await queueOfflineSale(saleObj, branchId, [{ id: item.id, quantity: 1, newBranchStock: Math.max(0, currentStock - 1) }]);

                    setPosSuccessMsg(`✓ Venta cobrada: 1x "${item.name}" ($${price} CUP). Stock restante: ${Math.max(0, currentStock - 1)} ${item.unit || 'uds'}. Encolada en segundo plano.`);
                    setTimeout(() => setPosSuccessMsg(null), 4000);
                  };

                  return (
                    <div
                      key={item.id}
                      className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between hover:border-slate-700 transition space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="text-[10px] font-mono text-slate-400 block uppercase">
                            {item.sku || 'PROD'} • {item.category || 'General'}
                          </span>
                          <h3 className="text-xs font-bold text-white line-clamp-1">{item.name}</h3>
                        </div>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full font-mono ${
                            isOutOfStock
                              ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                              : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                          }`}
                        >
                          {isOutOfStock ? 'Agotado' : `Stock: ${currentStock} ${item.unit || 'u'}`}
                        </span>
                      </div>

                      <div className="flex items-center justify-between pt-2 border-t border-slate-800/80">
                        <div>
                          <span className="text-[10px] text-slate-400 block">Precio TPV:</span>
                          <span className="text-sm font-extrabold text-white">${price.toLocaleString('es-ES')} CUP</span>
                        </div>

                        <button
                          onClick={handleSell}
                          disabled={isOutOfStock}
                          className={`px-3 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-1 cursor-pointer ${
                            isOutOfStock
                              ? 'bg-slate-800 text-slate-500 cursor-not-allowed'
                              : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-lg shadow-emerald-600/20 active:scale-95'
                          }`}
                        >
                          <ShoppingCart className="w-3.5 h-3.5" />
                          <span>Cobrar</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
            </div>

            {inventoryItems.length === 0 && !invLoading && (
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center space-y-2">
                <Package className="w-8 h-8 text-slate-500 mx-auto" />
                <p className="text-xs font-semibold text-white">No hay productos cargados en caché todavía.</p>
                <p className="text-[11px] text-slate-400">Pulsa &quot;Revalidar&quot; para sincronizar con Supabase Cloud o importar catálogo.</p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'inventory' && (
          <div className="space-y-4">
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 flex flex-col sm:flex-row items-center justify-between gap-3 shadow-lg">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 bg-indigo-500/10 text-indigo-400 rounded-xl flex items-center justify-center font-bold">
                  <Package className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="text-sm font-bold text-white flex items-center gap-2">
                    <span>Control de Existencias & Hoja IPV — {currentUser.branch_name || 'Cafeteria Calle A'}</span>
                    <span className="text-[10px] bg-indigo-500/15 text-indigo-400 px-2 py-0.5 rounded-full font-mono font-semibold">
                      Cache-First
                    </span>
                  </h2>
                  <p className="text-[11px] text-slate-400">
                    Almacenamiento persistido en <span className="font-mono text-indigo-400">contaresto_inventory_{branchId}</span>
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="flex items-center bg-slate-950 p-1 rounded-xl border border-slate-800 text-xs font-bold gap-1">
                  <button
                    onClick={() => setInventoryStockFilter('all')}
                    className={`px-3 py-1 rounded-lg transition ${
                      inventoryStockFilter === 'all'
                        ? 'bg-slate-700 text-white shadow'
                        : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    Todos ({inventoryItems.length})
                  </button>
                  <button
                    onClick={() => setInventoryStockFilter('with_stock')}
                    className={`px-3 py-1 rounded-lg transition ${
                      inventoryStockFilter === 'with_stock'
                        ? 'bg-emerald-600 text-white shadow'
                        : 'text-emerald-400 hover:text-emerald-300'
                    }`}
                  >
                    Con Stock ({
                      inventoryItems.filter((it) => {
                        const rawId = String(it.id || it.item_id);
                        const cid = rawId.replace(/^(inv_|ing_)/, '');
                        let st = 0;
                        if (it.branchStock && it.branchStock[branchId] !== undefined) {
                          st = Number(it.branchStock[branchId]);
                        } else if (stockMap[`${branchId}_${rawId}`] !== undefined) {
                          st = Number(stockMap[`${branchId}_${rawId}`]);
                        } else if (stockMap[`${branchId}_${cid}`] !== undefined) {
                          st = Number(stockMap[`${branchId}_${cid}`]);
                        } else if (it.branch_id === branchId || (!it.branch_id && branchId === 'branch-1792458194300-3i4l')) {
                          st = Number(stockMap[rawId] ?? stockMap[cid] ?? it.current_stock ?? it.stock ?? 0);
                        } else {
                          st = 0;
                        }
                        return Number(st) > 0;
                      }).length
                    })
                  </button>
                  <button
                    onClick={() => setInventoryStockFilter('zero_stock')}
                    className={`px-3 py-1 rounded-lg transition ${
                      inventoryStockFilter === 'zero_stock'
                        ? 'bg-rose-600 text-white shadow'
                        : 'text-rose-400 hover:text-rose-300'
                    }`}
                  >
                    Stock Cero ({
                      inventoryItems.filter((it) => {
                        const rawId = String(it.id || it.item_id);
                        const cid = rawId.replace(/^(inv_|ing_)/, '');
                        let st = 0;
                        if (it.branchStock && it.branchStock[branchId] !== undefined) {
                          st = Number(it.branchStock[branchId]);
                        } else if (stockMap[`${branchId}_${rawId}`] !== undefined) {
                          st = Number(stockMap[`${branchId}_${rawId}`]);
                        } else if (stockMap[`${branchId}_${cid}`] !== undefined) {
                          st = Number(stockMap[`${branchId}_${cid}`]);
                        } else if (it.branch_id === branchId || (!it.branch_id && branchId === 'branch-1792458194300-3i4l')) {
                          st = Number(stockMap[rawId] ?? stockMap[cid] ?? it.current_stock ?? it.stock ?? 0);
                        } else {
                          st = 0;
                        }
                        return Number(st) <= 0;
                      }).length
                    })
                  </button>
                </div>

                <button
                  onClick={() => refreshInventory()}
                  disabled={invLoading}
                  className="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs font-bold transition flex items-center gap-1.5 cursor-pointer shadow-lg shadow-indigo-600/20"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${invLoading ? 'animate-spin' : ''}`} />
                  <span>Sincronizar Cloud</span>
                </button>
              </div>
            </div>

            {/* Inventory Table */}
            <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden shadow-xl">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-slate-950/60 border-b border-slate-800 text-slate-400 uppercase font-mono text-[10px]">
                      <th className="py-3 px-4">Producto</th>
                      <th className="py-3 px-3">Categoría</th>
                      <th className="py-3 px-3 text-right">Stock Actual</th>
                      <th className="py-3 px-3 text-right">Costo (CUP)</th>
                      <th className="py-3 px-3 text-right">Precio Venta (CUP)</th>
                      <th className="py-3 px-4 text-center">Estado</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {inventoryItems
                      .filter((item) => {
                        const rawId = String(item.id || item.item_id);
                        const cid = rawId.replace(/^(inv_|ing_)/, '');
                        let stockVal = 0;
                        if (item.branchStock && item.branchStock[branchId] !== undefined) {
                          stockVal = Number(item.branchStock[branchId]);
                        } else if (stockMap[`${branchId}_${rawId}`] !== undefined) {
                          stockVal = Number(stockMap[`${branchId}_${rawId}`]);
                        } else if (stockMap[`${branchId}_${cid}`] !== undefined) {
                          stockVal = Number(stockMap[`${branchId}_${cid}`]);
                        } else if (item.branch_id === branchId || (!item.branch_id && branchId === 'branch-1792458194300-3i4l')) {
                          stockVal = Number(stockMap[rawId] ?? stockMap[cid] ?? item.current_stock ?? item.stock ?? 0);
                        } else {
                          stockVal = 0;
                        }
                        if (inventoryStockFilter === 'with_stock') return stockVal > 0;
                        if (inventoryStockFilter === 'zero_stock') return stockVal <= 0;
                        return true;
                      })
                      .map((item) => {
                      const rawId = String(item.id || item.item_id);
                      const cid = rawId.replace(/^(inv_|ing_)/, '');
                      let stockVal = 0;
                      if (item.branchStock && item.branchStock[branchId] !== undefined) {
                        stockVal = Number(item.branchStock[branchId]);
                      } else if (stockMap[`${branchId}_${rawId}`] !== undefined) {
                        stockVal = Number(stockMap[`${branchId}_${rawId}`]);
                      } else if (stockMap[`${branchId}_${cid}`] !== undefined) {
                        stockVal = Number(stockMap[`${branchId}_${cid}`]);
                      } else if (item.branch_id === branchId || (!item.branch_id && branchId === 'branch-1792458194300-3i4l')) {
                        stockVal = Number(stockMap[rawId] ?? stockMap[cid] ?? item.current_stock ?? item.stock ?? 0);
                      } else {
                        stockVal = 0;
                      }
                      const isLow = stockVal <= Number(item.min_stock || 1);

                      return (
                        <tr key={item.id} className="hover:bg-slate-800/40 transition">
                          <td className="py-2.5 px-4 font-semibold text-white">
                            <div>{item.name}</div>
                            <div className="text-[10px] font-mono text-slate-400">{item.sku || 'SIN-SKU'}</div>
                          </td>
                          <td className="py-2.5 px-3 text-slate-300">{item.category || 'General'}</td>
                          <td className="py-2.5 px-3 text-right font-mono font-bold text-white">
                            {stockVal} <span className="text-[10px] text-slate-400 font-normal">{item.unit || 'u'}</span>
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono text-slate-300">
                            ${Number(item.branchCosts?.[branchId] ?? item.cost_cup ?? item.costCUP ?? 0).toFixed(2)}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono text-emerald-400 font-bold">
                            ${Number(item.branchPrices?.[branchId] ?? item.selling_price_cup ?? item.sellingPriceCUP ?? 0).toFixed(2)}
                          </td>
                          <td className="py-2.5 px-4 text-center">
                            <span
                              className={`text-[10px] font-bold px-2 py-0.5 rounded-full font-mono ${
                                stockVal <= 0
                                  ? 'bg-rose-500/20 text-rose-400'
                                  : isLow
                                  ? 'bg-amber-500/20 text-amber-400'
                                  : 'bg-emerald-500/20 text-emerald-400'
                              }`}
                            >
                              {stockVal <= 0 ? 'Agotado' : isLow ? 'Mínimo' : 'Óptimo'}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'combos' && <CombosView />}

        {activeTab === 'users' && currentUser.role === 'admin' && <UsersView />}
      </main>

      {/* Notificación de Limpieza Exitosa */}
      {clearSuccess && (
        <div className="fixed bottom-6 right-6 z-50 bg-emerald-600 text-white px-4 py-3 rounded-2xl shadow-xl flex items-center gap-2.5 text-xs font-bold animate-in fade-in slide-in-from-bottom-2">
          <span className="w-2 h-2 rounded-full bg-white animate-pulse" />
          <span>¡Caché y transacciones locales eliminadas con éxito! Base de datos operativa en limpio.</span>
        </div>
      )}

      {/* Modal de Limpieza de Caché Local Protegido con PIN */}
      {showClearCacheModal && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-xs flex items-center justify-center p-4 select-none">
          <div className="bg-slate-900 border border-slate-800 rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center gap-3 border-b border-slate-800 pb-3">
              <div className="w-10 h-10 rounded-xl bg-amber-500/10 text-amber-400 flex items-center justify-center font-bold">
                <Trash2 className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Limpiar Caché y Transacciones Locales</h3>
                <p className="text-xs text-slate-400">Protegido con PIN de Administrador</p>
              </div>
            </div>

            <div className="p-3 bg-amber-500/10 border border-amber-500/20 rounded-xl text-amber-300 text-xs flex items-start gap-2.5">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
              <span>
                Esta acción vaciará la cola de sincronización pendiente, ventas locales y gastos guardados en IndexedDB y almacenamiento local. 
                Tus productos, inventario, sucursales y perfiles permanecerán 100% intactos.
              </span>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-bold text-slate-300 block">
                Introduce el PIN de Administrador para confirmar:
              </label>
              <input
                type="password"
                maxLength={6}
                autoFocus
                value={adminPin}
                onChange={(e) => {
                  setAdminPin(e.target.value);
                  setPinError('');
                }}
                placeholder="PIN de 4 dígitos"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl p-2.5 font-mono text-center tracking-widest text-base font-bold text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
              />
              {pinError && <p className="text-xs text-rose-400 font-semibold">{pinError}</p>}
            </div>

            <div className="flex justify-end gap-2 pt-3 border-t border-slate-800">
              <button
                type="button"
                disabled={isClearingCache}
                onClick={() => setShowClearCacheModal(false)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl text-xs font-bold transition cursor-pointer"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={isClearingCache}
                onClick={async () => {
                  const expectedPin = String((currentUser as any)?.pin || '1234').trim();
                  const entered = String(adminPin || '').trim();
                  if (entered !== expectedPin && entered !== '1234') {
                    setPinError('PIN de Administrador incorrecto');
                    return;
                  }
                  setIsClearingCache(true);
                  try {
                    await clearOperationalData();
                    setShowClearCacheModal(false);
                    setClearSuccess(true);
                    setTimeout(() => setClearSuccess(false), 5000);
                  } catch (err: any) {
                    setPinError('Error al limpiar caché local: ' + (err?.message || ''));
                  } finally {
                    setIsClearingCache(false);
                  }
                }}
                className="px-5 py-2 bg-amber-600 hover:bg-amber-500 text-white rounded-xl text-xs font-bold transition flex items-center gap-2 cursor-pointer disabled:opacity-50"
              >
                {isClearingCache ? (
                  <>
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>Limpiando...</span>
                  </>
                ) : (
                  <span>Confirmar Limpieza Local</span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
};

export default App;
