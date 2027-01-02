"""Cria ou atualiza o atalho «Validar PDF» no ambiente de trabalho. Chamado pelos instaladores do Mac e do Windows."""
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ID = "com.pim-accessibility.validador-pdf"

# Abrir o atalho pergunta o que validar; largar PDF ou pastas em cima dele valida-os logo.
MAC = '''property pasta : %s

on run
	if (system attribute "CI") is not "" then return
	set r to button returned of (display dialog "O que queres validar? Também podes largar PDF ou pastas em cima deste atalho." with title "Validar PDF" buttons {"Cancelar", "Uma pasta", "Ficheiros PDF"} default button "Ficheiros PDF" cancel button "Cancelar")
	if r is "Uma pasta" then
		validar({choose folder with prompt "Escolhe a pasta com os PDF"})
	else
		validar(choose file with prompt "Escolhe um ou mais PDF" of type {"com.adobe.pdf"} with multiple selections allowed)
	end if
end run

on open itens
	validar(itens)
end open

on validar(itens)
	set perfil to "generico"
	set automatico to (system attribute "CI") is not ""
	if not automatico then
		set r to button returned of (display dialog "Como foi feito o PDF? Só muda as recomendações de correção." with title "Validar PDF" buttons {"Quadient", "Word", "Outro"} default button "Outro")
		if r is "Quadient" then set perfil to "quadient"
		if r is "Word" then set perfil to "word"
		display notification "O relatório abre no browser quando acabar." with title "A validar os PDF…"
	end if
	set comando to "cd " & quoted form of pasta & " && PERFIL=" & perfil & " ./validar-mac.command"
	repeat with i in itens
		set comando to comando & " " & quoted form of (POSIX path of i)
	end repeat
	try
		with timeout of 86400 seconds
			set saida to do shell script comando & " 2>&1"
		end timeout
		if saida contains "AVISO:" and not automatico then display dialog "O relatório tem avisos:" & return & return & (text from (offset of "AVISO:" in saida) to -1 of saida) with title "Validar PDF" buttons {"OK"} default button "OK"
	on error erro
		if automatico then error erro
		if (length of erro) > 800 then set erro to "…" & text -800 thru -1 of erro
		display dialog "Não foi possível validar:" & return & return & erro with title "Validar PDF" buttons {"OK"} default button "OK" with icon caution
	end try
end validar
'''


def texto_applescript(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def mac(destino, pasta=AQUI):
    app = destino / "Validar PDF.app"
    info = app / "Contents/Info.plist"
    if app.exists() and (not info.is_file() or plistlib.loads(info.read_bytes()).get("CFBundleIdentifier") != ID):
        raise RuntimeError(f"já existe outro programa com o nome {app}")
    with tempfile.TemporaryDirectory() as t:
        fonte, nova = Path(t) / "a.applescript", Path(t) / "Validar PDF.app"
        fonte.write_text(MAC % texto_applescript(pasta), encoding="utf-8")
        subprocess.run(["osacompile", "-o", nova, fonte], check=True, capture_output=True)
        p = nova / "Contents/Info.plist"
        dados = plistlib.loads(p.read_bytes())
        dados["CFBundleIdentifier"] = ID
        dados["CFBundleDocumentTypes"] = [{"CFBundleTypeRole": "Viewer", "LSHandlerRank": "None", "LSItemContentTypes": ["com.adobe.pdf", "public.folder"]}]
        p.write_bytes(plistlib.dumps(dados))
        subprocess.run(["xattr", "-cr", nova], check=True)
        subprocess.run(["codesign", "--force", "--deep", "-s", "-", nova], check=True, capture_output=True)
        subprocess.run(["rm", "-rf", app], check=True)  # só o nosso, confirmado acima
        subprocess.run(["ditto", nova, app], check=True)
    return app


def windows(pasta=AQUI):
    """A pasta do ambiente de trabalho pode estar no OneDrive: pergunta-se ao Windows."""
    ps = ("$d = [Environment]::GetFolderPath('Desktop'); if (-not $d) { exit 3 }; "
          "$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Validar PDF.lnk')); "
          "$s.TargetPath = Join-Path $env:VALIDADOR_PASTA 'validar.bat'; $s.WorkingDirectory = $env:VALIDADOR_PASTA; $s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True, env={**os.environ, "VALIDADOR_PASTA": str(pasta)})
    return "Validar PDF"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if os.name == "nt":
            windows()
        elif sys.platform == "darwin" and (d := Path.home() / "Desktop").is_dir():
            mac(d)
        else:
            return
        print("Atalho «Validar PDF»: pronto, no ambiente de trabalho. Larga lá um PDF ou uma pasta.")
    except (OSError, subprocess.CalledProcessError, RuntimeError, plistlib.InvalidFileException) as ex:
        print(f"Atalho: não foi possível criá-lo ({ex}). A ferramenta funciona na mesma.")  # não estraga a instalação


if __name__ == "__main__":
    main()
