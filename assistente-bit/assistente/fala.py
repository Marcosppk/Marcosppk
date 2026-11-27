"""Saída por voz (síntese de fala) e sons de aviso.

No Windows usa a SAPI diretamente (a mesma família de vozes que o DOSVOX
usa), o que permite interromper a fala na hora. Fora do Windows cai para
pyttsx3 ou, em último caso, só imprime no terminal.
"""
import queue
import sys
import threading
import time

EH_WINDOWS = sys.platform.startswith("win")

# Flags da SAPI
_ASSINCRONO = 1
_LIMPAR_FILA = 2


class Fala:
    def __init__(self, cfg, ao_falar=None):
        self.cfg = cfg
        self.ao_falar = ao_falar          # callback (texto) -> balão do robô
        self.ultima = ""
        self._fila = queue.Queue()
        self._falando = threading.Event()
        self._parar = threading.Event()
        self._voz = None
        threading.Thread(target=self._laco, daemon=True, name="fala").start()

    # ------------------------------------------------------------ API pública
    def dizer(self, texto, interromper=False):
        texto = (texto or "").strip()
        if not texto:
            return
        if interromper:
            self.calar()
        self.ultima = texto
        print(f"[fala] {texto}")
        if self.ao_falar:
            try:
                self.ao_falar(texto)
            except Exception:
                pass
        self._fila.put(texto)

    def dizer_letra(self, letra):
        """Eco de digitação: fala só a letra, sem guardar como 'última'."""
        nomes = {" ": "espaço", ".": "ponto", ",": "vírgula", "?": "interrogação"}
        self._fila.put(("letra", nomes.get(letra, letra)))

    def repetir(self):
        if self.ultima:
            self.dizer(self.ultima, interromper=True)
        else:
            self.dizer("Ainda não falei nada.")

    def calar(self):
        while not self._fila.empty():
            try:
                self._fila.get_nowait()
            except queue.Empty:
                break
        self._parar.set()

    @property
    def falando(self):
        return self._falando.is_set() or not self._fila.empty()

    def esperar_terminar(self, limite=60):
        inicio = time.time()
        while self.falando and time.time() - inicio < limite:
            time.sleep(0.1)

    # ------------------------------------------------------------- interno
    def _iniciar_motor(self):
        if EH_WINDOWS:
            try:
                import pythoncom
                import win32com.client
                pythoncom.CoInitialize()
                voz = win32com.client.Dispatch("SAPI.SpVoice")
                preferidas = [p.lower() for p in self.cfg["voz_preferida"]]
                for v in voz.GetVoices():
                    nome = v.GetDescription().lower()
                    if any(p in nome for p in preferidas):
                        voz.Voice = v
                        break
                voz.Rate = int(self.cfg["voz_velocidade"])
                voz.Volume = int(self.cfg["voz_volume"])
                return ("sapi", voz)
            except Exception as erro:
                print(f"[fala] SAPI indisponível: {erro}")
        try:
            import pyttsx3
            motor = pyttsx3.init()
            for v in motor.getProperty("voices"):
                if "pt" in str(v.languages).lower() or "portug" in v.name.lower():
                    motor.setProperty("voice", v.id)
                    break
            return ("pyttsx3", motor)
        except Exception as erro:
            print(f"[fala] Sem sintetizador de voz ({erro}); só texto.")
            return ("texto", None)

    def _laco(self):
        tipo, motor = self._iniciar_motor()
        while True:
            item = self._fila.get()
            texto = item[1] if isinstance(item, tuple) else item
            self._parar.clear()
            self._falando.set()
            try:
                if tipo == "sapi":
                    motor.Speak(texto, _ASSINCRONO | _LIMPAR_FILA)
                    while not motor.WaitUntilDone(50):
                        if self._parar.is_set():
                            motor.Speak("", _ASSINCRONO | _LIMPAR_FILA)
                            break
                elif tipo == "pyttsx3":
                    motor.say(texto)
                    motor.runAndWait()
            except Exception as erro:
                print(f"[fala] erro ao falar: {erro}")
            finally:
                self._falando.clear()


# ---------------------------------------------------------------- sons curtos
def bip(tipo="ouvindo"):
    """Sons de aviso para quem não enxerga a tela.

    ouvindo: dois bipes subindo (pode falar)
    entendi: dois bipes descendo (parei de ouvir)
    erro:    um bipe grave
    ok:      um bipe agudo curto
    """
    sequencias = {
        "ouvindo": [(660, 90), (990, 120)],
        "entendi": [(990, 90), (660, 120)],
        "erro": [(220, 300)],
        "ok": [(1200, 80)],
    }
    notas = sequencias.get(tipo, [(800, 100)])

    def tocar():
        if EH_WINDOWS:
            try:
                import winsound
                for freq, dur in notas:
                    winsound.Beep(freq, dur)
                return
            except Exception:
                pass
        sys.stdout.write("\a")
        sys.stdout.flush()

    threading.Thread(target=tocar, daemon=True).start()
