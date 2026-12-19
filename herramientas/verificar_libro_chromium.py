"""Verifica el libro contra una DEMO sintética local. Requiere Playwright solo para pruebas."""
import argparse
import hashlib
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


MEDIR = """() => {
    const tabla = document.querySelector('.cuadricula-notas');
    const region = tabla.closest('.libro-desplazamiento');
    const boton = document.querySelector('#libro button[type=submit]');
    const rect = (n) => n.getBoundingClientRect();
    const cabecera = rect(tabla.tHead);
    const area = rect(region);
    const filas = [...tabla.tBodies[0].rows].filter(f => !f.hidden);
    const visibles = filas.filter(f => {
        const r = rect(f);
        return r.top >= Math.max(cabecera.bottom, area.top) - 1
            && r.bottom <= Math.min(innerHeight, area.bottom) + 1;
    });
    const tolerancia = 1;
    const superpuestas = filas.some(f => [...f.cells].some((c, i) => {
        if (c.matches('.resultado, .libro-estado') && c.scrollWidth > c.clientWidth + tolerancia) return true;
        const campo = c.querySelector('input[type=number]');
        if (campo && (rect(campo).left < rect(c).left - tolerancia
            || rect(campo).right > rect(c).right + tolerancia)) return true;
        const siguiente = f.cells[i + 1];
        return siguiente && rect(c).right > rect(siguiente).left + tolerancia;
    }));
    const b = rect(boton);
    return {
        viewport: [innerWidth, innerHeight],
        escala: visualViewport.scale,
        densidad: devicePixelRatio,
        altura_cabecera: cabecera.height,
        fila: rect(filas[0]).height,
        filas_completas: visibles.length,
        columnas: [...tabla.tHead.rows[0].cells].map(c => rect(c).width),
        campo: [rect(filas[0].querySelector('input[type=number]')).width,
            rect(filas[0].querySelector('input[type=number]')).height],
        desborde_pagina: document.documentElement.scrollWidth - innerWidth,
        desborde_cuadricula: region.scrollWidth - region.clientWidth,
        superpuestas,
        guardar_visible: b.top >= 0 && b.bottom <= innerHeight && b.left >= 0 && b.right <= innerWidth
            && document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2) === boton
    };
}"""


def abrir(pagina, base, curso):
    respuesta = pagina.goto(f'{base}/calificacion/?curso={curso}')
    assert respuesta.status == 200


def validar_escritorio(medidas, cantidad, ampliado):
    assert medidas['escala'] == medidas['densidad'] == 1, medidas
    assert 0 < medidas['altura_cabecera'] <= 60, medidas
    assert 40 <= medidas['fila'] <= 48, medidas
    assert 180 <= medidas['columnas'][0] <= 220, medidas
    assert 40 <= medidas['campo'][0] <= 55 and 28 <= medidas['campo'][1] <= 34, medidas
    assert medidas['desborde_pagina'] <= 1 and not medidas['superpuestas'], medidas
    assert medidas['guardar_visible'], medidas
    if ampliado:
        assert medidas['filas_completas'] >= min(cantidad, 8), medidas


def comprobar_fijos(pagina):
    region = pagina.locator('.libro-desplazamiento')
    medida = region.evaluate("""e => {
      const encabezado = e.querySelector('thead');
      const y = encabezado.getBoundingClientRect().top;
      const celda = e.querySelector('thead .libro-identidad');
      const x = celda.getBoundingClientRect().left;
      e.scrollTop = 132;
      e.scrollLeft = 120;
      const res = {
        vertical: e.scrollTop,
        horizontal: e.scrollLeft,
        y: encabezado.getBoundingClientRect().top - y,
        x: celda.getBoundingClientRect().left - x
      };
      e.scrollTop = 0;
      e.scrollLeft = 0;
      return res;
    }""")
    assert medida['vertical'] > 0 and abs(medida['y']) < 2, medida
    if medida['horizontal'] > 0:
        assert abs(medida['x']) < 2, medida


def probar_edicion(pagina, base, curso):
    pagina.set_viewport_size({"width": 1366, "height": 768})
    abrir(pagina, base, curso)
    otra = pagina.context.new_page()
    abrir(otra, base, curso)
    fila = pagina.locator('#libro tbody tr').nth(19)
    referencia = fila.get_attribute('data-inscripcion')
    campos = fila.locator('input[type=number]')
    campos.first.fill('0')
    campos.first.press('Tab')
    assert campos.nth(1).evaluate('n => document.activeElement === n')
    for campo in campos.all():
        campo.fill('0')
    fila.get_by_role('button', name='Observaciones de', exact=False).click()
    panel = pagina.locator(f'#obs-{referencia}')
    panel.locator('input').fill('Ensayo sin guardar')
    panel.get_by_role('button', name='Cerrar', exact=True).click()
    filtro = pagina.locator('#buscar-estudiante-libro')
    filtro.fill('Persona 02')
    assert not fila.is_visible()
    filtro.fill('')
    assert fila.is_visible()
    pagina.locator('#modo-libro').select_option('individual')
    pagina.locator('#alumno-libro').select_option(referencia)
    pagina.locator('[data-libro-ampliar]').click()
    pagina.locator('[data-libro-ampliar]').click()
    pagina.set_viewport_size({'width': 390, 'height': 844})
    assert campos.first.input_value() == '0'
    fila.get_by_role('button', name='Observaciones de', exact=False).click()
    assert panel.locator('input').input_value() == 'Ensayo sin guardar'
    pagina.keyboard.press('Escape')
    assert not panel.is_visible()
    campos.first.fill('41')
    assert campos.first.evaluate('e => e.validity.rangeOverflow')
    campos.first.fill('0')
    pagina.get_by_role('button', name='Guardar calificaciones provisionales').click()
    assert '1 calificaciones guardadas' in pagina.locator('main').inner_text()
    assert pagina.locator(f'tr[data-inscripcion="{referencia}"] [data-nota]').inner_text() in ('0,00', '0.00')
    assert pagina.locator(f'#obs-{referencia} input').input_value() == 'Ensayo sin guardar'
    viejo = otra.locator(f'tr[data-inscripcion="{referencia}"] input[type=number]')
    for campo in viejo.all():
        campo.fill('1')
    otra.get_by_role('button', name='Guardar calificaciones provisionales').click()
    assert 'No se guardó ninguna calificación' in otra.locator('main').inner_text()
    otra.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path, help='JSON privado con password y un mapa cursos por tamaño')
    parser.add_argument('evidencia', type=Path)
    parser.add_argument('--puerto', type=int, default=18808, metavar='PUERTO')
    parser.add_argument('--chromium', default='/usr/bin/chromium')
    args = parser.parse_args()
    if not 1024 <= args.puerto <= 65535:
        parser.error('Indique un puerto local entre 1024 y 65535.')
    datos = json.loads(args.fixture.read_text())
    base = f'http://127.0.0.1:{args.puerto}'
    args.evidencia.mkdir(parents=True, exist_ok=True)
    resultados = []
    with sync_playwright() as play:
        nav = play.chromium.launch(executable_path=args.chromium, args=['--no-sandbox'])
        contexto = nav.new_context(viewport={'width': 1366, 'height': 768}, device_scale_factor=1)
        pagina = contexto.new_page()
        pagina.goto(f'{base}/login/')
        pagina.locator('[name=numero_usuario]').fill('demo-doc-01')
        pagina.locator('[name=password]').fill(datos['password'])
        pagina.locator('form.login-form button').click()
        assert not pagina.url.endswith('/login/')
        css = pagina.request.get(f'{base}/static/css/calificaciones.css', headers={'Cache-Control': 'no-cache'})
        assert css.ok
        local = Path(__file__).resolve().parents[1] / 'static/css/calificaciones.css'
        assert hashlib.sha256(css.body()).digest() == hashlib.sha256(local.read_bytes()).digest()
        for ancho, alto in ((1366, 768), (1920, 1080)):
            pagina.set_viewport_size({'width': ancho, 'height': alto})
            for cantidad in (1, 10, 30, 50):
                abrir(pagina, base, datos['cursos'][str(cantidad)])
                assert pagina.locator('#libro tbody tr').count() == cantidad
                for ampliado in (False, True):
                    if ampliado:
                        pagina.locator('[data-libro-ampliar]').click()
                    medidas = pagina.evaluate(MEDIR)
                    validar_escritorio(medidas, cantidad, ampliado)
                    assert pagina.locator('.app-sidebar').is_visible() != ampliado
                    resultados.append({'estudiantes': cantidad, 'ampliado': ampliado, **medidas})
                    if (ancho == 1366 and (cantidad != 10 or ampliado)) or (ancho == 1920 and cantidad == 50 and ampliado):
                        modo = 'ampliado' if ampliado else 'normal'
                        pagina.screenshot(path=str(args.evidencia / f'{ancho}-{cantidad}-{modo}.png'))
                    if cantidad == 50 and not ampliado:
                        comprobar_fijos(pagina)
        pagina.set_viewport_size({'width': 390, 'height': 844})
        for cantidad in (1, 10, 30, 50):
            abrir(pagina, base, datos['cursos'][str(cantidad)])
            assert pagina.locator('#modo-libro').input_value() == 'individual'
            assert pagina.locator('#libro tbody tr:visible').count() == 1
            assert pagina.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
            if cantidad == 50:
                pagina.screenshot(path=str(args.evidencia / '390-50-individual.png'))
                pagina.locator('#modo-libro').select_option('tabla')
                assert pagina.locator('.libro-desplazamiento').evaluate('e => e.scrollWidth > e.clientWidth')
                comprobar_fijos(pagina)
        sin_js = nav.new_context(storage_state=pagina.context.storage_state(),
                                 viewport={'width': 1366, 'height': 768}, java_script_enabled=False)
        estatica = sin_js.new_page()
        abrir(estatica, base, datos['cursos']['30'])
        medidas = estatica.evaluate(MEDIR)
        validar_escritorio(medidas, 30, False)
        resultados.append({'estudiantes': 30, 'ampliado': False, 'javascript': False, **medidas})
        estatica.locator('tbody tr').first.get_by_role('button', name='Observaciones de', exact=False).click()
        assert estatica.locator('[popover]:popover-open').is_visible()
        probar_edicion(pagina, base, datos['cursos']['50'])
        nav.close()
    (args.evidencia / 'mediciones.json').write_text(json.dumps(resultados, ensure_ascii=False, indent=2) + '\n')
    print('Verificación de geometría, controles y guardado completada.')


if __name__ == '__main__':
    main()
