"""Catálogo institucional y códigos de cuentas, independientes de la nómina privada."""

PERSONAL = (
    ('demo-admin', 'ADMINISTRADOR'),
    ('demo-pastor', 'PASTOR_PRINCIPAL'),
    ('demo-directora', 'DIRECTORA'),
    ('demo-secretaria-general', 'SECRETARIA'),
    ('demo-secretaria-local', 'SECRETARIA'),
)
DOCENTES = tuple(f'{indice:02}' for indice in range(1, 11))

# El último valor es una decisión provisional de capacitación, independiente
# del orden del Excel. Curso.maestro conserva la asignación efectiva por cohorte.
MATERIAS = (
    ('DOCT-I', 'Doctrinas I', '03', 1),
    ('PED-CR', 'Pedagogía Cristiana', '02', 2),
    ('TEO-PA', 'Teología Pastoral', '01', 4),
    ('AT-I', 'Antiguo Testamento I', '04', 1),
    ('CTH', 'Costumbres y Tradiciones Hebreas', '06', 2),
    ('LID', 'Liderazgo', '10', 1),
    ('CHR-H', 'Cristianismo y sus Herejías', '05', 2),
    ('DOCT-II', 'Doctrinas II', '03', 2),
    ('AT-II', 'Antiguo Testamento II', '04', 2),
    ('MET-EV', 'Metodologías de Evangelismo', '09', 2),
    ('HERM', 'Hermenéutica', '05', 1),
    ('HIC', 'Historia de la Iglesia Cristiana', '06', 1),
    ('NT-I', 'Nuevo Testamento I', '04', 3),
    ('TIP-CR', 'Tipologías de Cristo', '07', 3),
    ('ET-REL', 'Ética y Relaciones', '02', 3),
    ('DISC-ESP', 'Disciplinas Espirituales', '08', 1),
    ('DOCT-III', 'Doctrinas III', '03', 3),
    ('CONS-PA', 'Consejería Pastoral', '02', 4),
    ('MIS', 'Misionología', '09', 3),
    ('ORA-HOM', 'Oratoria y Homilética', '02', 4),
    ('CRIST', 'Cristología', '07', 3),
    ('DOCT-IV', 'Doctrinas IV', '03', 4),
    ('NT-II', 'Nuevo Testamento II', '04', 4),
    ('ROM', 'Romanos', '08', 4),
)
