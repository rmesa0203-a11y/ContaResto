import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import {
  loadBranchInventory,
  getLocalBranchStockMapSync,
  deductLocalStock,
  queueOfflineSale,
  seedLocalInventoryIfEmpty,
} from './services/inventoryService';

// Initialize global bridge for ContaResto POS & Android APK offline persistence
if (typeof window !== 'undefined') {
  const localStore = {
    getLocalInventory: (branchId: string = 'branch-1792458194300-3i4l') => {
      try {
        const raw =
          localStorage.getItem(`contaresto_inventory_${branchId}`) ||
          localStorage.getItem('contaresto_inventory_branch-1792458194300-3i4l') ||
          localStorage.getItem('contaresto_catalog_items') ||
          localStorage.getItem(`bistro_local_catalog_${branchId}`) ||
          localStorage.getItem('bistro_inventory') ||
          localStorage.getItem('cache_inventory');
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed) && parsed.length > 0 && parsed.some(it => Number(it.current_stock ?? it.stock ?? 0) > 0)) {
            return parsed;
          }
        }
      } catch (e) {
        console.warn('[BistroLocalStore] Error reading local inventory:', e);
      }
      return seedLocalInventoryIfEmpty(branchId);
    },

    saveLocalInventory: (branchId: string = 'branch-main', items: any[]) => {
      try {
        if (!Array.isArray(items)) return;
        const serialized = JSON.stringify(items);
        localStorage.setItem(`contaresto_inventory_${branchId}`, serialized);
        localStorage.setItem(`bistro_local_catalog_${branchId}`, serialized);
        if (branchId === 'branch-1792458194300-3i4l') {
          localStorage.setItem('contaresto_catalog_items', serialized);
        }

        // Update fast stock map for this branch
        const stockMap: Record<string, number> = {};
        items.forEach(it => {
          const rawId = String(it.id || it.item_id || '');
          const cid = rawId.replace(/^(inv_|ing_)/, '');
          const isOwner = (it.branch_id === branchId) || (!it.branch_id && branchId === 'branch-1792458194300-3i4l');
          const stock = Number(it.branchStock?.[branchId] ?? (isOwner ? (it.current_stock ?? it.stock ?? 0) : 0));
          stockMap[rawId] = stock;
          stockMap[cid] = stock;
          stockMap[`${branchId}_${rawId}`] = stock;
          stockMap[`${branchId}_${cid}`] = stock;
        });
        localStorage.setItem(`contaresto_branch_stock_${branchId}`, JSON.stringify(stockMap));

        window.dispatchEvent(
          new CustomEvent('bistro_branch_stock_updated', { detail: stockMap })
        );
        window.dispatchEvent(
          new CustomEvent('bistro_catalog_updated', { detail: { branchId, count: items.length } })
        );
      } catch (e) {
        console.warn('[BistroLocalStore] Error saving local inventory:', e);
      }
    },

    getBranchStockMap: (branchId: string = 'branch-main') => {
      return getLocalBranchStockMapSync(branchId);
    },

    deductStock: (branchId: string, deductions: { id: string; quantity: number }[]) => {
      return deductLocalStock(branchId, deductions);
    },

    queueOfflineSale: (sale: any, branchId: string, deductions: any[] = []) => {
      return queueOfflineSale(sale, branchId, deductions);
    },

    loadBranchInventory: (branchId: string, companyId?: string) => {
      return loadBranchInventory(branchId, companyId);
    },

    getBranchSellingPrice: (item: any, branchId: string = 'branch-1792458194300-3i4l') => {
      if (!item) return 0;
      if (item.branchPrices && item.branchPrices[branchId] !== undefined) {
        const val = Number(item.branchPrices[branchId]);
        if (!isNaN(val) && val > 0) return val;
      }
      return Number(item.sellingPriceCUP ?? item.selling_price_cup ?? item.selling_price ?? item.price ?? 0);
    },

    getBranchCost: (item: any, branchId: string = 'branch-1792458194300-3i4l') => {
      if (!item) return 0;
      if (item.branchCosts && item.branchCosts[branchId] !== undefined) {
        const val = Number(item.branchCosts[branchId]);
        if (!isNaN(val) && val >= 0) return val;
      }
      return Number(item.cost_cup ?? item.costCUP ?? item.cost_per_unit ?? item.costPerUnit ?? 0);
    },
  };

  (window as any).__BISTRO_LOCAL_STORE__ = localStore;
  (window as any).__CONTA_INVENTORY_SERVICE__ = localStore;
}

const rootElement = document.getElementById('root');
if (rootElement) {
  // Hide initial loading splash if present
  const splash = document.getElementById('bistro-splash');
  if (splash) {
    splash.style.display = 'none';
  }

  ReactDOM.createRoot(rootElement).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>
  );
}
