/**
 * Local Offline Database Engine using IndexedDB (Native HTML5 IndexedDB API)
 * 
 * Provides 100% Offline-First persistent storage for ContaResto POS:
 * 1. local_profiles: stores authenticated user profiles for PIN/credential login without network.
 * 2. local_products: stores catalog, recipes, prices and categories.
 * 3. local_inventory: stores stock per branch (including 'Cafeteria Calle A' - 'branch-1792458194300-3i4l').
 * 4. local_sales: stores sales with local UUID, synced status, and detailed payload.
 * 5. sync_queue: stores queued transactions awaiting background synchronization with Supabase.
 */

import defaultSeedInventory from '../data/seedInventory.json';

export interface LocalProfile {
  id: string;
  email: string;
  full_name: string;
  name?: string;
  role: string;
  roleTitle?: string;
  pin?: string;
  company_id: string;
  branch_id: string | null;
  branch_name?: string;
  businessName?: string;
  status: string;
  avatarColor?: string;
  updated_at: string;
}

export interface LocalProduct {
  id: string;
  name: string;
  category: string;
  price: number;
  cost?: number;
  sku?: string;
  barcode?: string;
  unit?: string;
  current_stock?: number;
  min_stock?: number;
  branch_id?: string;
  active?: boolean;
  raw_data?: any;
  updated_at: string;
}

export interface LocalInventoryItem {
  id: string;
  item_id?: string;
  sku?: string;
  name: string;
  category?: string;
  branch_id: string;
  current_stock: number;
  min_stock?: number;
  ideal_stock?: number;
  cost_per_unit?: number;
  unit?: string;
  updated_at: string;
}

export interface LocalSale {
  id: string;
  saleNumber: string;
  date: string;
  time: string;
  branch_id: string;
  synced: boolean;
  total_amount: number;
  payment_method: string;
  payload: any;
  created_at: string;
  updated_at: string;
}

export interface LocalSyncQueueItem {
  id: string;
  table: string;
  action: 'insert' | 'update' | 'upsert' | 'delete';
  recordId: string;
  payload: any;
  retry_count: number;
  created_at: string;
  last_error?: string;
}

const DB_NAME = 'ContaRestoOfflineDB';
const DB_VERSION = 1;

class OfflineDbService {
  private static instance: OfflineDbService;
  private dbPromise: Promise<IDBDatabase> | null = null;

  private constructor() {
    this.getDb();
  }

  public static getInstance(): OfflineDbService {
    if (!OfflineDbService.instance) {
      OfflineDbService.instance = new OfflineDbService();
    }
    return OfflineDbService.instance;
  }

  public getDb(): Promise<IDBDatabase> {
    if (this.dbPromise) return this.dbPromise;

    this.dbPromise = new Promise((resolve, reject) => {
      if (typeof window === 'undefined' || !window.indexedDB) {
        reject(new Error('IndexedDB no está disponible en este entorno.'));
        return;
      }

      const request = window.indexedDB.open(DB_NAME, DB_VERSION);

      request.onupgradeneeded = (event: IDBVersionChangeEvent) => {
        const db = (event.target as IDBOpenDBRequest).result;

        // 1. local_profiles
        if (!db.objectStoreNames.contains('local_profiles')) {
          const profileStore = db.createObjectStore('local_profiles', { keyPath: 'id' });
          profileStore.createIndex('email', 'email', { unique: false });
          profileStore.createIndex('pin', 'pin', { unique: false });
          profileStore.createIndex('role', 'role', { unique: false });
        }

        // 2. local_products
        if (!db.objectStoreNames.contains('local_products')) {
          const productStore = db.createObjectStore('local_products', { keyPath: 'id' });
          productStore.createIndex('category', 'category', { unique: false });
          productStore.createIndex('barcode', 'barcode', { unique: false });
        }

        // 3. local_inventory
        if (!db.objectStoreNames.contains('local_inventory')) {
          const inventoryStore = db.createObjectStore('local_inventory', { keyPath: 'id' });
          inventoryStore.createIndex('branch_id', 'branch_id', { unique: false });
        }

        // 4. local_sales
        if (!db.objectStoreNames.contains('local_sales')) {
          const salesStore = db.createObjectStore('local_sales', { keyPath: 'id' });
          salesStore.createIndex('synced', 'synced', { unique: false });
          salesStore.createIndex('branch_id', 'branch_id', { unique: false });
          salesStore.createIndex('created_at', 'created_at', { unique: false });
        }

        // 5. sync_queue
        if (!db.objectStoreNames.contains('sync_queue')) {
          const queueStore = db.createObjectStore('sync_queue', { keyPath: 'id' });
          queueStore.createIndex('created_at', 'created_at', { unique: false });
          queueStore.createIndex('table', 'table', { unique: false });
        }
      };

      request.onsuccess = () => {
        resolve(request.result);
      };

      request.onerror = () => {
        console.error('[OfflineDB] Error al abrir base de datos IndexedDB:', request.error);
        reject(request.error);
      };
    });

    return this.dbPromise;
  }

  // =========================================================================
  // Generic IndexedDB Helpers
  // =========================================================================

  private async performTx<T>(
    storeName: string,
    mode: IDBTransactionMode,
    operation: (store: IDBObjectStore) => IDBRequest | void
  ): Promise<T> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(storeName, mode);
      const store = tx.objectStore(storeName);
      let req: IDBRequest | void;

      try {
        req = operation(store);
      } catch (err) {
        reject(err);
        return;
      }

      tx.oncomplete = () => {
        if (req && 'result' in req) {
          resolve(req.result as T);
        } else {
          resolve(undefined as unknown as T);
        }
      };

      tx.onerror = () => {
        reject(tx.error);
      };

      tx.onabort = () => {
        reject(new Error(`Transacción abortada en ${storeName}`));
      };
    });
  }

  // =========================================================================
  // 1. local_profiles
  // =========================================================================

  public async saveProfile(profile: LocalProfile): Promise<void> {
    await this.performTx('local_profiles', 'readwrite', (store) => {
      store.put({
        ...profile,
        updated_at: new Date().toISOString(),
      });
    });

    // Mirror to localStorage for dual-layer redundancy
    if (typeof localStorage !== 'undefined') {
      try {
        const storedStr = localStorage.getItem('bistro_users_list');
        const list = storedStr ? JSON.parse(storedStr) : [];
        const normEmail = (profile.email || '').toLowerCase().trim();
        const idx = list.findIndex(
          (u: any) => u.id === profile.id || (normEmail && (u.email || '').toLowerCase().trim() === normEmail)
        );
        if (idx >= 0) list[idx] = { ...list[idx], ...profile };
        else list.push(profile);
        localStorage.setItem('bistro_users_list', JSON.stringify(list));
      } catch {}
    }
  }

  public async getProfileById(id: string): Promise<LocalProfile | null> {
    return this.performTx<LocalProfile | null>('local_profiles', 'readonly', (store) => {
      return store.get(id);
    });
  }

  public async getProfileByEmail(email: string): Promise<LocalProfile | null> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_profiles', 'readonly');
      const store = tx.objectStore('local_profiles');
      const index = store.index('email');
      const req = index.get(email.trim().toLowerCase());

      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => reject(req.error);
    });
  }

  public async getProfileByPin(pin: string): Promise<LocalProfile | null> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_profiles', 'readonly');
      const store = tx.objectStore('local_profiles');
      const index = store.index('pin');
      const req = index.get(pin.trim());

      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => reject(req.error);
    });
  }

  public async getAllProfiles(): Promise<LocalProfile[]> {
    return this.performTx<LocalProfile[]>('local_profiles', 'readonly', (store) => {
      return store.getAll();
    });
  }

  // =========================================================================
  // 2. local_products
  // =========================================================================

  public async saveProducts(products: LocalProduct[]): Promise<void> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_products', 'readwrite');
      const store = tx.objectStore('local_products');
      products.forEach((p) => {
        store.put({
          ...p,
          updated_at: new Date().toISOString(),
        });
      });
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  public async getAllProducts(): Promise<LocalProduct[]> {
    return this.performTx<LocalProduct[]>('local_products', 'readonly', (store) => {
      return store.getAll();
    });
  }

  // =========================================================================
  // 3. local_inventory
  // =========================================================================

  public async saveInventoryItems(items: LocalInventoryItem[]): Promise<void> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_inventory', 'readwrite');
      const store = tx.objectStore('local_inventory');
      items.forEach((item) => {
        store.put({
          ...item,
          updated_at: new Date().toISOString(),
        });
      });
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  public async getInventoryByBranch(branchId: string): Promise<LocalInventoryItem[]> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_inventory', 'readonly');
      const store = tx.objectStore('local_inventory');
      const index = store.index('branch_id');
      const req = index.getAll(branchId);
      req.onsuccess = () => {
        const res = req.result || [];
        if (res.length > 0) {
          resolve(res);
        } else {
          const seeded: LocalInventoryItem[] = (defaultSeedInventory as any[]).map((it) => ({
            id: it.id,
            item_id: it.id,
            name: it.name,
            category: it.category || 'General',
            branch_id: branchId,
            current_stock: Number(it.branchStock?.[branchId] ?? it.current_stock ?? 0),
            min_stock: Number(it.min_stock || 1),
            cost_per_unit: Number(it.cost_cup || 0),
            unit: it.unit || 'uds',
            updated_at: new Date().toISOString(),
          }));
          this.saveInventoryItems(seeded).catch(() => {});
          resolve(seeded);
        }
      };
      req.onerror = () => reject(req.error);
    });
  }

  /**
   * Immediately deduct stock locally in IndexedDB to prevent overselling
   */
  public async deductStockLocally(
    branchId: string,
    deductions: { itemId: string; quantity: number; newStock?: number }[]
  ): Promise<void> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_inventory', 'readwrite');
      const store = tx.objectStore('local_inventory');

      deductions.forEach(({ itemId, quantity, newStock }) => {
        // Try getting by exact ID
        const getReq = store.get(itemId);
        getReq.onsuccess = () => {
          if (getReq.result) {
            const current = getReq.result as LocalInventoryItem;
            if (newStock !== undefined && !isNaN(Number(newStock))) {
              current.current_stock = Math.max(0, Number(newStock));
            } else {
              const curNum = Number(current.current_stock) || 0;
              const qtyNum = Number(quantity) || 0;
              current.current_stock = Math.max(0, +(curNum - qtyNum).toFixed(4));
            }
            current.updated_at = new Date().toISOString();
            store.put(current);
          }
        };
      });

      tx.oncomplete = () => {
        resolve();
      };
      tx.onerror = () => reject(tx.error);
    });
  }

  // =========================================================================
  // 4. local_sales
  // =========================================================================

  public async saveSale(sale: LocalSale): Promise<void> {
    await this.performTx('local_sales', 'readwrite', (store) => {
      store.put({
        ...sale,
        created_at: sale.created_at || new Date().toISOString(),
        updated_at: new Date().toISOString(),
      });
    });

    // Also update localStorage cache for legacy views
    if (typeof localStorage !== 'undefined') {
      try {
        const storedStr = localStorage.getItem('bistro_detailed_sales');
        const list = storedStr ? JSON.parse(storedStr) : [];
        list.unshift(sale.payload || sale);
        localStorage.setItem('bistro_detailed_sales', JSON.stringify(list));
        localStorage.setItem('cache_sales', JSON.stringify(list));
      } catch {}
    }
  }

  public async markSaleSynced(saleId: string): Promise<void> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_sales', 'readwrite');
      const store = tx.objectStore('local_sales');
      const getReq = store.get(saleId);
      getReq.onsuccess = () => {
        if (getReq.result) {
          const item = getReq.result as LocalSale;
          item.synced = true;
          item.updated_at = new Date().toISOString();
          store.put(item);
        }
      };
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  public async getUnsyncedSales(): Promise<LocalSale[]> {
    const db = await this.getDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('local_sales', 'readonly');
      const store = tx.objectStore('local_sales');
      const index = store.index('synced');
      const req = index.getAll(IDBKeyRange.only(false));
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => {
        // Fallback: getAll and filter
        const allReq = store.getAll();
        allReq.onsuccess = () => {
          const list = (allReq.result || []) as LocalSale[];
          resolve(list.filter((s) => !s.synced));
        };
        allReq.onerror = () => reject(allReq.error);
      };
    });
  }

  // =========================================================================
  // 5. sync_queue
  // =========================================================================

  public async enqueueMutation(
    table: string,
    action: 'insert' | 'update' | 'upsert' | 'delete',
    recordId: string,
    payload: any
  ): Promise<string> {
    const id = `sync-${Date.now()}-${Math.random().toString(36).substring(2, 7)}`;
    const queueItem: LocalSyncQueueItem = {
      id,
      table,
      action,
      recordId,
      payload,
      retry_count: 0,
      created_at: new Date().toISOString(),
    };

    await this.performTx('sync_queue', 'readwrite', (store) => {
      store.put(queueItem);
    });

    // Also mirror to window event for status updates
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('bistro_sync_queue_updated', { detail: { id, table, action } }));
    }

    return id;
  }

  public async getQueue(): Promise<LocalSyncQueueItem[]> {
    return this.performTx<LocalSyncQueueItem[]>('sync_queue', 'readonly', (store) => {
      return store.getAll();
    });
  }

  public async removeFromQueue(id: string): Promise<void> {
    await this.performTx('sync_queue', 'readwrite', (store) => {
      store.delete(id);
    });
  }

  public async clearOperationalData(): Promise<void> {
    const db = await this.getDb();

    // 1. Clear IndexedDB operational stores: local_sales and sync_queue
    const storesToClear = ['local_sales', 'sync_queue'];
    for (const storeName of storesToClear) {
      if (db.objectStoreNames.contains(storeName)) {
        await new Promise<void>((resolve, reject) => {
          try {
            const tx = db.transaction(storeName, 'readwrite');
            const store = tx.objectStore(storeName);
            const req = store.clear();
            req.onsuccess = () => resolve();
            req.onerror = () => reject(req.error);
          } catch (e) {
            resolve();
          }
        });
      }
    }

    // 2. Clear operational LocalStorage caches (sales, expenses, closings, queue)
    if (typeof localStorage !== 'undefined') {
      const operationalKeys = [
        'bistro_sync_queue',
        'bistro_pending_sales',
        'bistro_detailed_sales',
        'cache_sales',
        'bistro_detailed_expenses',
        'bistro_expenses',
        'bistro_cash_closings',
        'bistro_shifts',
        'bistro_ipv_sheets',
        'bistro_waste_logs',
        'bistro_waste',
        'bistro_kitchen_orders',
        'bistro_orders'
      ];
      operationalKeys.forEach((key) => {
        try {
          localStorage.removeItem(key);
        } catch {}
      });
      try {
        localStorage.setItem('bistro_clean_mode', 'true');
        localStorage.setItem('bistro_last_sync_time', new Date().toLocaleTimeString());
      } catch {}
    }

    // 3. Dispatch notification events
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('bistro_sync_queue_updated', { detail: { cleared: true } }));
      window.dispatchEvent(new CustomEvent('bistro_operational_data_cleared', { detail: { timestamp: new Date().toISOString() } }));
    }
  }

  public async getPendingCount(): Promise<number> {
    try {
      const items = await this.getQueue();
      return items.length;
    } catch {
      return 0;
    }
  }
}

export const offlineDb = OfflineDbService.getInstance();
