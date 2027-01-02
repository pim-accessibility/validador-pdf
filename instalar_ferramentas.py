"""Instala o Java e o veraPDF dentro da pasta «ferramentas», sem precisar de administrador."""
import hashlib
import json
import os
import platform
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import certifi

from validador import verapdf

PASTA = verapdf.FERRAMENTAS
# Versão fixa. A impressão digital foi calculada depois de confirmar a assinatura PGP publicada pelo veraPDF
# (chave 13DD 102B 4DD6 9354 D12D E5A8 3184 8632 78B1 7FE7). Ao mudar de versão, confirmar outra vez.
VERAPDF = "https://software.verapdf.org/releases/1.30/verapdf-greenfield-1.30.4-installer.zip"
VERAPDF_SHA256 = "04415ef3f149526a3048b9889723e81320ddf013bd891bcc7f0f297f3eadcc23"
ADOPTIUM = "https://api.adoptium.net/v3/assets/latest/21/hotspot?image_type=jre&vendor=eclipse&os={}&architecture={}"
AUTO = """<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<AutomatedInstallation langpack="eng">
<com.izforge.izpack.panels.htmlhello.HTMLHelloPanel id="welcome"/>
<com.izforge.izpack.panels.target.TargetPanel id="install_dir"><installpath>{}</installpath></com.izforge.izpack.panels.target.TargetPanel>
<com.izforge.izpack.panels.packs.PacksPanel id="sdk_pack_select">
<pack index="0" name="veraPDF GUI" selected="true"/><pack index="1" name="veraPDF CLI" selected="true"/>
<pack index="2" name="veraPDF Documentation" selected="true"/><pack index="3" name="veraPDF Sample Plugins" selected="false"/>
</com.izforge.izpack.panels.packs.PacksPanel>
<com.izforge.izpack.panels.install.InstallPanel id="install"/>
<com.izforge.izpack.panels.finish.FinishPanel id="finish"/>
</AutomatedInstallation>
"""


def descarregar(url, destino=None):
    pedido = urllib.request.Request(url, headers={"User-Agent": "validador-pdf"})
    with urllib.request.urlopen(pedido, timeout=120, context=ssl.create_default_context(cafile=certifi.where())) as r:
        if destino is None:
            return r.read()
        with open(destino, "wb") as f:
            shutil.copyfileobj(r, f)


def instalar_java(tmp):
    if verapdf.java_local():
        return print("Java: já instalado.")
    so = {"Darwin": "mac", "Windows": "windows", "Linux": "linux"}[platform.system()]
    arq = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    print("Java: a transferir (Eclipse Temurin)…")
    pacote = json.loads(descarregar(ADOPTIUM.format(so, arq)))[0]["binary"]["package"]
    f = tmp / pacote["name"]
    descarregar(pacote["link"], f)
    if hashlib.sha256(f.read_bytes()).hexdigest() != pacote["checksum"]:
        raise RuntimeError("O ficheiro do Java não corresponde ao original.")
    fora = tmp / "java"
    if f.suffix == ".zip":
        with zipfile.ZipFile(f) as z:
            z.extractall(fora)
    else:
        with tarfile.open(f) as t:
            t.extractall(fora, filter="data")
    shutil.move(next(fora.iterdir()), PASTA / "java")
    print("Java: instalado.")


def instalar_verapdf(tmp):
    if verapdf.instalado_aqui():
        return print("veraPDF: já instalado.")
    print("veraPDF: a transferir…")
    descarregar(VERAPDF, tmp / "v.zip")
    if hashlib.sha256((tmp / "v.zip").read_bytes()).hexdigest() != VERAPDF_SHA256:
        raise RuntimeError("O ficheiro do veraPDF não corresponde ao original.")
    with zipfile.ZipFile(tmp / "v.zip") as z:
        z.extractall(tmp / "v")
    jar = next((tmp / "v").rglob("verapdf-izpack-installer-*.jar"))
    xml = tmp / "auto-install.xml"
    xml.write_text(AUTO.format(PASTA / "verapdf"), encoding="utf-8")
    java = verapdf.java_local() / "bin" / ("java.exe" if os.name == "nt" else "java")
    r = subprocess.run([java, "-jar", jar, xml], capture_output=True, text=True, errors="replace")
    if r.returncode or not verapdf.instalado_aqui():
        raise RuntimeError(f"O instalador do veraPDF falhou.\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    print("veraPDF: instalado.")


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    PASTA.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory() as t:
            instalar_java(Path(t))
            instalar_verapdf(Path(t))
        r = subprocess.run([verapdf.procurar(), "--version"], capture_output=True, text=True, env=verapdf.ambiente())
        print((r.stdout or r.stderr).strip().splitlines()[0])
        sys.exit(r.returncode)
    except Exception as ex:
        print(f"\nERRO: {ex}\nVer «Instalar» no README para instalar o veraPDF à mão.")
        sys.exit(1)
