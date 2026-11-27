"""Encontrar e abrir programas e arquivos pelo nome falado."""
import os
import subprocess
import sys

from .texto import melhores, normalizar

EH_WINDOWS = sys.platform.startswith("win")

EXTENSOES_PROGRAMA = {".lnk", ".exe", ".url", ".appref-ms", ".bat"}
PASTAS_IGNORADAS = {"node_modules", ".git", "__pycache__", "appdata", "$recycle.bin", "venv", ".venv"}


def pastas_area_trabalho():
    home = os.path.expanduser("~")
    candidatas = [
        os.path.join(home, "Desktop"),
        os.path.join(home, "Área de Trabalho"),
        os.path.join(home, "OneDrive", "Desktop"),
        os.path.join(home, "OneDrive", "Área de Trabalho"),
        os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop"),
    ]
    return [p for p in dict.fromkeys(candidatas) if os.path.isdir(p)]


def pastas_menu_iniciar():
    candidatas = [
        os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"),
                     r"Microsoft\Windows\Start Menu\Programs"),
    ]
    return [p for p in candidatas if os.path.isdir(p)]


def pastas_arquivos(extras=()):
    home = os.path.expanduser("~")
    nomes = ["Documents", "Documentos", "Downloads", "Music", "Músicas",
             "Pictures", "Imagens", "Videos", "Vídeos",
             os.path.join("OneDrive", "Documents"), os.path.join("OneDrive", "Documentos")]
    pastas = pastas_area_trabalho() + [os.path.join(home, n) for n in nomes] + list(extras)
    return [p for p in dict.fromkeys(pastas) if os.path.isdir(p)]


def nome_amigavel(caminho):
    nome = os.path.basename(caminho)
    base, ext = os.path.splitext(nome)
    return base if ext.lower() in EXTENSOES_PROGRAMA else nome


def _varrer(pasta, profundidade, so_programas, limite=20000):
    achados = []
    pilha = [(pasta, 0)]
    while pilha and len(achados) < limite:
        atual, nivel = pilha.pop()
        try:
            entradas = list(os.scandir(atual))
        except OSError:
            continue
        for e in entradas:
            if e.name.startswith(("~$", ".")) or e.name.lower() == "desktop.ini":
                continue
            try:
                eh_pasta = e.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if eh_pasta:
                if nivel < profundidade and e.name.lower() not in PASTAS_IGNORADAS:
                    pilha.append((e.path, nivel + 1))
                    if not so_programas:
                        achados.append(e.path)
            else:
                ext = os.path.splitext(e.name)[1].lower()
                if so_programas and ext not in EXTENSOES_PROGRAMA:
                    continue
                if so_programas and ("desinstal" in e.name.lower()
                                     or "uninstall" in e.name.lower()):
                    continue
                achados.append(e.path)
    return achados


class Programas:
    def __init__(self, cfg):
        self.cfg = cfg
        self._programas = None

    def atualizar(self):
        caminhos = []
        for pasta in pastas_menu_iniciar():
            caminhos += _varrer(pasta, 3, so_programas=True)
        for pasta in pastas_area_trabalho():
            caminhos += _varrer(pasta, 0, so_programas=True)
        self._programas = caminhos

    @property
    def programas(self):
        if self._programas is None:
            self.atualizar()
        return self._programas

    def procurar_programa(self, nome):
        """Lista de candidatos: (nome_falado, destino)."""
        apelidos = self.cfg.get("apelidos_programas", {})
        norm = normalizar(nome)
        for apelido, destino in apelidos.items():
            if normalizar(apelido) == norm:
                return [(apelido, destino)]
        candidatos = [(nome_amigavel(c), c) for c in self.programas]
        candidatos += [(a, d) for a, d in apelidos.items()]
        achados = melhores(nome, candidatos, chave=lambda x: x[0], minimo=0.6)
        # remove nomes repetidos (mesmo atalho no menu e na área de trabalho)
        vistos, unicos = set(), []
        for n, c in achados:
            if normalizar(n) not in vistos:
                vistos.add(normalizar(n))
                unicos.append((n, c))
        return unicos

    def procurar_arquivo(self, nome):
        caminhos = []
        for pasta in pastas_arquivos(self.cfg.get("pastas_extras_arquivos", [])):
            caminhos += _varrer(pasta, 3, so_programas=False, limite=5000)
        candidatos = [(os.path.basename(c), c) for c in caminhos]
        # compara tanto com o nome completo quanto sem a extensão
        achados = melhores(nome, candidatos,
                           chave=lambda x: os.path.splitext(x[0])[0], minimo=0.65)
        return achados


def abrir(destino):
    """Abre programa, arquivo, pasta ou endereço. Retorna (ok, mensagem)."""
    try:
        if EH_WINDOWS:
            if os.path.exists(destino) or ":" in destino:
                os.startfile(destino)
            else:
                # comandos como "notepad", "calc", "msedge"
                subprocess.Popen(f'start "" "{destino}"', shell=True)
        else:
            subprocess.Popen(["xdg-open", destino])
        return True, ""
    except OSError as erro:
        return False, str(erro)
