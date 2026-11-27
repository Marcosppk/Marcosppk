import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from assistente.comandos import Assistente, interpretar_local
from assistente.escuta import extrair_apos_ativacao
from assistente.texto import melhores, normalizar, para_numero


@pytest.mark.parametrize("frase, acao, alvo", [
    ("Abrir o navegador", "abrir_programa", "navegador"),
    ("abre o Word", "abrir_programa", "word"),
    ("Bit, abra o bloco de notas", "abrir_programa", "bloco de notas"),
    ("abrir arquivo relatório final", "abrir_arquivo", "relatorio final"),
    ("abre a planilha de notas", "abrir_arquivo", "de notas"),
    ("O que você está vendo?", "descrever_cena", ""),
    ("descreve a sala", "descrever_cena", ""),
    ("Leia este papel", "ler_texto", ""),
    ("o que está escrito aqui", "ler_texto", ""),
    ("descreva a tela", "descrever_tela", ""),
    ("quem está aqui?", "descrever_pessoas", ""),
    ("liste a área de trabalho", "listar_area_trabalho", ""),
    ("vai até a lixeira", "robo_ir", "lixeira"),
    ("vá até o Chrome e abre", "robo_abrir_icone", "chrome"),
    ("clica no ícone do Word", "robo_abrir_icone", "word"),
    ("como está o computador?", "status_computador", ""),
    ("limpar arquivos temporários", "limpar_temporarios", ""),
    ("esvaziar a lixeira", "esvaziar_lixeira", ""),
    ("fazer manutenção", "manutencao_completa", ""),
    ("o computador está lento", "processos_pesados", ""),
    ("que horas são", "hora", ""),
    ("que dia é hoje", "data", ""),
    ("pare", "calar", ""),
    ("repete", "repetir", ""),
    ("ajuda", "ajuda", ""),
])
def test_interpretar_local(frase, acao, alvo):
    comando = interpretar_local(frase)
    assert comando is not None, frase
    assert comando["acao"] == acao
    assert comando["alvo"] == alvo


def test_frase_livre_vai_para_ia():
    assert interpretar_local("qual a capital da Mongólia") is None


def test_ativacao():
    ativ = ["bit", "robo"]
    assert extrair_apos_ativacao("Bit, abrir navegador", ativ) == "abrir navegador"
    assert extrair_apos_ativacao("Robô que horas são", ativ) == "que horas são"
    assert extrair_apos_ativacao("bit", ativ) == ""
    assert extrair_apos_ativacao("bitcoin subiu", ativ) is None
    assert extrair_apos_ativacao("conversa normal", ativ) is None


def test_numeros_e_busca():
    assert para_numero("o segundo") == 2
    assert para_numero("número 3") == 3
    assert para_numero("três") == 3
    assert normalizar("Relatório  Final!") == "relatorio final"
    nomes = ["Microsoft Word", "Microsoft Excel", "Google Chrome", "Lixeira"]
    assert melhores("word", nomes)[0] == "Microsoft Word"
    assert melhores("crome", nomes)[0] == "Google Chrome"
    assert melhores("lixeira", nomes) == ["Lixeira"]


class FalaFalsa:
    def __init__(self):
        self.ditos = []

    def dizer(self, t, interromper=False):
        self.ditos.append(t)

    def calar(self):
        pass

    def repetir(self):
        pass


class IAFalsa:
    disponivel = False


def test_escolha_e_confirmacao():
    fala = FalaFalsa()
    a = Assistente({"temporarios_idade_horas": 24}, fala, IAFalsa(), programas=None)
    escolhido = []
    a._oferecer_escolha(["x", "y"], ["Xis", "Ípsilon"], escolhido.append, "itens")
    assert "1, Xis; 2, Ípsilon" in fala.ditos[-1]
    a._processar("o segundo")
    assert escolhido == ["y"]

    feito = []
    a.pendente = ("confirmar", lambda: feito.append(True))
    a._processar("não")
    assert not feito and a.pendente is None
    a.pendente = ("confirmar", lambda: feito.append(True))
    a._processar("sim, pode")
    assert feito == [True]
