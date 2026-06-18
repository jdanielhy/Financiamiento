-- Índices compuestos para optimización de queries frecuentes
-- Ejecutar en PostgreSQL

-- 1. Pagos: filtro por cuota + fecha_pago (reporte mensual/anual)
CREATE INDEX IF NOT EXISTS idx_pagos_cuota_fecha 
ON pagos_detallados (cuota_id, fecha_pago);

-- 2. Financiamientos: filtro por beneficiario_id (lookup rápido)
CREATE INDEX IF NOT EXISTS idx_fin_beneficiario 
ON financiamientos (beneficiario_id);

-- 3. Cuotas: filtro por financiamiento + numero_cuota (ordenamiento, pagos)
CREATE INDEX IF NOT EXISTS idx_cuotas_fin_num 
ON cuotas (financiamiento_id, numero_cuota);

-- 4. Financiamientos: filtro combinado estado + municipio (dashboard, reportes)
CREATE INDEX IF NOT EXISTS idx_fin_estado_mun 
ON financiamientos (estado, municipio);

-- 5. Financiamientos: filtro por cedula_beneficiario (búsquedas, solvencia)
CREATE INDEX IF NOT EXISTS idx_fin_cedula 
ON financiamientos (cedula_beneficiario);

-- 6. Pagos: filtro por registrado_por + fecha_pago (auditoría por usuario)
CREATE INDEX IF NOT EXISTS idx_pagos_user_fecha 
ON pagos_detallados (registrado_por, fecha_pago);

-- 7. Índice parcial para motores (filtro ILIKE en 3 campos)
CREATE INDEX IF NOT EXISTS idx_fin_motor_subtipo 
ON financiamientos (sub_tipo_financiamiento) 
WHERE sub_tipo_financiamiento ILIKE '%MOTOR%';

CREATE INDEX IF NOT EXISTS idx_fin_motor_artes 
ON financiamientos (artes_de_pesca) 
WHERE artes_de_pesca ILIKE '%MOTOR%';

CREATE INDEX IF NOT EXISTS idx_fin_motor_descripcion 
ON financiamientos (descripcion_insumo) 
WHERE descripcion_insumo ILIKE '%MOTOR%';

-- 8. Cuotas: filtro por estado_cuota + financiamiento_id (dashboard deudores)
CREATE INDEX IF NOT EXISTS idx_cuotas_estado_fin 
ON cuotas (estado_cuota, financiamiento_id);

-- 9. Beneficiarios: búsqueda por nombre + cedula (autocomplete)
CREATE INDEX IF NOT EXISTS idx_ben_nombre_cedula 
ON beneficiarios (nombre, cedula);

-- 10. Logs: auditoría por fecha + usuario
CREATE INDEX IF NOT EXISTS idx_logs_fecha_user 
ON logs (fecha DESC, usuario_id);