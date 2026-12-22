#!/usr/bin/env python3
"""Arma el PDF de un guion a partir de un archivo Fountain (.fountain).

Uso:  python3 armar_pdf.py La_hija_de_todos.fountain La_hija_de_todos.pdf

Formato: A4, Courier Prime 12, escenas numeradas, cortes de diálogo con
(MÁS) / (CONT.), sin encabezados ni personajes huérfanos al pie de página.
Solo necesita reportlab.
"""
import os
import re
import sys

from reportlab import rl_config
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

AQUI = os.path.dirname(os.path.abspath(__file__))
rl_config.useA85 = 0       # PDF binario: pesa menos y git no le toca los saltos de línea

# --- Medidas (en puntos; Courier 12 = 10 caracteres por pulgada) ------------
ANCHO, ALTO = A4
CUERPO = 12
LINEA = 12
CARACTER = 7.2
MARGEN_IZQ = 108          # 1,5"
MARGEN_SUP = 70
LINEAS_POR_PAGINA = 59

COL = {                   # (sangría desde el margen, ancho en caracteres)
    "accion": (0, 58),
    "escena": (0, 58),
    "dialogo": (72, 37),
    "acotacion": (108, 30),
    "personaje": (158, 33),
}

RE_ESCENA = re.compile(r"^(INT\.|EXT\.|INT\./EXT\.|EXT\./INT\.)", re.I)


# --- Lectura del Fountain ---------------------------------------------------
def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        texto = f.read().replace("\r\n", "\n")
    portada = {}
    m = re.match(r"\A((?:[^\n:]+:.*\n(?:[ \t]+.*\n)*)+)\n", texto)
    if m:
        clave = None
        for ln in m.group(1).split("\n"):
            if not ln.strip():
                continue
            if ln[0] in " \t" and clave:
                portada[clave].append(ln.strip())
            else:
                clave, _, val = ln.partition(":")
                clave = clave.strip().lower()
                portada[clave] = [val.strip()] if val.strip() else []
        texto = texto[m.end():]
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    texto = re.sub(r"\[\[.*?\]\]", "", texto, flags=re.S)
    bloques = [b for b in re.split(r"\n[ \t]*\n", texto) if b.strip()]
    elementos = []
    for b in bloques:
        ls = [x.rstrip() for x in b.strip("\n").split("\n")]
        p = ls[0].strip()
        if p.startswith("===") or (p.startswith("#") and len(ls) == 1):
            continue
        if p.startswith(">") and p.endswith("<"):
            elementos.append(("centro", [x.strip().strip("><").strip() for x in ls]))
        elif p.startswith(">"):
            elementos.append(("corte", [p[1:].strip()]))
        elif RE_ESCENA.match(p) and len(ls) == 1:
            elementos.append(("escena", [p]))
        elif len(ls) > 1 and es_personaje(p):
            partes = []
            for x in ls[1:]:
                x = x.strip()
                if x.startswith("(") and x.endswith(")"):
                    partes.append(["acotacion", x])
                elif partes and partes[-1][0] == "dialogo":
                    partes[-1][1] += " " + x
                else:
                    partes.append(["dialogo", x])
            elementos.append(("habla", (p.lstrip("@"), partes)))
        else:
            if p.startswith("!"):
                ls[0] = ls[0].lstrip()[1:]
            # cada línea del fuente es un renglón propio (sirve para ráfagas)
            elementos.append(("accion", [x.strip() for x in ls]))
    return portada, elementos


def es_personaje(s):
    if s.startswith("@"):
        return True
    base = re.sub(r"\(.*?\)", "", s).strip()
    return bool(base) and base == base.upper() and any(c.isalpha() for c in base) \
        and not base.endswith((".", ":", "!", "?"))


# --- Composición ------------------------------------------------------------
def cortar(texto, ancho):
    """Corta por palabras; Courier es monoespaciada, así que alcanza con contar."""
    salida, actual = [], ""
    for palabra in texto.split():
        prueba = palabra if not actual else actual + " " + palabra
        if len(prueba) <= ancho:
            actual = prueba
        else:
            if actual:
                salida.append(actual)
            actual = palabra
    if actual:
        salida.append(actual)
    return salida or [""]


class Pagina(list):
    pass


def componer(elementos):
    """Devuelve páginas: listas de (renglón, tipo, texto, extra)."""
    paginas = [Pagina()]
    estado = {"y": 0, "escena": 0}
    indice = []

    def resto():
        return LINEAS_POR_PAGINA - estado["y"]

    def nueva():
        paginas.append(Pagina())
        estado["y"] = 0

    def poner(tipo, texto, extra=None):
        paginas[-1].append((estado["y"], tipo, texto, extra))
        estado["y"] += 1

    def espacio(n):
        if estado["y"] > 0:
            estado["y"] += n

    def alto_minimo(e):
        """Renglones que hay que garantizar para no dejar huérfanos."""
        tipo, dato = e
        if tipo == "accion":
            n = sum(len(cortar(x, COL["accion"][1])) for x in dato)
            return 1 + (2 if n >= 4 else n)    # con menos de 4 renglones no se parte
        if tipo == "habla":
            nombre, partes = dato
            n = 2
            for t, x in partes:
                k = len(cortar(x, COL[t][1]))
                if t == "acotacion":
                    n += k
                else:
                    return n + (k if k <= 3 else 2)
            return n
        return 2

    for i, e in enumerate(elementos):
        tipo, dato = e
        sig = elementos[i + 1] if i + 1 < len(elementos) else None

        if tipo == "escena":
            ls = cortar(dato[0].upper(), COL["escena"][1])
            antes = 2 if estado["y"] else 0
            falta = antes + len(ls) + (alto_minimo(sig) if sig else 0)
            if falta > resto():
                nueva()
            espacio(2)
            estado["escena"] += 1
            indice.append((1, f"{estado['escena']}. {dato[0]}", len(paginas) - 1, estado["y"]))
            for k, x in enumerate(ls):
                poner("escena", x, estado["escena"] if k == 0 else None)

        elif tipo == "centro":
            falta = 2 + len(dato) + 1 + (3 if sig else 0)
            if falta > resto():
                nueva()
            espacio(2)
            if re.match(r"\d+\. ", dato[0]):      # placas de parte -> índice del PDF
                indice.append((0, " ".join(dato), len(paginas) - 1, estado["y"]))
            for x in dato:
                poner("centro", x)

        elif tipo == "corte":
            if 2 > resto():
                nueva()
            espacio(1)
            poner("corte", dato[0])

        elif tipo == "accion":
            ls = []
            for x in dato:
                ls += cortar(x, COL["accion"][1])
            antes = 1 if estado["y"] else 0
            if antes + len(ls) <= resto():
                espacio(1)
                for x in ls:
                    poner("accion", x)
            else:
                caben = resto() - antes
                if len(ls) >= 4 and caben >= 2:
                    k = min(caben, len(ls) - 2)
                    espacio(1)
                    for x in ls[:k]:
                        poner("accion", x)
                    ls = ls[k:]
                nueva()
                while len(ls) > LINEAS_POR_PAGINA:
                    for x in ls[:LINEAS_POR_PAGINA]:
                        poner("accion", x)
                    ls = ls[LINEAS_POR_PAGINA:]
                    nueva()
                for x in ls:
                    poner("accion", x)

        elif tipo == "habla":
            nombre, partes = dato
            filas = []
            for t, x in partes:
                filas += [(t, y) for y in cortar(x, COL[t][1])]
            antes = 1 if estado["y"] else 0
            total = antes + 1 + len(filas)
            if total <= resto():
                espacio(1)
                poner("personaje", nombre)
                for t, x in filas:
                    poner(t, x)
                continue
            # No entra entero: buscar un corte prolijo
            caben = resto() - antes - 1 - 1        # personaje + (MÁS)
            corte = 0
            for k in range(min(caben, len(filas) - 2), 1, -1):
                if filas[k - 1][0] != "dialogo" or filas[k][0] == "acotacion" and k + 1 >= len(filas):
                    continue
                dialogo_antes = sum(1 for t, _ in filas[:k] if t == "dialogo")
                if dialogo_antes < 2:
                    continue
                if filas[k - 1][1].rstrip().endswith((".", "!", "?", "...", ":")):
                    corte = k
                    break
                if resto() > 8:                    # a mitad de frase, solo si queda mucho hueco
                    corte = corte or k
            if corte:
                espacio(1)
                poner("personaje", nombre)
                for t, x in filas[:corte]:
                    poner(t, x)
                poner("personaje", "(MÁS)")
                nueva()
                base = nombre if "(CONT.)" in nombre else nombre + " (CONT.)"
                poner("personaje", base)
                for t, x in filas[corte:]:
                    poner(t, x)
            else:
                nueva()
                poner("personaje", nombre)
                for t, x in filas:
                    poner(t, x)
    return paginas, indice, estado["escena"]


# --- Dibujo -----------------------------------------------------------------
def dibujar(portada, paginas, indice, salida):
    for estilo in ("Regular", "Bold", "Italic"):
        pdfmetrics.registerFont(
            TTFont(f"CP-{estilo}", os.path.join(AQUI, "fuentes", f"CourierPrime-{estilo}.ttf")))
    c = canvas.Canvas(salida, pagesize=A4)
    titulo = " ".join(portada.get("title", ["Guion"]))
    autor = " ".join(portada.get("author", [""]))
    c.setTitle(titulo)
    c.setAuthor(autor)
    c.setSubject("Guion de largometraje")
    c.setCreator("armar_pdf.py")

    # Carátula (no lleva número)
    y = ALTO * 0.64
    c.setFont("CP-Bold", 26)
    c.drawCentredString(ANCHO / 2, y, titulo.upper())
    y -= 54
    c.setFont("CP-Regular", 12)
    for clave in ("credit", "author", "notes"):
        for ln in portada.get(clave, []):
            if clave == "author":
                c.setFont("CP-Bold", 14)
            c.drawCentredString(ANCHO / 2, y, ln)
            c.setFont("CP-Regular", 12)
            y -= 18
        y -= 14
    y = 96
    for ln in reversed(portada.get("draft date", [])):
        c.drawString(MARGEN_IZQ - 36, y, ln)
        y += 14
    y = 96
    for ln in reversed(portada.get("contact", [])):
        c.drawRightString(ANCHO - 72, y, ln)
        y += 14
    c.showPage()

    marcas = {}
    for nivel, texto, pag, ren in indice:
        marcas.setdefault(pag, []).append((nivel, texto, ren))
    hay_padre = False
    for n, pagina in enumerate(paginas):
        for k, (nivel, texto, ren) in enumerate(marcas.get(n, [])):
            llave = f"p{n}_{k}"
            c.bookmarkHorizontal(llave, 0, ALTO - MARGEN_SUP - ren * LINEA + LINEA)
            nivel_real = nivel if hay_padre or nivel == 0 else 0
            c.addOutlineEntry(texto, llave, level=nivel_real, closed=True)
            hay_padre = hay_padre or nivel == 0
        if n > 0:
            c.setFont("CP-Regular", CUERPO)
            c.drawRightString(ANCHO - 72, ALTO - 44, f"{n + 1}.")
        for ren, tipo, texto, extra in pagina:
            y = ALTO - MARGEN_SUP - ren * LINEA - 9
            if tipo == "escena":
                c.setFont("CP-Bold", CUERPO)
                c.drawString(MARGEN_IZQ, y, texto)
                if extra:
                    c.setFont("CP-Regular", CUERPO)
                    c.drawRightString(MARGEN_IZQ - 18, y, str(extra))
            elif tipo == "centro":
                c.setFont("CP-Bold", CUERPO)
                c.drawCentredString(MARGEN_IZQ + COL["accion"][1] * CARACTER / 2, y, texto)
            elif tipo == "corte":
                c.setFont("CP-Regular", CUERPO)
                c.drawRightString(MARGEN_IZQ + COL["accion"][1] * CARACTER, y, texto)
            else:
                c.setFont("CP-Regular", CUERPO)
                c.drawString(MARGEN_IZQ + COL[tipo][0], y, texto)
        c.showPage()
    c.save()


def main():
    fuente, salida = sys.argv[1], sys.argv[2]
    portada, elementos = leer(fuente)
    paginas, indice, escenas = componer(elementos)
    dibujar(portada, paginas, indice, salida)
    usadas = len(paginas[-1]) and paginas[-1][-1][0] + 1
    print(f"{salida}: {len(paginas)} páginas de guion + carátula, "
          f"{escenas} escenas, última página con {usadas}/{LINEAS_POR_PAGINA} renglones")
    if "--partes" in sys.argv:
        for nivel, texto, pag, _ in indice:
            if nivel == 0:
                print(f"  p.{pag + 1:>3}  {texto}")


if __name__ == "__main__":
    main()
