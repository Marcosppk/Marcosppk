"""Monta a pasta para publicar no subdomínio (ex.: bit.concordy.dev.br).

Uso:  python site/montar.py https://bit.concordy.dev.br

Gera site/publicar/ com:
  index.html                      página de instalação acessível
  instalar-assistente-bit.bat     instalador assistido (dois cliques)
  i                               o mesmo instalador, para o comando do Win+R
  AssistenteBit-instalador.zip    o programa
Depois é só servir essa pasta no túnel.
"""
import os
import shutil
import subprocess
import sys
import zipfile

SITE = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(SITE)
SAIDA = os.path.join(SITE, "publicar")

# arquivos do programa que vão no ZIP (sem testes nem o site)
INCLUIR = ["app.py", "iniciar.bat", "requirements.txt", "README.md", "assistente"]

CABECALHO_BAT = (
    "@echo off\r\n"
    "rem Instalador assistido do Assistente Bit. Fala cada passo em voz alta.\r\n"
    "powershell -NoProfile -ExecutionPolicy Bypass -Command "
    "\"$t=[IO.File]::ReadAllText('%~f0'); iex $t.Substring($t.IndexOf('#'+'#INICIO_PS'))\"\r\n"
    "exit /b %errorlevel%\r\n"
    "##INICIO_PS\r\n"
)


def montar(endereco):
    endereco = endereco.rstrip("/")
    if os.path.exists(SAIDA):
        shutil.rmtree(SAIDA)
    os.makedirs(SAIDA)

    # 1. ZIP do programa
    caminho_zip = os.path.join(SAIDA, "AssistenteBit-instalador.zip")
    with zipfile.ZipFile(caminho_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for item in INCLUIR:
            origem = os.path.join(PROJETO, item)
            if os.path.isdir(origem):
                for raiz, pastas, arquivos in os.walk(origem):
                    pastas[:] = [p for p in pastas if p != "__pycache__"]
                    for arq in arquivos:
                        completo = os.path.join(raiz, arq)
                        z.write(completo, os.path.join(
                            "AssistenteBit", os.path.relpath(completo, PROJETO)))
            else:
                z.write(origem, os.path.join("AssistenteBit", item))

    # 2. Instalador com o endereço
    with open(os.path.join(SITE, "instalar.ps1"), encoding="ascii") as f:
        script = f.read().replace("__ENDERECO_BASE__", endereco)
    script_crlf = script.replace("\r\n", "\n").replace("\n", "\r\n")
    with open(os.path.join(SAIDA, "i"), "w", encoding="ascii", newline="") as f:
        f.write(script_crlf)
    with open(os.path.join(SAIDA, "instalar-assistente-bit.bat"), "w",
              encoding="ascii", newline="") as f:
        f.write(CABECALHO_BAT + script_crlf)

    # 3. Página
    with open(os.path.join(SITE, "index.html"), encoding="utf-8") as f:
        pagina = f.read().replace("__ENDERECO_BASE__", endereco)
    try:
        versao = subprocess.run(["git", "log", "-1", "--format=%h %cs"], cwd=PROJETO,
                                capture_output=True, text=True).stdout.strip()
    except OSError:
        versao = ""
    pagina = pagina.replace("__VERSAO__", versao or "local")
    with open(os.path.join(SAIDA, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)

    print(f"Pronto: {SAIDA}")
    for nome in sorted(os.listdir(SAIDA)):
        print(f"  {nome}  ({os.path.getsize(os.path.join(SAIDA, nome))} bytes)")


if __name__ == "__main__":
    montar(sys.argv[1] if len(sys.argv) > 1 else "https://bit.concordy.dev.br")
