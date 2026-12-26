import unittest
from pathlib import Path

from PIL import Image, ImageChops


class LoaderTest(unittest.TestCase):
    def test_gif_tem_movimento_e_repete(self):
        caminho = Path(__file__).parent / "web" / "loader-circuito.gif"
        with Image.open(caminho) as imagem:
            self.assertEqual(imagem.format, "GIF")
            self.assertGreater(imagem.n_frames, 1)
            self.assertEqual(imagem.info.get("loop"), 0)
            primeiro = imagem.convert("RGB")
            imagem.seek(imagem.n_frames // 4)
            outro = imagem.convert("RGB")
            self.assertIsNotNone(ImageChops.difference(primeiro, outro).getbbox())


if __name__ == "__main__":
    unittest.main()
