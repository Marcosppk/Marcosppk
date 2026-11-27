"""Teste de fumaça no Windows de verdade (roda no GitHub Actions).

Testa as partes que só existem no Windows: voz SAPI, atalhos de teclado,
menu Iniciar, ícones da área de trabalho, manutenção, captura de tela,
webcam ausente e o app inteiro ligado por alguns segundos (com foto da
tela para ver o robô).

Uso: python testes/smoke_windows.py [pasta_de_saida]
Sai com código 1 se alguma verificação ESSENCIAL falhar.
"""
import os
import subprocess
import sys
import time
import traceback

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PASTA)
SAIDA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PASTA, "resultado_smoke")
os.makedirs(SAIDA, exist_ok=True)

resultados = []   # (nome, ok, essencial, detalhe)


def verificar(nome, essencial=True):
    def decorador(funcao):
        try:
            detalhe = funcao()
            resultados.append((nome, True, essencial, str(detalhe or "")))
        except Exception as erro:
            resultados.append((nome, False, essencial, f"{erro!r}\n{traceback.format_exc()}"))
        return funcao
    return decorador


@verificar("Vozes SAPI disponíveis", essencial=False)
def _():
    import win32com.client
    voz = win32com.client.Dispatch("SAPI.SpVoice")
    nomes = [v.GetDescription() for v in voz.GetVoices()]
    assert nomes, "nenhuma voz instalada"
    return ", ".join(nomes)


@verificar("Fala: motor iniciado e fila funcionando")
def _():
    from assistente.config import PADRAO
    from assistente.fala import Fala
    ditos = []
    f = Fala(dict(PADRAO), ao_falar=ditos.append)
    f.dizer("Teste de voz do assistente.")
    f.esperar_terminar(limite=20)
    f.dizer("Esta frase vai ser interrompida no meio porque é bem comprida mesmo.")
    time.sleep(0.3)
    f.calar()
    f.esperar_terminar(limite=5)
    assert not f.falando, "não parou de falar"
    assert ditos, "callback do balão não foi chamado"
    return "ok"


@verificar("Atalhos de teclado (biblioteca keyboard)")
def _():
    import keyboard
    chamado = []
    keyboard.add_hotkey("ctrl+alt+f12", lambda: chamado.append(1))
    keyboard.send("ctrl+alt+f12")
    time.sleep(0.5)
    keyboard.unhook_all_hotkeys()
    return "disparou" if chamado else "registrou (o envio simulado não disparou neste servidor)"


@verificar("Menu Iniciar: programas encontrados")
def _():
    from assistente.config import PADRAO
    from assistente.programas import Programas
    p = Programas(dict(PADRAO))
    p.atualizar()
    assert len(p.programas) > 3, f"só {len(p.programas)} atalhos"
    achado = p.procurar_programa("notepad") or p.procurar_programa("command prompt")
    return f"{len(p.programas)} atalhos; exemplo: {achado[:2]}"


@verificar("Abrir e fechar um programa (Bloco de Notas)")
def _():
    from assistente.programas import abrir
    ok, erro = abrir("notepad")
    assert ok, erro
    time.sleep(2)
    subprocess.run(["taskkill", "/IM", "notepad.exe", "/F"], capture_output=True)
    return "ok"


@verificar("Área de trabalho: ícones e posições (UI Automation)", essencial=False)
def _():
    from assistente.area_trabalho import _posicoes_uia, listar_icones
    pos = _posicoes_uia()
    icones = listar_icones()
    return f"{len(pos)} posições lidas; ícones: {icones[:6]}"


@verificar("Manutenção: status falado")
def _():
    from assistente import manutencao
    return manutencao.status_falado()


@verificar("Manutenção: processos, inicialização, saúde do disco")
def _():
    from assistente import manutencao
    return " | ".join([manutencao.processos_pesados(3),
                       f"inicialização: {manutencao.programas_inicializacao()}",
                       f"disco: {manutencao.saude_disco()}"])


@verificar("Manutenção: limpeza de temporários")
def _():
    from assistente import manutencao
    liberado, quantos = manutencao.limpar_temporarios(24)
    return f"{quantos} arquivos, {liberado} bytes"


@verificar("Manutenção: esvaziar lixeira")
def _():
    from assistente import manutencao
    ok, msg = manutencao.esvaziar_lixeira()
    assert ok, msg
    return msg


@verificar("Captura de tela")
def _():
    from assistente import visao
    jpeg = visao.foto_tela()
    assert jpeg[:2] == b"\xff\xd8"
    return f"{len(jpeg)} bytes"


@verificar("Webcam ausente: mensagem clara, sem travar")
def _():
    from assistente import visao
    try:
        visao.foto_webcam(0)
        return "este servidor tem câmera (inesperado, mas ok)"
    except RuntimeError as erro:
        return f"mensagem: {erro}"


@verificar("Biblioteca do microfone (sounddevice) carregada")
def _():
    from assistente import microfone
    assert microfone.sounddevice is not None, "sounddevice não carregou"
    return f"tem microfone neste servidor: {microfone.existe_microfone()}"


@verificar("Microfone ausente: escuta desativada sem erro")
def _():
    from assistente.config import PADRAO
    from assistente.escuta import Escuta

    class F:
        falando = False
        def dizer(self, t, interromper=False): pass
        def calar(self): pass
    e = Escuta(dict(PADRAO), F())
    return f"disponível={e.disponivel}"


@verificar("App completo: liga, mostra o robô e desliga")
def _():
    log = os.path.join(PASTA, "assistente.log")
    if os.path.exists(log):
        os.remove(log)
    ambiente = dict(os.environ, ASSISTENTE_TESTE_SEGUNDOS="12")
    ambiente.pop("ANTHROPIC_API_KEY", None)
    proc = subprocess.Popen([sys.executable, os.path.join(PASTA, "app.py")],
                            cwd=PASTA, env=ambiente)
    time.sleep(7)
    try:
        from PIL import ImageGrab
        ImageGrab.grab().save(os.path.join(SAIDA, "tela_com_robo.png"))
    except Exception as erro:
        print(f"sem foto da tela: {erro}")
    proc.wait(timeout=60)
    texto = open(log, encoding="utf-8").read() if os.path.exists(log) else ""
    with open(os.path.join(SAIDA, "assistente.log"), "w", encoding="utf-8") as f:
        f.write(texto)
    assert proc.returncode == 0, f"código de saída {proc.returncode}"
    assert "Traceback" not in texto, texto
    assert "encerrado normalmente" in texto, texto
    return texto.strip().splitlines()[-1]


@verificar("App: segunda cópia é recusada")
def _():
    ambiente = dict(os.environ, ASSISTENTE_TESTE_SEGUNDOS="10")
    primeira = subprocess.Popen([sys.executable, os.path.join(PASTA, "app.py")],
                                cwd=PASTA, env=ambiente)
    time.sleep(5)
    inicio = time.time()
    segunda = subprocess.run([sys.executable, os.path.join(PASTA, "app.py")],
                             cwd=PASTA, env=ambiente, timeout=60)
    duracao = time.time() - inicio
    primeira.wait(timeout=60)
    assert segunda.returncode == 0
    assert duracao < 8, f"a segunda cópia ficou aberta {duracao:.0f}s"
    return f"segunda cópia fechou em {duracao:.1f}s"


# ------------------------------------------------------------------ relatório
linhas = ["# Resultado do teste no Windows", ""]
falhou_essencial = False
for nome, ok, essencial, detalhe in resultados:
    marca = "OK" if ok else ("FALHOU" if essencial else "aviso")
    falhou_essencial |= (not ok and essencial)
    linhas.append(f"## [{marca}] {nome}")
    linhas.append("```")
    linhas.append(detalhe[:3000])
    linhas.append("```")
relatorio = "\n".join(linhas)
print(relatorio)
with open(os.path.join(SAIDA, "relatorio.md"), "w", encoding="utf-8") as f:
    f.write(relatorio)
resumo = os.environ.get("GITHUB_STEP_SUMMARY")
if resumo:
    with open(resumo, "a", encoding="utf-8") as f:
        f.write(relatorio + "\n")
sys.exit(1 if falhou_essencial else 0)
