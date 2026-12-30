"""Extração de quadros na resolução original, com saída PNG ou JPG."""

import io
import math
import re
import tempfile
from pathlib import Path

from moviepy.video.io.VideoFileClip import VideoFileClip
from PIL import Image
from ajustes_imagem import aplicar_nitidez_leve


def codificar_quadro(imagem, formato="PNG", nitidez=False):
    """Salva sem redimensionar. PNG preserva os pixels decodificados."""
    if formato not in ("PNG", "JPG"):
        raise ValueError("Formato de quadro inválido.")
    rgba = imagem.convert("RGBA") if "A" in imagem.getbands() or "transparency" in imagem.info else None
    base = rgba.convert("RGB") if rgba else imagem.convert("RGB")
    if rgba and formato == "JPG":
        fundo = Image.new("RGB", rgba.size, "white")
        fundo.paste(rgba, mask=rgba.getchannel("A"))
        base = fundo
    if nitidez:
        base = aplicar_nitidez_leve(base)
    if rgba and formato == "PNG":
        base.putalpha(rgba.getchannel("A"))
    saida = io.BytesIO()
    if formato == "PNG":
        base.save(saida, format="PNG", compress_level=3)
    else:
        base.save(saida, format="JPEG", quality=100, subsampling=0)
    return saida.getvalue()


def extrair_quadros_gif(arquivo, intervalo=1, formato="PNG", nitidez=False, quadro_especifico=None):
    if intervalo < 1 or (quadro_especifico is not None and quadro_especifico < 0):
        raise ValueError("Informe um intervalo válido e um quadro não negativo.")
    arquivo.seek(0)
    quadros = []
    with Image.open(io.BytesIO(arquivo.getbuffer())) as gif:
        if quadro_especifico is not None:
            if quadro_especifico >= gif.n_frames:
                raise ValueError(f"O GIF tem {gif.n_frames} quadros, a partir de 0.")
            gif.seek(quadro_especifico)
            return [(quadro_especifico, codificar_quadro(gif, formato, nitidez))]
        for indice in range(0, gif.n_frames, intervalo):
            gif.seek(indice)
            quadros.append((indice, codificar_quadro(gif, formato, nitidez)))
    return quadros


def extrair_quadros_video(arquivo, intervalo_segundos=1, formato="PNG", nitidez=False, instante=None):
    if intervalo_segundos < 1 or (instante is not None and instante < 0):
        raise ValueError("Informe um intervalo válido e um instante não negativo.")
    extensao = Path(arquivo.name).suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,8}", extensao):
        extensao = ".video"
    with tempfile.TemporaryDirectory(prefix="formatlab_quadros_") as pasta:
        caminho = Path(pasta) / ("entrada" + extensao)
        arquivo.seek(0)
        caminho.write_bytes(arquivo.getbuffer())
        with VideoFileClip(str(caminho), audio=False) as clip:
            duracao = float(clip.duration or 0)
            if instante is not None:
                if instante >= duracao:
                    raise ValueError(f"O instante deve ser menor que {duracao:.2f} segundos.")
                tempos = [instante]
            else:
                tempos = range(0, math.ceil(duracao), intervalo_segundos)
            return [
                (tempo, codificar_quadro(Image.fromarray(clip.get_frame(tempo)), formato, nitidez))
                for tempo in tempos
            ]
