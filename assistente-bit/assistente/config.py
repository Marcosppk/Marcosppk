"""Configurações do Assistente Bit.

Tudo pode ser ajustado editando o arquivo config.json (criado na primeira
execução, ao lado do app.py). Valores que não estiverem no arquivo usam os
padrões abaixo.
"""
import copy
import json
import os

PASTA_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARQUIVO_CONFIG = os.path.join(PASTA_APP, "config.json")

PADRAO = {
    # Quem usa o assistente. Fica só no config.json deste computador.
    "nome_usuario": "",
    "perfil_usuario": (
        "A pessoa que você ajuda é cega e tem mobilidade reduzida. Ela usa um "
        "leitor de tela, uma caixa de som e um teclado."
    ),

    # Nome do robozinho e palavras que "acordam" a escuta contínua
    "nome_robo": "Bit",
    "palavras_ativacao": ["bit", "robô", "robo"],

    # Voz (SAPI do Windows). velocidade: -10 (lenta) a 10 (rápida)
    "voz_preferida": ["Maria", "Francisca", "Daniel", "Portuguese", "Português"],
    "voz_velocidade": 1,
    "voz_volume": 100,
    "eco_digitacao": True,          # fala cada letra no modo de digitar comando

    # Escuta por microfone
    "escuta_continua": True,        # fica ouvindo a palavra de ativação
    "idioma_reconhecimento": "pt-BR",
    "tempo_max_frase": 8,

    # Teclas de atalho (todas com uma mão do lado esquerdo do teclado)
    "atalhos": {
        "ouvir_comando": "ctrl+alt+space",
        "digitar_comando": "ctrl+alt+c",
        "descrever_cena": "ctrl+alt+d",
        "ler_texto": "ctrl+alt+l",
        "descrever_tela": "ctrl+alt+t",
        "status_computador": "ctrl+alt+s",
        "repetir": "ctrl+alt+r",
        "calar": "ctrl+alt+x",
        "ajuda": "ctrl+alt+a",
    },

    # Webcam
    "camera_indice": 0,
    "camera_largura_max": 1280,

    # IA (Claude). A chave fica na variável de ambiente ANTHROPIC_API_KEY.
    "modelo_ia": "claude-opus-5-5",
    "esforco_descricao": "low",     # low = mais rápido; high = mais detalhado
    "esforco_comandos": "low",

    # Robozinho
    "robo_visivel": True,
    "robo_passear_sozinho": True,
    "robo_velocidade": 6,           # pixels por quadro

    # Manutenção preventiva
    "monitor_intervalo_min": 30,
    "alerta_disco_livre_pct": 10,
    "alerta_memoria_pct": 90,
    "alerta_bateria_pct": 20,
    "alerta_dias_ligado": 7,
    "temporarios_idade_horas": 24,

    # Atalhos de nomes para programas: "como a pessoa fala": "o que abrir"
    "apelidos_programas": {
        "dosvox": r"C:\winvox\dosvox.exe",
        "navegador": "msedge",
        "internet": "msedge",
        "bloco de notas": "notepad",
        "calculadora": "calc",
        "explorador": "explorer",
        "terminal": "cmd",
        "prompt": "cmd",
        "vscode": "code",
        "visual studio code": "code",
        "configurações": "ms-settings:",
        "windows update": "ms-settings:windowsupdate",
    },

    # Pastas onde procurar arquivos (além das padrão do usuário)
    "pastas_extras_arquivos": [],
}


def _mesclar(base, novo):
    for chave, valor in novo.items():
        if isinstance(valor, dict) and isinstance(base.get(chave), dict):
            _mesclar(base[chave], valor)
        else:
            base[chave] = valor
    return base


def carregar():
    cfg = copy.deepcopy(PADRAO)
    if os.path.exists(ARQUIVO_CONFIG):
        try:
            with open(ARQUIVO_CONFIG, encoding="utf-8") as f:
                _mesclar(cfg, json.load(f))
        except (OSError, json.JSONDecodeError) as erro:
            print(f"[config] Não consegui ler config.json ({erro}); usando padrões.")
    else:
        salvar(cfg)
    return cfg


def salvar(cfg):
    try:
        with open(ARQUIVO_CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except OSError as erro:
        print(f"[config] Não consegui salvar config.json: {erro}")
