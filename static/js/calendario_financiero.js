const selectorCiclo = document.querySelector('#id_ciclo');
const primeraMensualidad = document.querySelector('#id_primer_mes');

if (selectorCiclo && primeraMensualidad) {
    let sugerencia = selectorCiclo.selectedOptions[0]?.dataset.primerMes;
    selectorCiclo.addEventListener('change', () => {
        const anterior = sugerencia;
        sugerencia = selectorCiclo.selectedOptions[0]?.dataset.primerMes;
        if (!primeraMensualidad.value || primeraMensualidad.value === anterior) {
            primeraMensualidad.value = sugerencia || '';
        }
    });
}
