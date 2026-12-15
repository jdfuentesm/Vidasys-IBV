const entradaFoto = document.querySelector('[data-foto-entrada]');
const vistaFoto = document.querySelector('[data-foto-previa]');

if (entradaFoto && vistaFoto) {
    let urlFoto;
    entradaFoto.addEventListener('change', () => {
        if (urlFoto) URL.revokeObjectURL(urlFoto);
        const archivo = entradaFoto.files[0];
        if (!archivo || archivo.size > 5 * 1024 * 1024) {
            vistaFoto.hidden = true;
            vistaFoto.removeAttribute('src');
            return;
        }
        urlFoto = URL.createObjectURL(archivo);
        vistaFoto.src = urlFoto;
        vistaFoto.hidden = false;
    });
}
