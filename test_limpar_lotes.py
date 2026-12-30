import io
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from streamlit.testing.v1 import AppTest


class Upload(io.BytesIO):
    def __init__(self, nome, dados=b"video"):
        super().__init__(dados)
        self.name = nome
        self.size = len(dados)
        self.file_id = nome


class LimparLotesTest(unittest.TestCase):
    def abrir(self, aba):
        tela = AppTest.from_file(str(Path(__file__).with_name("FormatLab.py"))).run(timeout=60)
        tela.session_state["ferramenta_ativa"] = tela.tabs[aba].label
        tela.run(timeout=60)
        return tela

    def limpar(self, tela, chave, aba):
        tela.button(key=f"limpar_{chave}").click()
        tela.session_state["ferramenta_ativa"] = tela.tabs[aba].label
        tela.run(timeout=60)
        self.assertFalse(tela.exception)
        self.assertEqual(tela.session_state[f"versao_{chave}"], 1)
        self.assertTrue(tela.button(key=f"limpar_{chave}").disabled)

    def test_limpar_video_converter_e_comprimir(self):
        arquivo = Upload("teste.mp4")
        uploads = {"upload_videos": [arquivo], "upload_compressao_video": [arquivo]}
        with patch("streamlit.file_uploader", side_effect=lambda *a, **kw: uploads.get(kw.get("key"), [])), \
             patch("FormatLab.analisar_video", return_value={}), \
             patch("FormatLab.planejar", return_value={"estimativa": 100}):
            tela = self.abrir(2)
            self.limpar(tela, "upload_videos", 2)
            tela.radio(key="modo_ferramenta_video").set_value("Comprimir vídeo")
            tela.session_state["ferramenta_ativa"] = tela.tabs[2].label
            tela.run(timeout=60)
            self.assertFalse(tela.exception)
            self.limpar(tela, "upload_compressao_video", 2)
            self.assertNotIn("metadados_compressao_video", tela.session_state)

    def test_limpar_extracao_gif_e_video(self):
        buffer = io.BytesIO()
        Image.new("RGB", (20, 20), "blue").save(buffer, format="GIF")
        gif = Upload("teste.gif", buffer.getvalue())
        video = Upload("teste.mp4")
        uploads = {"upload_quadros": gif}
        with patch("streamlit.file_uploader", side_effect=lambda *a, **kw: uploads.get(kw.get("key"), [])):
            tela = self.abrir(3)
            self.limpar(tela, "upload_quadros", 3)
            uploads["upload_quadros_1"] = video
            tela.radio(key="tipo_quadro").set_value("Vídeo (.mp4, .avi, .mkv, ...)")
            tela.session_state["ferramenta_ativa"] = tela.tabs[3].label
            tela.run(timeout=60)
            tela.button(key="limpar_upload_quadros").click()
            tela.session_state["ferramenta_ativa"] = tela.tabs[3].label
            tela.run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertEqual(tela.session_state["versao_upload_quadros"], 2)
            self.assertTrue(tela.button(key="limpar_upload_quadros").disabled)


if __name__ == "__main__":
    unittest.main()
