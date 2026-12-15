-- =============================================================================
-- ContaResto — Fase 3: Endurecimiento Contable, Unicidad, Índices y Period Lock
-- Ejecutar una sola vez en Supabase -> SQL Editor -> Run
-- Script 100% idempotente y seguro sobre datos existentes.
-- =============================================================================

-- 1. Saneamiento de tenant_id NULL en tablas operativas existentes
DO $$
DECLARE
  tbl TEXT;
  tables TEXT[] := ARRAY[
    'sales', 'expenses', 'purchases', 'inventory', 'branch_inventory',
    'cash_reports', 'ipv_reports', 'waste_records', 'recipes', 'branch_stock_ledger'
  ];
BEGIN
  FOREACH tbl IN ARRAY tables LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.columns
      WHERE table_schema = 'public' AND table_name = tbl AND column_name = 'tenant_id'
    ) THEN
      EXECUTE format(
        'UPDATE public.%I SET tenant_id = %L WHERE tenant_id IS NULL OR TRIM(tenant_id) = ''''',
        tbl, 'biz-main'
      );
    END IF;
  END LOOP;
END $$;

-- 2. Deduplicación segura de branch_inventory (conserva la fila más reciente por tenant/sucursal/producto)
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.tables
    WHERE table_schema = 'public' AND table_name = 'branch_inventory'
  ) THEN
    DELETE FROM public.branch_inventory bi
    USING (
      SELECT ctid,
             ROW_NUMBER() OVER (
               PARTITION BY COALESCE(NULLIF(TRIM(tenant_id), ''), 'biz-main'), branch_id, item_id
               ORDER BY updated_at DESC NULLS LAST, ctid DESC
             ) AS rn
      FROM public.branch_inventory
    ) dup
    WHERE bi.ctid = dup.ctid
      AND dup.rn > 1;
  END IF;
END $$;

-- 3. Restricción UNIQUE en branch_inventory para impedir duplicados concurrentes
CREATE UNIQUE INDEX IF NOT EXISTS uq_branch_inventory_tenant_branch_item
  ON public.branch_inventory (tenant_id, branch_id, item_id);

-- 4. Índices compuestos de rendimiento para consultas multi-sucursal y reportes P&L
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='sales' AND column_name='date') THEN
    EXECUTE 'CREATE INDEX IF NOT EXISTS idx_sales_tenant_branch_date ON public.sales (tenant_id, branch_id, date DESC)';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='expenses' AND column_name='date') THEN
    EXECUTE 'CREATE INDEX IF NOT EXISTS idx_expenses_tenant_branch_date ON public.expenses (tenant_id, branch_id, date DESC)';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='purchases' AND column_name='created_at') THEN
    EXECUTE 'CREATE INDEX IF NOT EXISTS idx_purchases_tenant_branch_created ON public.purchases (tenant_id, branch_id, created_at DESC)';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='waste_records' AND column_name='date') THEN
    EXECUTE 'CREATE INDEX IF NOT EXISTS idx_waste_tenant_branch_date ON public.waste_records (tenant_id, branch_id, date DESC)';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='cash_reports' AND column_name='date') THEN
    EXECUTE 'CREATE INDEX IF NOT EXISTS idx_cash_reports_tenant_branch_date ON public.cash_reports (tenant_id, branch_id, date DESC)';
  END IF;
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='ipv_reports' AND column_name='date') THEN
    EXECUTE 'CREATE INDEX IF NOT EXISTS idx_ipv_reports_tenant_branch_date ON public.ipv_reports (tenant_id, branch_id, date DESC)';
  END IF;
END $$;

-- 5. Tabla de Cierres Contables Mensuales (Period Lock multi-dispositivo)
CREATE TABLE IF NOT EXISTS public.closed_accounting_periods (
  tenant_id TEXT NOT NULL DEFAULT 'biz-main',
  period_ym TEXT NOT NULL,
  locked_by TEXT DEFAULT 'Admin',
  notes TEXT DEFAULT '',
  locked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (tenant_id, period_ym)
);

-- 6. Mejora de adjust_branch_stock_atomic: soporte ON CONFLICT ante inserciones simultáneas
CREATE OR REPLACE FUNCTION public.adjust_branch_stock_atomic(
  p_tenant_id TEXT,
  p_branch_id TEXT,
  p_item_id TEXT,
  p_delta NUMERIC,
  p_tx_id TEXT DEFAULT NULL
)
RETURNS TABLE(new_stock NUMERIC, already_applied BOOLEAN)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_existing_stock NUMERIC;
  v_row_id TEXT;
  v_prev_stock NUMERIC := 0;
  v_next_stock NUMERIC := 0;
  v_tenant TEXT := COALESCE(NULLIF(TRIM(p_tenant_id), ''), 'biz-main');
  v_now TIMESTAMPTZ := NOW();
BEGIN
  -- Idempotencia estricta por tx_id
  IF p_tx_id IS NOT NULL AND TRIM(p_tx_id) <> '' THEN
    SELECT l.new_stock
      INTO v_existing_stock
      FROM public.branch_stock_ledger l
     WHERE l.tx_id = p_tx_id
     LIMIT 1;

    IF FOUND THEN
      RETURN QUERY SELECT v_existing_stock, TRUE;
      RETURN;
    END IF;
  END IF;

  -- Bloqueo de fila existente
  SELECT bi.id::TEXT, COALESCE(bi.current_stock, 0)
    INTO v_row_id, v_prev_stock
    FROM public.branch_inventory bi
   WHERE bi.tenant_id = v_tenant
     AND bi.branch_id = p_branch_id
     AND bi.item_id = p_item_id
   LIMIT 1
   FOR UPDATE;

  IF v_row_id IS NOT NULL THEN
    v_next_stock := GREATEST(0, ROUND((COALESCE(v_prev_stock, 0) + COALESCE(p_delta, 0))::NUMERIC, 4));
    UPDATE public.branch_inventory
       SET current_stock = v_next_stock,
           updated_at = v_now
     WHERE id::TEXT = v_row_id;
  ELSE
    -- Inserción atómica segura contra carrera de primera inserción
    INSERT INTO public.branch_inventory (tenant_id, branch_id, item_id, current_stock, updated_at)
    VALUES (v_tenant, p_branch_id, p_item_id, GREATEST(0, ROUND(COALESCE(p_delta, 0)::NUMERIC, 4)), v_now)
    ON CONFLICT (tenant_id, branch_id, item_id)
    DO UPDATE SET
      current_stock = GREATEST(0, ROUND((COALESCE(public.branch_inventory.current_stock, 0) + COALESCE(p_delta, 0))::NUMERIC, 4)),
      updated_at = v_now
    RETURNING current_stock INTO v_next_stock;
    v_prev_stock := GREATEST(0, ROUND((v_next_stock - COALESCE(p_delta, 0))::NUMERIC, 4));
  END IF;

  IF p_tx_id IS NOT NULL AND TRIM(p_tx_id) <> '' THEN
    INSERT INTO public.branch_stock_ledger (
      tx_id, tenant_id, branch_id, item_id, delta, previous_stock, new_stock, created_at
    )
    VALUES (
      p_tx_id, v_tenant, p_branch_id, p_item_id, COALESCE(p_delta, 0), COALESCE(v_prev_stock, 0), v_next_stock, v_now
    )
    ON CONFLICT (tx_id) DO NOTHING;
  END IF;

  RETURN QUERY SELECT v_next_stock, FALSE;
END;
$$;

-- 7. Permisos y RLS limpio para tablas de auditoría y cierres
GRANT SELECT, INSERT, UPDATE, DELETE ON public.closed_accounting_periods TO anon, authenticated, service_role;
GRANT SELECT, INSERT ON public.branch_stock_ledger TO anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.adjust_branch_stock_atomic(TEXT, TEXT, TEXT, NUMERIC, TEXT) TO anon, authenticated, service_role;

ALTER TABLE public.branch_stock_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.closed_accounting_periods ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "bistro_ledger_tenant_access" ON public.branch_stock_ledger;
CREATE POLICY "bistro_ledger_tenant_access"
  ON public.branch_stock_ledger
  FOR ALL
  TO anon, authenticated
  USING (tenant_id IS NOT NULL AND TRIM(tenant_id) <> '')
  WITH CHECK (tenant_id IS NOT NULL AND TRIM(tenant_id) <> '');

DROP POLICY IF EXISTS "bistro_periods_tenant_access" ON public.closed_accounting_periods;
CREATE POLICY "bistro_periods_tenant_access"
  ON public.closed_accounting_periods
  FOR ALL
  TO anon, authenticated
  USING (tenant_id IS NOT NULL AND TRIM(tenant_id) <> '')
  WITH CHECK (tenant_id IS NOT NULL AND TRIM(tenant_id) <> '');

-- 8. Recargar caché de esquema PostgREST
NOTIFY pgrst, 'reload schema';
