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
        self.texto_balao = tk.Label(self.balao, bg="#fffbe6", fg="#123b5c", wraplength=280,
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
        """Bit roraimense: cores da bandeira de Roraima (azul, branco, verde,
        a linha vermelha e a estrela amarela), o Monte Roraima no peito e
        uma bandeirinha do estado no lugar da antena."""
        c = self.canvas
        c.delete("all")
        pulo = -abs(math.sin(self.feliz * 0.4)) * 10 if self.feliz else 0
        balanco = math.sin(self.angulo_roda * 2) * 1.5 if andando else 0
        oy = pulo + balanco

        azul, verde, vermelho, amarelo = "#2b8fd6", "#1f9d55", "#d62828", "#ffd60a"
        contorno = "#123b5c"

        # mastro com a bandeirinha de Roraima (tremula mais quando anda/comemora)
        forca = 3 if (andando or self.feliz) else 1
        onda = math.sin(self.piscar * 0.35) * forca
        c.create_line(55, 4 + oy, 55, 28 + oy, width=2, fill="#6b4f2a")
        bx, by, bl, ba = 56, 4 + oy, 30, 18          # posição e tamanho da bandeira
        faixa = ba / 3

        def pano(y0, y1, cor):
            c.create_polygon(bx, y0, bx + bl, y0 + onda, bx + bl, y1 + onda, bx, y1,
                             fill=cor, outline="")
        pano(by, by + faixa, azul)
        pano(by + faixa, by + 2 * faixa, "white")
        pano(by + 2 * faixa, by + ba, verde)
        c.create_line(bx, by + 2 * faixa, bx + bl, by + 2 * faixa + onda,
                      fill=vermelho, width=2)
        self._estrela(bx + bl / 2, by + faixa + onda / 2, 4.5, amarelo)
        c.create_polygon(bx, by, bx + bl, by + onda, bx + bl, by + ba + onda, bx, by + ba,
                         fill="", outline="#555")

        # cabeça azul-céu
        c.create_rectangle(25, 28 + oy, 85, 70 + oy, fill=azul, outline=contorno, width=2)
        # olhos
        if self.piscar > 112:
            c.create_line(38, 47 + oy, 50, 47 + oy, width=3, fill="#0b2239")
            c.create_line(60, 47 + oy, 72, 47 + oy, width=3, fill="#0b2239")
        else:
            for cx in (44, 66):
                c.create_oval(cx - 8, 39 + oy, cx + 8, 55 + oy, fill="white", outline="#0b2239")
                px = cx + self.olhar * 3
                c.create_oval(px - 3, 44 + oy, px + 3, 50 + oy, fill="#0b2239")
        # boca
        if self.feliz:
            c.create_arc(42, 52 + oy, 68, 66 + oy, start=180, extent=180,
                         style="arc", width=2, outline="#0b2239")
        else:
            c.create_line(46, 61 + oy, 64, 61 + oy, width=2, fill="#0b2239")

        # corpo: branco em cima, verde embaixo, separados pela linha vermelha
        c.create_rectangle(32, 72 + oy, 78, 104 + oy, fill="white", outline=contorno, width=2)
        c.create_rectangle(33, 93 + oy, 77, 103 + oy, fill=verde, outline="")
        c.create_line(33, 93 + oy, 77, 93 + oy, fill=vermelho, width=2)
        # Monte Roraima no peito: o tepui de topo reto, com a estrela brilhando
        c.create_polygon(37, 93 + oy, 42, 84 + oy, 44, 80 + oy, 64, 80 + oy,
                         67, 84 + oy, 73, 93 + oy, fill="#4a6b3a", outline="#2f4625")
        c.create_line(44, 80 + oy, 64, 80 + oy, fill="#2f4625", width=2)
        brilho = 3.5 + (1.5 * abs(math.sin(self.feliz * 0.3)) if self.feliz else 0)
        self._estrela(54, 75 + oy, brilho, amarelo)

        # braços (aceno com a mão direita quando comemora)
        aceno = math.sin(self.feliz * 0.5) * 12 if self.feliz else 0
        c.create_line(78, 80 + oy, 96, 72 + oy - aceno, width=4, fill=contorno)
        c.create_line(32, 80 + oy, 18, 94 + oy, width=4, fill=contorno)

        # rodas verdes (o Bit anda de rodas)
        for cx in (38, 72):
            cy = 112
            c.create_oval(cx - 13, cy - 13, cx + 13, cy + 13, fill="#263238", outline="#111")
            c.create_oval(cx - 9, cy - 9, cx + 9, cy + 9, fill=verde, outline="")
            c.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=amarelo)
            for k in range(3):
                a = self.angulo_roda + k * 2 * math.pi / 3
                c.create_line(cx, cy, cx + 9 * math.cos(a), cy + 9 * math.sin(a),
                              fill="white", width=2)

    def _estrela(self, cx, cy, raio, cor):
        pontos = []
        for i in range(10):
            r = raio if i % 2 == 0 else raio * 0.45
            a = -math.pi / 2 + i * math.pi / 5
            pontos += [cx + r * math.cos(a), cy + r * math.sin(a)]
        self.canvas.create_polygon(pontos, fill=cor, outline="#b8860b")
