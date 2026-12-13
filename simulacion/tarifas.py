"""Solo escenarios históricos de prueba con pagos y beneficios predefinidos."""
from financiero.models import Tarifa


def historicas(conceptos, responsable, inicio):
    for concepto in conceptos:
        Tarifa.objects.get_or_create(concepto=concepto, vigencia=inicio, defaults={
            'importe': '20.00', 'responsable': responsable, 'motivo': 'Simulación histórica ficticia'})
