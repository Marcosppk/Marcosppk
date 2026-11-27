"""Captura de imagem: webcam e tela."""
import io
import time

try:
    import cv2
except ImportError:
    cv2 = None


def _reduzir(imagem_pil, largura_max):
    if imagem_pil.width > largura_max:
        altura = int(imagem_pil.height * largura_max / imagem_pil.width)
        imagem_pil = imagem_pil.resize((largura_max, altura))
    saida = io.BytesIO()
    imagem_pil.convert("RGB").save(saida, format="JPEG", quality=85)
    return saida.getvalue()


def foto_webcam(indice=0, largura_max=1280):
    """Tira uma foto da webcam e devolve bytes JPEG (ou levanta RuntimeError)."""
    if cv2 is None:
        raise RuntimeError("A biblioteca da câmera (opencv) não está instalada.")
    from PIL import Image

    captura = cv2.VideoCapture(indice, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") \
        else cv2.VideoCapture(indice)
    if not captura.isOpened():
        captura = cv2.VideoCapture(indice)
    if not captura.isOpened():
        raise RuntimeError("Não consegui abrir a webcam. Ela pode estar em uso por outro programa.")
    try:
        # descarta os primeiros quadros: a câmera ainda está ajustando a luz
        quadro = None
        inicio = time.time()
        while time.time() - inicio < 1.5:
            ok, q = captura.read()
            if ok:
                quadro = q
        if quadro is None:
            raise RuntimeError("A webcam abriu, mas não mandou imagem.")
    finally:
        captura.release()
    rgb = cv2.cvtColor(quadro, cv2.COLOR_BGR2RGB)
    return _reduzir(Image.fromarray(rgb), largura_max)


def foto_tela(largura_max=1600):
    from PIL import ImageGrab
    return _reduzir(ImageGrab.grab(all_screens=False), largura_max)
