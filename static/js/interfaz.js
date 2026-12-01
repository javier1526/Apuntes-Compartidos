export const principal = document.querySelector("#contenido-principal");
export const rutas = principal.dataset;
export const buscar = (selector, raiz = document) => raiz.querySelector(selector);

export function rutaApunte(plantilla, id) {
    return plantilla.replace("/0/", `/${encodeURIComponent(id)}/`);
}

export function icono(nombre) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const figura = document.createElementNS(svg.namespaceURI, "use");
    svg.setAttribute("class", "icono");
    svg.setAttribute("aria-hidden", "true");
    figura.setAttribute("href", `${rutas.iconos}#${nombre}`);
    svg.append(figura);
    return svg;
}

export function notificar(texto, error = false) {
    const aviso = buscar("#aviso");
    aviso.dataset.error = String(error);
    buscar(".aviso-icono", aviso).replaceChildren(icono(error ? "alerta" : "check"));
    buscar("#aviso-texto").textContent = texto;
    window.bootstrap.Toast.getOrCreateInstance(aviso, { delay: 4500 }).show();
}

export function mensajeError(error) {
    if (error.estado === 400) return "Revisa los datos que ingresaste.";
    if (error.estado === 401) return "Tu sesión terminó. Inicia sesión para continuar.";
    if (error.estado === 403) return "No tienes permiso para realizar esta acción.";
    if (error.estado === 404) return "El apunte pudo haberse eliminado o tu acceso pudo haber cambiado.";
    if (!error.estado) return "No pudimos conectarnos. Revisa tu conexión e inténtalo otra vez.";
    return "No pudimos completar la solicitud. Inténtalo otra vez.";
}

export function errorVisible(error) {
    return error.name !== "AbortError" && error.estado !== 401;
}

export function validarCampo(entrada, salida, texto = "") {
    salida.textContent = texto;
    salida.hidden = !texto;
    if (texto) entrada.setAttribute("aria-invalid", "true");
    else entrada.removeAttribute("aria-invalid");
}

export function mensajeCampo(error, campo) {
    const valor = error.estado === 400 ? error.datos?.[campo] : "";
    return Array.isArray(valor) ? valor[0] : typeof valor === "string" ? valor : "";
}

export function mostrarEstado({ titulo, texto, figura, enlace, reintentar, enfocar }) {
    buscar("#estado-icono").replaceChildren(icono(figura));
    const encabezado = buscar("#estado-titulo");
    encabezado.textContent = titulo;
    buscar("#estado-texto").textContent = texto;
    const accion = buscar("#estado-enlace");
    accion.hidden = !enlace;
    if (enlace) {
        accion.href = enlace.href;
        accion.textContent = enlace.texto;
    }
    const boton = buscar("#estado-reintentar");
    boton.hidden = !reintentar;
    boton.onclick = reintentar || null;
    buscar("#estado").hidden = false;
    if (enfocar) encabezado.focus();
}

export function redirigirConAviso(destino, resultado) {
    const url = new URL(destino, location.origin);
    url.searchParams.set("resultado", resultado);
    location.assign(url);
}

export function mostrarAvisoPendiente() {
    const url = new URL(location.href);
    const resultado = url.searchParams.get("resultado");
    const mensajes = new Map([
        ["creado", "Apunte creado."],
        ["editado", "Cambios guardados."],
        ["eliminado", "Apunte eliminado."],
    ]);
    if (mensajes.has(resultado)) {
        url.searchParams.delete("resultado");
        history.replaceState(null, "", url);
        notificar(mensajes.get(resultado));
    }
}
