-- ==============================================================================
-- BistroConta: Procedimiento Almacenado de Registro de Lotes de Producción
-- Versión Hardened (2026-11-29):
--   1. Conversión automática de unidades (g↔kg, mg↔g, ml↔L, cl↔L, oz↔g, lb↔kg)
--   2. Bloqueo pesimista FOR UPDATE en branch_inventory y filtro por tenant_id
--   3. branch_inventory es la ÚNICA fuente de verdad del stock real:
--      siempre actualiza branch_inventory primero y luego proyecta hacia
--      inventory (current_stock, data.branchStock, data.totalValue y cost_cup)
-- ==============================================================================

CREATE OR REPLACE FUNCTION public._bistro_unit_conversion_factor(
  p_from_unit TEXT,
  p_to_unit TEXT
)
RETURNS NUMERIC
LANGUAGE plpgsql
IMMUTABLE
AS $$
DECLARE
  v_from TEXT := lower(trim(COALESCE(p_from_unit, '')));
  v_to   TEXT := lower(trim(COALESCE(p_to_unit, '')));
BEGIN
  IF v_from = '' OR v_to = '' OR v_from = v_to THEN
    RETURN 1;
  END IF;

  -- Normalizar alias comunes
  IF v_from IN ('g', 'gr', 'grs', 'gramo', 'gramos') THEN v_from := 'g';
  ELSIF v_from IN ('kg', 'kilo', 'kilos', 'kilogramo', 'kilogramos') THEN v_from := 'kg';
  ELSIF v_from IN ('mg', 'miligramo', 'miligramos') THEN v_from := 'mg';
  ELSIF v_from IN ('lb', 'lbs', 'libra', 'libras') THEN v_from := 'lb';
  ELSIF v_from IN ('oz', 'onza', 'onzas') THEN v_from := 'oz';
  ELSIF v_from IN ('ml', 'cc', 'mililitro', 'mililitros') THEN v_from := 'ml';
  ELSIF v_from IN ('cl', 'centilitro', 'centilitros') THEN v_from := 'cl';
  ELSIF v_from IN ('l', 'lt', 'lts', 'litro', 'litros') THEN v_from := 'l';
  END IF;

  IF v_to IN ('g', 'gr', 'grs', 'gramo', 'gramos') THEN v_to := 'g';
  ELSIF v_to IN ('kg', 'kilo', 'kilos', 'kilogramo', 'kilogramos') THEN v_to := 'kg';
  ELSIF v_to IN ('mg', 'miligramo', 'miligramos') THEN v_to := 'mg';
  ELSIF v_to IN ('lb', 'lbs', 'libra', 'libras') THEN v_to := 'lb';
  ELSIF v_to IN ('oz', 'onza', 'onzas') THEN v_to := 'oz';
  ELSIF v_to IN ('ml', 'cc', 'mililitro', 'mililitros') THEN v_to := 'ml';
  ELSIF v_to IN ('cl', 'centilitro', 'centilitros') THEN v_to := 'cl';
  ELSIF v_to IN ('l', 'lt', 'lts', 'litro', 'litros') THEN v_to := 'l';
  END IF;

  IF v_from = v_to THEN
    RETURN 1;
  END IF;

  -- Familia masa (base: gramos)
  IF v_from IN ('mg', 'g', 'kg', 'oz', 'lb') AND v_to IN ('mg', 'g', 'kg', 'oz', 'lb') THEN
    RETURN (
      CASE v_from
        WHEN 'mg' THEN 0.001
        WHEN 'g'  THEN 1.0
        WHEN 'kg' THEN 1000.0
        WHEN 'oz' THEN 28.349523125
        WHEN 'lb' THEN 453.59237
      END
    ) / (
      CASE v_to
        WHEN 'mg' THEN 0.001
        WHEN 'g'  THEN 1.0
        WHEN 'kg' THEN 1000.0
        WHEN 'oz' THEN 28.349523125
        WHEN 'lb' THEN 453.59237
      END
    );
  END IF;

  -- Familia volumen (base: mililitros)
  IF v_from IN ('ml', 'cl', 'l') AND v_to IN ('ml', 'cl', 'l') THEN
    RETURN (
      CASE v_from
        WHEN 'ml' THEN 1.0
        WHEN 'cl' THEN 10.0
        WHEN 'l'  THEN 1000.0
      END
    ) / (
      CASE v_to
        WHEN 'ml' THEN 1.0
        WHEN 'cl' THEN 10.0
        WHEN 'l'  THEN 1000.0
      END
    );
  END IF;

  -- Unidades discretas o no convertibles automáticamente
  RETURN 1;
END;
$$;

CREATE OR REPLACE FUNCTION public._bistro_sync_inventory_from_branch(
  p_item_id TEXT,
  p_company_id TEXT DEFAULT 'biz-main'
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_bs_json JSONB;
  v_total_stock NUMERIC := 0;
  v_total_value NUMERIC := 0;
  v_inv_data JSONB;
  v_default_cost NUMERIC := 0;
  v_rec RECORD;
  v_b_cost NUMERIC;
BEGIN
  SELECT COALESCE(data, '{}'::jsonb), COALESCE(cost_cup, 0)
    INTO v_inv_data, v_default_cost
    FROM public.inventory
   WHERE id = p_item_id
   LIMIT 1;

  IF NOT FOUND THEN
    RETURN;
  END IF;

  v_bs_json := '{}'::jsonb;
  FOR v_rec IN
    SELECT bi.branch_id, COALESCE(bi.current_stock, 0) AS stk
      FROM public.branch_inventory bi
     WHERE bi.item_id = p_item_id
       AND (bi.tenant_id = p_company_id OR bi.tenant_id IS NULL)
  LOOP
    v_bs_json := jsonb_set(v_bs_json, ARRAY[v_rec.branch_id], to_jsonb(ROUND(v_rec.stk::NUMERIC, 4)), true);
    v_total_stock := v_total_stock + v_rec.stk;
    v_b_cost := COALESCE(
      NULLIF((v_inv_data->'branchCosts'->>v_rec.branch_id)::NUMERIC, 0),
      NULLIF((v_inv_data->'branchWeightedCosts'->>v_rec.branch_id)::NUMERIC, 0),
      v_default_cost,
      0
    );
    v_total_value := v_total_value + (GREATEST(0, v_rec.stk) * GREATEST(0, v_b_cost));
  END LOOP;

  UPDATE public.inventory
     SET current_stock = ROUND(v_total_stock::NUMERIC, 4),
         data = jsonb_set(
           jsonb_set(
             jsonb_set(
               COALESCE(data, '{}'::jsonb),
               '{branchStock}',
               v_bs_json,
               true
             ),
             '{currentStock}',
             to_jsonb(ROUND(v_total_stock::NUMERIC, 4)),
             true
           ),
           '{totalValue}',
           to_jsonb(ROUND(v_total_value::NUMERIC, 2)),
           true
         ),
         updated_at = timezone('utc'::text, now())
   WHERE id = p_item_id;
END;
$$;

CREATE OR REPLACE FUNCTION public.register_batch_production(
  p_branch_id TEXT,
  p_product_id TEXT,
  p_quantity_produced NUMERIC,
  p_user_id UUID DEFAULT '00000000-0000-0000-0000-000000000000',
  p_company_id TEXT DEFAULT 'biz-main'
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_recipe_row RECORD;
  v_ing JSONB;
  v_raw_ing_id TEXT;
  v_clean_ing_id TEXT;
  v_ing_name TEXT;
  v_ing_type TEXT;
  v_ing_unit TEXT;
  v_dest_unit TEXT;
  v_conv_factor NUMERIC;
  v_unit_qty NUMERIC;
  v_portion_yield NUMERIC := 1;
  v_needed_stock NUMERIC;
  v_current_stock NUMERIC;
  v_bi_row_id TEXT;
  v_inv_record RECORD;
  v_tenant TEXT := COALESCE(NULLIF(TRIM(p_company_id), ''), 'biz-main');
  v_unit_cost NUMERIC := 0;
  v_sell_price NUMERIC := 0;
BEGIN
  IF p_branch_id IS NULL OR TRIM(p_branch_id) = '' OR p_branch_id = 'all' THEN
    RETURN jsonb_build_object(
      'success', false,
      'error', 'Se requiere una sucursal específica (p_branch_id) para registrar producción en serie.'
    );
  END IF;

  IF p_quantity_produced IS NULL OR p_quantity_produced <= 0 THEN
    RETURN jsonb_build_object(
      'success', false,
      'error', 'La cantidad a producir debe ser mayor que cero.'
    );
  END IF;

  -- Obtener la receta principal (filtrada por tenant)
  SELECT * INTO v_recipe_row
  FROM public.recipes
  WHERE id = p_product_id
    AND (tenant_id = v_tenant OR tenant_id IS NULL)
  LIMIT 1;

  IF NOT FOUND THEN
    RETURN jsonb_build_object(
      'success', false,
      'error', 'No se encontró el escandallo / receta con ID: ' || p_product_id
    );
  END IF;

  IF v_recipe_row.raw_data IS NOT NULL AND (v_recipe_row.raw_data->>'portionYield') IS NOT NULL THEN
    v_portion_yield := GREATEST(COALESCE((v_recipe_row.raw_data->>'portionYield')::NUMERIC, 1), 0.0001);
  END IF;

  -- 1. Bloquear (FOR UPDATE) y validar existencias convertidas a la unidad real de la sucursal
  IF v_recipe_row.ingredients IS NOT NULL AND jsonb_typeof(v_recipe_row.ingredients) = 'array' THEN
    FOR v_ing IN SELECT * FROM jsonb_array_elements(v_recipe_row.ingredients)
    LOOP
      v_raw_ing_id := COALESCE(v_ing->>'id', v_ing->>'ingredientId', v_ing->>'inventoryId', '');
      v_clean_ing_id := regexp_replace(v_raw_ing_id, '^(inv_|ing_)', '');
      v_ing_name := COALESCE(v_ing->>'name', v_ing->>'ingredientName', 'Insumo');
      v_ing_type := COALESCE(v_ing->>'type', 'raw_material');
      v_ing_unit := COALESCE(v_ing->>'unit', '');
      v_unit_qty := ABS(COALESCE((v_ing->>'quantity')::NUMERIC, 0));

      IF v_unit_qty > 0 AND v_clean_ing_id <> '' THEN
        SELECT id, name, category, unit, data INTO v_inv_record
        FROM public.inventory
        WHERE (tenant_id = v_tenant OR tenant_id IS NULL)
          AND (id = v_clean_ing_id OR id = v_raw_ing_id OR lower(trim(name)) = lower(trim(v_ing_name)))
        LIMIT 1;

        IF FOUND THEN
          v_clean_ing_id := v_inv_record.id;
          v_ing_name := v_inv_record.name;
          v_dest_unit := COALESCE(NULLIF(v_inv_record.data->'branchUnits'->>p_branch_id, ''), v_inv_record.unit, v_ing_unit);
        ELSE
          v_dest_unit := v_ing_unit;
        END IF;

        v_conv_factor := public._bistro_unit_conversion_factor(v_ing_unit, v_dest_unit);
        v_needed_stock := ROUND((v_unit_qty * (p_quantity_produced / v_portion_yield) * v_conv_factor)::NUMERIC, 4);

        IF v_needed_stock > 0 THEN
          SELECT bi.id::TEXT, COALESCE(bi.current_stock, 0)
            INTO v_bi_row_id, v_current_stock
            FROM public.branch_inventory bi
           WHERE bi.branch_id = p_branch_id
             AND bi.item_id = v_clean_ing_id
             AND (bi.tenant_id = v_tenant OR bi.tenant_id IS NULL)
           ORDER BY bi.updated_at DESC NULLS LAST
           LIMIT 1
           FOR UPDATE;

          v_current_stock := COALESCE(v_current_stock, 0);

          IF v_current_stock < v_needed_stock THEN
            RETURN jsonb_build_object(
              'success', false,
              'error', CASE WHEN v_ing_type = 'elaboration' OR v_inv_record.category = 'Elaboraciones'
                       THEN 'Stock insuficiente de sub-elaboración: '
                       ELSE 'Stock insuficiente de materia prima: ' END ||
                       v_ing_name || ' (Requerido: ' || v_needed_stock || ' ' || COALESCE(v_dest_unit, '') ||
                       ', Disponible: ' || v_current_stock || ')'
            );
          END IF;
        END IF;
      END IF;
    END LOOP;

    -- 2. Descontar insumos en branch_inventory (fuente de verdad) y proyectar hacia inventory
    FOR v_ing IN SELECT * FROM jsonb_array_elements(v_recipe_row.ingredients)
    LOOP
      v_raw_ing_id := COALESCE(v_ing->>'id', v_ing->>'ingredientId', v_ing->>'inventoryId', '');
      v_clean_ing_id := regexp_replace(v_raw_ing_id, '^(inv_|ing_)', '');
      v_ing_name := COALESCE(v_ing->>'name', v_ing->>'ingredientName', 'Insumo');
      v_ing_unit := COALESCE(v_ing->>'unit', '');
      v_unit_qty := ABS(COALESCE((v_ing->>'quantity')::NUMERIC, 0));

      IF v_unit_qty > 0 AND v_clean_ing_id <> '' THEN
        SELECT id, name, unit, data INTO v_inv_record
        FROM public.inventory
        WHERE (tenant_id = v_tenant OR tenant_id IS NULL)
          AND (id = v_clean_ing_id OR id = v_raw_ing_id OR lower(trim(name)) = lower(trim(v_ing_name)))
        LIMIT 1;

        IF FOUND THEN
          v_clean_ing_id := v_inv_record.id;
          v_dest_unit := COALESCE(NULLIF(v_inv_record.data->'branchUnits'->>p_branch_id, ''), v_inv_record.unit, v_ing_unit);
        ELSE
          v_dest_unit := v_ing_unit;
        END IF;

        v_conv_factor := public._bistro_unit_conversion_factor(v_ing_unit, v_dest_unit);
        v_needed_stock := ROUND((v_unit_qty * (p_quantity_produced / v_portion_yield) * v_conv_factor)::NUMERIC, 4);

        IF v_needed_stock > 0 THEN
          UPDATE public.branch_inventory
             SET current_stock = GREATEST(0, ROUND((COALESCE(current_stock, 0) - v_needed_stock)::NUMERIC, 4)),
                 updated_at = timezone('utc'::text, now())
           WHERE branch_id = p_branch_id
             AND item_id = v_clean_ing_id
             AND (tenant_id = v_tenant OR tenant_id IS NULL);

          PERFORM public._bistro_sync_inventory_from_branch(v_clean_ing_id, v_tenant);
        END IF;
      END IF;
    END LOOP;
  END IF;

  v_unit_cost := COALESCE(v_recipe_row.cost_per_portion, v_recipe_row.total_cost, 0);
  v_sell_price := COALESCE(v_recipe_row.selling_price_cup, v_recipe_row.selling_price, v_unit_cost * 1.5);

  -- 3. Incrementar o insertar el producto elaborado primero en branch_inventory (fuente de verdad)
  SELECT bi.id::TEXT
    INTO v_bi_row_id
    FROM public.branch_inventory bi
   WHERE bi.branch_id = p_branch_id
     AND bi.item_id = p_product_id
     AND (bi.tenant_id = v_tenant OR bi.tenant_id IS NULL)
   ORDER BY bi.updated_at DESC NULLS LAST
   LIMIT 1
   FOR UPDATE;

  IF v_bi_row_id IS NOT NULL THEN
    UPDATE public.branch_inventory
       SET current_stock = ROUND((COALESCE(current_stock, 0) + p_quantity_produced)::NUMERIC, 4),
           updated_at = timezone('utc'::text, now())
     WHERE id::TEXT = v_bi_row_id;
  ELSE
    INSERT INTO public.branch_inventory (
      id, branch_id, item_id, tenant_id, current_stock, min_stock, updated_at
    ) VALUES (
      gen_random_uuid(), p_branch_id, p_product_id, v_tenant, ROUND(p_quantity_produced::NUMERIC, 4), 0, timezone('utc'::text, now())
    );
  END IF;

  -- 4. Asegurar producto elaborado en inventory y sincronizar su stock/valoración desde branch_inventory
  INSERT INTO public.inventory (
    id, tenant_id, company_id, name, category, product_type, unit,
    cost_cup, selling_price_cup, current_stock, is_produced_internally, recipe_id, active, data, updated_at
  ) VALUES (
    p_product_id,
    v_tenant,
    v_tenant,
    v_recipe_row.name,
    'Elaboraciones',
    'elaborated',
    'porciones',
    v_unit_cost,
    v_sell_price,
    ROUND(p_quantity_produced::NUMERIC, 4),
    true,
    p_product_id,
    true,
    jsonb_build_object(
      'id', p_product_id,
      'name', v_recipe_row.name,
      'category', 'Elaboraciones',
      'productType', 'elaboracion',
      'isElaboration', true,
      'recipeId', p_product_id,
      'costPerUnit', v_unit_cost,
      'costCUP', v_unit_cost,
      'branchCosts', jsonb_build_object(p_branch_id, v_unit_cost)
    ),
    timezone('utc'::text, now())
  )
  ON CONFLICT (id)
  DO UPDATE SET
    category = 'Elaboraciones',
    is_produced_internally = true,
    recipe_id = p_product_id,
    cost_cup = CASE WHEN EXCLUDED.cost_cup > 0 THEN EXCLUDED.cost_cup ELSE public.inventory.cost_cup END,
    data = jsonb_set(
      COALESCE(public.inventory.data, '{}'::jsonb),
      ARRAY['branchCosts', p_branch_id],
      to_jsonb(CASE WHEN EXCLUDED.cost_cup > 0 THEN EXCLUDED.cost_cup ELSE COALESCE(public.inventory.cost_cup, 0) END),
      true
    ),
    updated_at = timezone('utc'::text, now());

  PERFORM public._bistro_sync_inventory_from_branch(p_product_id, v_tenant);

  RETURN jsonb_build_object('success', true, 'produced', p_quantity_produced, 'branch_id', p_branch_id);
END;
$$;

GRANT EXECUTE ON FUNCTION public.register_batch_production(TEXT, TEXT, NUMERIC, UUID, TEXT) TO anon, authenticated, service_role;
