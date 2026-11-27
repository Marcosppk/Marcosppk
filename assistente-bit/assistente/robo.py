"""O robozinho Bit: um pequeno robô sobre rodas que anda pela área de
trabalho, vai até os ícones, "toca" neles e mostra num balão o que está
falando (para quem estiver por perto enxergar).

Para quem não enxerga, tudo o que o robô faz é anunciado por voz.

Roda no tkinter, que precisa ficar na thread principal. As outras partes
do programa mandam ordens pela fila (método `ordem`), de qualquer thread.
"""
import math
import queue
import random
import sys
import tkinter as tk

EH_WINDOWS = sys.platform.startswith("win")
COR_TRANSPARENTE = "#ff00fe"
LARGURA, ALTURA = 110, 130


class Robo:
    def __init__(self, raiz, cfg):
        self.raiz = raiz
        self.cfg = cfg
        self.fila = queue.Queue()
        self.tela_l = raiz.winfo_screenwidth()
        self.tela_a = raiz.winfo_screenheight()
        self.x = self.tela_l - 220
        self.y = self.tela_a - 260
        self.alvo = None
        self.ao_chegar = None
        self.angulo_roda = 0.0
        self.piscar = 0
        self.olhar = 0              # -1 esquerda, 0 frente, 1 direita
        self.feliz = 0              # quadros de comemoração
        self.ocioso = 0

        self.janela = tk.Toplevel(raiz)
        self.janela.overrideredirect(True)
        self.janela.attributes("-topmost", True)
        self.janela.configure(bg=COR_TRANSPARENTE)
        if EH_WINDOWS:
            self.janela.attributes("-transparentcolor", COR_TRANSPARENTE)
        self.canvas = tk.Canvas(self.janela, width=LARGURA, height=ALTURA,
                                bg=COR_TRANSPARENTE, highlightthickness=0)
        self.canvas.pack()

        self.balao = tk.Toplevel(raiz)
        self.balao.overrideredirect(True)
        self.balao.attributes("-topmost", True)
        self.texto_balao = tk.Label(self.balao, bg="#fffbe6", fg="#222", wraplength=280,
                                    justify="left", font=("Segoe UI", 11),
                                    padx=10, pady=6, relief="solid", bd=1)
        self.texto_balao.pack()
        self.balao.withdraw()
        self._esconder_balao_id = None

        if not cfg["robo_visivel"]:
            self.janela.withdraw()
        self._mover_janela()
        self._quadro()

    # -------------------------------------------------- API (qualquer thread)
    def ordem(self, nome, *args):
        self.fila.put((nome, args))

    # ----------------------------------------------------- ordens internas
    def _ir_para(self, x, y, ao_chegar=None):
        # o ponto (x, y) é onde a "mão" do robô deve tocar: ajusta a janela
        self.alvo = (max(0, min(self.tela_l - LARGURA, x - LARGURA // 2)),
                     max(0, min(self.tela_a - ALTURA, y - 20)))
        self.ao_chegar = ao_chegar

    def _falar(self, texto):
        curto = texto if len(texto) < 220 else texto[:217] + "..."
        self.texto_balao.config(text=curto)
        self.balao.deiconify()
        self._posicionar_balao()
        if self._esconder_balao_id:
            self.raiz.after_cancel(self._esconder_balao_id)
        tempo = min(15000, 2500 + 70 * len(texto))
        self._esconder_balao_id = self.raiz.after(tempo, self.balao.withdraw)

    def _comemorar(self):
        self.feliz = 40

    def _mostrar(self, visivel):
        (self.janela.deiconify if visivel else self.janela.withdraw)()

    def _executar_ordens(self):
        while True:
            try:
                nome, args = self.fila.get_nowait()
            except queue.Empty:
                return
            metodo = {"ir_para": self._ir_para, "falar": self._falar,
                      "comemorar": self._comemorar, "mostrar": self._mostrar}.get(nome)
            if metodo:
                metodo(*args)

    # -------------------------------------------------------- animação
    def _quadro(self):
        self._executar_ordens()
        andando = False
        if self.alvo:
            dx, dy = self.alvo[0] - self.x, self.alvo[1] - self.y
            dist = math.hypot(dx, dy)
            passo = self.cfg["robo_velocidade"]
            if dist <= passo:
                self.x, self.y = self.alvo
                self.alvo = None
                callback, self.ao_chegar = self.ao_chegar, None
                if callback:
                    self.raiz.after(250, callback)   # pausa como se "tocasse"
            else:
                self.x += dx / dist * passo
                self.y += dy / dist * passo
                self.olhar = 1 if dx > 2 else (-1 if dx < -2 else 0)
                self.angulo_roda += passo * 0.15 * (1 if dx >= 0 else -1)
                andando = True
            self._mover_janela()
            self.ocioso = 0
        else:
            self.ocioso += 1
            if (self.cfg["robo_passear_sozinho"] and self.ocioso > 900
                    and random.random() < 0.004):
                # passeio curto perto da posição atual (~30 s parado antes)
                self._ir_para(self.x + LARGURA // 2 + random.randint(-150, 150),
                              self.y + 20 + random.randint(-60, 60))
        self.piscar = (self.piscar + 1) % 120
        if self.feliz:
            self.feliz -= 1
        self._desenhar(andando)
        self.raiz.after(33, self._quadro)        # ~30 quadros por segundo

    def _mover_janela(self):
        self.janela.geometry(f"{LARGURA}x{ALTURA}+{int(self.x)}+{int(self.y)}")
        if self.balao.winfo_viewable():
            self._posicionar_balao()

    def _posicionar_balao(self):
        self.balao.update_idletasks()
        bl = self.balao.winfo_width()
        bx = int(self.x - bl - 5) if self.x > bl + 10 else int(self.x + LARGURA + 5)
        by = int(max(0, self.y - 10))
        self.balao.geometry(f"+{bx}+{by}")

    def _desenhar(self, andando):
        c = self.canvas
        c.delete("all")
        pulo = -abs(math.sin(self.feliz * 0.4)) * 10 if self.feliz else 0
        balanco = math.sin(self.angulo_roda * 2) * 1.5 if andando else 0
        oy = pulo + balanco

        # antena com luz piscando
        luz = "#ff4d4d" if (self.piscar // 15) % 2 else "#ffd24d"
        c.create_line(55, 14 + oy, 55, 28 + oy, width=3, fill="#555")
        c.create_oval(49, 6 + oy, 61, 18 + oy, fill=luz, outline="#333")

        # cabeça
        c.create_rectangle(25, 28 + oy, 85, 70 + oy, fill="#6ec6ff", outline="#1e5f8c", width=2)
        # olhos
        if self.piscar > 112:
            c.create_line(38, 47 + oy, 50, 47 + oy, width=3, fill="#123")
            c.create_line(60, 47 + oy, 72, 47 + oy, width=3, fill="#123")
        else:
            for cx in (44, 66):
                c.create_oval(cx - 8, 39 + oy, cx + 8, 55 + oy, fill="white", outline="#123")
                px = cx + self.olhar * 3
                c.create_oval(px - 3, 44 + oy, px + 3, 50 + oy, fill="#123")
        # boca
        if self.feliz:
            c.create_arc(42, 52 + oy, 68, 66 + oy, start=180, extent=180,
                         style="arc", width=2, outline="#123")
        else:
            c.create_line(46, 61 + oy, 64, 61 + oy, width=2, fill="#123")

        # corpo
        c.create_rectangle(32, 72 + oy, 78, 104 + oy, fill="#ffb347", outline="#a0601a", width=2)
        c.create_oval(48, 80 + oy, 62, 94 + oy, fill="#fff0d9", outline="#a0601a")
        # braço (aceno quando comemora)
        aceno = math.sin(self.feliz * 0.5) * 12 if self.feliz else 0
        c.create_line(78, 80 + oy, 96, 72 + oy - aceno, width=4, fill="#a0601a")
        c.create_line(32, 80 + oy, 18, 94 + oy, width=4, fill="#a0601a")

        # rodas (o Bit anda de rodas)
        for cx in (38, 72):
            cy = 112
            c.create_oval(cx - 13, cy - 13, cx + 13, cy + 13, fill="#333", outline="#111")
            c.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill="#aaa")
            for k in range(3):
                a = self.angulo_roda + k * 2 * math.pi / 3
                c.create_line(cx, cy, cx + 11 * math.cos(a), cy + 11 * math.sin(a),
                              fill="#aaa", width=2)
