"""Manutenção preventiva do computador.

Verifica disco, memória, bateria, tempo ligado, saúde do disco, processos
pesados e limpa arquivos temporários. Um monitor em segundo plano avisa por
voz quando algo precisa de atenção, sem repetir o mesmo aviso toda hora.
Nada é apagado fora das pastas temporárias, e esvaziar a lixeira sempre
pede confirmação antes.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from .config import PASTA_APP

try:
    import psutil
except ImportError:
    psutil = None

EH_WINDOWS = sys.platform.startswith("win")
ARQUIVO_HISTORICO = os.path.join(PASTA_APP, "historico_manutencao.log")


def _registrar(texto):
    try:
        with open(ARQUIVO_HISTORICO, "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} {texto}\n")
    except OSError:
        pass


def _gb(bytes_):
    return bytes_ / 1024 ** 3


def _falar_tamanho(bytes_):
    mb = bytes_ / 1024 ** 2
    if mb >= 1024:
        return f"{mb / 1024:.1f} gigabytes".replace(".", ",")
    return f"{mb:.0f} megabytes"


def _disco_sistema():
    return os.environ.get("SystemDrive", "C:") + "\\" if EH_WINDOWS else "/"


# ------------------------------------------------------------------ medições
def medir():
    """Dicionário com as medições atuais (valores ausentes = None)."""
    m = {"cpu": None, "memoria": None, "disco_livre_pct": None,
         "disco_livre_gb": None, "bateria": None, "carregando": None,
         "dias_ligado": None}
    uso = shutil.disk_usage(_disco_sistema())
    m["disco_livre_pct"] = 100 * uso.free / uso.total
    m["disco_livre_gb"] = _gb(uso.free)
    if psutil:
        m["cpu"] = psutil.cpu_percent(interval=1)
        m["memoria"] = psutil.virtual_memory().percent
        m["dias_ligado"] = (time.time() - psutil.boot_time()) / 86400
        bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        if bat:
            m["bateria"], m["carregando"] = bat.percent, bat.power_plugged
    return m


def status_falado():
    m = medir()
    partes = []
    if m["cpu"] is not None:
        partes.append(f"Processador em {m['cpu']:.0f} por cento")
    if m["memoria"] is not None:
        partes.append(f"memória em {m['memoria']:.0f} por cento")
    partes.append(f"disco com {m['disco_livre_gb']:.0f} gigas livres, "
                  f"{m['disco_livre_pct']:.0f} por cento")
    if m["bateria"] is not None:
        estado = "carregando" if m["carregando"] else "na bateria"
        partes.append(f"bateria em {m['bateria']:.0f} por cento, {estado}")
    if m["dias_ligado"] is not None:
        dias = m["dias_ligado"]
        if dias >= 1:
            partes.append(f"ligado há {dias:.0f} dia{'s' if dias >= 2 else ''}")
        else:
            partes.append(f"ligado há {dias * 24:.0f} horas")
    return ". ".join(partes) + "."


def alertas(cfg, m=None):
    """Lista de (codigo, frase) com o que precisa de atenção."""
    m = m or medir()
    lista = []
    if m["disco_livre_pct"] is not None and m["disco_livre_pct"] < cfg["alerta_disco_livre_pct"]:
        lista.append(("disco", f"Atenção: o disco está quase cheio, só "
                      f"{m['disco_livre_pct']:.0f} por cento livre. Posso limpar os "
                      f"arquivos temporários se você pedir."))
    if m["memoria"] is not None and m["memoria"] > cfg["alerta_memoria_pct"]:
        lista.append(("memoria", f"A memória está em {m['memoria']:.0f} por cento. "
                      "Diga 'processos pesados' para saber quem está usando mais."))
    if (m["bateria"] is not None and not m["carregando"]
            and m["bateria"] < cfg["alerta_bateria_pct"]):
        lista.append(("bateria", f"Bateria baixa, {m['bateria']:.0f} por cento. "
                      "É bom ligar o carregador."))
    if m["dias_ligado"] is not None and m["dias_ligado"] > cfg["alerta_dias_ligado"]:
        lista.append(("ligado", f"O computador está ligado há {m['dias_ligado']:.0f} dias "
                      "sem reiniciar. Reiniciar ajuda a manter tudo rápido."))
    return lista


# ------------------------------------------------------------------ ações
def pastas_temporarias():
    """Pastas de arquivos temporários do sistema."""
    pastas = {tempfile.gettempdir()}
    if EH_WINDOWS:
        pastas.add(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Temp"))
        local = os.environ.get("LOCALAPPDATA")
        if local:
            pastas.add(os.path.join(local, "Temp"))
            pastas.add(os.path.join(local, r"Microsoft\Windows\INetCache"))
            pastas.add(os.path.join(local, "CrashDumps"))
    return pastas


def limpar_temporarios(idade_horas=24, pastas=None):
    """Apaga arquivos temporários antigos. Retorna (bytes_liberados, n_arquivos)."""
    pastas = set(pastas if pastas is not None else pastas_temporarias())
    # trava de segurança: só mexe em pastas que são claramente temporárias
    # (olha o nome da própria pasta, não o caminho inteiro)
    pastas = {p for p in pastas
              if any(t in os.path.basename(os.path.normpath(p)).lower()
                     for t in ("temp", "tmp", "cache", "crashdumps"))
              and len(os.path.normpath(p).split(os.sep)) >= 3}
    limite = time.time() - idade_horas * 3600
    liberado, quantos = 0, 0
    for pasta in pastas:
        if not os.path.isdir(pasta):
            continue
        for raiz, subpastas, arquivos in os.walk(pasta, topdown=False):
            for nome in arquivos:
                caminho = os.path.join(raiz, nome)
                try:
                    info = os.stat(caminho)
                    if info.st_mtime < limite:
                        os.remove(caminho)
                        liberado += info.st_size
                        quantos += 1
                except OSError:
                    pass        # em uso ou sem permissão: deixa quieto
            for nome in subpastas:
                try:
                    os.rmdir(os.path.join(raiz, nome))   # só remove se vazia
                except OSError:
                    pass
    _registrar(f"limpeza de temporários: {quantos} arquivos, {_falar_tamanho(liberado)}")
    return liberado, quantos


def esvaziar_lixeira():
    if not EH_WINDOWS:
        return False, "Só funciona no Windows."
    import ctypes
    # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
    resultado = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)
    if resultado in (0, -2147418113):     # S_OK ou lixeira já vazia
        _registrar("lixeira esvaziada")
        return True, "Lixeira esvaziada."
    return False, "Não consegui esvaziar a lixeira."


def processos_pesados(n=5):
    if not psutil:
        return "Não consigo ver os processos sem a biblioteca psutil."
    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            procs.append((p.info["memory_info"].rss, p.info["name"] or "?"))
        except (psutil.Error, AttributeError):
            pass
    # junta processos com o mesmo nome (ex.: várias abas do navegador)
    soma = {}
    for mem, nome in procs:
        chave = nome.lower().removesuffix(".exe")
        soma[chave] = soma.get(chave, 0) + mem
    top = sorted(soma.items(), key=lambda x: -x[1])[:n]
    partes = [f"{nome}, {_falar_tamanho(mem)}" for nome, mem in top]
    return "Os programas que mais usam memória são: " + "; ".join(partes) + "."


def saude_disco():
    if not EH_WINDOWS:
        return None
    try:
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-PhysicalDisk | Select-Object FriendlyName,HealthStatus | ConvertTo-Json"],
            capture_output=True, text=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        dados = json.loads(saida or "[]")
        if isinstance(dados, dict):
            dados = [dados]
        problemas = [d["FriendlyName"] for d in dados if d.get("HealthStatus") != "Healthy"]
        if not dados:
            return None
        if problemas:
            return ("Atenção: o disco " + ", ".join(problemas) +
                    " não está saudável. Faça backup dos seus arquivos o quanto antes.")
        return "A saúde do disco está boa."
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, KeyError):
        return None


def programas_inicializacao():
    """Nomes dos programas que abrem junto com o Windows."""
    if not EH_WINDOWS:
        return []
    import winreg
    nomes = []
    chaves = [(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
              (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run")]
    for raiz, caminho in chaves:
        try:
            with winreg.OpenKey(raiz, caminho) as chave:
                i = 0
                while True:
                    try:
                        nomes.append(winreg.EnumValue(chave, i)[0])
                        i += 1
                    except OSError:
                        break
        except OSError:
            pass
    return nomes


def manutencao_completa(cfg):
    """Faz a revisão completa e devolve o relatório falado."""
    frases = ["Começando a revisão do computador."]
    m = medir()
    frases.append(status_falado())
    liberado, quantos = limpar_temporarios(cfg["temporarios_idade_horas"])
    if quantos:
        frases.append(f"Apaguei {quantos} arquivos temporários e liberei {_falar_tamanho(liberado)}.")
    else:
        frases.append("Não havia arquivos temporários para limpar.")
    saude = saude_disco()
    if saude:
        frases.append(saude)
    inicio = programas_inicializacao()
    if len(inicio) > 8:
        frases.append(f"Há {len(inicio)} programas abrindo junto com o Windows; "
                      "isso pode deixar a inicialização lenta.")
    lista = alertas(cfg, medir())
    if lista:
        frases += [f for _, f in lista]
    else:
        frases.append("Está tudo em ordem.")
    _registrar("revisão completa: " + " ".join(frases[1:]))
    return " ".join(frases)


# --------------------------------------------------------- monitor contínuo
class Monitor:
    """Verifica de tempos em tempos e avisa por voz, sem repetir avisos."""

    REPETIR_APOS_H = 4

    def __init__(self, cfg, avisar):
        self.cfg = cfg
        self.avisar = avisar
        self._ultimo_aviso = {}

    def iniciar(self):
        threading.Thread(target=self._laco, daemon=True, name="monitor").start()

    def _laco(self):
        time.sleep(60)          # deixa o computador terminar de ligar
        while True:
            try:
                for codigo, frase in alertas(self.cfg):
                    ultimo = self._ultimo_aviso.get(codigo, 0)
                    if time.time() - ultimo > self.REPETIR_APOS_H * 3600:
                        self._ultimo_aviso[codigo] = time.time()
                        self.avisar(frase)
            except Exception as erro:
                print(f"[monitor] erro: {erro}")
            time.sleep(self.cfg["monitor_intervalo_min"] * 60)
