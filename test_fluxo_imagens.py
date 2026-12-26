import io
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from streamlit.testing.v1 import AppTest


class UploadSimulado(io.BytesIO):
    def __init__(self, indice):
        buffer = io.BytesIO()
        with Image.new("RGB", (16, 16), (indice, 80, 120)) as imagem:
            imagem.save(buffer, "PNG")
        dados = buffer.getvalue()
        super().__init__(dados)
        self.name = f"foto_{indice}.png"
        self.file_id = str(indice)
        self.size = len(dados)


class FluxoImagensTest(unittest.TestCase):
    def test_converter_limpar_e_receber_novo_lote(self):
        lotes = {
            "upload_imagens_0": [UploadSimulado(i) for i in range(30)],
            "upload_imagens_1": [UploadSimulado(50)],
        }
        app = str(Path(__file__).with_name("Check_Extensions_Pro.py"))
        with patch("streamlit.file_uploader", side_effect=lambda *args, **kwargs: lotes.get(kwargs.get("key"), [])):
            tela = AppTest.from_file(app).run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertNotIn("GIF", tela.selectbox(key="formato_saida").options)
            tela.text_input(key="senha_img").set_value("senha").run(timeout=60)
            tela.button(key="btn_img").click().run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertIn("resultado_imagens", tela.session_state)
            tela.button(key="limpar_img").click().run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertNotIn("resultado_imagens", tela.session_state)
            self.assertEqual(tela.session_state["versao_upload_imagens"], 1)
            self.assertNotIn("senha_img", tela.session_state)
            tela.button(key="btn_img").click().run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertIn("resultado_imagens", tela.session_state)


if __name__ == "__main__":
    unittest.main()
