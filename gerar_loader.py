"""Gera o GIF do circuito a partir dos caminhos definidos no SVG."""

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

PASTA = Path(__file__).resolve().parent / "web"
NS = {"svg": "http://www.w3.org/2000/svg"}
ESCALA = 5 / 6
TAMANHO = (600, 258)


def coordenadas(caminho):
    tokens = iter(re.findall(r"[MHV]|-?\d+(?:\.\d+)?", caminho))
    pontos = []
    x = y = 0.0
    for comando in tokens:
        if comando == "M":
            x, y = float(next(tokens)), float(next(tokens))
        elif comando == "H":
            x = float(next(tokens))
        elif comando == "V":
            y = float(next(tokens))
        else:
            raise ValueError(f"Comando SVG desconhecido: {comando}")
        pontos.append(((x - 40) * ESCALA, (y - 65) * ESCALA))
    return pontos


def ponto_no_caminho(pontos, fracao):
    comprimentos = [math.dist(a, b) for a, b in zip(pontos, pontos[1:])]
    distancia = sum(comprimentos) * max(0, min(1, fracao))
    for a, b, comprimento in zip(pontos, pontos[1:], comprimentos):
        if distancia <= comprimento and comprimento:
            t = distancia / comprimento
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        distancia -= comprimento
    return pontos[-1]


def gerar():
    raiz = ET.parse(PASTA / "loader-circuito.svg").getroot()
    trilhas = raiz.find("svg:g", NS).findall("svg:path", NS)
    sinais = []
    for circulo in raiz.findall(".//svg:circle", NS):
        movimento = circulo.find("svg:animateMotion", NS)
        if movimento is not None:
            duracao = float(movimento.attrib["dur"].removesuffix("s"))
            inicio = float(movimento.get("begin", "0s").removesuffix("s"))
            sinais.append((coordenadas(movimento.attrib["path"]), circulo.attrib["fill"], duracao, inicio))
    base = Image.new("RGB", TAMANHO, "#121212")
    desenho = ImageDraw.Draw(base)
    for trilha in trilhas:
        desenho.line(coordenadas(trilha.attrib["d"]), fill="#41444b", width=2)
    for pontos, _, _, _ in sinais:
        x, y = pontos[0]
        desenho.ellipse((x-4, y-4, x+4, y+4), fill="#090b0e", outline="#454850")

    def caixa(x, y, w, h):
        return ((x-40)*ESCALA, (y-65)*ESCALA, (x+w-40)*ESCALA, (y+h-65)*ESCALA)

    quadros = []
    for indice in range(48):
        tempo = indice * 0.06
        quadro = base.copy()
        luz = Image.new("RGB", TAMANHO, "black")
        caneta = ImageDraw.Draw(luz)
        for pontos, cor, duracao, inicio in sinais:
            fase = ((tempo - inicio) % duracao) / duracao
            for passo in range(12, 0, -1):
                anterior = max(0, fase - passo * 0.009)
                seguinte = max(0, fase - (passo-1) * 0.009)
                a = ponto_no_caminho(pontos, anterior)
                b = ponto_no_caminho(pontos, seguinte)
                rgb = tuple(int(cor[i:i+2], 16) * (13-passo) // 12 for i in (1, 3, 5))
                caneta.line((a, b), fill=rgb, width=3)
            x, y = ponto_no_caminho(pontos, fase)
            caneta.ellipse((x-3, y-3, x+3, y+3), fill=cor)
        quadro = ImageChops.screen(quadro, luz.filter(ImageFilter.GaussianBlur(4)))
        quadro = ImageChops.screen(quadro, luz)
        desenho = ImageDraw.Draw(quadro)
        desenho.rounded_rectangle(caixa(330, 190, 140, 100), radius=16, fill="#20242a", outline="#343942", width=2)
        for y in (205, 225, 245, 265):
            for x in (322, 470):
                desenho.rounded_rectangle(caixa(x, y, 8, 10), radius=2, fill="#999da3")
        desenho.text(((400-40)*ESCALA, (240-65)*ESCALA), "Processando", font=ImageFont.load_default(size=14), fill="#e5e9f0", anchor="mm")
        quadros.append(quadro)
    paleta = quadros[0].quantize(colors=192)
    frames = [q.quantize(palette=paleta, dither=Image.Dither.NONE) for q in quadros]
    frames[0].save(PASTA / "loader-circuito.gif", save_all=True, append_images=frames[1:],
                   duration=60, loop=0, disposal=2, optimize=False)


if __name__ == "__main__":
    gerar()
