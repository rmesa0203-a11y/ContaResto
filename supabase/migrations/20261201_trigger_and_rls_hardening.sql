-- =============================================================================
-- BistroConta — Actualización de Triggers Contables + Endurecimiento RLS
-- Fecha: 2026-12-01
-- Ejecutar en: Supabase Dashboard -> SQL Editor -> Run (como rol postgres/admin)
-- Script 100% idempotente y seguro sobre los datos actuales.
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- 1. ACTUALIZACIÓN DEL TRIGGER DE VENTAS (public.trg_fn_sales_guard)
--    - Lee unitCostAtSale, costAtSale, unitCost, costPerUnit, costCUP y cost
--      para que NUNCA vuelva a omitir productos directos ni inflar utilidad.
--    - Evita colisión de folios NOTA-NNN (no solo NOTA-001).
--    - Mantiene sincronizados totalCostCUP, grossProfitCUP y grossProfitMarginPct.
-- -----------------------------------------------------------------------------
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

  -- Prevenir folios duplicados (NOTA-NNN vacío o repetido en ventas activas)
  IF TG_OP = 'INSERT' AND (
    NEW.sale_number IS NULL
    OR TRIM(NEW.sale_number) = ''
    OR EXISTS (
      SELECT 1 FROM public.sales s
      WHERE s.id <> NEW.id
        AND COALESCE(s.tenant_id, 'biz-main') = COALESCE(NEW.tenant_id, 'biz-main')
        AND COALESCE(s.is_cancelled, false) = false
        AND LOWER(COALESCE(s.status, '')) NOT IN ('cancelled', 'anulada')
        AND s.sale_number = NEW.sale_number
    )
  ) THEN
    SELECT COALESCE(MAX(NULLIF(regexp_replace(sale_number, '^NOTA-(\d+)$', '\1'), '')::int), 0) + 1
    INTO v_next_n
    FROM public.sales
    WHERE COALESCE(tenant_id, 'biz-main') = COALESCE(NEW.tenant_id, 'biz-main')
      AND sale_number ~ '^NOTA-\d+$'
      AND COALESCE(is_cancelled, false) = false
      AND LOWER(COALESCE(status, '')) NOT IN ('cancelled', 'anulada');

    v_new_folio := 'NOTA-' || LPAD(v_next_n::text, 3, '0');
    NEW.sale_number := v_new_folio;
    IF NEW.data IS NOT NULL THEN
      NEW.data := jsonb_set(NEW.data, '{saleNumber}', to_jsonb(v_new_folio), true);
    END IF;
  END IF;

  -- Reconciliar COGS exacto desde itemsList soportando TODAS las claves de costo
  IF NEW.data IS NOT NULL AND jsonb_typeof(NEW.data->'itemsList') = 'array' THEN
    SELECT COALESCE(SUM(
      GREATEST(0, COALESCE(
        NULLIF(elem->>'totalCostCUP', '')::numeric,
        NULLIF(elem->>'totalCost', '')::numeric,
        COALESCE(
          NULLIF(elem->>'unitCostAtSale', '')::numeric,
          NULLIF(elem->>'costAtSale', '')::numeric,
          NULLIF(elem->>'unitCost', '')::numeric,
          NULLIF(elem->>'costPerUnit', '')::numeric,
          NULLIF(elem->>'costCUP', '')::numeric,
          NULLIF(elem->>'cost', '')::numeric,
          0
        ) * COALESCE(NULLIF(elem->>'quantity', '')::numeric, 1)
      ))
    ), 0)
    INTO v_line_cogs
    FROM jsonb_array_elements(NEW.data->'itemsList') AS elem;

    v_hdr_cogs := COALESCE(NULLIF(NEW.data->>'totalCostCUP', '')::numeric, 0);
    IF v_line_cogs > 0 AND ABS(v_hdr_cogs - v_line_cogs) > 0.05 THEN
      v_line_cogs := ROUND(v_line_cogs::numeric, 2);
      v_rev := COALESCE(NEW.total_amount, NULLIF(NEW.data->>'totalAmount', '')::numeric, 0);
      v_gp := ROUND((v_rev - v_line_cogs)::numeric, 2);
      NEW.data := NEW.data || jsonb_build_object(
        'totalCostCUP', v_line_cogs,
        'costoVentaFifoReal', v_line_cogs,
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

-- -----------------------------------------------------------------------------
-- 2. GUARDRAIL: BLOQUEAR EGRESOS DE COMPRA FANTASMA EN cash_reports
--    (Solo permite arqueos reales; bloquea nuevos registros cash-exp-*)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_cash_reports_block_phantom()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF TG_OP = 'INSERT' AND (
    COALESCE(NEW.id, '') LIKE 'cash-exp-%'
    OR COALESCE(NEW.data->>'tipo', '') = 'egreso_compra_sucursal'
    OR COALESCE(NEW.shift, '') = 'Compra / Insumos'
  ) THEN
    RAISE EXCEPTION 'Bloqueado por integridad contable: las compras no pueden registrarse en cash_reports (usar purchases y stock_movements).'
      USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_cash_reports_block_phantom ON public.cash_reports;
CREATE TRIGGER trg_cash_reports_block_phantom
  BEFORE INSERT ON public.cash_reports
  FOR EACH ROW
  EXECUTE FUNCTION public.trg_fn_cash_reports_block_phantom();

-- -----------------------------------------------------------------------------
-- 3. GUARDRAIL: UN SOLO TURNO ABIERTO POR SUCURSAL A NIVEL DE BASE DE DATOS
-- -----------------------------------------------------------------------------
CREATE UNIQUE INDEX IF NOT EXISTS uq_work_shifts_one_open_per_branch
  ON public.work_shifts (COALESCE(tenant_id, 'biz-main'), branch_id)
  WHERE LOWER(COALESCE(status, '')) IN ('open', 'abierto');

-- -----------------------------------------------------------------------------
-- 4. GUARDRAIL: FIRMA integrity_hash OBLIGATORIA EN accounting_audit_log
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.trg_fn_audit_log_ensure_hash()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF NEW.integrity_hash IS NULL OR TRIM(NEW.integrity_hash) = '' THEN
    NEW.integrity_hash := 'md5-bc-' || md5(
      COALESCE(NEW.tenant_id, 'biz-main') || '|' ||
      COALESCE(NEW.event_type, '') || '|' ||
      COALESCE(NEW.actor_name, '') || '|' ||
      COALESCE(NEW.entity_id, '') || '|' ||
      COALESCE(NEW.summary, '') || '|' ||
      COALESCE(NEW.created_at::text, NOW()::text)
    );
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_audit_log_ensure_hash ON public.accounting_audit_log;
CREATE TRIGGER trg_audit_log_ensure_hash
  BEFORE INSERT ON public.accounting_audit_log
  FOR EACH ROW
  EXECUTE FUNCTION public.trg_fn_audit_log_ensure_hash();

-- -----------------------------------------------------------------------------
-- 5. SANEAMIENTO COMPLEMENTARIO DE IDENTIDAD (Propietario Ramon Mesa)
-- -----------------------------------------------------------------------------
UPDATE public.users
   SET name = REPLACE(name, 'Roberto Mesa', 'Ramon Mesa'),
       updated_at = NOW()
 WHERE name ILIKE '%Roberto Mesa%';

UPDATE public.companies
   SET owner_id = '0054a163-ac13-44b8-b2b8-d180e2e7f735'
 WHERE id = 'biz-main'
   AND owner_id IS NULL;

-- -----------------------------------------------------------------------------
-- 6. FUNCIONES HELPER DE SEGURIDAD RLS (SECURITY DEFINER, sin recursión)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.bistro_current_tenant()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT COALESCE(
    (
      SELECT p.company_id
      FROM public.profiles p
      WHERE p.id = auth.uid()
        AND LOWER(COALESCE(p.status, '')) = 'active'
      LIMIT 1
    ),
    (
      SELECT cm.company_id
      FROM public.company_members cm
      WHERE cm.user_id = auth.uid()
        AND LOWER(COALESCE(cm.status, '')) = 'active'
      LIMIT 1
    )
  );
$$;

CREATE OR REPLACE FUNCTION public.bistro_is_active_member(p_tenant TEXT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT auth.uid() IS NOT NULL
     AND p_tenant IS NOT NULL
     AND public.bistro_current_tenant() = p_tenant;
$$;

CREATE OR REPLACE FUNCTION public.bistro_is_admin(p_tenant TEXT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT auth.uid() IS NOT NULL
     AND p_tenant IS NOT NULL
     AND (
       EXISTS (
         SELECT 1 FROM public.profiles p
         WHERE p.id = auth.uid()
           AND p.company_id = p_tenant
           AND LOWER(COALESCE(p.status, '')) = 'active'
           AND LOWER(COALESCE(p.role, '')) IN ('admin', 'administrador', 'owner', 'superadmin', 'gerente')
       )
       OR EXISTS (
         SELECT 1 FROM public.company_members cm
         WHERE cm.user_id = auth.uid()
           AND cm.company_id = p_tenant
           AND LOWER(COALESCE(cm.status, '')) = 'active'
           AND LOWER(COALESCE(cm.role, '')) IN ('admin', 'administrador', 'owner', 'superadmin', 'gerente')
       )
     );
$$;

REVOKE ALL ON FUNCTION public.bistro_current_tenant() FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.bistro_is_active_member(TEXT) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.bistro_is_admin(TEXT) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.bistro_current_tenant() TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.bistro_is_active_member(TEXT) TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.bistro_is_admin(TEXT) TO authenticated, service_role;

-- -----------------------------------------------------------------------------
-- 7. ENDURECIMIENTO TOTAL DE RLS EN LAS 25 TABLAS ACTIVAS
--    - Revoca permisos a rol anon (fin de lectura/escritura sin login).
--    - Elimina TODAS las políticas permisivas previas.
--    - Aplica aislamiento estricto por tenant_id/company_id + RBAC (admin vs cajero).
-- -----------------------------------------------------------------------------
DO $$
DECLARE
  v_tbl TEXT;
  v_pol RECORD;
  v_all_tables TEXT[] := ARRAY[
    'sales', 'purchases', 'expenses', 'cash_reports', 'ipv_reports',
    'work_shifts', 'inventory', 'branch_inventory', 'branch_stock_ledger',
    'stock_movements', 'recipes', 'waste_records', 'pnl_reports',
    'financial_reports', 'payroll', 'settings', 'branches', 'users',
    'profiles', 'company_members', 'companies', 'accounting_audit_log',
    'closed_accounting_periods', 'kitchen_orders', 'terminals'
  ];
BEGIN
  FOREACH v_tbl IN ARRAY v_all_tables LOOP
    IF EXISTS (
      SELECT 1 FROM information_schema.tables
      WHERE table_schema = 'public' AND table_name = v_tbl
    ) THEN
      -- 1) Habilitar RLS
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', v_tbl);

      -- 2) Revocar acceso directo del rol anon
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon', v_tbl);

      -- 3) Conceder permisos base solo a authenticated (filtrados por RLS) y service_role
      IF v_tbl IN ('accounting_audit_log', 'branch_stock_ledger') THEN
        -- Tablas inmutables append-only (prohibido UPDATE y DELETE)
        EXECUTE format('REVOKE UPDATE, DELETE ON TABLE public.%I FROM authenticated', v_tbl);
        EXECUTE format('GRANT SELECT, INSERT ON TABLE public.%I TO authenticated', v_tbl);
      ELSE
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO authenticated', v_tbl);
      END IF;
      EXECUTE format('GRANT ALL ON TABLE public.%I TO service_role', v_tbl);

      -- 4) Limpiar políticas antiguas permisivas para no dejar puertas traseras
      FOR v_pol IN
        SELECT policyname
        FROM pg_policies
        WHERE schemaname = 'public' AND tablename = v_tbl
      LOOP
        EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', v_pol.policyname, v_tbl);
      END LOOP;
    END IF;
  END LOOP;
END $$;

-- 7A. Tablas operativas diarias:
--     Miembros activos leen/crean/actualizan en su tenant; solo ADMIN puede eliminar.
DO $$
DECLARE
  v_tbl TEXT;
  v_op_tables TEXT[] := ARRAY[
    'sales', 'expenses', 'cash_reports', 'ipv_reports', 'work_shifts',
    'inventory', 'branch_inventory', 'stock_movements', 'recipes',
    'waste_records', 'kitchen_orders', 'terminals'
  ];
BEGIN
  FOREACH v_tbl IN ARRAY v_op_tables LOOP
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name=v_tbl) THEN
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR SELECT TO authenticated USING (public.bistro_is_active_member(tenant_id))',
        'rls_select_' || v_tbl, v_tbl
      );
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR INSERT TO authenticated WITH CHECK (public.bistro_is_active_member(tenant_id))',
        'rls_insert_' || v_tbl, v_tbl
      );
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR UPDATE TO authenticated USING (public.bistro_is_active_member(tenant_id)) WITH CHECK (public.bistro_is_active_member(tenant_id))',
        'rls_update_' || v_tbl, v_tbl
      );
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR DELETE TO authenticated USING (public.bistro_is_admin(tenant_id))',
        'rls_delete_' || v_tbl, v_tbl
      );
    END IF;
  END LOOP;
END $$;

-- 7B. Tablas inmutables (append-only): accounting_audit_log y branch_stock_ledger
CREATE POLICY rls_select_audit_log ON public.accounting_audit_log
  FOR SELECT TO authenticated
  USING (public.bistro_is_active_member(tenant_id));

CREATE POLICY rls_insert_audit_log ON public.accounting_audit_log
  FOR INSERT TO authenticated
  WITH CHECK (public.bistro_is_active_member(tenant_id));

CREATE POLICY rls_select_stock_ledger ON public.branch_stock_ledger
  FOR SELECT TO authenticated
  USING (public.bistro_is_active_member(tenant_id));

CREATE POLICY rls_insert_stock_ledger ON public.branch_stock_ledger
  FOR INSERT TO authenticated
  WITH CHECK (public.bistro_is_active_member(tenant_id));

-- 7C. Tablas administrativas y financieras críticas:
--     Miembros activos solo leen (donde aplica); SOLO ADMIN puede crear/editar/eliminar.
--     En payroll y financial_reports/pnl_reports, incluso la lectura se limita a ADMIN.
DO $$
DECLARE
  v_tbl TEXT;
  v_admin_write_tables TEXT[] := ARRAY[
    'purchases', 'settings', 'branches', 'closed_accounting_periods', 'users'
  ];
  v_admin_only_tables TEXT[] := ARRAY[
    'payroll', 'pnl_reports', 'financial_reports'
  ];
BEGIN
  FOREACH v_tbl IN ARRAY v_admin_write_tables LOOP
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name=v_tbl) THEN
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR SELECT TO authenticated USING (public.bistro_is_active_member(tenant_id))',
        'rls_select_' || v_tbl, v_tbl
      );
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR INSERT TO authenticated WITH CHECK (public.bistro_is_admin(tenant_id))',
        'rls_insert_' || v_tbl, v_tbl
      );
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR UPDATE TO authenticated USING (public.bistro_is_admin(tenant_id)) WITH CHECK (public.bistro_is_admin(tenant_id))',
        'rls_update_' || v_tbl, v_tbl
      );
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR DELETE TO authenticated USING (public.bistro_is_admin(tenant_id))',
        'rls_delete_' || v_tbl, v_tbl
      );
    END IF;
  END LOOP;

  FOREACH v_tbl IN ARRAY v_admin_only_tables LOOP
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name=v_tbl) THEN
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR ALL TO authenticated USING (public.bistro_is_admin(tenant_id)) WITH CHECK (public.bistro_is_admin(tenant_id))',
        'rls_admin_only_' || v_tbl, v_tbl
      );
    END IF;
  END LOOP;
END $$;

-- 7D. Tablas de identidad y empresa: profiles, company_members, companies
CREATE POLICY rls_profiles_select ON public.profiles
  FOR SELECT TO authenticated
  USING (
    id = auth.uid()
    OR public.bistro_is_active_member(company_id)
  );

CREATE POLICY rls_profiles_insert_own ON public.profiles
  FOR INSERT TO authenticated
  WITH CHECK (
    id = auth.uid()
    AND LOWER(COALESCE(role, 'cajero')) NOT IN ('admin', 'administrador', 'owner', 'superadmin')
  );

CREATE POLICY rls_profiles_update_admin ON public.profiles
  FOR UPDATE TO authenticated
  USING (public.bistro_is_admin(company_id))
  WITH CHECK (public.bistro_is_admin(company_id));

CREATE POLICY rls_profiles_delete_admin ON public.profiles
  FOR DELETE TO authenticated
  USING (public.bistro_is_admin(company_id));

CREATE POLICY rls_company_members_select ON public.company_members
  FOR SELECT TO authenticated
  USING (
    user_id = auth.uid()
    OR public.bistro_is_active_member(company_id)
  );

CREATE POLICY rls_company_members_admin_write ON public.company_members
  FOR ALL TO authenticated
  USING (public.bistro_is_admin(company_id))
  WITH CHECK (public.bistro_is_admin(company_id));

CREATE POLICY rls_companies_select ON public.companies
  FOR SELECT TO authenticated
  USING (public.bistro_is_active_member(id));

CREATE POLICY rls_companies_admin_update ON public.companies
  FOR UPDATE TO authenticated
  USING (public.bistro_is_admin(id))
  WITH CHECK (public.bistro_is_admin(id));

-- 7E. Restringir ejecución de RPC de inventario atómico solo a authenticated (si existe)
DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.proname = 'adjust_branch_stock_atomic'
  ) THEN
    EXECUTE 'REVOKE EXECUTE ON FUNCTION public.adjust_branch_stock_atomic(TEXT, TEXT, TEXT, NUMERIC, TEXT) FROM PUBLIC, anon';
    EXECUTE 'GRANT EXECUTE ON FUNCTION public.adjust_branch_stock_atomic(TEXT, TEXT, TEXT, NUMERIC, TEXT) TO authenticated, service_role';
  END IF;
END $$;

-- 7F. Sellar tablas backup_*, company_operators y sync_queue (cobertura total de las 31 tablas)
DO $$
DECLARE
  v_tbl TEXT;
  v_extra TEXT[] := ARRAY[
    'backup_branch_inventory', 'backup_branches',
    'backup_inventory', 'backup_recipes',
    'company_operators', 'sync_queue'
  ];
  v_backups TEXT[] := ARRAY[
    'backup_branch_inventory', 'backup_branches',
    'backup_inventory', 'backup_recipes'
  ];
BEGIN
  FOREACH v_tbl IN ARRAY v_extra LOOP
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = v_tbl) THEN
      EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', v_tbl);
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon', v_tbl);
      EXECUTE format('GRANT ALL ON TABLE public.%I TO service_role', v_tbl);
    END IF;
  END LOOP;

  FOREACH v_tbl IN ARRAY v_backups LOOP
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = v_tbl) THEN
      EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', 'rls_admin_only_' || v_tbl, v_tbl);
      EXECUTE format(
        'CREATE POLICY %I ON public.%I FOR ALL TO authenticated USING (public.bistro_is_admin(COALESCE(tenant_id, ''biz-main''))) WITH CHECK (public.bistro_is_admin(COALESCE(tenant_id, ''biz-main'')))',
        'rls_admin_only_' || v_tbl, v_tbl
      );
      EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO authenticated', v_tbl);
    END IF;
  END LOOP;
END $$;

COMMIT;

-- Recargar caché de esquema PostgREST
NOTIFY pgrst, 'reload schema';

-- Verificación rápida de tablas con RLS activo y conteo de políticas
SELECT tablename,
       rowsecurity AS rls_enabled,
       (SELECT COUNT(*) FROM pg_policies p WHERE p.schemaname = 'public' AND p.tablename = t.tablename) AS policy_count
FROM pg_tables t
WHERE schemaname = 'public'
ORDER BY tablename;
