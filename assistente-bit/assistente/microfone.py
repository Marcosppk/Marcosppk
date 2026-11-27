"""Microfone usando a biblioteca sounddevice.

O speech_recognition normalmente usa o PyAudio, mas o PyAudio não instala
nas versões novas do Python no Windows (não há pacote pronto para o Python
3.14, e compilar exige ferramentas que o usuário não tem). O sounddevice já
vem com tudo pronto para qualquer versão. Esta classe imita o microfone do
speech_recognition, então o resto do código não muda.
"""
try:
    import sounddevice
except (ImportError, OSError):     # OSError: biblioteca de áudio do sistema ausente
    sounddevice = None

try:
    import speech_recognition as sr
    _Base = sr.AudioSource
except ImportError:
    sr = None
    _Base = object


class _Leitor:
    """O speech_recognition chama stream.read(n) e espera bytes."""

    def __init__(self, fluxo):
        self.fluxo = fluxo

    def read(self, quadros):
        dados, _transbordou = self.fluxo.read(quadros)
        return bytes(dados)


class MicrofoneSD(_Base):
    SAMPLE_WIDTH = 2          # 16 bits

    def __init__(self, taxa=16000, bloco=1024, dispositivo=None):
        if sounddevice is None:
            raise OSError("A biblioteca sounddevice não está instalada.")
        self.SAMPLE_RATE = taxa
        self.CHUNK = bloco
        self.dispositivo = dispositivo
        self.stream = None
        self._fluxo = None

    def __enter__(self):
        self._fluxo = sounddevice.RawInputStream(
            samplerate=self.SAMPLE_RATE, blocksize=self.CHUNK, channels=1,
            dtype="int16", device=self.dispositivo)
        self._fluxo.start()
        self.stream = _Leitor(self._fluxo)
        return self

    def __exit__(self, *erro):
        try:
            if self._fluxo is not None:
                self._fluxo.stop()
                self._fluxo.close()
        finally:
            self._fluxo = None
            self.stream = None
        return False


def existe_microfone():
    """True se há algum dispositivo de entrada de áudio."""
    if sounddevice is None:
        return False
    try:
        return any(d.get("max_input_channels", 0) > 0 for d in sounddevice.query_devices())
    except Exception:
        return False


def criar_microfone():
    """Microfone que funcionar: sounddevice primeiro, PyAudio se houver."""
    if sounddevice is not None:
        return MicrofoneSD()
    if sr is not None:
        return sr.Microphone()      # precisa do PyAudio
    raise OSError("Nenhuma biblioteca de microfone instalada.")
