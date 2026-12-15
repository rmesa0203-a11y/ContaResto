-- ContaResto: Idempotent Atomic Branch Stock Adjustment RPC
-- Run this migration in Supabase SQL Editor to enable row-locked atomic stock deltas.
-- The app automatically detects this RPC and falls back gracefully if not yet installed.

CREATE TABLE IF NOT EXISTS public.branch_stock_ledger (
  tx_id TEXT PRIMARY KEY,
  tenant_id TEXT NOT NULL DEFAULT 'biz-main',
  branch_id TEXT NOT NULL,
  item_id TEXT NOT NULL,
  delta NUMERIC(14, 4) NOT NULL,
  previous_stock NUMERIC(14, 4) NOT NULL,
  new_stock NUMERIC(14, 4) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_branch_stock_ledger_lookup
  ON public.branch_stock_ledger (tenant_id, branch_id, item_id, created_at DESC);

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
  -- 1. Idempotency check: if p_tx_id was already applied, return stored result without re-applying delta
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

  -- 2. Lock the target branch_inventory row (if present) to serialize concurrent terminals
  SELECT bi.id::TEXT, COALESCE(bi.current_stock, 0)
    INTO v_row_id, v_prev_stock
    FROM public.branch_inventory bi
   WHERE bi.branch_id = p_branch_id
     AND bi.item_id = p_item_id
     AND (bi.tenant_id = v_tenant OR bi.tenant_id IS NULL)
   ORDER BY bi.updated_at DESC NULLS LAST
   LIMIT 1
   FOR UPDATE;

  v_next_stock := GREATEST(0, ROUND((COALESCE(v_prev_stock, 0) + COALESCE(p_delta, 0))::NUMERIC, 4));

  IF v_row_id IS NOT NULL THEN
    UPDATE public.branch_inventory
       SET current_stock = v_next_stock,
           updated_at = v_now
     WHERE id::TEXT = v_row_id;
  ELSE
    INSERT INTO public.branch_inventory (tenant_id, branch_id, item_id, current_stock, updated_at)
    VALUES (v_tenant, p_branch_id, p_item_id, v_next_stock, v_now);
  END IF;

  -- 3. Record ledger entry for idempotency and audit trail
  IF p_tx_id IS NOT NULL AND TRIM(p_tx_id) <> '' THEN
    INSERT INTO public.branch_stock_ledger (tx_id, tenant_id, branch_id, item_id, delta, previous_stock, new_stock, created_at)
    VALUES (p_tx_id, v_tenant, p_branch_id, p_item_id, COALESCE(p_delta, 0), COALESCE(v_prev_stock, 0), v_next_stock, v_now)
    ON CONFLICT (tx_id) DO NOTHING;
  END IF;

  RETURN QUERY SELECT v_next_stock, FALSE;
END;
$$;

GRANT EXECUTE ON FUNCTION public.adjust_branch_stock_atomic(TEXT, TEXT, TEXT, NUMERIC, TEXT) TO anon, authenticated, service_role;
