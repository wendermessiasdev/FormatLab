import io
import unittest

import pyzipper
from PIL import Image

from conversao_imagens import converter_bytes, detectar_formato_imagem, processar_lote


class Upload(io.BytesIO):
    def __init__(self, nome, dados):
        super().__init__(dados)
        self.name = nome


def imagem_exemplo(formato="PNG", modo="RGBA"):
    buffer = io.BytesIO()
    cor = (20, 100, 180, 120) if modo == "RGBA" else (20, 100, 180)
    with Image.new(modo, (120, 80), cor) as imagem:
        imagem.save(buffer, formato)
    return buffer.getvalue()


class ConversaoTest(unittest.TestCase):
    def test_nitidez_webp_preserva_transparencia_e_arquivo_sem_ajuste(self):
        imagem = Image.new("RGBA", (40, 30), (80, 80, 80, 120))
        for x in range(20, 40):
            for y in range(30):
                imagem.putpixel((x, y), (150, 150, 150, 120))
        entrada = io.BytesIO()
        imagem.save(entrada, "WEBP", lossless=True)
        dados = entrada.getvalue()
        self.assertEqual(converter_bytes(dados, "foto.webp", "WEBP"), dados)
        ajustado = converter_bytes(dados, "foto.webp", "WEBP", "Máxima qualidade", nitidez=True)
        with Image.open(io.BytesIO(ajustado)) as resultado:
            self.assertEqual(resultado.size, imagem.size)
            self.assertEqual(resultado.getchannel("A").tobytes(), imagem.getchannel("A").tobytes())
            self.assertNotEqual(resultado.convert("RGB").tobytes(), imagem.convert("RGB").tobytes())

    def test_webp_animado_mantem_quadros_com_nitidez(self):
        entrada = io.BytesIO()
        quadros = [Image.new("RGBA", (24, 16), cor) for cor in ("red", "blue")]
        quadros[0].save(entrada, "WEBP", save_all=True, append_images=quadros[1:],
                        duration=[100, 200], loop=2, lossless=True)
        dados = converter_bytes(entrada.getvalue(), "animado.webp", "WEBP", "Máxima qualidade", nitidez=True)
        with Image.open(io.BytesIO(dados)) as resultado:
            self.assertEqual(resultado.n_frames, 2)
            self.assertEqual(resultado.info["loop"], 2)
            duracoes = []
            for indice in range(resultado.n_frames):
                resultado.seek(indice)
                resultado.load()
                duracoes.append(resultado.info["duration"])
            self.assertEqual(duracoes, [100, 200])

    def test_nitidez_em_lote_webp(self):
        arquivos = [Upload("foto.png", imagem_exemplo()) for _ in range(2)]
        dados = processar_lote(arquivos, "senha", "WEBP", "webp", nitidez=True)
        with pyzipper.AESZipFile(io.BytesIO(dados)) as zipf:
            zipf.setpassword(b"senha")
            self.assertEqual(len(zipf.namelist()), 2)
            for nome in zipf.namelist():
                with Image.open(io.BytesIO(zipf.read(nome))) as imagem:
                    self.assertEqual(imagem.format, "WEBP")
                    self.assertIn("A", imagem.mode)

    def test_formatos_e_transparencia(self):
        dados = imagem_exemplo()
        for formato in ("JPEG", "WEBP", "PNG", "BMP", "TIFF", "GIF"):
            with self.subTest(formato=formato):
                convertido = converter_bytes(dados, "imagem.png", formato)
                with Image.open(io.BytesIO(convertido)) as imagem:
                    self.assertEqual(imagem.format, formato)
                    self.assertEqual(imagem.size, (120, 80))
                    if formato == "WEBP":
                        self.assertIn("A", imagem.mode)

    def test_preserva_original_e_detecta(self):
        dados = imagem_exemplo("JPEG", "RGB")
        self.assertEqual(converter_bytes(dados, "foto.jpg", "JPEG"), dados)
        self.assertEqual(detectar_formato_imagem(Upload("foto.jpg", dados)), ("JPEG", 1))

    def test_zip_criptografado_nomes_e_progresso(self):
        arquivos = [Upload("foto.png", imagem_exemplo()) for _ in range(12)]
        progresso = []
        zip_dados = processar_lote(arquivos, "senha", "WEBP", "webp", progresso=lambda n, t: progresso.append((n, t)))
        with pyzipper.AESZipFile(io.BytesIO(zip_dados)) as zipf:
            zipf.setpassword(b"senha")
            self.assertEqual(len(zipf.namelist()), 12)
            self.assertEqual(zipf.namelist()[:2], ["foto.webp", "foto_2.webp"])
            for nome in zipf.namelist():
                with Image.open(io.BytesIO(zipf.read(nome))) as imagem:
                    self.assertEqual(imagem.format, "WEBP")
        self.assertEqual(progresso[-1], (12, 12))

    def test_arquivo_invalido(self):
        with self.assertRaises(ValueError):
            converter_bytes(b"invalido", "erro.png", "JPEG")


if __name__ == "__main__":
    unittest.main()
