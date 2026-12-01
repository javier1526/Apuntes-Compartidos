const botonClave = document.querySelector("#mostrar-clave");
const clave = document.querySelector("#id_password");

botonClave.addEventListener("click", () => {
    const mostrar = clave.type === "password";
    clave.type = mostrar ? "text" : "password";
    botonClave.setAttribute("aria-pressed", String(mostrar));
    botonClave.setAttribute("aria-label", mostrar ? "Ocultar contraseña" : "Mostrar contraseña");
});
