-- Preparación; NO aplicar a un destino existente sin aprobación/revisión de sus ACL.
-- psql -X -v ON_ERROR_STOP=1 -v rol_web=vidasys_web -v base=BASE_NUEVA -f deploy/privilegios_web.sql
-- Conectar como propietario DDL. El rol web debe existir, sin pertenecer al rol DDL.
-- Crear el rol y fijar contraseña en terminal privada mediante \password, nunca en este archivo.
BEGIN;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE :"base" TO :"rol_web";
GRANT USAGE ON SCHEMA public TO :"rol_web";
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM :"rol_web";
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM :"rol_web";
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM :"rol_web";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO :"rol_web";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO :"rol_web";
GRANT EXECUTE ON FUNCTION estudiante_esta_solvente(bigint,date) TO :"rol_web";
GRANT EXECUTE ON FUNCTION recalcular_estado_obligacion(bigint) TO :"rol_web";
-- Los triggers existentes invocan funciones con el contrato probado; no se concede DDL.
REVOKE INSERT, UPDATE, DELETE ON django_migrations FROM :"rol_web";
REVOKE UPDATE, DELETE ON django_admin_log FROM :"rol_web";
REVOKE UPDATE, DELETE, TRUNCATE ON core_eventoauditoria FROM :"rol_web";
REVOKE UPDATE, DELETE, TRUNCATE ON financiero_derechograduacion FROM :"rol_web";
REVOKE DELETE, TRUNCATE ON academico_antecedenteacademico, financiero_saldoinicial FROM :"rol_web";
REVOKE UPDATE, DELETE, TRUNCATE ON academico_decisioncontinuidad FROM :"rol_web";
REVOKE DELETE, TRUNCATE ON academico_loteantecedentes FROM :"rol_web";
REVOKE UPDATE, DELETE, TRUNCATE ON academico_validacioncolectiva FROM :"rol_web";
COMMIT;
-- No ALTER DEFAULT PRIVILEGES global: volver a revisar concesiones sobre tablas nuevas
-- tras cada actualización autorizada, manteniendo DDL y ejecución separados.
