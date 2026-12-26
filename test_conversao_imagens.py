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
