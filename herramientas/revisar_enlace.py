"""Revisión automática de una propuesta: descarga el archivo del enlace y calcula su huella.

Lee el texto de la propuesta de la variable de entorno CUERPO y escribe un comentario en
Markdown en el archivo que se le pasa. No ejecuta ni abre nada de lo descargado.
"""
import hashlib
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

LIMITE = 2 * 1024 ** 3          # 2 GB
MARCA = "<!-- revision-automatica -->"
TITULO_ENLACE = re.compile(r"^###\s*Enlace de descarga[^\n]*\n+(.+?)\s*$", re.M | re.I)


def buscar_enlace(cuerpo):
    m = TITULO_ENLACE.search(cuerpo or "")
    if not m:
        return None
    m2 = re.search(r"https?://\S+", m.group(1))
    return m2.group(0).rstrip(").,>") if m2 else None


def huella_de_github(url):
    """Si es un archivo de una publicación de GitHub, la huella que publica GitHub (o None)."""
    m = re.match(r"https://github\.com/([^/]+)/([^/]+)/releases/download/([^/]+)/([^/?#]+)", url)
    if not m:
        return None
    import json
    dueno, repo, etiqueta, nombre = m.groups()
    api = f"https://api.github.com/repos/{dueno}/{repo}/releases/tags/{etiqueta}"
    cab = {"Accept": "application/vnd.github+json", "User-Agent": "propuestas-mods"}
    if os.environ.get("GITHUB_TOKEN"):
        cab["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    try:
        with urllib.request.urlopen(urllib.request.Request(api, headers=cab), timeout=30) as r:
            datos = json.load(r)
    except (urllib.error.URLError, ValueError, OSError):
        return None
    for a in datos.get("assets", []):
        if a.get("name") == urllib.parse.unquote(nombre) and (a.get("digest") or "").startswith("sha256:"):
            return a["digest"][7:]
    return None


def revisar(url):
    lineas = [MARCA, "**Revisión automática / Automatic check**", ""]
    if not url:
        return lineas + ["- No encontré el enlace de descarga. / I could not find the download link."]
    if not url.startswith("https://"):
        return lineas + [f"- El enlace debe empezar con https:// / The link must start with https://: `{url}`"]
    lineas.append(f"- Enlace / Link: {url}")
    try:
        pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (propuestas-mods)"})
        with urllib.request.urlopen(pedido, timeout=60) as r:
            tipo = r.headers.get("Content-Type", "")
            final = r.geturl()
            if "text/html" in tipo:
                return lineas + [
                    "- Atención / Warning: El enlace abre una página web, no un archivo. Si puedes, pon el enlace directo al archivo. "
                    "/ The link opens a web page, not a file. If you can, use the direct link to the file."]
            nombre = re.findall(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', r.headers.get("Content-Disposition", ""))
            nombre = urllib.parse.unquote(nombre[0]) if nombre else urllib.parse.unquote(
                os.path.basename(urllib.parse.urlparse(final).path)) or "?"
            h, total = hashlib.sha256(), 0
            while True:
                trozo = r.read(1 << 20)
                if not trozo:
                    break
                total += len(trozo)
                if total > LIMITE:
                    return lineas + ["- Atención / Warning: El archivo pesa más de 2 GB; se revisará a mano. "
                                     "/ The file is over 2 GB; it will be checked by hand."]
                h.update(trozo)
    except urllib.error.HTTPError as e:
        return lineas + [f"- Error: No se pudo descargar (error {e.code}). / Could not download (error {e.code})."]
    except (urllib.error.URLError, OSError) as e:
        return lineas + [f"- Error: No se pudo descargar: {e}. / Could not download: {e}."]
    huella = h.hexdigest()
    lineas += [f"- Archivo / File: `{nombre}`",
               f"- Tamaño / Size: {total / 1024 ** 2:.1f} MB",
               f"- Huella SHA-256 / SHA-256 hash: `{huella}`"]
    publicada = huella_de_github(url)
    if publicada:
        lineas.append("- Bien / OK: Coincide con la huella que publica GitHub. / Matches the hash GitHub publishes."
                      if publicada == huella else
                      "- Error: NO coincide con la huella que publica GitHub. / Does NOT match the hash GitHub publishes.")
    lineas += ["", "Esto solo comprueba que el archivo se descarga. La revisión de verdad la hace una persona. "
               "/ This only checks that the file downloads. The real review is done by a person."]
    return lineas


if __name__ == "__main__":
    texto = "\n".join(revisar(buscar_enlace(os.environ.get("CUERPO", ""))))
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(texto + "\n")
    sys.stdout.reconfigure(encoding="utf-8")
    print(texto)
