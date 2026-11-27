"""Assistente Bit - programa principal.

Execute com:  python app.py     (ou dê dois cliques em iniciar.bat)
"""
import ctypes
import sys
import threading
import tkinter as tk

from assistente import config
from assistente.comandos import Assistente
from assistente.escuta import Escuta
from assistente.fala import Fala, bip
from assistente.ia import IA
from assistente.manutencao import Monitor
from assistente.programas import Programas
from assistente.robo import Robo

EH_WINDOWS = sys.platform.startswith("win")


class JanelaDigitar:
    """Caixa para digitar um comando, com eco por voz de cada tecla.

    Útil quando a voz estiver cansada ou o ambiente barulhento.
    Enter envia, Esc cancela, Backspace fala a letra apagada.
    """

    def __init__(self, raiz, fala, cfg, ao_enviar):
        self.raiz, self.fala, self.cfg, self.ao_enviar = raiz, fala, cfg, ao_enviar
        self.janela = None

    def abrir(self):
        if self.janela is not None:
            self.janela.focus_force()
            return
        j = self.janela = tk.Toplevel(self.raiz)
        j.title("Comando para o Bit")
        j.attributes("-topmost", True)
        j.geometry(f"520x70+{self.raiz.winfo_screenwidth() // 2 - 260}+80")
        self.var = tk.StringVar()
        campo = tk.Entry(j, textvariable=self.var, font=("Segoe UI", 18))
        campo.pack(fill="both", expand=True, padx=8, pady=8)
        campo.bind("<Return>", self._enviar)
        campo.bind("<Escape>", lambda e: self._fechar("Cancelado."))
        campo.bind("<Key>", self._eco)
        j.protocol("WM_DELETE_WINDOW", lambda: self._fechar(None))
        j.lift()
        j.focus_force()
        campo.focus_set()
        self.fala.dizer("Digite o comando e tecle Enter.", interromper=True)

    def _eco(self, evento):
        if not self.cfg["eco_digitacao"]:
            return
        if evento.keysym == "BackSpace" and self.var.get():
            self.fala.dizer_letra("apagou " + self.var.get()[-1])
        elif evento.char and evento.char.isprintable():
            self.fala.dizer_letra(evento.char)

    def _enviar(self, _):
        texto = self.var.get().strip()
        self._fechar(None)
        if texto:
            self.ao_enviar(texto)

    def _fechar(self, mensagem):
        if self.janela is not None:
            self.janela.destroy()
            self.janela = None
        if mensagem:
            self.fala.dizer(mensagem)


def registrar_atalhos(cfg, funcoes):
    try:
        import keyboard
    except ImportError:
        print("[atalhos] Biblioteca 'keyboard' não instalada; atalhos desativados.")
        return False
    for nome, tecla in cfg["atalhos"].items():
        if nome in funcoes and tecla:
            try:
                keyboard.add_hotkey(tecla, funcoes[nome], suppress=True)
            except Exception as erro:
                print(f"[atalhos] Não consegui registrar {tecla}: {erro}")
    return True


def main():
    if EH_WINDOWS:
        try:   # coordenadas reais de pixels, para o robô achar os ícones certos
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    cfg = config.carregar()
    raiz = tk.Tk()
    raiz.withdraw()

    robo = Robo(raiz, cfg)
    fala = Fala(cfg, ao_falar=lambda t: robo.ordem("falar", t))
    saudacao = f"Olá, {cfg['nome_usuario']}." if cfg.get("nome_usuario") else "Olá."
    fala.dizer(f"{saudacao} {cfg['nome_robo']} está ligando.")

    ia = IA(cfg)
    programas = Programas(cfg)
    threading.Thread(target=programas.atualizar, daemon=True).start()
    assistente = Assistente(cfg, fala, ia, programas, robo)
    escuta = Escuta(cfg, fala)
    digitar = JanelaDigitar(raiz, fala, cfg, assistente.pedir)

    def ouvir_comando():
        fala.calar()
        def tarefa():
            texto = escuta.ouvir_uma_vez()
            if texto:
                assistente.pedir(texto)
            elif texto == "":
                fala.dizer("Não ouvi nada.")
        threading.Thread(target=tarefa, daemon=True).start()

    funcoes = {
        "ouvir_comando": ouvir_comando,
        "digitar_comando": lambda: raiz.after(0, digitar.abrir),
        "descrever_cena": lambda: assistente.acao_direta("descrever_cena"),
        "ler_texto": lambda: assistente.acao_direta("ler_texto"),
        "descrever_tela": lambda: assistente.acao_direta("descrever_tela"),
        "status_computador": lambda: assistente.acao_direta("status_computador"),
        "repetir": fala.repetir,
        "calar": fala.calar,
        "ajuda": lambda: assistente.acao_direta("ajuda"),
    }
    atalhos_ok = registrar_atalhos(cfg, funcoes)

    monitor = Monitor(cfg, fala.dizer)
    monitor.iniciar()

    avisos = []
    if not ia.disponivel:
        avisos.append(f"A inteligência artificial está desligada: {ia.erro} "
                      "Os comandos básicos continuam funcionando.")
    if not escuta.disponivel:
        avisos.append("Não encontrei o microfone; use Control Alt C para digitar.")
    elif cfg["escuta_continua"]:
        escuta.iniciar_continua(assistente.pedir)
        avisos.append(f"Pode me chamar dizendo {cfg['nome_robo']}, e o pedido.")
    if not atalhos_ok:
        avisos.append("Os atalhos de teclado não estão funcionando.")
    fala.dizer("Pronto. " + " ".join(avisos) + " Control Alt A para ajuda.")
    bip("ok")

    try:
        raiz.mainloop()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
