import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import imageio_ffmpeg
from streamlit.testing.v1 import AppTest

from compressao_video import FORMATOS, analisar_video, comprimir_video, planejar


class UploadVideo(io.BytesIO):
    name = "teste.mp4"

    def __init__(self, dados):
        super().__init__(dados)
        self.file_id = "video-teste"
        self.size = len(dados)


class CompressaoVideoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        caminho = Path(cls.pasta.name) / "teste.mp4"
        subprocess.run([
            imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
            "-t", "1.2", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-c:a", "aac", str(caminho),
        ], check=True, capture_output=True)
        cls.dados = caminho.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.pasta.cleanup()

    def test_planejamento_nao_aumenta_resolucao(self):
        info = analisar_video(UploadVideo(self.dados))
        plano = planejar(info, "MP4 (H.264)", "Equilibrada", "1080p")
        self.assertLessEqual(plano["largura"], info["largura"])
        self.assertLessEqual(plano["altura"], info["altura"])
        self.assertGreater(plano["estimativa"], 0)

    def test_fluxo_streamlit(self):
        app = str(Path(__file__).with_name("FormatLab.py"))
        arquivo = UploadVideo(self.dados)
        with patch("streamlit.file_uploader", side_effect=lambda *a, **kw: [arquivo] if kw.get("key") == "upload_compressao_video" else []):
            tela = AppTest.from_file(app).run(timeout=60)
            tela.session_state["ferramenta_ativa"] = tela.tabs[2].label
            tela.run(timeout=60)
            tela.radio(key="modo_ferramenta_video").set_value("Comprimir vídeo")
            tela.session_state["ferramenta_ativa"] = tela.tabs[2].label
            tela.run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertFalse(tela.error, ascii([x.value for x in tela.error]))
            tela.button(key="btn_comprimir_video").click()
            tela.session_state["ferramenta_ativa"] = tela.tabs[2].label
            tela.run(timeout=60)
            self.assertFalse(tela.exception)
            self.assertIn("resultado_compressao_video", tela.session_state)

    def test_formatos_e_progresso(self):
        info = analisar_video(UploadVideo(self.dados))
        for formato, (extensao, _) in FORMATOS.items():
            with self.subTest(formato=formato):
                progresso = []
                saida = comprimir_video(UploadVideo(self.dados), info, formato, "Equilibrada", "480p", progresso.append)
                convertido = UploadVideo(saida)
                convertido.name = "saida." + extensao
                novo = analisar_video(convertido)
                self.assertGreater(novo["duracao"], 0)
                self.assertEqual((novo["largura"], novo["altura"]), (320, 180))
                self.assertTrue(novo["audio"])
                self.assertTrue(progresso)


if __name__ == "__main__":
    unittest.main()
