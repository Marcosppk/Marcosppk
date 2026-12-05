"""Testes das partes do assistente, com microfone, IA e Windows simulados."""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from assistente import area_trabalho, comandos, escuta, manutencao, programas
from assistente.config import PADRAO
from assistente.comandos import Assistente


# ------------------------------------------------------------ simulações
class FalaFalsa:
    def __init__(self):
        self.ditos = []
        self.falando = False

    def dizer(self, t, interromper=False):
        self.ditos.append(t)

    def calar(self):
        pass

    def repetir(self):
        pass

    def esperar_terminar(self, limite=0):
        pass


class IAFalsa:
    disponivel = False


def esperar(cond, limite=3):
    inicio = time.time()
    while not cond() and time.time() - inicio < limite:
        time.sleep(0.02)
    return cond()


@pytest.fixture(autouse=True)
def sem_bipes(monkeypatch):
    monkeypatch.setattr(escuta, "bip", lambda *a: None)
    monkeypatch.setattr(comandos, "bip", lambda *a: None)


# ---------------------------------------------------------------- escuta
class SrFalso:
    """Imita o speech_recognition: cada listen() devolve a próxima frase."""

    class WaitTimeoutError(Exception):
        pass

    class UnknownValueError(Exception):
        pass

    class RequestError(Exception):
        pass

    def __init__(self, frases):
        self.frases = list(frases)
        sr = self

        class Microphone:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        class Recognizer:
            dynamic_energy_threshold = True
            pause_threshold = 1

            def adjust_for_ambient_noise(self, fonte, duration=1):
                pass

            def listen(self, fonte, timeout=None, phrase_time_limit=None):
                time.sleep(0.01)
                if not sr.frases:
                    raise sr.WaitTimeoutError()
                frase = sr.frases.pop(0)
                if frase is None:
                    raise sr.WaitTimeoutError()
                return frase

            def recognize_google(self, audio, language=None):
                if audio == "":
                    raise sr.UnknownValueError()
                return audio

        self.Microphone = Microphone
        self.Recognizer = Recognizer


def criar_escuta(monkeypatch, frases):
    sr = SrFalso(frases)
    monkeypatch.setattr(escuta, "sr", sr)
    fala = FalaFalsa()
    return escuta.Escuta(dict(PADRAO), fala, fabrica_microfone=sr.Microphone), fala, sr


def test_escuta_continua_com_palavra_de_ativacao(monkeypatch):
    e, fala, sr = criar_escuta(monkeypatch, ["conversa qualquer", "Bit, que horas são"])
    recebidos = []
    e.iniciar_continua(recebidos.append)
    assert esperar(lambda: recebidos)
    e.parar_continua()
    assert recebidos == ["que horas são"]


def test_escuta_so_o_nome_espera_o_pedido(monkeypatch):
    e, fala, sr = criar_escuta(monkeypatch, ["Bit", "abrir o navegador"])
    recebidos = []
    e.iniciar_continua(recebidos.append)
    assert esperar(lambda: recebidos)
    e.parar_continua()
    assert recebidos == ["abrir o navegador"]


def test_atalho_aceita_frase_sem_ativacao(monkeypatch):
    e, fala, sr = criar_escuta(monkeypatch, [])
    recebidos = []
    e.iniciar_continua(recebidos.append)
    time.sleep(0.05)
    e.ouvir_comando(recebidos.append)     # Ctrl+Alt+Espaço
    sr.frases.append("descreva a sala")
    assert esperar(lambda: recebidos)
    e.parar_continua()
    assert recebidos == ["descreva a sala"]


def test_atalho_sem_escuta_continua(monkeypatch):
    e, fala, sr = criar_escuta(monkeypatch, ["leia este papel"])
    recebidos = []
    e.ouvir_comando(recebidos.append)
    assert esperar(lambda: recebidos)
    assert recebidos == ["leia este papel"]


def test_atalho_silencio_avisa(monkeypatch):
    e, fala, sr = criar_escuta(monkeypatch, [None])
    e.ouvir_comando(lambda t: None)
    assert esperar(lambda: "Não ouvi nada." in fala.ditos)


def test_sem_microfone(monkeypatch):
    monkeypatch.setattr(escuta, "sr", None)
    fala = FalaFalsa()
    e = escuta.Escuta(dict(PADRAO), fala)
    assert not e.disponivel
    e.ouvir_comando(lambda t: None)
    assert "Control Alt C" in fala.ditos[-1]


# -------------------------------------------------------------- comandos
class ProgramasFalsos:
    def __init__(self, progs=(), arquivos=()):
        self.progs, self.arquivos = list(progs), list(arquivos)

    def procurar_programa(self, nome):
        return self.progs

    def procurar_arquivo(self, nome):
        return self.arquivos


def assistente_teste(monkeypatch, progs=(), arquivos=(), robo=None):
    abertos = []
    monkeypatch.setattr(comandos, "abrir", lambda d: (abertos.append(d), (True, ""))[1])
    fala = FalaFalsa()
    a = Assistente(dict(PADRAO), fala, IAFalsa(), ProgramasFalsos(progs, arquivos), robo)
    return a, fala, abertos


def test_abrir_programa_unico(monkeypatch):
    a, fala, abertos = assistente_teste(monkeypatch, progs=[("Word", r"C:\word.lnk")])
    a._processar("abra o Word")
    assert abertos == [r"C:\word.lnk"]
    assert fala.ditos[-1] == "Abrindo Word."


def test_abrir_programa_com_escolha(monkeypatch):
    progs = [("Word 2016", "w16"), ("Word 2019", "w19")]
    a, fala, abertos = assistente_teste(monkeypatch, progs=progs)
    a._processar("abra o word")
    assert "Qual número?" in fala.ditos[-1]
    a._processar("dois")
    assert abertos == ["w19"]


def test_programa_inexistente_procura_arquivo(monkeypatch):
    a, fala, abertos = assistente_teste(monkeypatch, arquivos=[("notas.txt", "/x/notas.txt")])
    a._processar("abre notas")
    assert abertos == ["/x/notas.txt"]


def test_nao_entendeu_sem_ia(monkeypatch):
    a, fala, _ = assistente_teste(monkeypatch)
    a._processar("qual a capital da Mongólia")
    assert "Não entendi" in fala.ditos[-1]


def test_encerrar_pede_confirmacao(monkeypatch):
    a, fala, _ = assistente_teste(monkeypatch)
    desligou = []
    a.ao_encerrar = lambda: desligou.append(True)
    a._processar("desligar o assistente")
    assert "Diga sim ou não" in fala.ditos[-1] and not desligou
    a._processar("sim")
    assert desligou == [True]


def test_hora_e_data(monkeypatch):
    a, fala, _ = assistente_teste(monkeypatch)
    a._processar("que horas são")
    assert fala.ditos[-1].startswith("São ")
    a._processar("que dia é hoje")
    assert fala.ditos[-1].startswith("Hoje é ")


class RoboFalso:
    tela_l, tela_a = 1920, 1080

    def __init__(self):
        self.ordens = []

    def ordem(self, nome, *args):
        self.ordens.append((nome, args))
        if nome == "ir_para" and len(args) > 2 and args[2]:
            args[2]()          # chega na hora


def test_robo_vai_e_abre_icone(monkeypatch):
    robo = RoboFalso()
    a, fala, abertos = assistente_teste(monkeypatch, robo=robo)
    icones = [area_trabalho.Icone("Google Chrome", 100, 200, r"C:\chrome.lnk"),
              area_trabalho.Icone("Lixeira", 40, 50, "shell:RecycleBinFolder")]
    monkeypatch.setattr(comandos, "listar_icones", lambda *a: icones)
    a._processar("vá até o Chrome e abre")
    assert robo.ordens[0][0] == "ir_para" and robo.ordens[0][1][:2] == (100, 200)
    assert abertos == [r"C:\chrome.lnk"]
    assert ("comemorar", ()) in robo.ordens
    a._processar("liste a área de trabalho")
    assert "Google Chrome; Lixeira" in fala.ditos[-1]


def test_erro_inesperado_e_falado(monkeypatch):
    a, fala, _ = assistente_teste(monkeypatch)

    def quebra(_):
        raise ValueError("teste")
    monkeypatch.setattr(a, "_a_hora", quebra)
    a.pedir("que horas são")
    assert esperar(lambda: fala.ditos and "erro" in fala.ditos[-1])


# ------------------------------------------------------------- programas
def test_busca_de_programas_e_arquivos(monkeypatch, tmp_path):
    menu = tmp_path / "Menu"
    (menu / "Office").mkdir(parents=True)
    (menu / "Office" / "Word.lnk").write_text("x")
    (menu / "Office" / "Desinstalar Office.lnk").write_text("x")
    (menu / "Google Chrome.lnk").write_text("x")
    docs = tmp_path / "Documentos"
    (docs / "aulas").mkdir(parents=True)
    (docs / "aulas" / "Relatório Final.docx").write_text("x")
    monkeypatch.setattr(programas, "pastas_menu_iniciar", lambda: [str(menu)])
    monkeypatch.setattr(programas, "pastas_area_trabalho", lambda: [])
    monkeypatch.setattr(programas, "pastas_arquivos", lambda extras=(): [str(docs)])
    p = programas.Programas(dict(PADRAO))
    assert [n for n, _ in p.procurar_programa("word")] == ["Word"]
    assert p.procurar_programa("crome")[0][0] == "Google Chrome"
    assert p.procurar_programa("calculadora") == [("calculadora", "calc")]
    assert not any("Desinstalar" in n for n, _ in p.procurar_programa("office"))
    achados = p.procurar_arquivo("relatorio final")
    assert achados and achados[0][0] == "Relatório Final.docx"


# ------------------------------------------------------------- manutenção
def test_limpeza_so_apaga_temporarios_antigos(monkeypatch, tmp_path):
    temp = tmp_path / "dados" / "Temp"
    (temp / "sub").mkdir(parents=True)
    velho, novo = temp / "velho.tmp", temp / "novo.tmp"
    velho_sub = temp / "sub" / "velho2.tmp"
    for f in (velho, novo, velho_sub):
        f.write_bytes(b"x" * 1000)
    antigo = time.time() - 3 * 86400
    os.utime(velho, (antigo, antigo))
    os.utime(velho_sub, (antigo, antigo))
    monkeypatch.setattr(manutencao, "_registrar", lambda t: None)
    liberado, quantos = manutencao.limpar_temporarios(24, pastas=[str(temp)])
    assert quantos == 2 and liberado == 2000
    assert novo.exists() and not velho.exists() and not (temp / "sub").exists()


def test_limpeza_recusa_pasta_que_nao_e_temporaria(monkeypatch, tmp_path):
    pasta = tmp_path / "MeusDocumentos"
    pasta.mkdir()
    arq = pasta / "tese.docx"
    arq.write_text("importante")
    antigo = time.time() - 30 * 86400
    os.utime(arq, (antigo, antigo))
    monkeypatch.setattr(manutencao, "_registrar", lambda t: None)
    assert manutencao.limpar_temporarios(1, pastas=[str(pasta)]) == (0, 0)
    assert arq.exists()


def test_alertas():
    cfg = dict(PADRAO)
    m = {"cpu": 10, "memoria": 95, "disco_livre_pct": 5, "disco_livre_gb": 3,
         "bateria": 10, "carregando": False, "dias_ligado": 9}
    codigos = [c for c, _ in manutencao.alertas(cfg, m)]
    assert codigos == ["disco", "memoria", "bateria", "ligado"]
    m.update(memoria=40, disco_livre_pct=50, carregando=True, dias_ligado=1)
    assert manutencao.alertas(cfg, m) == []


def test_status_falado_funciona():
    texto = manutencao.status_falado()
    assert "disco com" in texto


# --------------------------------------------------------------------- IA
class _ServidorFalso(BaseHTTPRequestHandler):
    pedidos = []
    recusar = False

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.pedidos.append(corpo)
        formato = corpo.get("output_config", {}).get("format")
        texto = json.dumps({"acao": "conversar", "alvo": "piada"}) if formato else "Uma sala."
        resposta = {
            "id": "msg_1", "type": "message", "role": "assistant", "model": corpo["model"],
            "content": [{"type": "text", "text": texto}],
            "stop_reason": "refusal" if self.recusar else "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1}}
        dados = json.dumps(resposta).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *a):
        pass


@pytest.fixture
def ia_falsa(monkeypatch):
    pytest.importorskip("anthropic")
    servidor = HTTPServer(("127.0.0.1", 0), _ServidorFalso)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "teste")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{servidor.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    _ServidorFalso.pedidos, _ServidorFalso.recusar = [], False
    from assistente.ia import IA
    yield IA(dict(PADRAO, nome_usuario="Fulano", perfil_usuario="Perfil de teste."))
    servidor.shutdown()


def test_ia_descreve_e_responde_perguntas(ia_falsa):
    assert ia_falsa.descrever_imagem(b"\xff\xd8jpeg", "cena") == "Uma sala."
    assert ia_falsa.perguntar_sobre_imagem("tem alguém?") == "Uma sala."
    ultimo = _ServidorFalso.pedidos[-1]
    assert [m["role"] for m in ultimo["messages"]] == ["user", "assistant", "user"]
    assert "Fulano" in ultimo["system"] and "Perfil de teste." in ultimo["system"]
    assert ultimo["fallbacks"] == "default"


def test_ia_interpreta_comando(ia_falsa):
    assert ia_falsa.interpretar("me conta uma piada") == {"acao": "conversar", "alvo": "piada"}


def test_ia_recusa_e_avisada(ia_falsa):
    _ServidorFalso.recusar = True
    assert "preferiu não responder" in ia_falsa.descrever_imagem(b"x", "cena")
    assert ia_falsa.interpretar("x") is None


def test_ia_sem_chave(monkeypatch):
    pytest.importorskip("anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    from assistente.ia import IA
    ia = IA(dict(PADRAO))
    assert not ia.disponivel and "chave" in ia.erro
    assert "chave" in ia.descrever_imagem(b"x")


# ------------------------------------------------------------- microfone
def test_microfone_sounddevice_com_reconhecedor_real(monkeypatch):
    """Áudio sintético: silêncio, 'fala' (onda forte), silêncio."""
    sr = pytest.importorskip("speech_recognition")
    import math
    import struct
    from assistente import microfone

    taxa, bloco = 16000, 1024
    amostras = [0] * taxa                                   # 1 s silêncio
    amostras += [int(12000 * math.sin(2 * math.pi * 440 * i / taxa)) for i in range(taxa)]
    amostras += [0] * (2 * taxa)                            # 2 s silêncio
    audio = struct.pack(f"<{len(amostras)}h", *amostras)

    class FluxoFalso:
        def __init__(self, **kw):
            assert kw["dtype"] == "int16" and kw["channels"] == 1
            self.pos = 0

        def start(self):
            pass

        def stop(self):
            pass

        def close(self):
            pass

        def read(self, n):
            pedaco = audio[self.pos:self.pos + 2 * n]
            self.pos += 2 * n
            if len(pedaco) < 2 * n:
                pedaco += b"\0" * (2 * n - len(pedaco))
            return memoryview(pedaco), False

    class SdFalso:
        RawInputStream = FluxoFalso

    monkeypatch.setattr(microfone, "sounddevice", SdFalso)
    rec = sr.Recognizer()
    rec.energy_threshold = 300
    rec.dynamic_energy_threshold = False
    rec.pause_threshold = 0.5
    with microfone.MicrofoneSD(taxa, bloco) as fonte:
        gravado = rec.listen(fonte, timeout=3, phrase_time_limit=5)
    assert isinstance(gravado, sr.AudioData)
    segundos = len(gravado.frame_data) / (taxa * 2)
    assert 0.9 < segundos < 2.5, segundos
