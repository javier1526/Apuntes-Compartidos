import { api, ErrorApi } from "./api.js";
import { iniciarAcciones } from "./accesos.js";
import {
    buscar, errorVisible, mensajeCampo, mensajeError, mostrarAvisoPendiente,
    mostrarEstado, notificar, redirigirConAviso, rutaApunte, rutas, validarCampo,
} from "./interfaz.js";

const formatoFecha = new Intl.DateTimeFormat("es-CL", {
    day: "numeric", month: "short", year: "numeric", timeZone: "America/Santiago",
});
const formatoContador = new Intl.NumberFormat("es-CL");

function escribirFecha(nodo, valor) {
    nodo.dateTime = valor;
    nodo.textContent = formatoFecha.format(new Date(valor));
}

function enlaceDetalle(apunte) {
    const url = rutaApunte(rutas.detalle, apunte.id);
    return apunte.es_propietario ? url : url + "?origen=compartidos";
}

function tarjeta(apunte) {
    const fragmento = buscar("#tarjeta-apunte").content.cloneNode(true);
    const titulo = buscar("[data-titulo]", fragmento);
    const editar = buscar("[data-editar-apunte]", fragmento);
    const contenido = apunte.contenido.replace(/\s+/g, " ").trim();
    const caracteres = [...contenido];
    const abrir = buscar("[data-abrir]", fragmento);
    titulo.textContent = apunte.titulo;
    titulo.href = enlaceDetalle(apunte);
    abrir.href = titulo.href;
    abrir.setAttribute("aria-label", `Abrir ${apunte.titulo}`);
    buscar("[data-asignatura]", fragmento).textContent = apunte.asignatura;
    buscar("[data-extracto]", fragmento).textContent = caracteres.length > 155
        ? caracteres.slice(0, 155).join("").trimEnd() + "…"
        : contenido;
    escribirFecha(buscar("[data-fecha]", fragmento), apunte.fecha_modificacion);
    if (apunte.es_propietario) {
        editar.href = rutaApunte(rutas.editar, apunte.id);
        editar.setAttribute("aria-label", `Editar ${apunte.titulo}`);
        editar.hidden = false;
    } else {
        buscar("[data-lectura]", fragmento).hidden = false;
    }
    return fragmento;
}

function mostrarProblema(error, reintentar) {
    if (!errorVisible(error)) return;
    const titulo = {
        403: "Acceso denegado",
        404: "Apunte no disponible",
    }[error.estado] || "No pudimos cargar los datos";
    mostrarEstado({
        titulo, texto: mensajeError(error), figura: "alerta",
        reintentar: error.estado === 403 || error.estado === 404 ? null : reintentar,
        enfocar: rutas.pagina !== "listado",
    });
}

function cargarListado() {
    const formulario = buscar("#buscar-apuntes");
    const entrada = buscar("#busqueda");
    const resultado = buscar("#apuntes");
    const cuenta = buscar("#cantidad-apuntes");
    const skeleton = buscar("#skeleton");
    const carga = buscar("#carga");
    const propios = rutas.tipo === "propios";
    let controlador;
    let espera;
    entrada.value = new URL(location.href).searchParams.get("search") || "";

    async function cargar() {
        controlador?.abort();
        controlador = new AbortController();
        const { signal } = controlador;
        const termino = entrada.value.trim();
        const url = new URL(rutas.api, location.origin);
        url.searchParams.set("tipo", rutas.tipo);
        const paginaActual = new URL(location.href);
        if (termino) {
            url.searchParams.set("search", termino);
            paginaActual.searchParams.set("search", termino);
        } else {
            paginaActual.searchParams.delete("search");
        }
        history.replaceState(null, "", paginaActual);
        resultado.hidden = true;
        skeleton.hidden = false;
        carga.hidden = false;
        cuenta.textContent = "";
        buscar("#estado").hidden = true;

        try {
            const apuntes = await api(url, { signal });
            if (signal.aborted) return;
            cuenta.textContent = formatoContador.format(apuntes.length);
            resultado.replaceChildren(...apuntes.map(tarjeta));
            resultado.hidden = !apuntes.length;
            if (apuntes.length) return;
            mostrarEstado(termino ? {
                titulo: "No encontramos coincidencias",
                texto: "Prueba con otro título o asignatura.",
                figura: "buscar",
            } : propios ? {
                titulo: "Todavía no tienes apuntes",
                texto: "Crea tu primer apunte para empezar a guardar tus ideas.",
                figura: "documento",
                enlace: { href: rutas.nuevo, texto: "Crear mi primer apunte" },
            } : {
                titulo: "Todavía no tienes apuntes compartidos",
                texto: "Los apuntes que compartan contigo aparecerán aquí.",
                figura: "usuarios",
            });
        } catch (error) {
            if (!signal.aborted) mostrarProblema(error, cargar);
        } finally {
            if (!signal.aborted) {
                skeleton.hidden = true;
                carga.hidden = true;
            }
        }
    }

    entrada.addEventListener("input", () => {
        controlador?.abort();
        clearTimeout(espera);
        espera = setTimeout(cargar, 230);
    });
    formulario.addEventListener("submit", (evento) => {
        evento.preventDefault();
        clearTimeout(espera);
        cargar();
    });
    cargar();
}

function marcarOrigen(esPropietario) {
    const tipo = esPropietario ? "propios" : "compartidos";
    const propio = buscar("#nav-propios");
    const compartido = buscar("#nav-compartidos");
    propio.removeAttribute("aria-current");
    compartido.removeAttribute("aria-current");
    (esPropietario ? propio : compartido).setAttribute("aria-current", "page");
    buscar("#ruta-seccion").textContent = esPropietario ? "Mis apuntes" : "Compartidos conmigo";
    const volver = buscar("#volver-detalle");
    volver.href = rutas[tipo];
    buscar("span", volver).textContent = esPropietario ? "Volver a Mis apuntes" : "Volver a Compartidos conmigo";
}

async function cargarDetalle() {
    const carga = buscar("#carga");
    const detalleApi = rutas.api + rutas.id + "/";
    carga.hidden = false;
    buscar("#estado").hidden = true;
    try {
        const apunte = await api(detalleApi);
        marcarOrigen(apunte.es_propietario);
        buscar("#titulo-detalle").textContent = apunte.titulo;
        document.title = apunte.titulo + " | Apuntes Compartidos";
        buscar("#asignatura-detalle").textContent = apunte.asignatura;
        buscar("#contenido-detalle").textContent = apunte.contenido;
        escribirFecha(buscar("#fecha-creacion"), apunte.fecha_creacion);
        escribirFecha(buscar("#fecha-modificacion"), apunte.fecha_modificacion);
        buscar("#detalle-lectura").hidden = apunte.es_propietario;
        buscar("#acciones-dueno").hidden = !apunte.es_propietario;
        buscar("#apunte-detalle").hidden = false;
        if (apunte.es_propietario) iniciarAcciones(apunte, detalleApi);
    } catch (error) {
        mostrarProblema(error, cargarDetalle);
    } finally {
        carga.hidden = true;
    }
}

function iniciarFormulario() {
    const formulario = buscar("#formulario-apunte");
    const informacion = buscar("#error-formulario");
    const guardar = buscar("#guardar-apunte");
    const campos = ["titulo", "asignatura", "contenido"];
    const carga = buscar("#carga");
    const detalleApi = rutas.api + rutas.id + "/";
    let original;

    function actualizarContador(campo) {
        const entrada = formulario.elements[campo];
        const valor = campo === "contenido" ? entrada.value : entrada.value.trim();
        const largo = [...valor].length;
        const limite = Number(entrada.dataset.limite);
        const contador = buscar(`#contador-${campo}`);
        contador.textContent = `${formatoContador.format(largo)} / ${formatoContador.format(limite)}`;
        contador.classList.toggle("excedido", largo > limite);
    }

    for (const campo of campos) {
        const entrada = formulario.elements[campo];
        entrada.addEventListener("input", () => {
            actualizarContador(campo);
            validarCampo(entrada, buscar(`#error-${campo}`));
        });
    }

    async function cargarEdicion() {
        carga.hidden = false;
        buscar("#estado").hidden = true;
        try {
            original = await api(detalleApi);
            if (!original.es_propietario) throw new ErrorApi(403);
            for (const campo of campos) {
                formulario.elements[campo].value = original[campo];
                actualizarContador(campo);
            }
            formulario.hidden = false;
        } catch (error) {
            mostrarProblema(error, cargarEdicion);
        } finally {
            carga.hidden = true;
        }
    }
    if (rutas.id) cargarEdicion();

    formulario.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        if (guardar.disabled) return;
        informacion.hidden = true;
        const datos = Object.fromEntries(campos.map((campo) => [campo, formulario.elements[campo].value]));
        const cambios = campos.filter((campo) => !original || original[campo] !== datos[campo]);
        if (!cambios.length) {
            notificar("No tienes cambios por guardar.");
            return;
        }
        for (const campo of campos) validarCampo(formulario.elements[campo], buscar(`#error-${campo}`));
        guardar.disabled = true;
        buscar("span", guardar).textContent = "Guardando…";
        try {
            const metodo = !original ? "POST" : cambios.length === campos.length ? "PUT" : "PATCH";
            const payload = Object.fromEntries(cambios.map((campo) => [campo, datos[campo]]));
            const apunte = await api(original ? detalleApi : rutas.api, { metodo, datos: payload });
            redirigirConAviso(enlaceDetalle(apunte), original ? "editado" : "creado");
        } catch (error) {
            if (errorVisible(error)) {
                let primero;
                for (const campo of campos) {
                    const mensaje = mensajeCampo(error, campo);
                    if (mensaje) {
                        const entrada = formulario.elements[campo];
                        validarCampo(entrada, buscar(`#error-${campo}`), mensaje);
                        primero ||= entrada;
                    }
                }
                if (primero) primero.focus();
                else {
                    informacion.textContent = mensajeError(error);
                    informacion.hidden = false;
                }
            }
            guardar.disabled = false;
            buscar("span", guardar).textContent = "Guardar apunte";
        }
    });
}

mostrarAvisoPendiente();
if (rutas.pagina === "listado") cargarListado();
if (rutas.pagina === "detalle") cargarDetalle();
if (rutas.pagina === "formulario") iniciarFormulario();
