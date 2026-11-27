"""Reconhecimento de voz pelo microfone.

Dois modos:
  * ouvir_uma_vez(): depois de um atalho de teclado, ouve uma frase.
  * escuta contínua: fica ouvindo e só reage quando a frase começa com a
    palavra de ativação (ex.: "Bit, abrir o navegador").

Importante: algumas condições de saúde mudam a voz com o tempo.
Por isso todo comando de voz também pode ser digitado (Ctrl+Alt+C).
"""
import threading
import time

from .fala import bip
from .texto import normalizar

try:
    import speech_recognition as sr
except ImportError:  # permite rodar os testes sem a biblioteca
    sr = None


class Escuta:
    def __init__(self, cfg, fala):
        self.cfg = cfg
        self.fala = fala
        self.disponivel = sr is not None
        self._trava = threading.Lock()
        self._continua_ativa = False
        if self.disponivel:
            self.reconhecedor = sr.Recognizer()
            self.reconhecedor.dynamic_energy_threshold = True
            self.reconhecedor.pause_threshold = 1.0  # tolera pausas na fala
            try:
                with sr.Microphone() as fonte:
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

    def ouvir_uma_vez(self, aviso=True):
        """Retorna o texto falado, "" se não entendeu, None se deu erro."""
        if not self.disponivel:
            self.fala.dizer("O microfone não está disponível. Use Control Alt C para digitar.")
            return None
        with self._trava:
            self.fala.esperar_terminar(limite=15)
            if aviso:
                bip("ouvindo")
                time.sleep(0.35)
            try:
                with sr.Microphone() as fonte:
                    audio = self.reconhecedor.listen(
                        fonte, timeout=6,
                        phrase_time_limit=self.cfg["tempo_max_frase"])
            except sr.WaitTimeoutError:
                bip("erro")
                return ""
            except Exception as erro:
                print(f"[escuta] erro: {erro}")
                return None
            bip("entendi")
            texto = self._reconhecer(audio)
            print(f"[escuta] ouvi: {texto!r}")
            return texto

    # ------------------------------------------------------ escuta contínua
    def iniciar_continua(self, ao_ouvir_comando):
        if not self.disponivel or self._continua_ativa:
            return
        self._continua_ativa = True
        threading.Thread(target=self._laco_continuo, args=(ao_ouvir_comando,),
                         daemon=True, name="escuta").start()

    def parar_continua(self):
        self._continua_ativa = False

    def _laco_continuo(self, ao_ouvir_comando):
        ativacao = [normalizar(p) for p in self.cfg["palavras_ativacao"]]
        while self._continua_ativa:
            if self.fala.falando or self._trava.locked():
                time.sleep(0.2)          # não ouvir a própria voz
                continue
            with self._trava:
                try:
                    with sr.Microphone() as fonte:
                        audio = self.reconhecedor.listen(
                            fonte, timeout=3,
                            phrase_time_limit=self.cfg["tempo_max_frase"])
                except Exception:
                    continue
            texto = self._reconhecer(audio)
            if not texto:
                continue
            comando = extrair_apos_ativacao(texto, ativacao)
            if comando is None:
                continue
            if comando:
                bip("entendi")
                ao_ouvir_comando(comando)
            else:
                # disse só "Bit": pergunta o que quer
                comando = self.ouvir_uma_vez()
                if comando:
                    ao_ouvir_comando(comando)


def extrair_apos_ativacao(texto, palavras_ativacao):
    """'Bit, abrir navegador' -> 'abrir navegador'. Sem ativação -> None."""
    norm = normalizar(texto)
    for palavra in palavras_ativacao:
        if norm == palavra:
            return ""
        for sep in (" ", ", ", ","):
            prefixo = palavra + sep
            if norm.startswith(prefixo):
                return texto[len(prefixo):].strip(" ,")
    return None
