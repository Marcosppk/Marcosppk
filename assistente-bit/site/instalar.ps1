# Instalador assistido do Assistente Bit.
#
# Fala cada passo em voz alta (SAPI) e so usa o teclado: pode ser feito por
# uma pessoa cega. Instala sem pedir senha de administrador, na pasta
# %LOCALAPPDATA%\AssistenteBit.
#
# Este arquivo e escrito so com letras sem acento (ASCII) para funcionar em
# qualquer forma de download. Os acentos das falas sao escritos como {a~}, {c,}
# etc. e trocados pela funcao T().

$ErrorActionPreference = 'Stop'
$Base = '__ENDERECO_BASE__'
$Teste = ($env:ASSISTENTE_INSTALADOR_TESTE -eq '1')
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$Destino = Join-Path $env:LOCALAPPDATA 'AssistenteBit'

# ------------------------------------------------------------------ voz
$mapa = [ordered]@{
    '{a~}' = 0xE3; '{o~}' = 0xF5; '{a''}' = 0xE1; '{e''}' = 0xE9; '{i''}' = 0xED
    '{o''}' = 0xF3; '{u''}' = 0xFA; '{e^}' = 0xEA; '{a^}' = 0xE2; '{o^}' = 0xF4
    '{c,}' = 0xE7; '{A''}' = 0xC1; '{E''}' = 0xC9
}
function T([string]$s) {
    foreach ($k in $mapa.Keys) { $s = $s.Replace($k, [string][char]$mapa[$k]) }
    return $s
}

$voz = $null
try {
    $voz = New-Object -ComObject SAPI.SpVoice
    foreach ($v in $voz.GetVoices()) {
        if ($v.GetDescription() -match 'Portug|Maria|Francisca|Daniel') { $voz.Voice = $v; break }
    }
} catch { $voz = $null }

function Falar([string]$s) {
    $t = T $s
    Write-Host ''
    Write-Host $t
    if ($voz -and -not $Teste) { try { [void]$voz.Speak($t) } catch {} }
}

function Perguntar([string]$s, [bool]$padraoTeste = $false) {
    Falar "$s Tecle S para sim, ou N para n{a~}o."
    if ($Teste) { return $padraoTeste }
    while ($true) {
        $k = [Console]::ReadKey($true).KeyChar.ToString().ToLower()
        if ($k -eq 's') { Falar 'Sim.'; return $true }
        if ($k -eq 'n') { Falar 'N{a~}o.'; return $false }
        Falar 'Tecle S ou N.'
    }
}

function Bipe { try { [Console]::Beep(990, 120) } catch {} }

function Encerrar([int]$codigo) {
    if (-not $Teste) {
        Falar 'Tecle qualquer tecla para fechar esta janela.'
        [void][Console]::ReadKey($true)
    }
    exit $codigo
}

# ---------------------------------------------------------------- python
function Achar-Python {
    $candidatos = @()
    foreach ($c in @('py', 'python')) {
        if (Get-Command $c -ErrorAction SilentlyContinue) { $candidatos += $c }
    }
    $candidatos += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | ForEach-Object { $_.FullName }
    foreach ($c in $candidatos) {
        try {
            $args3 = @()
            if ($c -eq 'py') { $args3 = @('-3') }
            $saida = & $c @args3 -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
            $exe = ($saida | Select-Object -Last 1)
            if ($exe -and (Test-Path $exe)) { return $exe.Trim() }
        } catch {}
    }
    return $null
}

try {
    Falar 'Ol{a''}! Vou instalar o Assistente Bit. Eu vou falar cada passo. A instala{c,}{a~}o leva alguns minutos e precisa de internet.'

    # 1. Python
    Falar 'Passo 1: verificando o Python.'
    $py = Achar-Python
    if (-not $py) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            Falar 'N{a~}o encontrei o Python nem o instalador de programas do Windows. Pe{c,}a ajuda para instalar o Python pelo site python ponto org, e depois rode este instalador de novo.'
            Encerrar 1
        }
        Falar 'O Python n{a~}o est{a''} instalado. Vou instalar agora. Isso pode levar alguns minutos.'
        winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Host
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
        $py = Achar-Python
        if (-not $py) {
            Falar 'N{a~}o consegui instalar o Python sozinho. Pe{c,}a ajuda para instalar pelo site python ponto org.'
            Encerrar 1
        }
    }
    Bipe
    Falar 'Python pronto.'

    # 2. Baixar o assistente
    Falar 'Passo 2: baixando o assistente.'
    $zip = Join-Path $env:TEMP 'AssistenteBit-instalador.zip'
    if ($env:ASSISTENTE_ZIP_LOCAL) {
        Copy-Item $env:ASSISTENTE_ZIP_LOCAL $zip -Force
    } else {
        (New-Object Net.WebClient).DownloadFile("$Base/AssistenteBit-instalador.zip", $zip)
    }

    # fecha o assistente, se estiver aberto (atualizacao)
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*AssistenteBit*app.py*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

    $temp = Join-Path $env:TEMP ('AssistenteBit-' + [guid]::NewGuid().ToString('N'))
    Expand-Archive -Path $zip -DestinationPath $temp -Force
    New-Item -ItemType Directory -Path $Destino -Force | Out-Null
    # copia por cima; o config.json da pessoa nao vem no pacote, entao e mantido
    Copy-Item -Path (Join-Path $temp 'AssistenteBit\*') -Destination $Destino -Recurse -Force
    Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
    Bipe
    Falar 'Assistente baixado.'

    # 3. Bibliotecas
    Falar 'Passo 3: instalando as partes do assistente. Esta {e''} a parte mais demorada.'
    $vpy = Join-Path $Destino '.venv\Scripts\python.exe'
    if (-not (Test-Path $vpy)) { & $py -m venv (Join-Path $Destino '.venv') | Out-Host }
    & $vpy -m pip install --upgrade pip --quiet --disable-pip-version-check | Out-Host
    $pacotes = Get-Content (Join-Path $Destino 'requirements.txt') | Where-Object { $_.Trim() }
    $falhas = @()
    $i = 0
    foreach ($p in $pacotes) {
        $i++
        Falar "Parte $i de $($pacotes.Count)."
        & $vpy -m pip install $p --quiet --disable-pip-version-check | Out-Host
        if ($LASTEXITCODE -ne 0) { $falhas += $p }
    }
    if ($falhas.Count -gt 0) {
        $falhas | Set-Content (Join-Path $Destino 'falhas_instalacao.txt')
        Falar "Aten{c,}{a~}o: $($falhas.Count) parte n{a~}o instalou. O assistente pode funcionar com menos recursos. A lista ficou no arquivo falhas instala{c,}{a~}o."
    } else {
        Bipe
        Falar 'Todas as partes instaladas.'
    }

    # 4. Nome da pessoa
    $cfgArq = Join-Path $Destino 'config.json'
    Falar 'Passo 4: qual o nome da pessoa que vai usar o assistente? Digite o nome e tecle Enter. Ou s{o''} tecle Enter para pular.'
    $nome = if ($Teste) { 'Teste' } else { Read-Host 'Nome' }
    if ($nome -and $nome.Trim()) {
        if (Test-Path $cfgArq) {
            $cfg = Get-Content $cfgArq -Raw -Encoding UTF8 | ConvertFrom-Json
        } else {
            $cfg = New-Object PSObject
        }
        $cfg | Add-Member -NotePropertyName 'nome_usuario' -NotePropertyValue $nome.Trim() -Force
        [IO.File]::WriteAllText($cfgArq, ($cfg | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding $false))
        Falar "Obrigado, $($nome.Trim())."
    }

    # 5. Chave da IA
    Falar 'Passo 5: a chave da intelig{e^}ncia artificial. Ela {e''} necess{a''}ria para descrever a webcam e conversar. O resto funciona sem ela.'
    if ($env:ANTHROPIC_API_KEY -or [Environment]::GetEnvironmentVariable('ANTHROPIC_API_KEY', 'User')) {
        Falar 'J{a''} existe uma chave gravada neste computador. Vou manter.'
    } elseif (Perguntar 'Voc{e^} tem a chave agora?') {
        Falar 'Digite ou cole a chave e tecle Enter. Ela n{a~}o aparece na tela.'
        $seguro = Read-Host -AsSecureString 'Chave'
        $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($seguro)
        $chave = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
        if ($chave -and $chave.Trim()) {
            [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', $chave.Trim(), 'User')
            $env:ANTHROPIC_API_KEY = $chave.Trim()
            Falar 'Chave gravada.'
        }
    } else {
        Falar 'Tudo bem. D{a''} para gravar a chave depois, rodando este instalador de novo.'
    }

    # 6. Atalhos
    Falar 'Passo 6: criando os atalhos.'
    $pyw = Join-Path $Destino '.venv\Scripts\pythonw.exe'
    $app = Join-Path $Destino 'app.py'
    $shell = New-Object -ComObject WScript.Shell
    function Criar-Atalho([string]$arquivo) {
        $a = $shell.CreateShortcut($arquivo)
        $a.TargetPath = $pyw
        $a.Arguments = "`"$app`""
        $a.WorkingDirectory = $Destino
        $a.Description = 'Assistente Bit'
        $a.Save()
    }
    Criar-Atalho (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Assistente Bit.lnk')
    Criar-Atalho (Join-Path ([Environment]::GetFolderPath('Programs')) 'Assistente Bit.lnk')
    Falar 'Criei o atalho Assistente Bit na {a''}rea de trabalho e no menu Iniciar.'
    $inicio = Join-Path ([Environment]::GetFolderPath('Startup')) 'Assistente Bit.lnk'
    if (Perguntar 'Quer que o assistente ligue sozinho junto com o Windows?' $false) {
        Criar-Atalho $inicio
        Falar 'Combinado. Ele vai ligar junto com o Windows.'
    }

    # 7. Ligar
    Bipe
    if ($Teste) {
        $env:ASSISTENTE_TESTE_SEGUNDOS = '8'
        $proc = Start-Process -FilePath $vpy -ArgumentList "`"$app`"" -WorkingDirectory $Destino -PassThru -Wait
        Falar "Teste: o assistente fechou com c{o''}digo $($proc.ExitCode)."
        exit $proc.ExitCode
    }
    Falar 'Instala{c,}{a~}o conclu{i''}da! Vou ligar o Assistente Bit agora. Para pedir ajuda a ele, tecle Control Alt A.'
    Start-Process -FilePath $pyw -ArgumentList "`"$app`"" -WorkingDirectory $Destino
    Encerrar 0
}
catch {
    Write-Host $_.ScriptStackTrace
    Falar "Desculpe, a instala{c,}{a~}o deu um erro: $($_.Exception.Message). Pe{c,}a ajuda e mostre esta janela."
    Encerrar 1
}
