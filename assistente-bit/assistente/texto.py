"""Utilidades de texto: normalização e busca aproximada de nomes."""
import difflib
import re
import unicodedata

NUMEROS = {
    "um": 1, "uma": 1, "primeiro": 1, "primeira": 1,
    "dois": 2, "duas": 2, "segundo": 2, "segunda": 2,
    "tres": 3, "terceiro": 3, "terceira": 3,
    "quatro": 4, "quarto": 4, "quarta": 4,
    "cinco": 5, "quinto": 5, "quinta": 5,
    "seis": 6, "sexto": 6, "sete": 7, "setimo": 7,
    "oito": 8, "oitavo": 8, "nove": 9, "nono": 9, "dez": 10, "decimo": 10,
}


def normalizar(texto):
    """Minúsculas, sem acentos, sem pontuação, espaços simples.

    Mantém a correspondência de posição só aproximada; use para comparar.
    """
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^\w\s]", " ", texto.lower())
    return re.sub(r"\s+", " ", texto).strip()


def para_numero(texto):
    """'2', 'dois', 'o segundo', 'número três' -> int ou None."""
    for palavra in normalizar(texto).split():
        if palavra.isdigit():
            return int(palavra)
        if palavra in NUMEROS:
            return NUMEROS[palavra]
    return None


def pontuar(busca, nome):
    """Nota de 0 a 1 de quanto 'nome' combina com o que foi falado."""
    b, n = normalizar(busca), normalizar(nome)
    if not b or not n:
        return 0.0
    if b == n:
        return 1.0
    nota = difflib.SequenceMatcher(None, b, n).ratio()
    palavras_b, palavras_n = set(b.split()), set(n.split())
    if palavras_b and palavras_b <= palavras_n:
        nota = max(nota, 0.85)
    elif b in n:
        nota = max(nota, 0.75)
    else:
        comuns = palavras_b & palavras_n
        if comuns:
            nota = max(nota, 0.4 + 0.4 * len(comuns) / len(palavras_b))
        # palavra parecida (erros do reconhecimento: "crome" -> "chrome")
        parecidas = [max(difflib.SequenceMatcher(None, pb, pn).ratio() for pn in palavras_n)
                     for pb in palavras_b if len(pb) >= 3]
        if parecidas:
            media = sum(parecidas) / len(palavras_b)
            if media >= 0.8:
                nota = max(nota, 0.7 * media)
    return nota


def melhores(busca, itens, chave=lambda x: x, minimo=0.6, limite=5):
    """Itens ordenados pela nota, só os que passam do mínimo."""
    notas = [(pontuar(busca, chave(i)), i) for i in itens]
    notas = [p for p in notas if p[0] >= minimo]
    notas.sort(key=lambda p: -p[0])
    if notas and notas[0][0] >= 0.99:
        return [notas[0][1]]
    return [i for _, i in notas[:limite]]
