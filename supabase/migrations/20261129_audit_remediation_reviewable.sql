-- ==============================================================================
-- ContaResto / BistroConta — SCRIPT REVISABLE DE SANEAMIENTO CONTABLE (2026-11-29)
-- ==============================================================================
-- REGLA INMUTABLE CONFIRMADA POR EL PROPIETARIO:
--   • `public.branch_inventory` ES LA ÚNICA FUENTE DE VERDAD DEL STOCK REAL.
--   • Este script NUNCA modifica ni sobrescribe ninguna fila de `branch_inventory`.
--   • Toda sincronización de inventario fluye estrictamente:
--         branch_inventory  ───▶  inventory (current_stock, data.branchStock, data.totalValue)
--
-- DECISIONES CONFIRMADAS INCLUIDAS EN ESTE SCRIPT:
--   1. Sincronizar `inventory` desde `branch_inventory` (9 productos con desfase +
--      valoración por sucursal ∑(stock_b × costo_b) eliminando +$175,485.21 CUP).
--   2. Recalcular COGS histórico y utilidad bruta en las ventas afectadas
--      (corrigiendo fuga FIFO en 5b4b9d86, COGS $0 en IPV y brecha Calle A).
--   3. Anular contablemente la venta fantasma `POS-IA-6589` ($2,040, costo $0).
--   4. Limpiar (anular) 2 registros huérfanos en `cash_reports` de compras borradas
--      y normalizar diferencia=0 en egresos de compras para no contaminar arqueos.
--   5. Corregir totales del turno nocturno `shift-1795625239092-shs8p` (25/11→27/11).
--   6. Unificar configuración fiscal (`enableTax=false`, `taxConfig.enabled=false`)
--      y deduplicar las 2 presentaciones repetidas en `settings`.
--   7. Marcar inactiva la receta huérfana `rec-1794382328936` (`SALCHICHA 340G SUELTA`)
--      y normalizar `exchangeRateUsed` / `total_usd` con tasa real 970 (sin tocar CUP).
--   8. [OPCIONAL COMENTADO] Revisión del turno abierto rezagado del 27/11.
--   • Las 49 compras históricas con `branch_id IS NULL` ($1,149,841.61 CUP) NO se
--     alteran (permanecen en vista Consolidada según lo confirmado).
--
-- INSTRUCCIONES:
--   1. Ejecuta primero las consultas de PRE-VERIFICACIÓN si deseas inspeccionar.
--   2. Ejecuta el bloque transaccional `BEGIN; ... COMMIT;`.
--   3. Ejecuta las consultas de POST-VERIFICACIÓN al final para confirmar cuadre.
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- [0] PRE-VERIFICACIÓN (SOLO LECTURA — OPCIONAL)
-- ------------------------------------------------------------------------------
-- SELECT i.id, i.name, i.current_stock AS inv_stock_antes,
--        COALESCE(SUM(bi.current_stock), 0) AS real_branch_inventory_sum
--   FROM public.inventory i
--   LEFT JOIN public.branch_inventory bi ON bi.item_id = i.id
--  GROUP BY i.id, i.name, i.current_stock
-- HAVING ABS(COALESCE(i.current_stock, 0) - COALESCE(SUM(bi.current_stock), 0)) > 0.001
--  ORDER BY i.name;


BEGIN;

-- ==============================================================================
-- BLOQUE 1: SINCRONIZACIÓN UNIDIRECCIONAL `branch_inventory` ──▶ `inventory`
--           (NO MODIFICA `branch_inventory` — SOLO ACTUALIZA `inventory`)
-- ==============================================================================
WITH bi_agg AS (
  SELECT
    i.id AS item_id,
    COALESCE(
      jsonb_object_agg(bi.branch_id, ROUND(COALESCE(bi.current_stock, 0)::NUMERIC, 4))
      FILTER (WHERE bi.branch_id IS NOT NULL),
      '{}'::jsonb
    ) AS real_branch_stock,
    ROUND(COALESCE(SUM(COALESCE(bi.current_stock, 0)), 0)::NUMERIC, 4) AS real_total_stock,
    ROUND(
      COALESCE(
        SUM(
          GREATEST(0, COALESCE(bi.current_stock, 0)) *
          GREATEST(
            0,
            COALESCE(
              NULLIF((i.data->'branchCosts'->>bi.branch_id)::NUMERIC, 0),
              NULLIF((i.data->'branchWeightedCosts'->>bi.branch_id)::NUMERIC, 0),
              NULLIF(i.cost_cup, 0),
              NULLIF((i.data->>'costPerUnit')::NUMERIC, 0),
              0
            )
          )
        ),
        0
      )::NUMERIC,
      2
    ) AS real_total_value
  FROM public.inventory i
  LEFT JOIN public.branch_inventory bi
    ON bi.item_id = i.id
   AND (bi.tenant_id = i.tenant_id OR bi.tenant_id IS NULL OR i.tenant_id IS NULL)
  GROUP BY i.id
)
UPDATE public.inventory i
   SET current_stock = bi_agg.real_total_stock,
       data = jsonb_set(
         jsonb_set(
           jsonb_set(
             COALESCE(i.data, '{}'::jsonb),
             '{branchStock}',
             bi_agg.real_branch_stock,
             true
           ),
           '{currentStock}',
           to_jsonb(bi_agg.real_total_stock),
           true
         ),
         '{totalValue}',
         to_jsonb(bi_agg.real_total_value),
         true
       ),
       updated_at = timezone('utc'::text, now())
  FROM bi_agg
 WHERE i.id = bi_agg.item_id;


-- ==============================================================================
-- BLOQUE 2: RECÁLCULO DE COGS HISTÓRICO Y UTILIDAD BRUTA EN VENTAS AFECTADAS
--   • 5b4b9d86: elimina fuga FIFO botella ($29,505 → $20,879.46; -$8,625.54)
--   • sale-ipv-1794624142116: corrige COGS faltante ($0 → $600.00)
--   • a81f6873 / POS-IA-4155 / POS-IA-8474 / ff106ec4: alinea cabecera con líneas
--   • Ajustes de precisión por costo de sucursal en el resto de ventas históricas
-- ==============================================================================
WITH corrected_sales(sale_id, real_cogs) AS (
  VALUES
    ('5b4b9d86-9384-4297-8e6f-5ce7ecd25a95',  20879.46::NUMERIC),
    ('sale-ipv-1794624142116',                   600.00::NUMERIC),
    ('a81f6873-17f6-4df7-a99e-771d011eb519', 103566.86::NUMERIC),
    ('sale-ai-pos-1795881506581-0ukk',         80656.29::NUMERIC),
    ('sale-ai-pos-1795961306639-qtzd',        143479.35::NUMERIC),
    ('ff106ec4-9f52-4d1a-abff-d5d981011b1f',    7977.12::NUMERIC),
    ('63630572-ee79-4eab-8413-4ddd787f29b2',   11554.39::NUMERIC),
    ('81919d9d-bf9e-42ad-bb24-190d0776a264',    2866.33::NUMERIC),
    ('e4fe2953-f13d-47cd-ba8c-428aed500fa8',   27739.84::NUMERIC),
    ('e1437e32-555b-40ae-a9db-8fdeaf8d253e',    4408.59::NUMERIC),
    ('sale-ai-pos-1795910359996-34i7',         63139.66::NUMERIC),
    ('6972b5d3-7f82-4ae2-80ab-d22cff121579',   32335.21::NUMERIC),
    ('31680904-6bb2-496e-b006-6d4c54b3e73a',   35883.50::NUMERIC),
    ('34184642-c0d0-41e0-8afc-dfcf14d6b08e',   31779.84::NUMERIC),
    ('08403418-343f-4365-b6cc-730d2325c97d',   50738.87::NUMERIC),
    ('11b57dbb-21c0-4766-bfbc-2dad5433d0cb',   22745.19::NUMERIC),
    ('356557b4-5180-459b-a88a-0c045ca266fd',    2303.78::NUMERIC)
)
UPDATE public.sales s
   SET data = jsonb_set(
         jsonb_set(
           jsonb_set(
             jsonb_set(
               COALESCE(s.data, '{}'::jsonb),
               '{totalCostCUP}',
               to_jsonb(cs.real_cogs),
               true
             ),
             '{costoVentaFifoReal}',
             to_jsonb(cs.real_cogs),
             true
           ),
           '{grossProfitCUP}',
           to_jsonb(ROUND((COALESCE((s.data->>'subtotal')::NUMERIC, (s.data->>'totalAmount')::NUMERIC, 0) - cs.real_cogs)::NUMERIC, 2)),
           true
         ),
         '{grossProfitMarginPct}',
         to_jsonb(
           CASE
             WHEN COALESCE((s.data->>'subtotal')::NUMERIC, (s.data->>'totalAmount')::NUMERIC, 0) > 0
             THEN ROUND((((COALESCE((s.data->>'subtotal')::NUMERIC, (s.data->>'totalAmount')::NUMERIC, 0) - cs.real_cogs) / COALESCE((s.data->>'subtotal')::NUMERIC, (s.data->>'totalAmount')::NUMERIC, 1)) * 100)::NUMERIC, 1)
             ELSE 0
           END
         ),
         true
       ),
       updated_at = timezone('utc'::text, now())
  FROM corrected_sales cs
 WHERE s.id = cs.sale_id;


-- ==============================================================================
-- BLOQUE 3: ANULACIÓN CONTABLE DE LA VENTA FANTASMA `POS-IA-6589`
--           ($2,040 CUP, costo $0 en Almacén Central, 2026-11-29)
-- ==============================================================================
UPDATE public.sales
   SET status = 'anulada',
       is_cancelled = true,
       cancelled_at = timezone('utc'::text, now()),
       data = COALESCE(data, '{}'::jsonb) || jsonb_build_object(
         'status', 'cancelled',
         'isCancelled', true,
         'cancelledAt', timezone('utc'::text, now()),
         'cancellationReason', 'Anulación por auditoría contable 2026-11-29: venta fantasma POS-IA-6589 ($2,040 CUP, costo $0 en Almacén Central)'
       ),
       updated_at = timezone('utc'::text, now())
 WHERE id = 'sale-ai-pos-1795956067216-qjiy';


-- ==============================================================================
-- BLOQUE 4: LIMPIEZA DE 2 EGRESOS HUÉRFANOS EN `cash_reports` Y NORMALIZACIÓN
--           DE REGISTROS `egreso_compra_sucursal`
-- ==============================================================================
UPDATE public.cash_reports
   SET status = 'cancelled',
       is_cancelled = true,
       cancelled_at = timezone('utc'::text, now()),
       data = COALESCE(data, '{}'::jsonb) || jsonb_build_object(
         'status', 'cancelled',
         'isCancelled', true,
         'cancelledAt', timezone('utc'::text, now()),
         'cancellationReason', 'Anulación por auditoría contable 2026-11-29: egreso huérfano de compra eliminada'
       ),
       updated_at = timezone('utc'::text, now())
 WHERE id IN (
   'cash-exp-purch-1794598774186',
   'cash-exp-purch-1795319110940'
 );

-- Evitar que los egresos de compras vigentes aparezcan como faltante negativo (-$975k) en arqueos
UPDATE public.cash_reports
   SET difference = 0,
       data = jsonb_set(
         jsonb_set(
           COALESCE(data, '{}'::jsonb),
           '{difference}',
           '0'::jsonb,
           true
         ),
         '{recordKind}',
         '"egreso_compra_sucursal"'::jsonb,
         true
       ),
       updated_at = timezone('utc'::text, now())
 WHERE (id LIKE 'cash-exp-%' OR data->>'tipo' = 'egreso_compra_sucursal')
   AND COALESCE(status, '') <> 'cancelled';


-- ==============================================================================
-- BLOQUE 5: CORRECCIÓN DEL TURNO NOCTURNO `shift-1795625239092-shs8p`
--           (25/11 → 27/11 en Ranchón Hotel Cmg; venta de $27,640 del 26/11)
--           Fondo inicial: $150 | Ventas: $27,640 | Esperado: $27,790
--           Contado: $28,130 | Diferencia real: +$340 (antes: +$27,980 falso)
-- ==============================================================================
UPDATE public.work_shifts
   SET total_sales_amount = 27640,
       expected_cash_in_drawer = 27790,
       difference = 340,
       closing_status = 'Sobrante',
       data = COALESCE(data, '{}'::jsonb) || jsonb_build_object(
         'totalSalesAmount', 27640,
         'totalGrossSales', 27640,
         'cashSales', 27640,
         'totalSalesCount', 1,
         'expectedCash', 27790,
         'expectedCashInDrawer', 27790,
         'difference', 340,
         'closingStatus', 'Sobrante',
         'auditNote', 'Recalculado por auditoría contable 2026-11-29: incluye venta 11b57dbb ($27,640) del turno nocturno 25/11-26/11'
       ),
       updated_at = timezone('utc'::text, now())
 WHERE id = 'shift-1795625239092-shs8p';


-- ==============================================================================
-- BLOQUE 6: UNIFICACIÓN FISCAL (SIN IVA EN POS) Y DEDUPLICACIÓN DE PRESENTACIONES
--   • settings-biz-main: enableTax = false y taxConfig.enabled = false
--   • Elimina 2 duplicados exactos en productPresentations:
--       - prs-1795561466897 (duplica CIGARRO VESS SUELTO)
--       - prs-1795561416427 (duplica CIGARRO HUPMAN CON FILTRO SUELTO)
-- ==============================================================================
UPDATE public.settings
   SET raw_data = jsonb_set(
         jsonb_set(
           jsonb_set(
             COALESCE(raw_data, '{}'::jsonb),
             '{enableTax}',
             'false'::jsonb,
             true
           ),
           '{taxConfig,enabled}',
           'false'::jsonb,
           true
         ),
         '{productPresentations}',
         COALESCE(
           (
             SELECT jsonb_agg(elem)
               FROM jsonb_array_elements(COALESCE(raw_data->'productPresentations', '[]'::jsonb)) AS elem
              WHERE COALESCE(elem->>'id', '') NOT IN (
                'prs-1795561466897',
                'prs-1795561416427'
              )
           ),
           '[]'::jsonb
         ),
         true
       ),
       updated_at = timezone('utc'::text, now())
 WHERE id = 'settings-biz-main';


-- ==============================================================================
-- BLOQUE 7: HIGIENE DE RECETA HUÉRFANA Y TASA USD EQUIVALENTE (970 CUP/USD)
--   • Desactiva receta huérfana rec-1794382328936 (SALCHICHA 340G SUELTA)
--   • Actualiza equivalencia USD en ventas IA con tasa 320 → 970 (sin tocar CUP)
-- ==============================================================================
UPDATE public.recipes
   SET active = false,
       raw_data = COALESCE(raw_data, '{}'::jsonb) || jsonb_build_object(
         'active', false,
         'archivedByAudit', true,
         'auditNote', 'Desactivada por auditoría contable 2026-11-29: receta huérfana sin insumo vinculado'
       ),
       updated_at = timezone('utc'::text, now())
 WHERE id = 'rec-1794382328936';

UPDATE public.sales
   SET data = jsonb_set(
         jsonb_set(
           COALESCE(data, '{}'::jsonb),
           '{exchangeRateUsed}',
           '970'::jsonb,
           true
         ),
         '{amountUSD}',
         to_jsonb(ROUND((COALESCE((data->>'totalAmount')::NUMERIC, (data->>'amountCUP')::NUMERIC, 0) / 970.0)::NUMERIC, 2)),
         true
       ),
       updated_at = timezone('utc'::text, now())
 WHERE COALESCE((data->>'exchangeRateUsed')::NUMERIC, 0) IN (320, 350);

COMMIT;


-- ==============================================================================
-- BLOQUE 8 (OPCIONAL — COMENTADO PARA REVISIÓN MANUAL DEL ADMINISTRADOR)
-- Turno abierto rezagado del 27/11/2026 en Ranchón Hotel Cmg:
--   id: shift-1795811698978-q7ii8 | fondo inicial: $150 | ventas asociadas: $0
-- Descomenta y ejecuta SOLO si confirmas que ese turno quedó abierto por error:
-- ==============================================================================
-- UPDATE public.work_shifts
--    SET status = 'closed',
--        closed_at = timezone('utc'::text, now()),
--        total_sales_amount = 0,
--        expected_cash_in_drawer = 150,
--        actual_counted_cash = 150,
--        difference = 0,
--        closing_status = 'Cuadrado',
--        data = COALESCE(data, '{}'::jsonb) || jsonb_build_object(
--          'status', 'closed',
--          'closedAt', timezone('utc'::text, now()),
--          'actualCountedCash', 150,
--          'expectedCash', 150,
--          'difference', 0,
--          'closingStatus', 'Cuadrado',
--          'notes', 'Cierre administrativo por auditoría contable 2026-11-29 (turno rezagado sin ventas)'
--        ),
--        updated_at = timezone('utc'::text, now())
--  WHERE id = 'shift-1795811698978-q7ii8'
--    AND status = 'open';


-- ==============================================================================
-- [9] POST-VERIFICACIÓN (SOLO LECTURA — EJECUTAR TRAS EL COMMIT)
-- ==============================================================================
-- 1) Debe devolver 0 filas (inventory sincronizado 100% desde branch_inventory):
SELECT i.id, i.name, i.current_stock AS inv_stock, COALESCE(SUM(bi.current_stock), 0) AS real_bi_stock
  FROM public.inventory i
  LEFT JOIN public.branch_inventory bi ON bi.item_id = i.id
 GROUP BY i.id, i.name, i.current_stock
HAVING ABS(COALESCE(i.current_stock, 0) - COALESCE(SUM(bi.current_stock), 0)) > 0.001;

-- 2) Valoración corregida de RON BARTOLOME 1LT ($36,163.78) y RON AÑEJO RITUAL 700ML ($176,920.00):
SELECT id, name, current_stock, (data->>'totalValue')::NUMERIC AS total_value_cup, data->'branchStock' AS branch_stock
  FROM public.inventory
 WHERE name ILIKE '%BARTOLOME%' OR name ILIKE '%RITUAL%';

-- 3) Verificar ventas corregidas y anulación de POS-IA-6589:
SELECT id, data->>'saleNumber' AS sale_num, status,
       (data->>'totalAmount')::NUMERIC AS total_cup,
       (data->>'totalCostCUP')::NUMERIC AS cogs_cup,
       (data->>'grossProfitCUP')::NUMERIC AS gross_profit_cup
  FROM public.sales
 WHERE id IN (
   '5b4b9d86-9384-4297-8e6f-5ce7ecd25a95',
   'sale-ipv-1794624142116',
   'a81f6873-17f6-4df7-a99e-771d011eb519',
   'sale-ai-pos-1795881506581-0ukk',
   'sale-ai-pos-1795961306639-qtzd',
   'sale-ai-pos-1795956067216-qjiy'
 )
 ORDER BY id;

-- 4) Verificar turno nocturno corregido y configuración fiscal unificada:
SELECT id, date, status, total_sales_amount, expected_cash_in_drawer, actual_counted_cash, difference
  FROM public.work_shifts
 WHERE id = 'shift-1795625239092-shs8p';

SELECT id, raw_data->>'enableTax' AS enable_tax, raw_data->'taxConfig'->>'enabled' AS tax_cfg_enabled,
       jsonb_array_length(COALESCE(raw_data->'productPresentations', '[]'::jsonb)) AS presentations_count
  FROM public.settings
 WHERE id = 'settings-biz-main';
