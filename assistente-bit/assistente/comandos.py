"""Entende o que o usuário pediu (por voz ou digitado) e executa.

Primeiro tenta reconhecer o comando localmente (rápido e funciona sem
internet). Se não reconhecer, pergunta à IA o que a frase significa.
"""
import datetime
import queue
import re
import threading

from . import manutencao, visao
from .area_trabalho import listar_icones
from .fala import bip
from .programas import abrir
from .texto import melhores, normalizar, para_numero

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]

ARTIGO = r"(?:o |a |os |as |um |uma |no |na |do |da |pro |pra |para o |para a )?"

# (ação, expressão regular sobre o texto normalizado). A ordem importa:
# os padrões mais específicos vêm antes dos genéricos.
PADROES = [
    ("encerrar", r"^(desliga|desligar|desligue|encerra|encerrar|encerre|fecha|fechar|feche|sair|sai)( d?o)? (assistente|bit|robo|programa)$"),
    ("calar", r"^(para|pare|parar|silencio|cala|cale|chega|quieto)( a boca| de falar)?$"),
    ("repetir", r"^(repete|repita|repetir|de novo|fala de novo|o que voce disse)\b"),
    ("ajuda", r"^(ajuda|socorro me ajuda|o que voce (faz|sabe fazer)|quais (sao )?(os )?comandos|comandos)\b"),
    ("hora", r"\b(que horas|hora certa|horas sao)\b"),
    ("data", r"\b(que dia (e )?hoje|data de hoje|qual (e )?a data|dia de hoje)\b"),
    ("esvaziar_lixeira", r"\b(esvazia|esvaziar|limpa|limpar) " + ARTIGO + r"lixeira\b"),
    ("limpar_temporarios", r"\b(limpa|limpar|apaga|apagar) " + ARTIGO + r"(arquivos )?(temporarios|lixo)\b"),
    ("manutencao_completa", r"\b(manutencao|revisao|faxina|check ?up|limpeza geral|otimiza|otimizar)\b"),
    ("processos_pesados", r"\b(processos pesados|deixando (o computador )?lento|esta lento|usando (mais )?memoria|programas pesados)\b"),
    ("status_computador", r"\b(status|como (esta|anda) o (computador|pc|notebook)|estado do (computador|pc|notebook)|bateria)\b"),
    ("listar_area_trabalho", r"\b(lista|liste|listar|quais|le|leia|ler|fala|diga) .*(icones|area de trabalho)\b"),
    ("descrever_tela", r"\b(descreve|descreva|descrever|o que (tem|aparece|esta)|le|leia|ler|olha|olhe) " + ARTIGO + r"tela\b"),
    ("descrever_pessoas", r"\b(quem esta (aqui|ai|na sala|comigo|na minha frente)|tem alguem|quantas pessoas)\b"),
    ("ler_texto", r"\b(le|ler|leia|lendo) " + ARTIGO + r"(este |esse |isso|texto|papel|documento|carta|bilhete|rotulo|livro|folha|placa|o que esta escrito)"),
    ("ler_texto", r"\bo que esta escrito\b"),
    ("descrever_cena", r"\b(o que (voce|eu) (ve|vejo|esta vendo|estou vendo)|descreve|descrever|descreva|olha|olhe|o que tem (aqui|a minha frente|na minha frente|na sala)|onde estou|me descreve)\b"),
    ("robo_abrir_icone", r"\b(vai|va|anda|ande|ir) ate " + ARTIGO + r"(icone )?(?P<alvo>.+?) e (abre|abra|abrir|clica|toca)$"),
    ("robo_abrir_icone", r"\b(clica|clique|toca|toque|aperta) (no|na|em) (icone )?(do |da )?(?P<alvo>.+)$"),
    ("robo_ir", r"\b(vai|va|anda|ande|ir|mostra|mostre) (ate|onde esta|onde fica) " + ARTIGO + r"(icone )?(?P<alvo>.+)$"),
    ("abrir_arquivo", r"\b(abre|abrir|abra|mostra) " + ARTIGO + r"(arquivo|documento|planilha|pasta|foto|musica|video|pdf) (?P<alvo>.+)$"),
    ("abrir_programa", r"^(?:\w+ )?(abre|abrir|abra|executa|executar|execute|inicia|iniciar|inicie|liga|ligar|roda|rodar) " + ARTIGO + r"(programa |aplicativo |app )?(?P<alvo>.+)$"),
]

AJUDA = (
    "Eu entendo frases como estas. Para ver: o que você está vendo; leia este papel; "
    "quem está aqui; descreva a tela. Depois de uma descrição, pode me perguntar "
    "detalhes sobre a imagem. Para o computador: abra o navegador; abra o arquivo "
    "relatório; liste a área de trabalho; vá até a lixeira; clique no Word. "
    "Para cuidar do computador: status do computador; processos pesados; limpar "
    "temporários; esvaziar lixeira; fazer manutenção. Também: que horas são, repita, "
    "pare, e desligar assistente. Atalhos de teclado, todos com Control e Alt: Espaço para falar comigo, "
    "C para digitar um comando, D para descrever a cena, L para ler texto, T para "
    "descrever a tela, S para o status, R para repetir, X para eu parar de falar, e A "
    "para esta ajuda. Se eu não entender, eu pergunto à inteligência artificial."
)


def interpretar_local(frase):
    """Retorna {'acao': ..., 'alvo': ...} ou None se não reconhecer."""
    texto = normalizar(frase)
    if not texto:
        return None
    for acao, padrao in PADROES:
        achou = re.search(padrao, texto)
        if achou:
            alvo = achou.groupdict().get("alvo") or ""
            return {"acao": acao, "alvo": alvo.strip()}
    return None


class Assistente:
    def __init__(self, cfg, fala, ia, programas, robo=None, ao_encerrar=None):
        self.cfg = cfg
        self.fala = fala
        self.ia = ia
        self.programas = programas
        self.robo = robo
        self.ao_encerrar = ao_encerrar
        self.pendente = None      # ("escolha", itens, acao) ou ("confirmar", funcao)
        self._fila = queue.Queue()
        self._ultima_descricao = False
        threading.Thread(target=self._trabalhador, daemon=True, name="comandos").start()

    # ---------------------------------------------------------- entrada
    def pedir(self, frase):
        """Pode ser chamado de qualquer thread; executa em ordem, sem travar."""
        if frase:
            self._fila.put(frase)

    def acao_direta(self, acao, alvo=""):
        self._fila.put({"acao": acao, "alvo": alvo})

    def _trabalhador(self):
        while True:
            item = self._fila.get()
            try:
                if isinstance(item, dict):
                    self._executar(item)
                else:
                    self._processar(item)
            except Exception as erro:
                print(f"[comandos] erro: {erro!r}")
                bip("erro")
                self.fala.dizer("Desculpe, aconteceu um erro ao fazer isso.")

    def _processar(self, frase):
        print(f"[comandos] pedido: {frase!r}")
        if self.pendente and self._resolver_pendente(frase):
            return
        comando = interpretar_local(frase)
        if comando is None and self._ultima_descricao and self.ia.disponivel:
            # depois de uma descrição, frases soltas viram perguntas sobre a imagem
            contexto = "Acabei de descrever uma imagem para ele."
        else:
            contexto = ""
        if comando is None:
            if not self.ia.disponivel:
                self.fala.dizer(f"Não entendi: {frase}. Diga ajuda para ouvir os comandos.")
                return
            comando = self.ia.interpretar(frase, contexto)
            if comando is None:
                self.fala.dizer("Não consegui entender. Pode repetir de outro jeito?")
                return
            if comando["acao"] in ("conversar", "pergunta_imagem") and not comando["alvo"]:
                comando["alvo"] = frase
        self._executar(comando)

    def _resolver_pendente(self, frase):
        tipo = self.pendente[0]
        norm = normalizar(frase)
        if tipo == "confirmar":
            funcao = self.pendente[1]
            if re.match(r"^(sim|pode|confirmo|claro|isso|ok|manda|faz)\b", norm):
                self.pendente = None
                funcao()
                return True
            if re.match(r"^(nao|cancela|deixa|esquece)\b", norm):
                self.pendente = None
                self.fala.dizer("Tudo bem, cancelado.")
                return True
        elif tipo == "escolha":
            _, itens, acao = self.pendente
            numero = para_numero(frase)
            if numero and 1 <= numero <= len(itens):
                self.pendente = None
                acao(itens[numero - 1])
                return True
            if re.match(r"^(nenhum|cancela|deixa)\b", norm):
                self.pendente = None
                self.fala.dizer("Tudo bem.")
                return True
        self.pendente = None     # outra coisa: esquece a pergunta e segue
        return False

    def _oferecer_escolha(self, itens, nomes, acao, o_que):
        if len(itens) == 1:
            acao(itens[0])
            return
        self.pendente = ("escolha", itens, acao)
        opcoes = "; ".join(f"{i}, {n}" for i, n in enumerate(nomes, 1))
        self.fala.dizer(f"Achei {len(itens)} {o_que}: {opcoes}. Qual número?")

    # ---------------------------------------------------------- execução
    def _executar(self, comando):
        acao, alvo = comando["acao"], comando.get("alvo", "")
        if acao not in ("pergunta_imagem", "repetir", "calar"):
            self._ultima_descricao = acao in ("descrever_cena", "ler_texto",
                                              "descrever_tela", "descrever_pessoas")
        metodo = getattr(self, f"_a_{acao}", None)
        if metodo is None:
            self.fala.dizer("Não sei fazer isso ainda.")
            return
        metodo(alvo)

    # --- fala e tempo
    def _a_encerrar(self, _):
        if not self.ao_encerrar:
            return
        self.pendente = ("confirmar", self.ao_encerrar)
        self.fala.dizer("Quer mesmo desligar o assistente? Diga sim ou não.")

    def _a_calar(self, _):
        self.fala.calar()

    def _a_repetir(self, _):
        self.fala.repetir()

    def _a_ajuda(self, _):
        self.fala.dizer(AJUDA)

    def _a_hora(self, _):
        agora = datetime.datetime.now()
        self.fala.dizer(f"São {agora.hour} horas e {agora.minute} minutos.")

    def _a_data(self, _):
        hoje = datetime.date.today()
        self.fala.dizer(f"Hoje é {DIAS[hoje.weekday()]}, {hoje.day} de "
                        f"{MESES[hoje.month - 1]} de {hoje.year}.")

    def _a_desconhecido(self, _):
        self.fala.dizer("Não entendi o pedido. Diga ajuda para ouvir exemplos.")

    # --- visão
    def _descrever(self, modo, fonte="webcam", pergunta=None):
        self.fala.dizer("Olhando." if fonte == "webcam" else "Vendo a tela.")
        try:
            if fonte == "webcam":
                foto = visao.foto_webcam(self.cfg["camera_indice"], self.cfg["camera_largura_max"])
            else:
                foto = visao.foto_tela()
        except RuntimeError as erro:
            bip("erro")
            self.fala.dizer(str(erro))
            return
        bip("ok")
        self.fala.dizer(self.ia.descrever_imagem(foto, modo, pergunta))

    def _a_descrever_cena(self, alvo):
        self._descrever("cena")

    def _a_ler_texto(self, _):
        self._descrever("texto")

    def _a_descrever_tela(self, _):
        self._descrever("tela", fonte="tela")

    def _a_descrever_pessoas(self, _):
        self._descrever("pessoas")

    def _a_pergunta_imagem(self, pergunta):
        self.fala.dizer(self.ia.perguntar_sobre_imagem(pergunta))

    def _a_conversar(self, pergunta):
        self.fala.dizer(self.ia.conversar(pergunta))

    # --- programas e arquivos
    def _a_abrir_programa(self, nome):
        if not nome:
            self.fala.dizer("Qual programa?")
            return
        achados = self.programas.procurar_programa(nome)
        if not achados:
            # talvez seja um arquivo
            arquivos = self.programas.procurar_arquivo(nome)
            if arquivos:
                return self._a_abrir_arquivo(nome, arquivos)
            self.fala.dizer(f"Não encontrei o programa {nome}.")
            return

        def abrir_item(item):
            falado, destino = item
            ok, erro = abrir(destino)
            self.fala.dizer(f"Abrindo {falado}." if ok else f"Não consegui abrir {falado}.")
        self._oferecer_escolha(achados, [a[0] for a in achados], abrir_item, "programas")

    def _a_abrir_arquivo(self, nome, achados=None):
        if not nome:
            self.fala.dizer("Qual arquivo?")
            return
        if achados is None:
            self.fala.dizer("Procurando.")
            achados = self.programas.procurar_arquivo(nome)
        if not achados:
            self.fala.dizer(f"Não encontrei o arquivo {nome}.")
            return

        def abrir_item(item):
            falado, destino = item
            ok, _ = abrir(destino)
            self.fala.dizer(f"Abrindo {falado}." if ok else f"Não consegui abrir {falado}.")
        self._oferecer_escolha(achados, [a[0] for a in achados], abrir_item, "arquivos")

    # --- área de trabalho e robô
    def _icones(self):
        if self.robo:
            return listar_icones(self.robo.tela_l, self.robo.tela_a)
        return listar_icones()

    def _a_listar_area_trabalho(self, _):
        icones = self._icones()
        if not icones:
            self.fala.dizer("A área de trabalho está vazia.")
            return
        nomes = "; ".join(i.nome for i in icones)
        self.fala.dizer(f"Há {len(icones)} ícones na área de trabalho: {nomes}.")

    def _achar_icone(self, nome, depois):
        icones = self._icones()
        achados = melhores(nome, icones, chave=lambda i: i.nome, minimo=0.55)
        if not achados:
            self.fala.dizer(f"Não achei o ícone {nome} na área de trabalho.")
            return
        self._oferecer_escolha(achados, [i.nome for i in achados], depois, "ícones")

    def _a_robo_ir(self, nome):
        def ir(icone):
            self.fala.dizer(f"Indo até {icone.nome}.")
            if self.robo:
                self.robo.ordem("ir_para", icone.x, icone.y,
                                lambda: self.fala.dizer(f"Cheguei em {icone.nome}."))
        self._achar_icone(nome, ir)

    def _a_robo_abrir_icone(self, nome):
        def ir_e_abrir(icone):
            def tocar():
                destino = icone.caminho or icone.nome
                ok, _ = abrir(destino)
                if ok:
                    self.fala.dizer(f"Abrindo {icone.nome}.")
                    self.robo and self.robo.ordem("comemorar")
                else:
                    self.fala.dizer(f"Não consegui abrir {icone.nome}.")
            if self.robo:
                self.fala.dizer(f"Indo abrir {icone.nome}.")
                self.robo.ordem("ir_para", icone.x, icone.y, tocar)
            else:
                tocar()
        self._achar_icone(nome, ir_e_abrir)

    # --- manutenção
    def _a_status_computador(self, _):
        self.fala.dizer(manutencao.status_falado())

    def _a_processos_pesados(self, _):
        self.fala.dizer(manutencao.processos_pesados())

    def _a_limpar_temporarios(self, _):
        self.fala.dizer("Limpando arquivos temporários.")
        liberado, quantos = manutencao.limpar_temporarios(self.cfg["temporarios_idade_horas"])
        if quantos:
            self.fala.dizer(f"Pronto. Apaguei {quantos} arquivos e liberei "
                            f"{manutencao._falar_tamanho(liberado)}.")
            self.robo and self.robo.ordem("comemorar")
        else:
            self.fala.dizer("Não havia nada para limpar.")

    def _a_esvaziar_lixeira(self, _):
        def esvaziar():
            ok, msg = manutencao.esvaziar_lixeira()
            self.fala.dizer(msg)
        self.pendente = ("confirmar", esvaziar)
        self.fala.dizer("Os arquivos da lixeira serão apagados para sempre. Confirma? Diga sim ou não.")

    def _a_manutencao_completa(self, _):
        self.fala.dizer("Vou revisar o computador. Isso leva cerca de um minuto.")
        relatorio = manutencao.manutencao_completa(self.cfg)
        self.fala.dizer(relatorio)
        self.robo and self.robo.ordem("comemorar")
