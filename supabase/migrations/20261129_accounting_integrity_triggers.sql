-- ============================================================================
-- BistroConta / ContaResto — Blindaje Estructural en PostgreSQL (Triggers)
-- Fecha: 2026-11-29
-- Propósito: Impedir a nivel de motor de base de datos que vuelvan a ocurrir
--   1) Desfaces entre branch_inventory, inventory y capas FIFO (incl. nulls)
--   2) Lotes FIFO huérfanos en ítems con stock = 0
--   3) Compras vacías $0, compras con tasa USD desactualizada o egresos huérfanos
--   4) Folios duplicados NOTA-001, COGS cabecera != líneas o estado anulada desfasado
--   5) Errores matemáticos de cuadre en turnos cerrados (work_shifts)
--   6) Ítems elaborados huérfanos en inventory tras eliminar/desactivar una receta
-- Regla de Oro: branch_inventory es SIEMPRE la fuente de verdad del stock real.
-- Script 100% idempotente (seguro de re-ejecutar).
-- ============================================================================

BEGIN;

-- ----------------------------------------------------------------------------
-- Helper: obtener tasa USD vigente desde public.settings (fallback 970)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.bistro_live_usd_rate()
RETURNS numeric
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
  v_rate numeric;
BEGIN
  SELECT COALESCE(
    NULLIF((raw_data->'exchangeRate'->>'usdRateCUP')::numeric, 0),
    NULLIF((raw_data->'exchangeRate'->>'usdToCup')::numeric, 0),
    970
  )
  INTO v_rate
  FROM public.settings
  ORDER BY updated_at DESC NULLS LAST
  LIMIT 1;

  IF v_rate IS NULL OR v_rate <= 0 THEN
    RETURN 970;
  END IF;
  RETURN v_rate;
EXCEPTION WHEN OTHERS THEN
  RETURN 970;
END;
$$;

-- ----------------------------------------------------------------------------
-- 1. Guardrail BEFORE en public.inventory:
--    Purgar cualquier elemento NULL o malformado de branchFifoBatches/fifoBatches
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_inventory_sanitize_fifo()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_bfb jsonb;
  v_clean_bfb jsonb := '{}'::jsonb;
  v_key text;
  v_arr jsonb;
  v_clean_arr jsonb;
  v_flat jsonb := '[]'::jsonb;
BEGIN
  IF NEW.data IS NULL OR jsonb_typeof(NEW.data) <> 'object' THEN
    RETURN NEW;
  END IF;

  -- Limpiar branchFifoBatches eliminando nulls y lotes con cantidad <= 0
  IF jsonb_typeof(NEW.data->'branchFifoBatches') = 'object' THEN
    v_bfb := NEW.data->'branchFifoBatches';
    FOR v_key, v_arr IN SELECT key, value FROM jsonb_each(v_bfb)
    LOOP
      IF jsonb_typeof(v_arr) = 'array' THEN
        SELECT COALESCE(jsonb_agg(elem), '[]'::jsonb)
        INTO v_clean_arr
        FROM jsonb_array_elements(v_arr) AS elem
        WHERE elem IS NOT NULL
          AND jsonb_typeof(elem) = 'object'
          AND COALESCE(NULLIF(elem->>'quantityRemaining', '')::numeric, NULLIF(elem->>'quantity', '')::numeric, 0) > 0.0001;
      ELSE
        v_clean_arr := '[]'::jsonb;
      END IF;
      v_clean_bfb := v_clean_bfb || jsonb_build_object(v_key, v_clean_arr);
      v_flat := v_flat || v_clean_arr;
    END LOOP;
    NEW.data := jsonb_set(NEW.data, '{branchFifoBatches}', v_clean_bfb, true);
    NEW.data := jsonb_set(NEW.data, '{fifoBatches}', v_flat, true);
  ELSIF jsonb_typeof(NEW.data->'fifoBatches') = 'array' THEN
    SELECT COALESCE(jsonb_agg(elem), '[]'::jsonb)
    INTO v_flat
    FROM jsonb_array_elements(NEW.data->'fifoBatches') AS elem
    WHERE elem IS NOT NULL
      AND jsonb_typeof(elem) = 'object'
      AND COALESCE(NULLIF(elem->>'quantityRemaining', '')::numeric, NULLIF(elem->>'quantity', '')::numeric, 0) > 0.0001;
    NEW.data := jsonb_set(NEW.data, '{fifoBatches}', v_flat, true);
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_inventory_sanitize_fifo ON public.inventory;
CREATE TRIGGER trg_inventory_sanitize_fifo
BEFORE INSERT OR UPDATE ON public.inventory
FOR EACH ROW
EXECUTE FUNCTION public.trg_fn_inventory_sanitize_fifo();

-- ----------------------------------------------------------------------------
-- 2. Guardrail AFTER en public.branch_inventory:
--    Mantener inventory.current_stock, data.branchStock, data.totalValue y
--    data.branchFifoBatches SIEMPRE sincronizados con branch_inventory (stock real)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_bi_sync_inventory()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_item_id text;
  v_inv_data jsonb;
  v_total_stock numeric := 0;
  v_total_value numeric := 0;
  v_branch_stock jsonb := '{}'::jsonb;
  v_bfb jsonb;
  v_new_bfb jsonb := '{}'::jsonb;
  v_flat jsonb := '[]'::jsonb;
  v_rate numeric;
  v_rec record;
  v_b_cost numeric;
  v_cur_arr jsonb;
  v_cur_sum numeric;
  v_excess numeric;
  v_deficit numeric;
  v_elem jsonb;
  v_q numeric;
  v_trimmed jsonb;
BEGIN
  IF pg_trigger_depth() > 1 THEN
    RETURN COALESCE(NEW, OLD);
  END IF;

  v_item_id := COALESCE(NEW.item_id, OLD.item_id);
  IF v_item_id IS NULL THEN
    RETURN COALESCE(NEW, OLD);
  END IF;

  SELECT data INTO v_inv_data FROM public.inventory WHERE id = v_item_id FOR UPDATE;
  IF NOT FOUND THEN
    RETURN COALESCE(NEW, OLD);
  END IF;

  v_inv_data := COALESCE(v_inv_data, '{}'::jsonb);
  v_bfb := COALESCE(v_inv_data->'branchFifoBatches', '{}'::jsonb);
  v_rate := public.bistro_live_usd_rate();

  FOR v_rec IN
    SELECT branch_id, GREATEST(0, COALESCE(current_stock, 0)) AS st
    FROM public.branch_inventory
    WHERE item_id = v_item_id
  LOOP
    v_b_cost := COALESCE(
      NULLIF((v_inv_data->'branchCosts'->>v_rec.branch_id), '')::numeric,
      NULLIF((v_inv_data->'branchWeightedCosts'->>v_rec.branch_id), '')::numeric,
      NULLIF((v_inv_data->>'costPerUnit'), '')::numeric,
      NULLIF((v_inv_data->>'costCUP'), '')::numeric,
      0
    );
    v_total_stock := v_total_stock + v_rec.st;
    v_total_value := v_total_value + (v_rec.st * v_b_cost);
    v_branch_stock := v_branch_stock || jsonb_build_object(v_rec.branch_id, ROUND(v_rec.st::numeric, 4));

    -- Reconciliar capas FIFO de esta sucursal contra el stock real v_rec.st
    IF v_rec.st <= 0.0001 THEN
      v_new_bfb := v_new_bfb || jsonb_build_object(v_rec.branch_id, '[]'::jsonb);
    ELSE
      SELECT COALESCE(jsonb_agg(e ORDER BY COALESCE(NULLIF(e->>'entryTimestamp','')::bigint, 0) ASC), '[]'::jsonb)
      INTO v_cur_arr
      FROM jsonb_array_elements(
        CASE WHEN jsonb_typeof(v_bfb->v_rec.branch_id) = 'array' THEN v_bfb->v_rec.branch_id ELSE '[]'::jsonb END
      ) AS e
      WHERE e IS NOT NULL
        AND jsonb_typeof(e) = 'object'
        AND COALESCE(NULLIF(e->>'quantityRemaining','')::numeric, NULLIF(e->>'quantity','')::numeric, 0) > 0.0001;

      SELECT COALESCE(SUM(COALESCE(NULLIF(e->>'quantityRemaining','')::numeric, NULLIF(e->>'quantity','')::numeric, 0)), 0)
      INTO v_cur_sum
      FROM jsonb_array_elements(v_cur_arr) AS e;

      IF v_cur_sum > v_rec.st + 0.005 THEN
        v_excess := v_cur_sum - v_rec.st;
        v_trimmed := '[]'::jsonb;
        FOR v_elem IN SELECT * FROM jsonb_array_elements(v_cur_arr)
        LOOP
          v_q := COALESCE(NULLIF(v_elem->>'quantityRemaining','')::numeric, NULLIF(v_elem->>'quantity','')::numeric, 0);
          IF v_excess <= 0.0001 THEN
            v_trimmed := v_trimmed || jsonb_build_array(v_elem);
          ELSIF v_q <= v_excess + 0.0001 THEN
            v_excess := v_excess - v_q;
          ELSE
            v_q := ROUND((v_q - v_excess)::numeric, 4);
            v_excess := 0;
            IF v_q > 0.0001 THEN
              v_trimmed := v_trimmed || jsonb_build_array(
                v_elem || jsonb_build_object('quantity', v_q, 'quantityRemaining', v_q)
              );
            END IF;
          END IF;
        END LOOP;
        v_cur_arr := v_trimmed;
      ELSIF v_cur_sum < v_rec.st - 0.005 THEN
        v_deficit := ROUND((v_rec.st - v_cur_sum)::numeric, 4);
        v_cur_arr := v_cur_arr || jsonb_build_array(
          jsonb_build_object(
            'id', 'lote-db-sync-' || v_rec.branch_id || '-' || EXTRACT(EPOCH FROM NOW())::bigint,
            'date', TO_CHAR(NOW(), 'YYYY-MM-DD'),
            'branchId', v_rec.branch_id,
            'quantity', v_deficit,
            'originalQuantity', v_deficit,
            'quantityRemaining', v_deficit,
            'costPerUnit', ROUND(v_b_cost::numeric, 4),
            'unitCostCUP', ROUND(v_b_cost::numeric, 4),
            'unitCostUSD', ROUND((v_b_cost / v_rate)::numeric, 4),
            'supplierName', 'Sincronización Automática BD',
            'invoiceRef', 'DB-AUTO-SYNC',
            'entryTimestamp', (EXTRACT(EPOCH FROM NOW()) * 1000)::bigint,
            'freightProratedPerUnit', 0
          )
        );
      END IF;

      v_new_bfb := v_new_bfb || jsonb_build_object(v_rec.branch_id, v_cur_arr);
      v_flat := v_flat || v_cur_arr;
    END IF;
  END LOOP;

  v_inv_data := v_inv_data || jsonb_build_object(
    'branchStock', v_branch_stock,
    'branchFifoBatches', v_new_bfb,
    'fifoBatches', v_flat,
    'currentStock', ROUND(v_total_stock::numeric, 4),
    'current_stock', ROUND(v_total_stock::numeric, 4),
    'stock', ROUND(v_total_stock::numeric, 4),
    'totalValue', ROUND(v_total_value::numeric, 2),
    'updatedAt', NOW(),
    'updated_at', NOW()
  );

  UPDATE public.inventory
  SET current_stock = ROUND(v_total_stock::numeric, 4),
      data = v_inv_data,
      updated_at = NOW()
  WHERE id = v_item_id;

  RETURN COALESCE(NEW, OLD);
END;
$$;

DROP TRIGGER IF EXISTS trg_bi_sync_inventory ON public.branch_inventory;
CREATE TRIGGER trg_bi_sync_inventory
AFTER INSERT OR UPDATE OR DELETE ON public.branch_inventory
FOR EACH ROW
EXECUTE FUNCTION public.trg_fn_bi_sync_inventory();

-- ----------------------------------------------------------------------------
-- 3. Guardrail en public.purchases:
--    - Evitar compras activas vacías de $0
--    - Recalcular total_usd con tasa vigente si viene en 0 o tasa obsoleta
--    - Anular en cascada cash_reports ('cash-exp-' || id) al anular una compra
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_purchases_guard()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_rate numeric;
  v_expected_usd numeric;
  v_is_can boolean;
  v_items_len int;
BEGIN
  v_is_can := COALESCE(NEW.is_cancelled, false)
              OR LOWER(COALESCE(NEW.status, '')) IN ('cancelled', 'anulada')
              OR COALESCE((NEW.raw_data->>'isCancelled')::boolean, false);

  IF v_is_can THEN
    NEW.is_cancelled := true;
    IF LOWER(COALESCE(NEW.status, '')) NOT IN ('cancelled', 'anulada') THEN
      NEW.status := 'anulada';
    END IF;
    NEW.cancelled_at := COALESCE(NEW.cancelled_at, NOW());
    RETURN NEW;
  END IF;

  -- Bloquear compras fantasma de $0 sin ítems en INSERT
  v_items_len := CASE
    WHEN jsonb_typeof(NEW.raw_data->'items') = 'array' THEN jsonb_array_length(NEW.raw_data->'items')
    ELSE 0
  END;
  IF TG_OP = 'INSERT' AND COALESCE(NEW.total_cup, 0) <= 0 AND v_items_len = 0 THEN
    RAISE EXCEPTION 'Compra rechazada: monto total_cup <= 0 y sin artículos';
  END IF;

  -- Mantener total_usd coherente con tasa vigente si falta o está desfasado (>15%)
  v_rate := public.bistro_live_usd_rate();
  IF COALESCE(NEW.total_cup, 0) > 0 THEN
    v_expected_usd := ROUND((NEW.total_cup / v_rate)::numeric, 2);
    IF COALESCE(NEW.total_usd, 0) <= 0
       OR ABS(NEW.total_usd - v_expected_usd) > GREATEST(0.5, v_expected_usd * 0.15) THEN
      NEW.total_usd := v_expected_usd;
      NEW.raw_data := COALESCE(NEW.raw_data, '{}'::jsonb) ||
        jsonb_build_object('totalUsd', v_expected_usd, 'exchangeRate', v_rate);
    END IF;
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_purchases_guard ON public.purchases;
CREATE TRIGGER trg_purchases_guard
BEFORE INSERT OR UPDATE ON public.purchases
FOR EACH ROW
EXECUTE FUNCTION public.trg_fn_purchases_guard();

CREATE OR REPLACE FUNCTION public.trg_fn_purchases_cascade_cancel()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF COALESCE(NEW.is_cancelled, false) = true
     OR LOWER(COALESCE(NEW.status, '')) IN ('cancelled', 'anulada') THEN
    UPDATE public.cash_reports
    SET is_cancelled = true,
        status = 'cancelled',
        cancelled_at = COALESCE(cancelled_at, NOW()),
        data = COALESCE(data, '{}'::jsonb) || jsonb_build_object('isCancelled', true, 'status', 'cancelled'),
        updated_at = NOW()
    WHERE id = 'cash-exp-' || NEW.id
      AND COALESCE(is_cancelled, false) = false;
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_purchases_cascade_cancel ON public.purchases;
CREATE TRIGGER trg_purchases_cascade_cancel
AFTER UPDATE ON public.purchases
FOR EACH ROW
EXECUTE FUNCTION public.trg_fn_purchases_cascade_cancel();

-- ----------------------------------------------------------------------------
-- 4. Guardrail BEFORE en public.sales:
--    - Sincronizar is_cancelled <-> status ('anulada'/'cancelled')
--    - Evitar folios duplicados NOTA-001 asignando el siguiente NOTA-NNN
--    - Reconciliar data.totalCostCUP desde itemsList si falta o está desfasado
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_sales_guard()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_is_can boolean;
  v_next_n int;
  v_new_folio text;
  v_line_cogs numeric;
  v_hdr_cogs numeric;
  v_rev numeric;
  v_gp numeric;
BEGIN
  v_is_can := COALESCE(NEW.is_cancelled, false)
              OR LOWER(COALESCE(NEW.status, '')) IN ('cancelled', 'anulada')
              OR COALESCE((NEW.data->>'isCancelled')::boolean, false)
              OR LOWER(COALESCE(NEW.data->>'status', '')) IN ('cancelled', 'anulada');

  IF v_is_can THEN
    NEW.is_cancelled := true;
    IF LOWER(COALESCE(NEW.status, '')) NOT IN ('cancelled', 'anulada') THEN
      NEW.status := 'anulada';
    END IF;
    NEW.cancelled_at := COALESCE(NEW.cancelled_at, NOW());
    IF NEW.data IS NOT NULL THEN
      NEW.data := NEW.data || jsonb_build_object('isCancelled', true, 'status', NEW.status);
    END IF;
    RETURN NEW;
  END IF;

  -- Prevenir folio duplicado NOTA-001 en nuevas ventas activas
  IF TG_OP = 'INSERT' AND (NEW.sale_number IS NULL OR NEW.sale_number = '' OR NEW.sale_number = 'NOTA-001') THEN
    IF EXISTS (
      SELECT 1 FROM public.sales
      WHERE id <> NEW.id
        AND COALESCE(is_cancelled, false) = false
        AND LOWER(COALESCE(status, '')) NOT IN ('cancelled', 'anulada')
        AND sale_number = 'NOTA-001'
    ) THEN
      SELECT COALESCE(MAX(NULLIF(regexp_replace(sale_number, '^NOTA-(\d+)$', '\1'), '')::int), 0) + 1
      INTO v_next_n
      FROM public.sales
      WHERE sale_number ~ '^NOTA-\d+$'
        AND COALESCE(is_cancelled, false) = false
        AND LOWER(COALESCE(status, '')) NOT IN ('cancelled', 'anulada');
      v_new_folio := 'NOTA-' || LPAD(v_next_n::text, 3, '0');
      NEW.sale_number := v_new_folio;
      IF NEW.data IS NOT NULL THEN
        NEW.data := jsonb_set(NEW.data, '{saleNumber}', to_jsonb(v_new_folio), true);
      END IF;
    END IF;
  END IF;

  -- Reconciliar cabecera COGS desde itemsList si hay líneas con costo
  IF NEW.data IS NOT NULL AND jsonb_typeof(NEW.data->'itemsList') = 'array' THEN
    SELECT COALESCE(SUM(
      GREATEST(0, COALESCE(
        NULLIF(elem->>'totalCostCUP', '')::numeric,
        NULLIF(elem->>'totalCost', '')::numeric,
        COALESCE(
          NULLIF(elem->>'unitCostAtSale','')::numeric,
          NULLIF(elem->>'costAtSale','')::numeric,
          NULLIF(elem->>'unitCost','')::numeric,
          NULLIF(elem->>'costPerUnit','')::numeric,
          NULLIF(elem->>'costCUP','')::numeric,
          NULLIF(elem->>'cost','')::numeric,
          0
        ) * COALESCE(NULLIF(elem->>'quantity','')::numeric, 1)
      ))
    ), 0)
    INTO v_line_cogs
    FROM jsonb_array_elements(NEW.data->'itemsList') AS elem;

    v_hdr_cogs := COALESCE(NULLIF(NEW.data->>'totalCostCUP', '')::numeric, 0);
    IF v_line_cogs > 0 AND ABS(v_hdr_cogs - v_line_cogs) > 0.05 THEN
      v_line_cogs := ROUND(v_line_cogs::numeric, 2);
      v_rev := COALESCE(NEW.total_amount, NULLIF(NEW.data->>'totalAmount','')::numeric, 0);
      v_gp := ROUND((v_rev - v_line_cogs)::numeric, 2);
      NEW.data := NEW.data || jsonb_build_object(
        'totalCostCUP', v_line_cogs,
        'grossProfitCUP', v_gp,
        'grossProfitMarginPct', CASE WHEN v_rev > 0 THEN ROUND(((v_gp / v_rev) * 100)::numeric, 2) ELSE 0 END
      );
    END IF;
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_sales_guard ON public.sales;
CREATE TRIGGER trg_sales_guard
BEFORE INSERT OR UPDATE ON public.sales
FOR EACH ROW
EXECUTE FUNCTION public.trg_fn_sales_guard();

-- ----------------------------------------------------------------------------
-- 5. Guardrail BEFORE en public.work_shifts:
--    Garantizar cuadre exacto difference = actual_counted_cash - expected_cash_in_drawer
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_work_shifts_math_guard()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_exp numeric;
  v_cnt numeric;
  v_diff numeric;
  v_cstat text;
BEGIN
  IF LOWER(COALESCE(NEW.status, '')) = 'closed' THEN
    v_exp := ROUND(COALESCE(NEW.expected_cash_in_drawer, 0)::numeric, 2);
    v_cnt := ROUND(COALESCE(NEW.actual_counted_cash, 0)::numeric, 2);
    v_diff := ROUND((v_cnt - v_exp)::numeric, 2);
    v_cstat := CASE
      WHEN ABS(v_diff) < 0.01 THEN 'square'
      WHEN v_diff > 0 THEN 'surplus'
      ELSE 'shortage'
    END;
    NEW.expected_cash_in_drawer := v_exp;
    NEW.actual_counted_cash := v_cnt;
    NEW.difference := v_diff;
    NEW.closing_status := v_cstat;
    IF NEW.data IS NOT NULL THEN
      NEW.data := NEW.data || jsonb_build_object(
        'expectedCashInDrawer', v_exp,
        'actualCountedCash', v_cnt,
        'difference', v_diff,
        'closingStatus', v_cstat
      );
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_work_shifts_math_guard ON public.work_shifts;
CREATE TRIGGER trg_work_shifts_math_guard
BEFORE INSERT OR UPDATE ON public.work_shifts
FOR EACH ROW
EXECUTE FUNCTION public.trg_fn_work_shifts_math_guard();

-- ----------------------------------------------------------------------------
-- 6. Guardrail AFTER en public.recipes:
--    Al eliminar o desactivar una receta, archivar su ítem elaborado en inventory
--    si su stock real es 0 (evita ítems huérfanos con costo $0)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_recipes_cascade_archive_inv()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_rec_id text;
BEGIN
  IF TG_OP = 'DELETE' THEN
    v_rec_id := OLD.id;
  ELSIF TG_OP = 'UPDATE' AND COALESCE(NEW.active, true) = false THEN
    v_rec_id := NEW.id;
  ELSE
    RETURN COALESCE(NEW, OLD);
  END IF;

  UPDATE public.inventory
  SET active = false,
      data = COALESCE(data, '{}'::jsonb) || jsonb_build_object(
        'active', false,
        'stock', 0,
        'currentStock', 0,
        'totalValue', 0,
        'branchFifoBatches', '{}'::jsonb,
        'fifoBatches', '[]'::jsonb
      ),
      updated_at = NOW()
  WHERE id = v_rec_id
    AND COALESCE(current_stock, 0) <= 0.0001;

  RETURN COALESCE(NEW, OLD);
END;
$$;

DROP TRIGGER IF EXISTS trg_recipes_cascade_archive_inv ON public.recipes;
CREATE TRIGGER trg_recipes_cascade_archive_inv
AFTER UPDATE OR DELETE ON public.recipes
FOR EACH ROW
EXECUTE FUNCTION public.trg_fn_recipes_cascade_archive_inv();

COMMIT;
