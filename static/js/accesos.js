import { api } from "./api.js";
import {
    buscar, errorVisible, icono, mensajeCampo, mensajeError, notificar,
    redirigirConAviso, rutas, validarCampo,
} from "./interfaz.js";

export function iniciarAcciones(apunte, detalleApi) {
    const modalAccesos = buscar("#modal-accesos");
    const formulario = buscar("#formulario-compartir");
    const correo = buscar("#correo-acceso");
    const errorCorreo = buscar("#error-correo");
    const estado = buscar("#estado-accesos");
    const lista = buscar("#destinatarios");
    const reintentar = buscar("#reintentar-accesos");
    const compartir = buscar("button[type=submit]", formulario);
    let ocupado = false;

    function filaDestinatario(direccion) {
        const fila = document.createElement("li");
        const texto = document.createElement("span");
        const boton = document.createElement("button");
        texto.textContent = direccion;
        boton.type = "button";
        boton.className = "btn boton-peligro-suave";
        boton.textContent = "Revocar";
        boton.setAttribute("aria-label", `Revocar acceso a ${direccion}`);
        boton.addEventListener("click", () => operar("revocar", direccion));
        fila.append(icono("usuarios"), texto, boton);
        return fila;
    }

    async function actualizarDestinatarios() {
        reintentar.hidden = true;
        lista.replaceChildren();
        estado.textContent = "Cargando destinatarios…";
        try {
            const destinatarios = await api(detalleApi + "compartidos/");
            lista.replaceChildren(...destinatarios.map(filaDestinatario));
            estado.textContent = destinatarios.length ? "" : "Este apunte aún no está compartido.";
        } catch (error) {
            if (!errorVisible(error)) return;
            estado.textContent = mensajeError(error);
            reintentar.hidden = false;
        }
    }

    async function conBloqueo(tarea, etiqueta = "Compartir") {
        if (ocupado) return;
        ocupado = true;
        compartir.disabled = true;
        correo.disabled = true;
        reintentar.disabled = true;
        lista.querySelectorAll("button").forEach((boton) => { boton.disabled = true; });
        buscar("span", compartir).textContent = etiqueta;
        try {
            await tarea();
        } finally {
            ocupado = false;
            compartir.disabled = false;
            correo.disabled = false;
            reintentar.disabled = false;
            lista.querySelectorAll("button").forEach((boton) => { boton.disabled = false; });
            buscar("span", compartir).textContent = "Compartir";
        }
    }

    async function operar(accion, direccion) {
        const conceder = accion === "compartir";
        let enfocarCorreo = false;
        await conBloqueo(async () => {
            validarCampo(correo, errorCorreo);
            try {
                await api(detalleApi + accion + "/", { metodo: "POST", datos: { correo: direccion } });
                if (conceder) correo.value = "";
                notificar(conceder ? "Apunte compartido." : "Acceso revocado.");
                await actualizarDestinatarios();
            } catch (error) {
                if (!errorVisible(error)) return;
                const mensaje = mensajeCampo(error, "correo") || mensajeError(error);
                if (conceder && error.estado === 400) {
                    validarCampo(correo, errorCorreo, mensaje);
                    enfocarCorreo = true;
                } else {
                    notificar(mensaje, true);
                }
            }
        }, conceder ? "Compartiendo…" : "Guardando…");
        if (enfocarCorreo) correo.focus();
        else if (!conceder && modalAccesos.classList.contains("show")) {
            buscar("#titulo-destinos").focus();
        }
    }

    modalAccesos.addEventListener("show.bs.modal", () => {
        validarCampo(correo, errorCorreo);
        conBloqueo(actualizarDestinatarios);
    });
    modalAccesos.addEventListener("shown.bs.modal", () => {
        if (!correo.disabled) correo.focus();
    });
    buscar("#titulo-destinos").tabIndex = -1;
    correo.addEventListener("input", () => validarCampo(correo, errorCorreo));
    reintentar.addEventListener("click", () => conBloqueo(actualizarDestinatarios));
    formulario.addEventListener("submit", (evento) => {
        evento.preventDefault();
        operar("compartir", correo.value);
    });

    const eliminar = buscar("#confirmar-eliminar");
    const errorEliminar = buscar("#error-eliminar");
    const modalEliminar = buscar("#modal-eliminar");
    buscar("#apunte-a-eliminar").textContent = apunte.titulo;
    modalEliminar.addEventListener("shown.bs.modal", () => {
        errorEliminar.hidden = true;
        buscar(".modal-footer [data-bs-dismiss]", modalEliminar).focus();
    });
    eliminar.addEventListener("click", async () => {
        if (eliminar.disabled) return;
        eliminar.disabled = true;
        buscar("span", eliminar).textContent = "Eliminando…";
        errorEliminar.hidden = true;
        try {
            await api(detalleApi, { metodo: "DELETE" });
            redirigirConAviso(rutas.propios, "eliminado");
        } catch (error) {
            if (errorVisible(error)) {
                errorEliminar.textContent = mensajeError(error);
                errorEliminar.hidden = false;
            }
            eliminar.disabled = false;
            buscar("span", eliminar).textContent = "Eliminar apunte";
        }
    });
}
