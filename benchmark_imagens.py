"""Mede um lote sintético local. Execute: python benchmark_imagens.py"""

import argparse
import io
import random
import time

from PIL import Image, ImageOps

from conversao_imagens import processar_lote


class Upload(io.BytesIO):
    def __init__(self, nome, dados):
        super().__init__(dados)
        self.name = nome


def main():
    parser = argparse.ArgumentParser(description="Compara codificação WebP em um lote sintético.")
    parser.add_argument("--quantidade", type=int, default=12)
    parser.add_argument("--largura", type=int, default=128)
    parser.add_argument("--altura", type=int, default=96)
    args = parser.parse_args()
    if min(args.quantidade, args.largura, args.altura) < 1:
        parser.error("Quantidade e dimensões devem ser positivas.")
    rng = random.Random(42)
    arquivos = []
    for i in range(args.quantidade):
        with Image.frombytes("L", (80, 60), rng.randbytes(80 * 60)) as textura:
            with textura.resize((args.largura, args.altura), Image.Resampling.BICUBIC) as ampliada:
                imagem = ImageOps.colorize(ampliada, "#18334f", "#e5b784")
        with imagem:
            buffer = io.BytesIO()
            imagem.save(buffer, "PNG")
            arquivos.append(Upload(f"foto_{i}.png", buffer.getvalue()))

    print(f"Lote sintético de {args.quantidade} imagens {args.largura}x{args.altura}.", flush=True)
    inicio = time.perf_counter()
    for arquivo in arquivos:
        arquivo.seek(0)
        with Image.open(arquivo) as original:
            original.verify()
        arquivo.seek(0)
        with Image.open(arquivo) as original, ImageOps.exif_transpose(original) as imagem:
            imagem.save(io.BytesIO(), "WEBP", quality=100, lossless=True, method=6)
    print(f"WebP anterior, sem perdas, sequencial, sem ZIP: {time.perf_counter() - inicio:.2f} s")

    inicio = time.perf_counter()
    processar_lote(arquivos, "teste", "WEBP", "webp", "Equilibrado")
    print(f"WebP equilibrado, com perdas e ZIP AES: {time.perf_counter() - inicio:.2f} s")


if __name__ == "__main__":
    main()
