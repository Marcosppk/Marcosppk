"""Ícones da área de trabalho: nomes, posições na tela e caminhos.

As posições vêm da UI Automation do Windows (biblioteca 'uiautomation'),
que lê a lista de ícones do Explorer. Assim o robozinho anda até o lugar
real de cada ícone. Se não der para ler as posições, o robô usa uma grade
estimada, e os ícones ainda podem ser abertos pelo nome.
"""
import os
import sys

from .programas import nome_amigavel, pastas_area_trabalho

EH_WINDOWS = sys.platform.startswith("win")


class Icone:
    def __init__(self, nome, x=None, y=None, caminho=None):
        self.nome, self.x, self.y, self.caminho = nome, x, y, caminho

    def __repr__(self):
        return f"Icone({self.nome!r}, {self.x}, {self.y})"


def _posicoes_uia():
    """{nome: (x_centro, y_centro)} lido do Explorer, ou {} se falhar."""
    if not EH_WINDOWS:
        return {}
    try:
        import uiautomation as auto
    except ImportError:
        return {}
    posicoes = {}
    try:
        with auto.UIAutomationInitializerInThread():
            posicoes = _ler_lista(auto)
    except Exception as erro:
        print(f"[area_trabalho] não consegui ler posições: {erro}")
    return posicoes


def _ler_lista(auto):
    """Os ícones ficam numa lista (SysListView32) dentro da janela Progman,
    ou de uma das várias janelas WorkerW, dependendo do papel de parede."""
    posicoes = {}
    for janela in auto.GetRootControl().GetChildren():
        if janela.ClassName not in ("Progman", "WorkerW"):
            continue
        lista = janela.ListControl(searchDepth=3, ClassName="SysListView32")
        if not lista.Exists(0.2, 0):
            continue
        for item in lista.GetChildren():
            r = item.BoundingRectangle
            if r.width() > 0:
                posicoes[item.Name] = ((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        if posicoes:
            break
    return posicoes


def listar_icones(largura_tela=1920, altura_tela=1080):
    """Lista de Icone, na ordem da tela (colunas de cima para baixo)."""
    caminhos = {}
    for pasta in pastas_area_trabalho():
        try:
            for nome in os.listdir(pasta):
                if nome.lower() == "desktop.ini" or nome.startswith("~$"):
                    continue
                caminhos.setdefault(nome_amigavel(nome), os.path.join(pasta, nome))
        except OSError:
            pass

    posicoes = _posicoes_uia()
    icones = []
    nomes = list(posicoes) or sorted(caminhos, key=str.lower)
    for i, nome in enumerate(nomes):
        if nome in posicoes:
            x, y = posicoes[nome]
        else:
            # grade padrão do Windows: colunas de ~75 px, linhas de ~100 px
            por_coluna = max(1, (altura_tela - 60) // 100)
            x = 40 + (i // por_coluna) * 75
            y = 50 + (i % por_coluna) * 100
        icones.append(Icone(nome, x, y, caminhos.get(nome)))
    # Ícones do sistema (Lixeira, Este Computador) não têm arquivo
    for ic in icones:
        if ic.caminho is None:
            n = ic.nome.lower()
            if "lixeira" in n or "recycle" in n:
                ic.caminho = "shell:RecycleBinFolder"
            elif "computador" in n or "computer" in n or n == "este pc":
                ic.caminho = "shell:MyComputerFolder"
    icones.sort(key=lambda ic: (ic.x // 50, ic.y))
    return icones
