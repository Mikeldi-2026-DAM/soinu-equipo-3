import os
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator

DB_PATH = os.environ.get("SOINU_DB", "soinu.db")

CANTIDAD_MINIMA = 1
CORREO_VALIDO = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
LETRAS = "TRWAGMYFPDXBNJZSQVHLCKE"

ENTRADAS_INICIALES = [
    (
        1,
        "General · 1 día",
        "Acceso al recinto un día a elegir.",
        "Acceso a todos los escenarios durante un día (sábado o domingo), "
        "de 17:00 al cierre. Se puede salir y volver a entrar con la pulsera.",
        35.0,
        200,
        200,
        6,
    ),
    (
        2,
        "Abono 2 días",
        "Sábado y domingo con una sola pulsera.",
        "Acceso a todos los escenarios los dos días del festival. "
        "Sale más barato que comprar dos entradas generales.",
        60.0,
        100,
        100,
        4,
    ),
    (
        3,
        "Adaptada",
        "Plataforma accesible y acompañante gratis.",
        "Para personas con movilidad reducida o discapacidad. Incluye sitio en la "
        "plataforma accesible frente al escenario principal y entrada gratuita para "
        "un acompañante (no hace falta comprarla).",
        35.0,
        20,
        20,
        2,
    ),
    (
        4,
        "VIP",
        "Zona VIP, barra propia y aparcamiento.",
        "Los dos días, con acceso a la zona VIP (barra y baños propios), "
        "entrada rápida y plaza de aparcamiento. Plazas muy limitadas.",
        120.0,
        5,
        5,
        2,
    ),
]


def conectar() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def crear_tablas():
    with closing(conectar()) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                apellidos TEXT NOT NULL,
                correo TEXT NOT NULL UNIQUE,
                documento TEXT NOT NULL UNIQUE,
                fecha_alta TEXT NOT NULL,
                activo INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS entradas (
                id INTEGER PRIMARY KEY,
                nombre TEXT NOT NULL,
                descripcion TEXT NOT NULL,
                detalle TEXT NOT NULL,
                precio REAL NOT NULL,
                plazas_totales INTEGER NOT NULL,
                plazas_libres INTEGER NOT NULL,
                max_por_compra INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS compras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo TEXT NOT NULL UNIQUE,
                entrada_id INTEGER NOT NULL,
                entrada_nombre TEXT NOT NULL,
                usuario_id INTEGER,
                cantidad INTEGER NOT NULL,
                precio_unidad REAL NOT NULL,
                total REAL NOT NULL,
                fecha TEXT NOT NULL,
                nombre TEXT NOT NULL,
                correo TEXT NOT NULL,
                documento TEXT NOT NULL,
                anulada INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (entrada_id) REFERENCES entradas(id),
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
            )
            """
        )
        total_entradas = conn.execute("SELECT COUNT(*) FROM entradas").fetchone()[0]
        if total_entradas == 0:
            conn.executemany(
                """
                INSERT INTO entradas (
                    id, nombre, descripcion, detalle, precio,
                    plazas_totales, plazas_libres, max_por_compra
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ENTRADAS_INICIALES,
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    crear_tablas()
    yield


app = FastAPI(title="SOINU · Venta de entradas y usuarios", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
crear_tablas()


def documento_valido(documento: str) -> bool:
    """True si es un DNI (8 cifras y letra) o un NIE (X, Y o Z, 7 cifras y letra) con la letra correcta."""
    doc = documento.strip().upper()
    if re.fullmatch(r"\d{8}[A-Z]", doc):
        numero = int(doc[:8])
    elif re.fullmatch(r"[XYZ]\d{7}[A-Z]", doc):
        numero = int(str("XYZ".index(doc[0])) + doc[1:8])
    else:
        return False
    return doc[8] == LETRAS[numero % 23]


def fila_compra_a_dict(fila: sqlite3.Row) -> dict:
    datos = dict(fila)
    datos["anulada"] = bool(datos["anulada"])
    return datos


def buscar_entrada(conn: sqlite3.Connection, entrada_id: int) -> dict | None:
    fila = conn.execute("SELECT * FROM entradas WHERE id = ?", (entrada_id,)).fetchone()
    return dict(fila) if fila else None


def buscar_compra(conn: sqlite3.Connection, compra_id: int) -> dict | None:
    fila = conn.execute("SELECT * FROM compras WHERE id = ?", (compra_id,)).fetchone()
    return fila_compra_a_dict(fila) if fila else None


def buscar_usuario(conn: sqlite3.Connection, usuario_id: int) -> dict | None:
    fila = conn.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    return dict(fila) if fila else None


def calcular_total(entrada: dict, cantidad: int) -> float:
    # El total SIEMPRE lo calcula el servidor con el precio guardado.
    return round(entrada["precio"] * cantidad, 2)


def nuevo_codigo(conn: sqlite3.Connection) -> str:
    # Código único por compra, por ejemplo SOINU-3F9A2C
    while True:
        codigo = "SOINU-" + secrets.token_hex(3).upper()
        existe = conn.execute("SELECT 1 FROM compras WHERE codigo = ?", (codigo,)).fetchone()
        if not existe:
            return codigo


def validar_datos_usuario(nombre: str, apellidos: str, correo: str, documento: str) -> str | None:
    if not nombre:
        return "El nombre es obligatorio."
    if len(nombre) > 60:
        return "El nombre no puede superar los 60 caracteres."
    if not apellidos:
        return "Los apellidos son obligatorios."
    if len(apellidos) > 100:
        return "Los apellidos no pueden superar los 100 caracteres."
    if len(correo) > 100 or not re.match(CORREO_VALIDO, correo):
        return "El correo no es válido (ejemplo: nombre@dominio.com)."
    if not documento_valido(documento):
        return "El DNI o NIE no es válido."
    return None


def mensaje_duplicado(err: sqlite3.IntegrityError) -> str:
    texto = str(err).lower()
    if "correo" in texto:
        return "Ya existe un usuario con ese correo."
    if "documento" in texto:
        return "Ya existe un usuario con ese DNI o NIE."
    return "Ya existe un usuario con ese correo o documento."


class CompraNueva(BaseModel):
    entrada_id: int = Field(ge=1)
    cantidad: int = Field(ge=CANTIDAD_MINIMA, le=10)
    nombre: str = Field(min_length=2, max_length=60)
    correo: str = Field(max_length=100, pattern=CORREO_VALIDO)
    documento: str
    usuario_id: int | None = Field(default=None, ge=1)

    @field_validator("documento")
    @classmethod
    def validar_documento(cls, v: str) -> str:
        doc = v.strip().upper()
        if not documento_valido(doc):
            raise ValueError("El DNI o NIE no es válido.")
        return doc


class ErrorCompra(Exception):
    def __init__(self, mensaje, codigo_http):
        self.mensaje = mensaje
        self.codigo_http = codigo_http


def realizar_compra(datos: CompraNueva) -> dict:
    """Comprueba las reglas, descuenta plazas y guarda la compra en SQLite."""
    doc = datos.documento.strip().upper()
    with closing(conectar()) as conn, conn:
        entrada = buscar_entrada(conn, datos.entrada_id)
        if entrada is None:
            raise ErrorCompra("No existe ese tipo de entrada.", 404)
        if datos.cantidad > entrada["max_por_compra"]:
            raise ErrorCompra(
                f"Como máximo se pueden comprar {entrada['max_por_compra']} entradas de este tipo.",
                422,
            )
        if entrada["plazas_libres"] == 0:
            raise ErrorCompra("Esta entrada está agotada.", 409)
        if datos.cantidad > entrada["plazas_libres"]:
            raise ErrorCompra(f"Solo quedan {entrada['plazas_libres']} plazas.", 409)

        usuario_id = datos.usuario_id
        if usuario_id is not None:
            if buscar_usuario(conn, usuario_id) is None:
                raise ErrorCompra("El usuario seleccionado no existe.", 404)
        else:
            # Si hay un usuario registrado con ese documento, lo enlazamos por FOREIGN KEY.
            fila_usuario = conn.execute(
                "SELECT id FROM usuarios WHERE documento = ?", (doc,)
            ).fetchone()
            if fila_usuario is not None:
                usuario_id = fila_usuario["id"]

        conn.execute(
            "UPDATE entradas SET plazas_libres = plazas_libres - ? WHERE id = ?",
            (datos.cantidad, entrada["id"]),
        )
        codigo = nuevo_codigo(conn)
        total = calcular_total(entrada, datos.cantidad)
        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur = conn.execute(
            """
            INSERT INTO compras (
                codigo, entrada_id, entrada_nombre, usuario_id, cantidad,
                precio_unidad, total, fecha, nombre, correo, documento, anulada
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                codigo,
                entrada["id"],
                entrada["nombre"],
                usuario_id,
                datos.cantidad,
                entrada["precio"],
                total,
                fecha,
                datos.nombre.strip(),
                datos.correo.strip().lower(),
                doc,
            ),
        )
        return buscar_compra(conn, cur.lastrowid)


def anular_compra(conn: sqlite3.Connection, compra_id: int) -> dict | None:
    compra = buscar_compra(conn, compra_id)
    if compra is None:
        return None
    if not compra["anulada"]:
        conn.execute("UPDATE compras SET anulada = 1 WHERE id = ?", (compra_id,))
        conn.execute(
            "UPDATE entradas SET plazas_libres = plazas_libres + ? WHERE id = ?",
            (compra["cantidad"], compra["entrada_id"]),
        )
        compra["anulada"] = True
    return compra


@app.get("/salud")
def salud():
    return {"ok": True, "app": "SOINU"}


# ---------- API (JSON) ----------
@app.get("/api/entradas")
def api_listar_entradas():
    with closing(conectar()) as conn:
        return [dict(f) for f in conn.execute("SELECT * FROM entradas ORDER BY id").fetchall()]


@app.get("/api/entradas/{entrada_id}")
def api_ver_entrada(entrada_id: int):
    with closing(conectar()) as conn:
        entrada = buscar_entrada(conn, entrada_id)
    if entrada is None:
        raise HTTPException(status_code=404, detail="No existe ese tipo de entrada")
    return entrada


@app.post("/api/compras", status_code=201)
def api_crear_compra(nueva: CompraNueva):
    try:
        return realizar_compra(nueva)
    except ErrorCompra as e:
        raise HTTPException(status_code=e.codigo_http, detail=e.mensaje)


@app.get("/api/compras")
def api_listar_compras():
    with closing(conectar()) as conn:
        filas = conn.execute("SELECT * FROM compras ORDER BY id").fetchall()
    return [fila_compra_a_dict(f) for f in filas]


@app.get("/api/compras/{compra_id}")
def api_ver_compra(compra_id: int):
    with closing(conectar()) as conn:
        compra = buscar_compra(conn, compra_id)
    if compra is None:
        raise HTTPException(status_code=404, detail="No existe esa compra")
    return compra


@app.post("/api/compras/{compra_id}/anular")
def api_anular_compra(compra_id: int):
    with closing(conectar()) as conn, conn:
        compra = anular_compra(conn, compra_id)
    if compra is None:
        raise HTTPException(status_code=404, detail="No existe esa compra")
    return compra


# ---------- PÁGINAS (HTML con Jinja2) ----------
def pagina_error(request, titulo, mensaje, status_code=404):
    return templates.TemplateResponse(
        request, "error.html", {"titulo": titulo, "mensaje": mensaje}, status_code=status_code
    )


@app.get("/", response_class=HTMLResponse)
def portada(request: Request):
    with closing(conectar()) as conn:
        entradas = [dict(f) for f in conn.execute("SELECT * FROM entradas ORDER BY id").fetchall()]
    return templates.TemplateResponse(request, "index.html", {"entradas": entradas})


@app.get("/entradas/{entrada_id}", response_class=HTMLResponse)
def pagina_entrada(request: Request, entrada_id: int):
    with closing(conectar()) as conn:
        entrada = buscar_entrada(conn, entrada_id)
        usuarios = [
            dict(f)
            for f in conn.execute(
                "SELECT id, nombre, apellidos, correo, documento FROM usuarios WHERE activo = 1 ORDER BY apellidos, nombre"
            ).fetchall()
        ]
    if entrada is None:
        return pagina_error(request, "Entrada no encontrada", "Ese tipo de entrada no existe.")
    return templates.TemplateResponse(
        request, "entrada.html", {"entrada": entrada, "usuarios": usuarios, "error": None, "valores": {}}
    )


@app.post("/entradas/{entrada_id}/comprar", response_class=HTMLResponse)
def comprar(
    request: Request,
    entrada_id: int,
    cantidad: str = Form(""),
    nombre: str = Form(""),
    correo: str = Form(""),
    documento: str = Form(""),
    usuario_id: str = Form(""),
):
    with closing(conectar()) as conn:
        entrada = buscar_entrada(conn, entrada_id)
        usuarios = [
            dict(f)
            for f in conn.execute(
                "SELECT id, nombre, apellidos, correo, documento FROM usuarios WHERE activo = 1 ORDER BY apellidos, nombre"
            ).fetchall()
        ]
    if entrada is None:
        return pagina_error(request, "Entrada no encontrada", "Ese tipo de entrada no existe.")

    valores = {
        "cantidad": cantidad,
        "nombre": nombre,
        "correo": correo,
        "documento": documento,
        "usuario_id": usuario_id,
    }
    uid = int(usuario_id) if usuario_id.strip().isdigit() else None
    if uid is not None and not nombre.strip() and not correo.strip() and not documento.strip():
        with closing(conectar()) as conn:
            u = buscar_usuario(conn, uid)
        if u is not None:
            nombre = f"{u['nombre']} {u['apellidos']}"
            correo = u["correo"]
            documento = u["documento"]

    nombre = nombre.strip()
    correo = correo.strip()
    documento = documento.strip().upper()

    # Validación del formulario con mensajes en castellano
    error = None
    if not cantidad.strip().isdigit():
        error = "La cantidad tiene que ser un número entero."
    elif int(cantidad) < CANTIDAD_MINIMA:
        error = f"Tienes que comprar al menos {CANTIDAD_MINIMA} entrada."
    elif len(nombre) < 2 or len(nombre) > 60:
        error = "El nombre tiene que tener entre 2 y 60 caracteres."
    elif len(correo) > 100 or not re.match(CORREO_VALIDO, correo):
        error = "El correo no es válido (ejemplo: nombre@dominio.com)."
    elif not documento_valido(documento):
        error = "El DNI o NIE no es válido."

    if error is None:
        try:
            datos = CompraNueva(
                entrada_id=entrada_id,
                cantidad=int(cantidad),
                nombre=nombre,
                correo=correo,
                documento=documento,
                usuario_id=uid,
            )
            compra = realizar_compra(datos)
            # POST-redirect-GET: recargar la confirmación no repite la compra
            return RedirectResponse(url=f"/compra/{compra['id']}", status_code=303)
        except ErrorCompra as e:
            error = e.mensaje
        except ValueError:
            error = f"Como máximo se pueden comprar {entrada['max_por_compra']} entradas de este tipo."

    return templates.TemplateResponse(
        request,
        "entrada.html",
        {"entrada": entrada, "usuarios": usuarios, "error": error, "valores": valores},
        status_code=400,
    )


@app.get("/compra/{compra_id}", response_class=HTMLResponse)
def confirmacion(request: Request, compra_id: int):
    with closing(conectar()) as conn:
        compra = buscar_compra(conn, compra_id)
        usuario = buscar_usuario(conn, compra["usuario_id"]) if compra and compra["usuario_id"] else None
    if compra is None:
        return pagina_error(request, "Compra no encontrada", "No existe ninguna compra con ese número.")
    return templates.TemplateResponse(request, "compra.html", {"compra": compra, "usuario": usuario})


@app.post("/compra/{compra_id}/anular")
def anular(request: Request, compra_id: int):
    with closing(conectar()) as conn, conn:
        compra = anular_compra(conn, compra_id)
    if compra is None:
        return pagina_error(request, "Compra no encontrada", "No existe ninguna compra con ese número.")
    return RedirectResponse(url=f"/compra/{compra_id}", status_code=303)


@app.get("/compras", response_class=HTMLResponse)
def lista_compras(request: Request, correo: str = ""):
    buscado = correo.strip().lower()
    with closing(conectar()) as conn:
        if buscado:
            filas = conn.execute(
                "SELECT * FROM compras WHERE correo LIKE ? ORDER BY id DESC",
                (f"%{buscado}%",),
            ).fetchall()
        else:
            filas = conn.execute("SELECT * FROM compras ORDER BY id DESC").fetchall()
        totales = conn.execute(
            """
            SELECT COUNT(*) AS total_compras,
                   COALESCE(SUM(CASE WHEN anulada = 0 THEN total ELSE 0 END), 0) AS recaudado
            FROM compras
            """
        ).fetchone()
    compras = [fila_compra_a_dict(f) for f in filas]
    return templates.TemplateResponse(
        request,
        "compras.html",
        {
            "compras": compras,
            "correo": correo,
            "recaudado": totales["recaudado"],
            "total_compras": totales["total_compras"],
        },
    )


# ---------- USUARIOS (CRUD con SQLite) ----------
@app.get("/usuarios", response_class=HTMLResponse)
def lista_usuarios(request: Request, q: str = "", ver_bajas: int = 0):
    buscado = q.strip()
    activo_filtro = 0 if ver_bajas else 1
    with closing(conectar()) as conn:
        if buscado:
            patron = f"%{buscado}%"
            filas = conn.execute(
                """
                SELECT * FROM usuarios
                WHERE activo = ? AND (apellidos LIKE ? OR documento LIKE ?)
                ORDER BY id DESC
                """,
                (activo_filtro, patron, patron),
            ).fetchall()
        else:
            filas = conn.execute(
                "SELECT * FROM usuarios WHERE activo = ? ORDER BY id DESC",
                (activo_filtro,),
            ).fetchall()
        bajas_count = conn.execute("SELECT COUNT(*) FROM usuarios WHERE activo = 0").fetchone()[0]
    usuarios = [dict(f) for f in filas]
    return templates.TemplateResponse(
        request,
        "usuarios.html",
        {
            "usuarios": usuarios,
            "q": q,
            "ver_bajas": bool(ver_bajas),
            "bajas_count": bajas_count,
        },
    )


@app.get("/usuarios/nuevo", response_class=HTMLResponse)
def form_nuevo_usuario(request: Request):
    return templates.TemplateResponse(
        request, "usuario_form.html", {"usuario": None, "error": None, "editando": False}
    )


@app.post("/usuarios/nuevo", response_class=HTMLResponse)
def crear_usuario(
    request: Request,
    nombre: str = Form(""),
    apellidos: str = Form(""),
    correo: str = Form(""),
    documento: str = Form(""),
):
    nombre = nombre.strip()
    apellidos = apellidos.strip()
    correo = correo.strip().lower()
    documento = documento.strip().upper()
    datos_form = {"nombre": nombre, "apellidos": apellidos, "correo": correo, "documento": documento}

    error = validar_datos_usuario(nombre, apellidos, correo, documento)
    if error is None:
        fecha_alta = datetime.now().isoformat(timespec="seconds")
        try:
            with closing(conectar()) as conn, conn:
                cur = conn.execute(
                    """
                    INSERT INTO usuarios (nombre, apellidos, correo, documento, fecha_alta, activo)
                    VALUES (?, ?, ?, ?, ?, 1)
                    """,
                    (nombre, apellidos, correo, documento, fecha_alta),
                )
                nuevo_id = cur.lastrowid
            return RedirectResponse(url=f"/usuarios/{nuevo_id}", status_code=303)
        except sqlite3.IntegrityError as err:
            error = mensaje_duplicado(err)

    return templates.TemplateResponse(
        request,
        "usuario_form.html",
        {"usuario": datos_form, "error": error, "editando": False},
        status_code=400,
    )


@app.get("/usuarios/{usuario_id}", response_class=HTMLResponse)
def ver_usuario(request: Request, usuario_id: int):
    with closing(conectar()) as conn:
        usuario = buscar_usuario(conn, usuario_id)
        if usuario is None:
            return pagina_error(request, "Usuario no encontrado", "No existe ningún usuario con ese número.")
        compras = [
            fila_compra_a_dict(f)
            for f in conn.execute(
                "SELECT * FROM compras WHERE usuario_id = ? ORDER BY id DESC", (usuario_id,)
            ).fetchall()
        ]
    return templates.TemplateResponse(request, "usuario.html", {"usuario": usuario, "compras": compras})


@app.get("/usuarios/{usuario_id}/editar", response_class=HTMLResponse)
def form_editar_usuario(request: Request, usuario_id: int):
    with closing(conectar()) as conn:
        usuario = buscar_usuario(conn, usuario_id)
    if usuario is None:
        return pagina_error(request, "Usuario no encontrado", "No existe ningún usuario con ese número.")
    return templates.TemplateResponse(
        request, "usuario_form.html", {"usuario": usuario, "error": None, "editando": True}
    )


@app.post("/usuarios/{usuario_id}/editar", response_class=HTMLResponse)
def editar_usuario(
    request: Request,
    usuario_id: int,
    nombre: str = Form(""),
    apellidos: str = Form(""),
    correo: str = Form(""),
    documento: str = Form(""),
):
    with closing(conectar()) as conn:
        existente = buscar_usuario(conn, usuario_id)
    if existente is None:
        return pagina_error(request, "Usuario no encontrado", "No existe ningún usuario con ese número.")

    nombre = nombre.strip()
    apellidos = apellidos.strip()
    correo = correo.strip().lower()
    documento = documento.strip().upper()
    datos_form = {
        "id": usuario_id,
        "nombre": nombre,
        "apellidos": apellidos,
        "correo": correo,
        "documento": documento,
        "fecha_alta": existente["fecha_alta"],
    }

    error = validar_datos_usuario(nombre, apellidos, correo, documento)
    if error is None:
        try:
            with closing(conectar()) as conn, conn:
                cur = conn.execute(
                    """
                    UPDATE usuarios
                    SET nombre = ?, apellidos = ?, correo = ?, documento = ?
                    WHERE id = ?
                    """,
                    (nombre, apellidos, correo, documento, usuario_id),
                )
                if cur.rowcount == 0:
                    return pagina_error(
                        request, "Usuario no encontrado", "No existe ningún usuario con ese número."
                    )
            return RedirectResponse(url=f"/usuarios/{usuario_id}", status_code=303)
        except sqlite3.IntegrityError as err:
            error = mensaje_duplicado(err)

    return templates.TemplateResponse(
        request,
        "usuario_form.html",
        {"usuario": datos_form, "error": error, "editando": True},
        status_code=400,
    )


@app.post("/usuarios/{usuario_id}/borrar")
def borrar_usuario(request: Request, usuario_id: int):
    with closing(conectar()) as conn, conn:
        cur = conn.execute("UPDATE usuarios SET activo = 0 WHERE id = ?", (usuario_id,))
    if cur.rowcount == 0:
        return pagina_error(request, "Usuario no encontrado", "No existe ningún usuario con ese número.")
    return RedirectResponse(url="/usuarios", status_code=303)


@app.post("/usuarios/{usuario_id}/reactivar")
def reactivar_usuario(request: Request, usuario_id: int):
    with closing(conectar()) as conn, conn:
        cur = conn.execute("UPDATE usuarios SET activo = 1 WHERE id = ?", (usuario_id,))
    if cur.rowcount == 0:
        return pagina_error(request, "Usuario no encontrado", "No existe ningún usuario con ese número.")
    return RedirectResponse(url=f"/usuarios/{usuario_id}", status_code=303)
