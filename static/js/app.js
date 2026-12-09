// Comportamiento común. Sin dependencias además de HTMX.
(function () {
  "use strict";

  // --- Modal ---------------------------------------------------------------
  // Las vistas devuelven el contenido del modal en #modal-contenido; aquí se abre.
  const modal = document.getElementById("modal");
  if (modal) {
    document.body.addEventListener("htmx:afterSwap", function (evento) {
      if (evento.detail.target.id === "modal-contenido" && !modal.open) {
        modal.showModal();
      }
    });
    modal.addEventListener("click", function (evento) {
      if (evento.target.closest("[data-cerrar-modal]") || evento.target === modal) {
        modal.close();
      }
    });
  }

  // --- Ventanas de ayuda escritas en la página ---------------------------
  // Un botón con data-abrir-modal="id" abre el <dialog> con ese id.
  document.body.addEventListener("click", function (evento) {
    const boton = evento.target.closest("[data-abrir-modal]");
    if (boton) {
      const dialogo = document.getElementById(boton.dataset.abrirModal);
      if (dialogo && !dialogo.open) dialogo.showModal();
      return;
    }
    const dialogo = evento.target.closest("dialog:not(#modal)");
    if (dialogo && (evento.target.closest("[data-cerrar-modal]") || evento.target === dialogo)) {
      dialogo.close();
    }
  });

  // --- Mensajes: los de éxito se van solos; todos se pueden cerrar ------
  const quitar = function (mensaje) {
    mensaje.classList.add("saliendo");
    setTimeout(function () {
      const lista = mensaje.parentElement;
      mensaje.remove();
      if (lista && !lista.children.length) lista.remove();
    }, 400);
  };
  // Se van cuando la barra de tiempo termina; pasar el mouse la detiene.
  document.querySelectorAll(".mensajes li[data-se-va]").forEach(function (mensaje) {
    const barra = mensaje.querySelector(".barra-tiempo");
    if (barra) barra.addEventListener("animationend", function () { quitar(mensaje); });
    else setTimeout(function () { quitar(mensaje); }, 6000);
  });
  document.body.addEventListener("click", function (evento) {
    const boton = evento.target.closest(".cerrar-mensaje");
    if (boton) quitar(boton.closest("li"));
  });

  // --- Filtros que cambian toda la página (p. ej. el día de las ventas) ---
  document.body.addEventListener("change", function (evento) {
    const campo = evento.target.closest("[data-recargar]");
    if (!campo || !campo.form) return;
    const parametros = new URLSearchParams(new FormData(campo.form));
    for (const [clave, valor] of [...parametros]) if (!valor) parametros.delete(clave);
    window.location.search = parametros.toString();
  });

  // --- Resaltar los filtros que están en uso ------------------------------
  document.body.addEventListener("input", function (evento) {
    const filtro = evento.target.closest(".filtros .filtro");
    if (filtro && !evento.target.hasAttribute("data-recargar")) {
      filtro.classList.toggle("activo", Boolean(evento.target.value));
    }
  });

  // --- Avisar si un formulario tiene cambios sin guardar ------------------
  document.querySelectorAll("form[data-avisar-cambios]").forEach(function (form) {
    const barra = form.querySelector(".barra-guardar");
    const estado = barra && barra.querySelector(".estado-cambios");
    if (!barra || !estado) return;
    const inicial = new URLSearchParams(new FormData(form)).toString();
    form.addEventListener("input", function () {
      const cambio = new URLSearchParams(new FormData(form)).toString() !== inicial;
      barra.classList.toggle("con-cambios", cambio);
      estado.textContent = cambio ? estado.dataset.conCambios : estado.dataset.sinCambios;
    });
  });

  // --- Errores de red o del servidor -------------------------------------
  document.body.addEventListener("htmx:responseError", function () {
    window.alert("No se pudo completar la acción. Intenta de nuevo.");
  });
  document.body.addEventListener("htmx:sendError", function () {
    window.alert("No hay conexión con FullStock. ¿Está abierto el programa?");
  });

  // --- Bloqueo por inactividad -------------------------------------------
  // El servidor cierra la sesión tras N minutos sin peticiones. Al cumplirse
  // ese tiempo se recarga la página, y la recarga lleva a la pantalla de entrada.
  const minutos = Number(document.body.dataset.minutosInactividad || 0);
  if (minutos > 0) {
    let temporizador;
    const reiniciar = function () {
      clearTimeout(temporizador);
      temporizador = setTimeout(function () { window.location.reload(); }, minutos * 60000 + 5000);
    };
    document.body.addEventListener("htmx:afterRequest", reiniciar);
    reiniciar();
  }

  // --- Mostrar el bloque de cliente cuando la venta es fiada -------------
  document.body.addEventListener("change", function (evento) {
    if (evento.target.matches("[data-alterna]")) {
      const destino = document.getElementById(evento.target.dataset.alterna);
      if (destino) destino.classList.toggle("oculto", !evento.target.checked);
    }
  });
})();
