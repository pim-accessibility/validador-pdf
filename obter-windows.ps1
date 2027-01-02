# Transfere ou atualiza a ferramenta em %USERPROFILE%\validador-pdf, instala tudo e cria um atalho no ambiente de trabalho.
# Nao apaga os teus PDF (local), os relatorios nem as estruturas aprovadas. Nao precisa de administrador.
# Mensagens sem acentos: o Windows PowerShell 5.1 le mal os acentos de um ficheiro sem BOM.
# So para testes: VALIDADOR_REF (ramo ou commit) e FORCAR_PYTHON=1 (ignora o Python do computador).
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$consola = [Console]::OutputEncoding
[Console]::OutputEncoding = [Text.Encoding]::UTF8   # caminhos com acentos
$env:PYTHONIOENCODING = 'utf-8'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$destino = Join-Path $env:USERPROFILE 'validador-pdf'
$ref = if ($env:VALIDADOR_REF) { $env:VALIDADOR_REF } else { 'main' }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('validador-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $tmp | Out-Null
try {
    Write-Host 'A transferir o validador-pdf...'
    Invoke-WebRequest "https://github.com/pim-accessibility/validador-pdf/archive/$ref.zip" -OutFile "$tmp\v.zip" -UseBasicParsing
    Expand-Archive "$tmp\v.zip" "$tmp\v"
    New-Item -ItemType Directory -Force $destino | Out-Null
    Copy-Item (Join-Path (Get-ChildItem "$tmp\v" -Directory | Select-Object -First 1).FullName '*') $destino -Recurse -Force

    # Python: o do computador, se servir; senao, uma copia propria em ferramentas, com o uv (https://docs.astral.sh/uv/)
    $py = $null
    if (-not $env:FORCAR_PYTHON) {
        foreach ($c in @(@('py', '-3'), @('python'))) {
            if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
            $resto = @($c | Select-Object -Skip 1) + @('-c', 'import sys; print(sys.executable if (3, 10) <= sys.version_info < (3, 15) else 1)')
            try { $r = & $c[0] @resto 2>$null } catch { $r = $null }
            if ($LASTEXITCODE -eq 0 -and $r -and (Test-Path -LiteralPath $r)) { $py = $r; break }
        }
    }
    if (-not $py) {
        Write-Host 'Python: a transferir...'
        $uvDir = Join-Path $destino 'ferramentas\uv'
        New-Item -ItemType Directory -Force $uvDir | Out-Null
        $nome = 'uv-x86_64-pc-windows-msvc.zip'
        # Versao fixa. Ao mudar, atualizar tambem a impressao digital.
        $base = 'https://github.com/astral-sh/uv/releases/download/0.14.0'
        $esperado = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'
        Invoke-WebRequest "$base/$nome" -OutFile "$tmp\$nome" -UseBasicParsing
        if ((Get-FileHash "$tmp\$nome" -Algorithm SHA256).Hash -ne $esperado) { throw 'O ficheiro do uv nao corresponde ao original.' }
        Expand-Archive "$tmp\$nome" $uvDir -Force
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $destino 'ferramentas\python'
        $env:UV_PYTHON_PREFERENCE = 'only-managed'
        $env:UV_PYTHON_INSTALL_BIN = '0'
        & "$uvDir\uv.exe" python install -q --no-registry 3.13
        if ($LASTEXITCODE) { throw 'Nao foi possivel instalar o Python.' }
        $py = Get-ChildItem "$env:UV_PYTHON_INSTALL_DIR\cpython-3.13*\python.exe" | Select-Object -First 1 -ExpandProperty FullName
        if (-not $py) { throw 'O Python foi transferido mas nao foi encontrado.' }
        Write-Host 'Python: instalado.'
    }
    $env:VALIDADOR_PYTHON = $py
    & cmd /c "`"$destino\instalar.bat`""
    if ($LASTEXITCODE) { throw 'A instalacao nao terminou. A mensagem esta acima.' }

    $onde = 'o ficheiro validar.bat, nessa pasta.'
    try {
        $atalho = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Validar PDF.lnk'))
        $atalho.TargetPath = Join-Path $destino 'validar.bat'
        $atalho.WorkingDirectory = $destino
        $atalho.Save()
        $onde = 'o atalho "Validar PDF", no ambiente de trabalho.'
    } catch { Write-Host 'Nao foi possivel criar o atalho no ambiente de trabalho.' }
    Write-Host ''
    Write-Host "TUDO INSTALADO em $destino"
    Write-Host "Arrasta um PDF ou uma pasta para $onde"
} finally {
    [Console]::OutputEncoding = $consola
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
