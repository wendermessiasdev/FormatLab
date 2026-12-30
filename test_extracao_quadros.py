import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import imageio_ffmpeg
from PIL import Image, JpegImagePlugin
from streamlit.testing.v1 import AppTest

from extracao_quadros import codificar_quadro, extrair_quadros_gif, extrair_quadros_video


class Upload(io.BytesIO):
    def __init__(self, dados, nome):
        super().__init__(dados)
        self.name = nome


class ExtracaoQuadrosTest(unittest.TestCase):
    def test_interface_extracao_png(self):
        saida = io.BytesIO()
        Image.new("RGB", (40, 24), "blue").save(saida, format="GIF")
        arquivo = Upload(saida.getvalue(), "teste.gif")
        app = str(Path(__file__).with_name("FormatLab.py"))
        with patch("streamlit.file_uploader", side_effect=lambda *a, **kw: arquivo if kw.get("key") == "upload_quadros" else []):
            tela = AppTest.from_file(app).run(timeout=60)
            tela.session_state["ferramenta_ativa"] = tela.tabs[3].label
            tela.run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertEqual(tela.selectbox(key="formato_quadro").value, "PNG")
            tela.button(key="btn_quadro").click()
            tela.session_state["ferramenta_ativa"] = tela.tabs[3].label
            tela.run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertFalse(tela.error)
            self.assertTrue(tela.success)

    def test_png_preserva_pixels_e_transparencia(self):
        imagem = Image.new("RGBA", (37, 23), (37, 99, 171, 117))
        dados = codificar_quadro(imagem, "PNG")
        with Image.open(io.BytesIO(dados)) as resultado:
            self.assertEqual(resultado.size, imagem.size)
            self.assertEqual(resultado.tobytes(), imagem.tobytes())

    def test_jpg_maximo_sem_subamostragem(self):
        dados = codificar_quadro(Image.new("RGB", (37, 23), "orange"), "JPG")
        with Image.open(io.BytesIO(dados)) as resultado:
            self.assertEqual(resultado.size, (37, 23))
            self.assertEqual(JpegImagePlugin.get_sampling(resultado), 0)
            self.assertTrue(all(valor == 1 for tabela in resultado.quantization.values() for valor in tabela))

    def test_gif_seleciona_quadro(self):
        saida = io.BytesIO()
        imagens = [Image.new("RGB", (40, 24), cor) for cor in ("red", "blue")]
        imagens[0].save(saida, format="GIF", save_all=True, append_images=imagens[1:], duration=100)
        arquivo = Upload(saida.getvalue(), "teste.gif")
        quadros = extrair_quadros_gif(arquivo, quadro_especifico=1)
        self.assertEqual(quadros[0][0], 1)
        with Image.open(io.BytesIO(quadros[0][1])) as resultado:
            self.assertEqual(resultado.size, (40, 24))
            self.assertEqual(resultado.getpixel((0, 0)), (0, 0, 255))
        with self.assertRaises(ValueError):
            extrair_quadros_gif(arquivo, quadro_especifico=2)

    def test_video_resolucao_e_instante(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "teste.mp4"
            subprocess.run([
                imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25", "-t", "1.2",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", str(caminho),
            ], check=True, capture_output=True)
            arquivo = Upload(caminho.read_bytes(), "teste.mp4")
            quadros = extrair_quadros_video(arquivo, instante=0.48)
            self.assertEqual(quadros[0][0], 0.48)
            with Image.open(io.BytesIO(quadros[0][1])) as resultado:
                self.assertEqual(resultado.format, "PNG")
                self.assertEqual(resultado.size, (640, 360))
            with self.assertRaises(ValueError):
                extrair_quadros_video(arquivo, instante=3)


if __name__ == "__main__":
    unittest.main()
