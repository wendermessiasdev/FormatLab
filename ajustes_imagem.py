"""Ajustes opcionais de imagem em resolução original."""

from PIL import ImageFilter


def aplicar_nitidez_leve(imagem):
    """Realça bordas sem alterar a transparência."""
    filtro = ImageFilter.UnsharpMask(radius=1.2, percent=110, threshold=3)
    if imagem.mode == "RGBA":
        with imagem.convert("RGB") as rgb:
            resultado = rgb.filter(filtro)
        resultado.putalpha(imagem.getchannel("A"))
        return resultado
    return imagem.filter(filtro)
