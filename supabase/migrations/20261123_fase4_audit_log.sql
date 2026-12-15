-- =============================================================================
-- ContaResto — Fase 4: Bitácora Inmutable de Auditoría Financiera
-- Ejecutar una sola vez en Supabase -> SQL Editor -> Run
-- Script 100% idempotente (append-only: protege la pista de auditoría).
-- =============================================================================

-- 1. Tabla inmutable de eventos financieros críticos
CREATE TABLE IF NOT EXISTS public.accounting_audit_log (
  id TEXT PRIMARY KEY,
  tenant_id TEXT NOT NULL DEFAULT 'biz-main',
  event_type TEXT NOT NULL,
  actor_name TEXT NOT NULL DEFAULT 'Admin',
  period_ym TEXT DEFAULT NULL,
  branch_id TEXT DEFAULT 'all',
  entity_id TEXT DEFAULT NULL,
  summary TEXT NOT NULL DEFAULT '',
  integrity_hash TEXT DEFAULT NULL,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Índices para consulta rápida por fecha, negocio y tipo de evento
CREATE INDEX IF NOT EXISTS idx_accounting_audit_tenant_created
  ON public.accounting_audit_log (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_accounting_audit_tenant_event
  ON public.accounting_audit_log (tenant_id, event_type, created_at DESC);

-- 3. Trigger de inmutabilidad: impide UPDATE o DELETE sobre registros de auditoría
CREATE OR REPLACE FUNCTION public.prevent_audit_log_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'accounting_audit_log es inmutable (solo inserción permitida)';
END;
$$;

DROP TRIGGER IF EXISTS trg_accounting_audit_immutable ON public.accounting_audit_log;
CREATE TRIGGER trg_accounting_audit_immutable
  BEFORE UPDATE OR DELETE ON public.accounting_audit_log
  FOR EACH ROW
  EXECUTE FUNCTION public.prevent_audit_log_mutation();

-- 4. Permisos estrictamente append-only (SELECT + INSERT únicamente) y RLS
REVOKE ALL ON public.accounting_audit_log FROM anon, authenticated;
GRANT SELECT, INSERT ON public.accounting_audit_log TO anon, authenticated, service_role;

ALTER TABLE public.accounting_audit_log ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "bistro_audit_log_select" ON public.accounting_audit_log;
CREATE POLICY "bistro_audit_log_select"
  ON public.accounting_audit_log
  FOR SELECT
  TO anon, authenticated
  USING (tenant_id IS NOT NULL AND TRIM(tenant_id) <> '');

DROP POLICY IF EXISTS "bistro_audit_log_insert" ON public.accounting_audit_log;
CREATE POLICY "bistro_audit_log_insert"
  ON public.accounting_audit_log
  FOR INSERT
  TO anon, authenticated
  WITH CHECK (tenant_id IS NOT NULL AND TRIM(tenant_id) <> '');

-- 5. Recargar caché de esquema PostgREST
NOTIFY pgrst, 'reload schema';
