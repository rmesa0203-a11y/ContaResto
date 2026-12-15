-- ============================================================================
-- BistroConta / ContaResto — Saneamiento Contable Fase 2 (Idempotente)
-- Fecha: 2026-11-29
-- Regla de Oro: NO modifica branch_inventory (fuente de verdad del stock real)
-- ============================================================================

BEGIN;

-- 1. Archivar ítem elaborado huérfano SALCHICHA 340G SUELTA en inventory
--    (ya desactivado en recipes; stock real = 0 en branch_inventory)
UPDATE public.inventory
SET
  data = jsonb_set(
    jsonb_set(
      jsonb_set(
        jsonb_set(
          jsonb_set(
            jsonb_set(
              COALESCE(data, '{}'::jsonb),
              '{active}', 'false'::jsonb, true
            ),
            '{stock}', '0'::jsonb, true
          ),
          '{currentStock}', '0'::jsonb, true
        ),
        '{totalValue}', '0'::jsonb, true
      ),
      '{branchFifoBatches}', '{}'::jsonb, true
    ),
    '{fifoBatches}', '[]'::jsonb, true
  ),
  updated_at = NOW()
WHERE id = 'rec-1794382328936';

-- 2. Corregir factor de conversión en RON AÑEJO RITUAL 700ML
--    (15 tragos por botella en Ranchón Hotel Cmg y Matriz; 1 botella en Calle A)
UPDATE public.inventory
SET
  data = jsonb_set(
    COALESCE(data, '{}'::jsonb),
    '{branchUnitConversions}',
    COALESCE(data->'branchUnitConversions', '{}'::jsonb) ||
    jsonb_build_object(
      'branch-main', 15,
      'branch-1792458194300-3i4l', 1,
      'branch-1794424792159-03i6', 15
    ),
    true
  ),
  updated_at = NOW()
WHERE id = 'inv-1795708883043-0af';

-- 3. Anular compra fantasma vacía de $0 sin ítems (purch-1794925179121)
UPDATE public.purchases
SET
  status = 'anulada',
  is_cancelled = true,
  cancelled_at = COALESCE(cancelled_at, NOW()),
  raw_data = COALESCE(raw_data, '{}'::jsonb) ||
    jsonb_build_object(
      'status', 'anulada',
      'isCancelled', true,
      'cancelledAt', NOW()
    )
WHERE id = 'purch-1794925179121'
  AND COALESCE(total_cup, 0) = 0
  AND COALESCE(is_cancelled, false) = false;

-- 4. Recalcular total_usd de compras activas a la tasa vigente (970 CUP/USD)
--    conservando historicalTotalUsd en raw_data para trazabilidad
UPDATE public.purchases
SET
  total_usd = ROUND((COALESCE(total_cup, 0) / 970.0)::numeric, 2),
  raw_data = COALESCE(raw_data, '{}'::jsonb) ||
    jsonb_build_object(
      'historicalTotalUsd', COALESCE((raw_data->>'historicalTotalUsd')::numeric, total_usd),
      'totalUsd', ROUND((COALESCE(total_cup, 0) / 970.0)::numeric, 2),
      'exchangeRate', 970
    )
WHERE COALESCE(is_cancelled, false) = false
  AND status NOT IN ('cancelled', 'anulada')
  AND COALESCE(total_cup, 0) > 0
  AND ABS(COALESCE(total_usd, 0) - ROUND((COALESCE(total_cup, 0) / 970.0)::numeric, 2)) > 0.01;

-- 5. Renumerar secuencialmente (NOTA-001 .. NOTA-018) las 18 ventas históricas duplicadas
WITH ranked_notas AS (
  SELECT
    id,
    'NOTA-' || LPAD(ROW_NUMBER() OVER (ORDER BY date ASC, COALESCE(time, '') ASC, COALESCE(data->>'createdAt', '') ASC, id ASC)::text, 3, '0') AS new_sale_number
  FROM public.sales
  WHERE COALESCE(is_cancelled, false) = false
    AND status NOT IN ('cancelled', 'anulada')
    AND (sale_number = 'NOTA-001' OR data->>'saleNumber' = 'NOTA-001')
)
UPDATE public.sales s
SET
  sale_number = r.new_sale_number,
  data = jsonb_set(COALESCE(s.data, '{}'::jsonb), '{saleNumber}', to_jsonb(r.new_sale_number), true),
  updated_at = NOW()
FROM ranked_notas r
WHERE s.id = r.id
  AND (s.sale_number IS DISTINCT FROM r.new_sale_number OR s.data->>'saleNumber' IS DISTINCT FROM r.new_sale_number);

-- 6. Cerrar turno abierto rezagado del 27/11 sin ventas (fondo $150 cuadrado)
UPDATE public.work_shifts
SET
  status = 'closed',
  closed_at = '2026-11-27T21:00:00.000Z',
  closed_by = COALESCE(closed_by, opened_by),
  total_sales_amount = 0,
  expected_cash_in_drawer = 150,
  actual_counted_cash = 150,
  difference = 0,
  closing_status = 'square',
  audit_status = 'reconciled',
  data = COALESCE(data, '{}'::jsonb) ||
    jsonb_build_object(
      'status', 'closed',
      'closedAt', '2026-11-27T21:00:00.000Z',
      'totalSalesAmount', 0,
      'expectedCashInDrawer', 150,
      'actualCountedCash', 150,
      'difference', 0,
      'closingStatus', 'square',
      'auditStatus', 'reconciled',
      'notes', 'Cerrado en auditoría fase 2 (turno abierto sin ventas, fondo $150 cuadrado)'
    ),
  updated_at = NOW()
WHERE id = 'shift-1795811698978-q7ii8'
  AND status = 'open';

-- Nota: La reconciliación por capas FIFO (purga de 44 elementos null y ajuste
-- exacto de branchFifoBatches/fifoBatches hacia branch_inventory sin alterar
-- branch_inventory) se aplicó directamente vía API REST contra Supabase en Fase 2.

COMMIT;
