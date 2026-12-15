-- =============================================================================
-- ContaResto — Fase 5: Cierre Total de Auditoría (Soft-Cancel + Period Lock SQL)
-- Ejecutar una sola vez en Supabase -> SQL Editor -> Run
-- Script 100% idempotente y seguro sobre datos existentes.
-- =============================================================================

-- 1. Columnas de anulación contable (soft-cancel) en todas las tablas financieras
DO $$
DECLARE
  tbl TEXT;
  tables TEXT[] := ARRAY[
    'sales', 'expenses', 'purchases', 'waste_records', 'cash_reports', 'ipv_reports'
  ];
BEGIN
  FOREACH tbl IN ARRAY tables LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = 'public' AND table_name = tbl
    ) THEN
      EXECUTE format('ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS is_cancelled BOOLEAN NOT NULL DEFAULT FALSE', tbl);
      EXECUTE format('ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMPTZ DEFAULT NULL', tbl);
    END IF;
  END LOOP;
END $$;

-- 2. Función Trigger de Bloqueo de Períodos Cerrados a nivel PostgreSQL
-- Impide INSERT, UPDATE o DELETE en cualquier mes registrado en closed_accounting_periods,
-- protegiendo la integridad incluso ante dispositivos desactualizados o accesos externos.
CREATE OR REPLACE FUNCTION public.enforce_closed_accounting_period()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
  v_tenant TEXT;
  v_date_raw TEXT;
  v_ym TEXT;
  v_is_locked BOOLEAN := FALSE;
BEGIN
  IF TG_OP = 'DELETE' THEN
    v_tenant := COALESCE(NULLIF(TRIM(to_jsonb(OLD)->>'tenant_id'), ''), 'biz-main');
    v_date_raw := COALESCE(
      NULLIF(TRIM(to_jsonb(OLD)->>'date'), ''),
      NULLIF(TRIM(to_jsonb(OLD)->>'created_at'), '')
    );
  ELSE
    v_tenant := COALESCE(NULLIF(TRIM(to_jsonb(NEW)->>'tenant_id'), ''), 'biz-main');
    v_date_raw := COALESCE(
      NULLIF(TRIM(to_jsonb(NEW)->>'date'), ''),
      NULLIF(TRIM(to_jsonb(OLD)->>'date'), ''),
      NULLIF(TRIM(to_jsonb(NEW)->>'created_at'), '')
    );
  END IF;

  IF v_date_raw IS NOT NULL AND length(v_date_raw) >= 7 THEN
    v_ym := substring(v_date_raw FROM 1 FOR 7);
    IF v_ym ~ '^\d{4}-\d{2}$' THEN
      SELECT EXISTS (
        SELECT 1
          FROM public.closed_accounting_periods cap
         WHERE cap.tenant_id = v_tenant
           AND cap.period_ym = v_ym
      ) INTO v_is_locked;

      IF v_is_locked THEN
        RAISE EXCEPTION 'Período contable % CERRADO en base de datos: operación % rechazada en %',
          v_ym, TG_OP, TG_TABLE_NAME
          USING ERRCODE = 'P0001';
      END IF;
    END IF;
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END;
$$;

-- 3. Instalar el trigger en todas las tablas financieras existentes
DO $$
DECLARE
  tbl TEXT;
  tables TEXT[] := ARRAY[
    'sales', 'expenses', 'purchases', 'waste_records', 'cash_reports', 'ipv_reports'
  ];
BEGIN
  FOREACH tbl IN ARRAY tables LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = 'public' AND table_name = tbl
    ) THEN
      EXECUTE format('DROP TRIGGER IF EXISTS trg_period_lock_%I ON public.%I', tbl, tbl);
      EXECUTE format(
        'CREATE TRIGGER trg_period_lock_%I BEFORE INSERT OR UPDATE OR DELETE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.enforce_closed_accounting_period()',
        tbl, tbl
      );
    END IF;
  END LOOP;
END $$;

-- 4. Recargar caché de esquema PostgREST
NOTIFY pgrst, 'reload schema';
