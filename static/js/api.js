const datosPagina = document.querySelector("#contenido-principal").dataset;
const formularioSalida = document.querySelector("#cerrar-sesion");
const csrf = formularioSalida.elements.csrfmiddlewaretoken.value;
const cicloPagina = new AbortController();
let acceso;
let renovacion;
let saliendo = false;

export class ErrorApi extends Error {
    constructor(estado, datos = {}) {
        super(String(estado));
        this.estado = estado;
        this.datos = datos;
    }
}

function limpiarSesionLocal() {
    saliendo = true;
    acceso = null;
    cicloPagina.abort();
}

function solicitarInicio() {
    if (saliendo) return;
    limpiarSesionLocal();
    const destino = new URL(datosPagina.inicio, location.origin);
    destino.searchParams.set("sesion", "caducada");
    destino.searchParams.set("next", location.pathname + location.search);
    location.assign(destino);
}

async function renovarAcceso() {
    if (saliendo) throw new DOMException("Salida", "AbortError");
    if (renovacion) return renovacion;

    renovacion = (async () => {
        const respuesta = await fetch(datosPagina.puente, {
            method: "POST",
            credentials: "same-origin",
            headers: { "X-CSRFToken": csrf, Accept: "application/json" },
            cache: "no-store",
            signal: cicloPagina.signal,
        });
        if (respuesta.status === 401 || respuesta.status === 403) {
            solicitarInicio();
            throw new ErrorApi(401);
        }
        if (!respuesta.ok) throw new ErrorApi(respuesta.status);
        const datos = await respuesta.json();
        if (saliendo) throw new DOMException("Salida", "AbortError");
        acceso = datos.access;
        return acceso;
    })();
    try {
        return await renovacion;
    } finally {
        renovacion = null;
    }
}

export async function api(url, { metodo = "GET", datos, signal } = {}) {
    const enviar = (token) => {
        if (saliendo) throw new DOMException("Salida", "AbortError");
        const headers = { Authorization: `Bearer ${token}`, Accept: "application/json" };
        if (datos !== undefined) headers["Content-Type"] = "application/json";
        return fetch(url, {
            method: metodo,
            body: datos === undefined ? undefined : JSON.stringify(datos),
            headers,
            cache: "no-store",
            signal: signal || cicloPagina.signal,
        });
    };

    const token = acceso || await renovarAcceso();
    let respuesta = await enviar(token);
    if (respuesta.status === 401) {
        if (acceso === token) acceso = null;
        respuesta = await enviar(acceso || await renovarAcceso());
        if (respuesta.status === 401) solicitarInicio();
    }
    if (!respuesta.ok) {
        const cuerpo = await respuesta.json().catch(() => ({}));
        throw new ErrorApi(respuesta.status, cuerpo);
    }
    return respuesta.status === 204 ? null : respuesta.json();
}

formularioSalida.addEventListener("submit", limpiarSesionLocal);
window.addEventListener("pagehide", limpiarSesionLocal);
window.addEventListener("pageshow", (evento) => {
    if (evento.persisted) location.reload();
});
