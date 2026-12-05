"""Conversa com a IA Claude: descrever imagens, entender comandos livres e
responder perguntas.

A chave fica na variável de ambiente ANTHROPIC_API_KEY (nunca no código).
"""
import base64
import json
import os

try:
    import anthropic
except ImportError:
    anthropic = None

BETA_FALLBACK = "server-side-fallback-2026-07-01"

REGRAS_FALA = (
    "Tudo que você escreve será LIDO EM VOZ ALTA por um sintetizador, então: "
    "escreva em português do Brasil, frases curtas e naturais, sem markdown, sem "
    "listas com marcadores, sem emojis, sem símbolos. Trate a pessoa como a "
    "adulta capaz que ela é: direto, respeitoso, sem tom infantil e sem pena."
)


def montar_perfil(cfg):
    """Prompt de sistema: quem é o usuário (vem do config.json) + regras de fala."""
    nome = cfg.get("nome_usuario")
    de_quem = f", assistente pessoal de {nome}" if nome else ", um assistente pessoal"
    return (f"Você é o {cfg.get('nome_robo', 'Bit')}{de_quem}. "
            f"{cfg.get('perfil_usuario', '')} {REGRAS_FALA}")

MODOS_IMAGEM = {
    "cena": (
        "Esta foto é da webcam do usuário, apontada para onde ele está. Descreva "
        "a cena como se fosse os olhos dele. Comece com uma frase de resumo. "
        "Depois diga quem está presente (quantas pessoas, posição, expressão, o "
        "que fazem, roupas marcantes), objetos importantes e onde estão em "
        "relação a ele (à sua frente, à esquerda, à direita, perto, longe), e "
        "qualquer texto visível. Se houver algo que mereça atenção para a "
        "segurança de quem não enxerga ou usa cadeira de rodas (obstáculo, degrau, objeto caindo, fogo, "
        "porta aberta), diga isso primeiro. Seja breve: no máximo uns 6 frases, "
        "a menos que ele peça detalhes."
    ),
    "texto": (
        "Leia em voz alta todo o texto visível nesta imagem, na ordem natural de "
        "leitura, exatamente como está escrito. Antes, diga em poucas palavras "
        "que tipo de material é (por exemplo: carta, tela de celular, rótulo, "
        "livro). Se parte estiver ilegível ou cortada, avise onde."
    ),
    "tela": (
        "Esta é uma captura da tela do computador do usuário. Diga qual programa "
        "ou janela está em primeiro plano, o que ela mostra, mensagens de erro ou "
        "avisos, botões e campos importantes e onde estão. Se houver uma janela "
        "pedindo uma decisão, leia o texto dela e as opções."
    ),
    "pessoas": (
        "Foque nas pessoas desta foto da webcam: quantas, posição em relação ao "
        "usuário, idade aparente, expressão, gestos, se estão olhando para ele. "
        "Não tente identificar quem é a pessoa pelo rosto."
    ),
}

ACOES = [
    "abrir_programa", "abrir_arquivo", "descrever_cena", "ler_texto",
    "descrever_tela", "descrever_pessoas", "pergunta_imagem", "robo_ir",
    "robo_abrir_icone", "listar_area_trabalho", "status_computador",
    "manutencao_completa", "limpar_temporarios", "esvaziar_lixeira",
    "processos_pesados", "hora", "data", "conversar", "ajuda", "repetir",
    "calar", "encerrar", "desconhecido",
]

ESQUEMA_COMANDO = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ACOES},
        "alvo": {
            "type": "string",
            "description": "Nome do programa, arquivo, ícone ou a pergunta. Vazio se não houver.",
        },
    },
    "required": ["acao", "alvo"],
    "additionalProperties": False,
}


class IA:
    def __init__(self, cfg):
        self.cfg = cfg
        self.cliente = None
        self.erro = None
        self._historico_imagem = []   # para perguntas sobre a última imagem
        self._historico_conversa = []
        if anthropic is None:
            self.erro = "A biblioteca anthropic não está instalada."
            return
        try:
            if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
                self.erro = ("a chave da IA não foi configurada. Grave a variável "
                             "ANTHROPIC_API_KEY, como explica o guia de instalação.")
                return
            # 90 s por tentativa: a pessoa está esperando, sem ver a tela
            self.cliente = anthropic.Anthropic(timeout=90.0, max_retries=2)
        except Exception as e:
            self.erro = f"não consegui ligar a IA ({e})."

    @property
    def disponivel(self):
        return self.cliente is not None

    # ------------------------------------------------------------ chamada base
    def _chamar(self, mensagens, esforco, max_tokens=4000, formato=None):
        parametros = dict(
            model=self.cfg["modelo_ia"],
            max_tokens=max_tokens,
            system=montar_perfil(self.cfg),
            messages=mensagens,
            output_config={"effort": esforco},
            betas=[BETA_FALLBACK],
            fallbacks="default",
        )
        if formato:
            parametros["output_config"]["format"] = formato
        try:
            resposta = self.cliente.beta.messages.create(**parametros)
        except anthropic.AuthenticationError:
            return None, "A chave da IA é inválida. Verifique a variável ANTHROPIC_API_KEY."
        except anthropic.RateLimitError:
            return None, "A IA está ocupada agora. Tente de novo em um minuto."
        except anthropic.BadRequestError as e:
            return None, f"A IA recusou o pedido: {e.message}"
        except anthropic.APIStatusError as e:
            return None, f"A IA deu um erro, código {e.status_code}. Tente de novo."
        except anthropic.APITimeoutError:
            return None, "A IA demorou demais para responder. Tente de novo."
        except anthropic.APIConnectionError:
            return None, "Sem conexão com a internet para usar a IA."
        except anthropic.AnthropicError as e:
            print(f"[ia] erro: {e!r}")
            return None, "Não consegui usar a IA agora."
        if resposta.stop_reason == "refusal":
            return resposta, "A IA preferiu não responder a esse pedido."
        texto = " ".join(b.text for b in resposta.content if b.type == "text").strip()
        return resposta, texto

    # --------------------------------------------------------------- imagens
    def descrever_imagem(self, jpeg_bytes, modo="cena", pergunta=None):
        if not self.disponivel:
            return self.erro
        instrucao = pergunta or MODOS_IMAGEM.get(modo, MODOS_IMAGEM["cena"])
        conteudo = [
            {"type": "image", "source": {
                "type": "base64", "media_type": "image/jpeg",
                "data": base64.standard_b64encode(jpeg_bytes).decode("ascii")}},
            {"type": "text", "text": instrucao},
        ]
        self._historico_imagem = [{"role": "user", "content": conteudo}]
        resposta, texto = self._chamar(self._historico_imagem,
                                       self.cfg["esforco_descricao"])
        if resposta is not None and resposta.stop_reason != "refusal":
            self._historico_imagem.append({"role": "assistant", "content": resposta.content})
        else:
            self._historico_imagem = []
        return texto

    def perguntar_sobre_imagem(self, pergunta):
        if not self.disponivel:
            return self.erro
        if not self._historico_imagem:
            return "Ainda não tenho nenhuma imagem. Peça para eu descrever a cena primeiro."
        mensagens = self._historico_imagem + [{"role": "user", "content": pergunta}]
        resposta, texto = self._chamar(mensagens, self.cfg["esforco_descricao"])
        if resposta is not None and resposta.stop_reason != "refusal":
            self._historico_imagem = mensagens + [
                {"role": "assistant", "content": resposta.content}]
        return texto

    # ------------------------------------------------------------- comandos
    def interpretar(self, frase, contexto=""):
        """Traduz uma frase livre em {acao, alvo}. Retorna None se falhar."""
        if not self.disponivel:
            return None
        pedido = (
            "Classifique o pedido do usuário em uma das ações do esquema. "
            "Use 'pergunta_imagem' se ele perguntar algo sobre a última imagem "
            "descrita; 'conversar' para perguntas gerais, dúvidas ou bate-papo "
            "(nesse caso alvo é a pergunta inteira). 'alvo' é o nome do programa, "
            "arquivo ou ícone, sem artigos.\n"
            f"Contexto: {contexto or 'nenhum'}\n"
            f"Pedido: {frase}"
        )
        resposta, texto = self._chamar(
            [{"role": "user", "content": pedido}], self.cfg["esforco_comandos"],
            max_tokens=2000, formato={"type": "json_schema", "schema": ESQUEMA_COMANDO})
        if resposta is None or resposta.stop_reason == "refusal":
            return None
        try:
            dados = json.loads(texto)
        except json.JSONDecodeError:
            return None
        if dados.get("acao") not in ACOES:
            return None
        return dados

    # ------------------------------------------------------------- conversa
    def conversar(self, pergunta):
        if not self.disponivel:
            return self.erro
        if len(self._historico_conversa) >= 40:   # conversa longa: recomeça
            self._historico_conversa = []
        mensagens = self._historico_conversa + [{"role": "user", "content": pergunta}]
        resposta, texto = self._chamar(mensagens, "medium", max_tokens=8000)
        if resposta is not None and resposta.stop_reason != "refusal":
            self._historico_conversa = mensagens + [
                {"role": "assistant", "content": resposta.content}]
        return texto
