// dni.js · Validador de DNI y NIE para la web de SOINU
// Es el «Proyecto: validador de DNI y NIE» del curso de JavaScript (bloque Fundamentos), ya terminado,
// más lo necesario para conectarlo a un formulario.
//
// Uso: en el HTML, cualquier <input> con el atributo data-dni se comprueba solo mientras se escribe:
//   <input name="documento" data-dni required>
// Si el documento no es válido, el formulario no se envía (setCustomValidity) y debajo sale un aviso.

const LETRAS = "TRWAGMYFPDXBNJZSQVHLCKE"

// La letra de control: el resto de dividir el número entre 23 dice su posición en LETRAS
function letraDNI(numero) {
  return LETRAS[numero % 23]
}

// DNI: 8 cifras y la letra que les corresponde
function validarDNI(dni) {
  const limpio = dni.trim().toUpperCase()
  if (!/^\d{8}[A-Z]$/.test(limpio)) return false
  const numero = Number(limpio.slice(0, 8))
  return limpio[8] === letraDNI(numero)
}

// NIE: X, Y o Z, 7 cifras y la letra. La inicial cuenta como 0, 1 o 2 delante de las cifras
function validarNIE(nie) {
  const limpio = nie.trim().toUpperCase()
  if (!/^[XYZ]\d{7}[A-Z]$/.test(limpio)) return false
  const inicial = "XYZ".indexOf(limpio[0])
  const numero = Number(inicial + limpio.slice(1, 8))
  return limpio[8] === letraDNI(numero)
}

// Un documento cualquiera: si empieza por X, Y o Z es un NIE; si no, un DNI
function validarDocumento(documento) {
  const limpio = documento.trim().toUpperCase()
  if ("XYZ".includes(limpio[0])) {
    return validarNIE(limpio)
  }
  return validarDNI(limpio)
}

// Para hacer pruebas: un DNI y un NIE válidos al azar (en la consola del navegador: generarDNI())
function generarDNI() {
  const numero = Math.floor(Math.random() * 100000000)
  return String(numero).padStart(8, "0") + letraDNI(numero)
}

function generarNIE() {
  const inicial = Math.floor(Math.random() * 3)
  const cifras = String(Math.floor(Math.random() * 10000000)).padStart(7, "0")
  return "XYZ"[inicial] + cifras + letraDNI(Number(inicial + cifras))
}

// Conexión con los formularios: cada <input data-dni> de la página
function prepararCampo(campo) {
  const aviso = document.createElement("small")
  aviso.style.display = "block"
  campo.insertAdjacentElement("afterend", aviso)

  function comprobar() {
    const valor = campo.value.trim()
    if (valor === "") {
      campo.setCustomValidity("")
      aviso.textContent = ""
      return
    }
    if (validarDocumento(valor)) {
      campo.setCustomValidity("")
      aviso.textContent = "✔ Documento válido"
      aviso.style.color = "#0b6e62"
    } else {
      campo.setCustomValidity("El DNI o NIE no es válido: revisa las cifras y la letra")
      aviso.textContent = "✘ DNI o NIE no válido"
      aviso.style.color = "#b42318"
    }
  }

  campo.addEventListener("input", comprobar)
  campo.addEventListener("blur", () => {
    campo.value = campo.value.trim().toUpperCase()
    comprobar()
  })
  comprobar()   // por si el formulario vuelve con un valor ya escrito (por ejemplo, al editar)
}

document.addEventListener("DOMContentLoaded", () => {
  for (const campo of document.querySelectorAll("input[data-dni]")) {
    prepararCampo(campo)
  }
})
