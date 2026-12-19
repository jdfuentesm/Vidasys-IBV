/* Un solo DOM y formulario por lote; ampliar nunca copia ni reinicia campos. */
(() => {
  document.querySelector('[data-error-docente]')?.focus();
  const filtro = document.querySelector('[data-filtro-docente]');
  if (filtro) {
    filtro.hidden = false;
    const normal = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const panel = document.querySelector('[data-vistas-libro]');
    const libro = document.querySelector('#libro');
    const modo = panel?.querySelector('#modo-libro');
    const alumno = panel?.querySelector('#alumno-libro');
    const filas = [...libro.querySelectorAll('[data-inscripcion]')];
    const actualizar = () => {
      const texto = normal(filtro.querySelector('input').value).trim();
      const coinciden = filas.filter(fila => normal(fila.querySelector('.estudiante').textContent).includes(texto));
      const individual = modo?.value === 'individual';
      if (alumno) {
        const ids = new Set(coinciden.map(fila => fila.dataset.inscripcion));
        [...alumno.options].forEach(opcion => { opcion.hidden = !ids.has(opcion.value); });
        if (!ids.has(alumno.value)) alumno.value = coinciden[0]?.dataset.inscripcion ?? '';
        alumno.closest('label').hidden = !individual;
      }
      libro.classList.toggle('libro-individual', individual);
      filas.forEach(fila => {
        fila.hidden = !coinciden.includes(fila) || (individual && fila.dataset.inscripcion !== alumno.value);
      });
      filtro.querySelector('[data-conteo-docente]').textContent = `${coinciden.length} estudiantes coinciden. El lote no cambia.`;
    };
    if (panel) {
      panel.hidden = false;
      if (window.matchMedia('(max-width: 700px)').matches) modo.value = 'individual';
      panel.addEventListener('change', actualizar);
    }
    filtro.querySelector('input').addEventListener('input', actualizar);
    document.querySelectorAll('[data-ir-estudiante]').forEach(enlace => enlace.addEventListener('click', () => {
      if (alumno) alumno.value = enlace.dataset.irEstudiante;
      filtro.querySelector('input').value = '';
      actualizar();
    }));
    actualizar();
  }
  document.querySelectorAll('#libro,#asistencia').forEach(form => {
    form.addEventListener('invalid', event => {
      const fila = event.target.closest('[data-inscripcion]'); if (fila) {
        const selector = document.querySelector('#alumno-libro');
        if (selector && form.classList.contains('libro-individual')) {
          document.querySelector('#buscar-estudiante-libro').value = '';
          selector.value = fila.dataset.inscripcion;
          selector.dispatchEvent(new Event('change', {bubbles: true}));
        }
        fila.hidden = false;
      }
      const detalle = event.target.closest('[data-componentes]');
      if (detalle?.matches('[popover]:not(:popover-open)')) detalle.showPopover();
    }, true);
    form.addEventListener('submit', event => {
      if (form.dataset.enviando === 'si') { event.preventDefault(); return; }
      form.dataset.enviando = 'si'; form.setAttribute('aria-busy', 'true');
    });
  });
  window.addEventListener('pageshow', () => document.querySelectorAll('#libro,#asistencia').forEach(f => {
    delete f.dataset.enviando; f.removeAttribute('aria-busy');
  }));
})();
