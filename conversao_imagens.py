"""Conversão local de imagens e lotes ZIP para o FormatLab."""

import io
import os
import re
from concurrent.futures import ThreadPoolExecutor

import pyzipper
from PIL import Image, ImageOps, UnidentifiedImageError
from ajustes_imagem import aplicar_nitidez_leve


PERFIS = {
    "Rápido": {"jpeg": 85, "webp": 75, "png": 1, "metodo": 0},
    "Equilibrado": {"jpeg": 92, "webp": 85, "png": 3, "metodo": 2},
    "Máxima qualidade": {"jpeg": 100, "webp": 100, "png": 6, "metodo": 6},
}


def nome_seguro(nome, fallback="arquivo"):
    nome = str(nome or "").replace("\\", "/").split("/")[-1]
    return re.sub(r'[\x00-\x1f<>:"|?*]', "_", nome).strip(" .") or fallback


def nome_unico_zip(nome, nomes_usados):
    nome = nome_seguro(nome)
    raiz, extensao = os.path.splitext(nome)
    candidato = nome
    contador = 2
    while candidato.casefold() in nomes_usados:
        candidato = f"{raiz}_{contador}{extensao}"
        contador += 1
    nomes_usados.add(candidato.casefold())
    return candidato


def detectar_formato_imagem(arquivo):
    """Lê os cabeçalhos para a prévia; a decodificação ocorre na conversão."""
    try:
        with Image.open(io.BytesIO(arquivo.getvalue())) as imagem:
            return imagem.format, getattr(imagem, "n_frames", 1)
    except (UnidentifiedImageError, OSError, ValueError) as erro:
        raise ValueError(f"Imagem inválida: {nome_seguro(arquivo.name)}") from erro


def imagem_para_rgb(imagem):
    if imagem.mode in ("RGBA", "LA") or "transparency" in imagem.info:
        with imagem.convert("RGBA") as rgba:
            fundo = Image.new("RGB", imagem.size, "white")
            fundo.paste(rgba, mask=rgba.getchannel("A"))
            return fundo
    return imagem.convert("RGB")


def webp_animado_com_nitidez(original, config, perfil):
    """Mantém os quadros e tempos de um WebP animado ao aplicar nitidez."""
    quadros, duracoes = [], []
    try:
        for indice in range(original.n_frames):
            original.seek(indice)
            with ImageOps.exif_transpose(original) as quadro:
                with quadro.convert("RGBA") as rgba:
                    quadros.append(aplicar_nitidez_leve(rgba))
            duracoes.append(original.info.get("duration", 0))
        saida = io.BytesIO()
        quadros[0].save(saida, format="WEBP", save_all=True, append_images=quadros[1:],
                         duration=duracoes, loop=original.info.get("loop", 0),
                         quality=config["webp"], lossless=perfil == "Máxima qualidade", method=config["metodo"])
        return saida.getvalue()
    finally:
        for quadro in quadros:
            quadro.close()


def converter_bytes(dados, nome, formato_saida, perfil="Equilibrado", nitidez=False):
    """Cada tarefa abre sua própria imagem, sem compartilhar cursores de upload."""
    config = PERFIS[perfil]
    try:
        with Image.open(io.BytesIO(dados)) as original:
            aplicar_nitidez = nitidez and formato_saida == "WEBP"
            if original.format == formato_saida and not aplicar_nitidez:
                # Verifica o arquivo preservado sem recodificá-lo.
                original.verify()
                return dados
            if aplicar_nitidez and original.format == "WEBP" and getattr(original, "n_frames", 1) > 1:
                return webp_animado_com_nitidez(original, config, perfil)
            dpi = original.info.get("dpi")
            with ImageOps.exif_transpose(original) as imagem:
                opcoes = {"dpi": dpi} if dpi else {}
                convertida = ajustada = None
                try:
                    if formato_saida in ("JPEG", "BMP", "PDF"):
                        convertida = imagem_para_rgb(imagem)
                    elif formato_saida == "WEBP" and (imagem.mode not in ("RGB", "RGBA") or "transparency" in imagem.info):
                        convertida = imagem.convert("RGBA" if "transparency" in imagem.info or imagem.mode == "LA" else "RGB")
                    elif formato_saida == "PNG" and imagem.mode == "CMYK":
                        convertida = imagem.convert("RGB")
                    if formato_saida == "JPEG":
                        opcoes.update(quality=config["jpeg"], subsampling=0 if perfil == "Máxima qualidade" else 2,
                                      optimize=perfil == "Máxima qualidade")
                    elif formato_saida == "WEBP":
                        opcoes.update(quality=config["webp"], lossless=perfil == "Máxima qualidade", method=config["metodo"])
                    elif formato_saida == "PNG":
                        opcoes.update(compress_level=config["png"])
                    if aplicar_nitidez:
                        ajustada = aplicar_nitidez_leve(convertida if convertida is not None else imagem)
                    saida = io.BytesIO()
                    (ajustada if ajustada is not None else convertida if convertida is not None else imagem).save(saida, format=formato_saida, **opcoes)
                    return saida.getvalue()
                finally:
                    if ajustada is not None:
                        ajustada.close()
                    if convertida is not None:
                        convertida.close()
    except (UnidentifiedImageError, OSError, ValueError) as erro:
        raise ValueError(f"Não foi possível converter '{nome_seguro(nome)}': {erro}") from erro


def processar_lote(arquivos, senha, formato_saida, extensao_saida, perfil="Equilibrado", progresso=None, nitidez=False):
    """Converte com poucas tarefas simultâneas e grava o ZIP na ordem de entrada."""
    if not senha:
        raise ValueError("Defina uma senha para o ZIP.")
    total = len(arquivos)
    if not total:
        raise ValueError("Nenhuma imagem enviada.")
    trabalhadores = min(4, max(1, (os.cpu_count() or 2) - 1), total)
    nomes_usados = set()
    buffer = io.BytesIO()
    # Imagens comprimidas ganham pouco com DEFLATE. AES continua habilitado.
    compressao = pyzipper.ZIP_DEFLATED if formato_saida in ("BMP", "TIFF") else pyzipper.ZIP_STORED
    with pyzipper.AESZipFile(buffer, "w", compression=compressao, encryption=pyzipper.WZ_AES) as zipf:
        zipf.setpassword(senha.encode("utf-8"))
        with ThreadPoolExecutor(max_workers=trabalhadores) as executor:
            pendentes = {}
            proximo = 0
            concluidos = 0
            while proximo < min(total, trabalhadores):
                arquivo = arquivos[proximo]
                pendentes[proximo] = executor.submit(converter_bytes, arquivo.getvalue(), arquivo.name, formato_saida, perfil, nitidez)
                proximo += 1
            # Consome em ordem para limitar a memória e manter os nomes previsíveis.
            for indice, arquivo in enumerate(arquivos):
                dados = pendentes.pop(indice).result()
                base = os.path.splitext(nome_seguro(arquivo.name))[0] + "." + extensao_saida
                zipf.writestr(nome_unico_zip(base, nomes_usados), dados)
                concluidos += 1
                if progresso:
                    progresso(concluidos, total)
                if proximo < total:
                    seguinte = arquivos[proximo]
                    pendentes[proximo] = executor.submit(converter_bytes, seguinte.getvalue(), seguinte.name, formato_saida, perfil, nitidez)
                    proximo += 1
    return buffer.getvalue()
