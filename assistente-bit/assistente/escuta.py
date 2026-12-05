"""Reconhecimento de voz pelo microfone.

Dois jeitos de dar um comando:
  * atalho de teclado (Ctrl+Alt+Espaço): toca o bipe e ouve uma frase;
  * escuta contínua: fica ouvindo e só reage quando a frase começa com a
    palavra de ativação (ex.: "Bit, abrir o navegador").

Só existe UMA thread ouvindo o microfone. Quando a escuta contínua está
ligada e o atalho é apertado, a próxima frase é aceita mesmo sem a palavra
de ativação. Assim o atalho responde na hora, sem esperar a escuta
contínua terminar.

Importante: algumas condições de saúde mudam a voz com o tempo.
Por isso todo comando de voz também pode ser digitado (Ctrl+Alt+C).
"""
import threading
import time

from .fala import bip
from .microfone import criar_microfone
from .texto import normalizar

try:
    import speech_recognition as sr
except ImportError:  # permite rodar os testes sem a biblioteca
    sr = None

JANELA_DIRETA_S = 10   # depois do atalho, quanto tempo espera a pessoa falar


class Escuta:
    def __init__(self, cfg, fala, fabrica_microfone=criar_microfone):
        self._microfone = fabrica_microfone
        self.cfg = cfg
        self.fala = fala
        self.disponivel = sr is not None
        self._trava = threading.Lock()
        self._continua_ativa = False
        self._direto_ate = 0.0           # aceitar frase sem ativação até este horário
        self._ao_ouvir = None
        if self.disponivel:
            self.reconhecedor = sr.Recognizer()
            self.reconhecedor.dynamic_energy_threshold = True
            self.reconhecedor.pause_threshold = 1.0  # tolera pausas na fala
            try:
                with self._microfone() as fonte:
                    self.reconhecedor.adjust_for_ambient_noise(fonte, duration=1)
            except Exception as erro:
                print(f"[escuta] Microfone indisponível: {erro}")
                self.disponivel = False

    def _reconhecer(self, audio):
        try:
            return self.reconhecedor.recognize_google(
                audio, language=self.cfg["idioma_reconhecimento"])
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as erro:
            print(f"[escuta] Serviço de reconhecimento indisponível: {erro}")
            return None
        except Exception as erro:
            print(f"[escuta] erro no reconhecimento: {erro}")
            return None

    def _gravar(self, timeout):
        with self._microfone() as fonte:
            return self.reconhecedor.listen(
                fonte, timeout=timeout, phrase_time_limit=self.cfg["tempo_max_frase"])

    # ------------------------------------------------------- pelo atalho
    def ouvir_comando(self, ao_ouvir):
        """Atalho apertado: ouve uma frase e entrega para ao_ouvir(texto).

        Não bloqueia: pode ser chamado direto da thread do teclado.
        """
        if not self.disponivel:
            self.fala.dizer("O microfone não está disponível. Use Control Alt C para digitar.")
            return
        self.fala.calar()
        bip("ouvindo")
        if self._continua_ativa:
            # a thread da escuta contínua pega a próxima frase
            self._direto_ate = time.time() + JANELA_DIRETA_S
            return
        threading.Thread(target=self._ouvir_avulso, args=(ao_ouvir,), daemon=True).start()

    def _ouvir_avulso(self, ao_ouvir):
        if not self._trava.acquire(timeout=1):
            return
        try:
            time.sleep(0.3)                     # não gravar o próprio bipe
            try:
                audio = self._gravar(timeout=6)
            except sr.WaitTimeoutError:
                bip("erro")
                self.fala.dizer("Não ouvi nada.")
                return
            except Exception as erro:
                print(f"[escuta] erro: {erro}")
                self.fala.dizer("Não consegui usar o microfone.")
                return
        finally:
            self._trava.release()
        bip("entendi")
        self._entregar(self._reconhecer(audio), ao_ouvir)

    def _entregar(self, texto, ao_ouvir):
        print(f"[escuta] ouvi: {texto!r}")
        if texto:
            ao_ouvir(texto)
        elif texto == "":
            self.fala.dizer("Não entendi. Pode repetir?")
        else:
            self.fala.dizer("O reconhecimento de voz precisa de internet. "
                            "Use Control Alt C para digitar.")

    # ------------------------------------------------------ escuta contínua
    def iniciar_continua(self, ao_ouvir_comando):
        if not self.disponivel or self._continua_ativa:
            return
        self._continua_ativa = True
        self._ao_ouvir = ao_ouvir_comando
        self._thread = threading.Thread(target=self._laco_continuo, daemon=True, name="escuta")
        self._thread.start()

    def parar_continua(self):
        self._continua_ativa = False
        if getattr(self, "_thread", None):
            self._thread.join(timeout=3)

    def _laco_continuo(self):
        ativacao = [normalizar(p) for p in self.cfg["palavras_ativacao"]]
        while self._continua_ativa:
            try:
                self._rodada(ativacao)
            except Exception as erro:    # nunca deixar a escuta morrer calada
                print(f"[escuta] erro inesperado: {erro!r}")
                time.sleep(1)

    def _rodada(self, ativacao):
        direto = time.time() < self._direto_ate
        if self.fala.falando and not direto:
            time.sleep(0.2)          # não ouvir a própria voz
            return
        with self._trava:
            try:
                audio = self._gravar(timeout=2)
            except sr.WaitTimeoutError:
                if self._direto_ate and time.time() >= self._direto_ate:
                    self._direto_ate = 0.0
                    bip("erro")
                    self.fala.dizer("Não ouvi nada.")
                return
            except Exception as erro:
                print(f"[escuta] erro no microfone: {erro}")
                time.sleep(2)
                return
        # o atalho pode ter sido apertado enquanto a pessoa já falava
        direto = direto or time.time() < self._direto_ate
        texto = self._reconhecer(audio)
        if direto:
            self._direto_ate = 0.0
            bip("entendi")
            self._entregar(texto, self._ao_ouvir)
            return
        if not texto:
            return
        comando = extrair_apos_ativacao(texto, ativacao)
        if comando is None:
            return
        bip("entendi" if comando else "ouvindo")
        if comando:
            self._ao_ouvir(comando)
        else:
            # disse só "Bit": a próxima frase é o pedido
            self._direto_ate = time.time() + JANELA_DIRETA_S


def extrair_apos_ativacao(texto, palavras_ativacao):
    """'Bit, abrir navegador' -> 'abrir navegador'. Sem ativação -> None."""
    norm = normalizar(texto)
    for palavra in palavras_ativacao:
        if norm == palavra:
            return ""
        if norm.startswith(palavra + " "):
            # corta no texto original a mesma quantidade de palavras
            resto = texto.strip().split(None, len(palavra.split()))
            return resto[-1].strip(" ,.") if len(resto) > len(palavra.split()) else ""
    return None
