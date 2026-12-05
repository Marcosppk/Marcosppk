"""Assistente Bit - programa principal.

Execute com:  python app.py     (ou dê dois cliques em iniciar.bat)
"""
import ctypes
import datetime
import os
import queue
import sys
import threading
import tkinter as tk
import traceback

from assistente import config
from assistente.comandos import Assistente
from assistente.escuta import Escuta
from assistente.fala import Fala, bip
from assistente.ia import IA
from assistente.manutencao import Monitor
from assistente.programas import Programas
from assistente.robo import Robo

EH_WINDOWS = sys.platform.startswith("win")
_MUTEX = None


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
        self._trazer_para_frente()
        self.fala.dizer("Digite o comando e tecle Enter.", interromper=True)

    def _trazer_para_frente(self):
        """O Windows não deixa um programa em segundo plano pegar o foco.

        Truque conhecido: simular um toque na tecla Alt antes de pedir o foco.
        Sem isto, o que a pessoa digitasse poderia ir para outra janela.
        """
        if not EH_WINDOWS:
            return
        try:
            self.janela.update_idletasks()
            hwnd = int(self.janela.wm_frame(), 16)
            user32 = ctypes.windll.user32
            if user32.GetForegroundWindow() != hwnd:
                user32.keybd_event(0x12, 0, 0, 0)        # Alt pressionado
                user32.keybd_event(0x12, 0, 2, 0)        # Alt solto
                user32.SetForegroundWindow(hwnd)
        except Exception as erro:
            print(f"[digitar] não consegui pegar o foco: {erro}")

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


def configurar_registro():
    """Grava tudo que o programa imprime em assistente.log.

    Com pythonw (sem janela preta) não há terminal; sem isto os erros sumiriam.
    """
    caminho = os.path.join(config.PASTA_APP, "assistente.log")
    try:
        if os.path.exists(caminho) and os.path.getsize(caminho) > 2_000_000:
            os.replace(caminho, caminho + ".antigo")
        arquivo = open(caminho, "a", encoding="utf-8", buffering=1)
    except OSError:
        return
    arquivo.write(f"\n===== início {datetime.datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
    # sempre grava no arquivo; se houver uma janela de terminal, mostra lá também
    sys.stdout = _Duplicador(arquivo, sys.stdout)
    sys.stderr = _Duplicador(arquivo, sys.stderr)


class _Duplicador:
    """Escreve no arquivo de registro e, se existir, também no terminal."""

    def __init__(self, arquivo, terminal):
        self.arquivo, self.terminal = arquivo, terminal

    def write(self, texto):
        for destino in (self.arquivo, self.terminal):
            if destino is not None:
                try:
                    destino.write(texto)
                except Exception:
                    pass
        return len(texto)

    def flush(self):
        for destino in (self.arquivo, self.terminal):
            if destino is not None:
                try:
                    destino.flush()
                except Exception:
                    pass

    def isatty(self):
        return False


def ja_esta_aberto():
    """Evita dois assistentes ao mesmo tempo (dois robôs, atalhos dobrados)."""
    if not EH_WINDOWS:
        return False
    global _MUTEX
    _MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "AssistenteBit_unico")
    return ctypes.windll.kernel32.GetLastError() == 183   # ERROR_ALREADY_EXISTS


def falar_erro_fatal(mensagem):
    """Último recurso: avisa por voz mesmo se o resto do programa falhou."""
    print(mensagem)
    if EH_WINDOWS:
        try:
            import win32com.client
            win32com.client.Dispatch("SAPI.SpVoice").Speak(mensagem)
            return
        except Exception:
            pass
        try:
            import winsound
            winsound.Beep(220, 800)
        except Exception:
            pass


def main():
    configurar_registro()
    if ja_esta_aberto():
        falar_erro_fatal("O assistente já está aberto.")
        return
    if EH_WINDOWS:
        try:   # coordenadas reais de pixels, para o robô achar os ícones certos
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    cfg = config.carregar()
    raiz = tk.Tk()
    raiz.withdraw()

    # Ordens para a interface vindas de outras threads (teclado, comandos).
    # O tkinter só pode ser mexido pela thread principal.
    fila_ui = queue.Queue()

    def na_interface(funcao):
        fila_ui.put(funcao)

    def processar_fila_ui():
        while True:
            try:
                funcao = fila_ui.get_nowait()
            except queue.Empty:
                break
            try:
                funcao()
            except Exception as erro:
                print(f"[interface] erro: {erro!r}")
        raiz.after(50, processar_fila_ui)

    processar_fila_ui()

    robo = Robo(raiz, cfg)
    fala = Fala(cfg, ao_falar=lambda t: robo.ordem("falar", t))
    saudacao = f"Olá, {cfg['nome_usuario']}." if cfg.get("nome_usuario") else "Olá."
    fala.dizer(f"{saudacao} {cfg['nome_robo']} está ligando.")

    def encerrar():
        fala.dizer(f"Até logo. {cfg['nome_robo']} desligando.", interromper=True)
        fala.esperar_terminar(limite=5)
        na_interface(raiz.quit)

    ia = IA(cfg)
    programas = Programas(cfg)
    threading.Thread(target=programas.atualizar, daemon=True).start()
    assistente = Assistente(cfg, fala, ia, programas, robo, ao_encerrar=encerrar)
    escuta = Escuta(cfg, fala)
    digitar = JanelaDigitar(raiz, fala, cfg, assistente.pedir)

    funcoes = {
        "ouvir_comando": lambda: escuta.ouvir_comando(assistente.pedir),
        "digitar_comando": lambda: na_interface(digitar.abrir),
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

    # Usado pelos testes automáticos: fecha sozinho depois de N segundos
    segundos_teste = os.environ.get("ASSISTENTE_TESTE_SEGUNDOS")
    if segundos_teste:
        raiz.after(int(float(segundos_teste) * 1000), raiz.quit)

    try:
        raiz.mainloop()
    except KeyboardInterrupt:
        pass
    escuta.parar_continua()
    print("[app] encerrado normalmente")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        falar_erro_fatal("O assistente teve um erro e precisou fechar. "
                         "Peça ajuda para ver o arquivo assistente ponto log.")
        raise
