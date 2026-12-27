"""Análise e compressão de vídeos com o FFmpeg do imageio-ffmpeg."""

import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

FORMATOS = {
    "MP4 (H.264)": ("mp4", "libx264"),
    "MP4 (H.265)": ("mp4", "libx265"),
    "WebM (VP9)": ("webm", "libvpx-vp9"),
}
QUALIDADES = {"Alta": 0.12, "Equilibrada": 0.075, "Compacta": 0.045}
RESOLUCOES = {"Original": None, "1080p": 1080, "720p": 720, "480p": 480}


def salvar_entrada(arquivo, pasta):
    sufixo = Path(arquivo.name).suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,8}", sufixo):
        sufixo = ".video"
    caminho = Path(pasta) / ("entrada" + sufixo)
    with caminho.open("wb") as destino:
        destino.write(arquivo.getbuffer())
    return caminho


def analisar_video(arquivo):
    with tempfile.TemporaryDirectory(prefix="formatlab_video_") as pasta:
        entrada = salvar_entrada(arquivo, pasta)
        resultado = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(entrada)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
    texto = resultado.stderr
    duracao = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", texto)
    linha = next((l for l in texto.splitlines() if "Video:" in l), "")
    tamanho = re.search(r"\b(\d{2,5})x(\d{2,5})\b", linha)
    if not duracao or not tamanho:
        raise ValueError("Não foi possível identificar a duração e a resolução do vídeo.")
    horas, minutos, segundos = map(float, duracao.groups())
    largura, altura = map(int, tamanho.groups())
    rotacao = re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees", texto)
    if rotacao and round(float(rotacao.group(1))) % 180 == 90:
        largura, altura = altura, largura
    fps = re.search(r"([\d.]+) fps", linha)
    return {
        "duracao": horas * 3600 + minutos * 60 + segundos,
        "largura": largura, "altura": altura,
        "fps": float(fps.group(1)) if fps else 30.0,
        "audio": "Audio:" in texto,
        "bytes": len(arquivo.getbuffer()),
    }


def planejar(info, formato, qualidade, resolucao):
    largura, altura = info["largura"], info["altura"]
    limite = RESOLUCOES[resolucao]
    if limite:
        max_l, max_a = (round(limite * 16 / 9), limite)
        if altura > largura:
            max_l, max_a = max_a, max_l
        fator = min(1, max_l / largura, max_a / altura)
    else:
        fator = 1
    largura = max(2, int(largura * fator) // 2 * 2)
    altura = max(2, int(altura * fator) // 2 * 2)
    audio = 96_000 if info["audio"] else 0
    eficiencia = 1.0 if formato == "MP4 (H.264)" else 0.75
    video = max(64_000, int(largura * altura * min(60, max(15, info["fps"])) * QUALIDADES[qualidade] * eficiencia))
    # Limita a meta pela taxa média de entrada quando ela já é pequena.
    taxa_origem = info["bytes"] * 8 / max(info["duracao"], 0.01)
    video = min(video, max(32_000, int(taxa_origem * 0.85 - audio)))
    estimativa = int((video + audio) * info["duracao"] / 8 * 1.02)
    return {"largura": largura, "altura": altura, "video_bps": video,
            "audio_bps": audio, "estimativa": estimativa}


def comprimir_video(arquivo, info, formato, qualidade, resolucao, progresso=None):
    extensao, codec = FORMATOS[formato]
    plano = planejar(info, formato, qualidade, resolucao)
    with tempfile.TemporaryDirectory(prefix="formatlab_video_") as pasta:
        entrada = salvar_entrada(arquivo, pasta)
        saida = Path(pasta) / ("saida." + extensao)
        comando = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                   "-i", str(entrada), "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1",
                   "-filter_threads", "1", "-vf", f"scale={plano['largura']}:{plano['altura']},setsar=1",
                   "-c:v", codec, "-pix_fmt", "yuv420p", "-threads", "2",
                   "-b:v", str(plano["video_bps"]), "-maxrate", str(int(plano["video_bps"] * 1.3)),
                   "-bufsize", str(plano["video_bps"] * 2)]
        if codec == "libx265":
            comando += ["-preset", "fast", "-x265-params", "pools=2:frame-threads=2:log-level=error", "-tag:v", "hvc1"]
        elif codec == "libvpx-vp9":
            comando += ["-deadline", "good", "-cpu-used", "4", "-row-mt", "1"]
        else:
            comando += ["-preset", "medium"]
        comando += ["-c:a", "libopus" if extensao == "webm" else "aac", "-b:a", "96k"]
        if extensao == "mp4":
            comando += ["-movflags", "+faststart"]
        comando += ["-progress", "pipe:1", "-nostats", str(saida)]
        with tempfile.TemporaryFile(mode="w+b") as erros:
            processo = subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=erros, text=True,
                                        encoding="utf-8", errors="replace")
            try:
                for linha in processo.stdout:
                    if progresso and linha.startswith("out_time_us="):
                        try:
                            segundos = int(linha.split("=", 1)[1]) / 1_000_000
                            progresso(min(1.0, max(0.0, segundos / info["duracao"])))
                        except ValueError:
                            pass
                codigo = processo.wait()
            except BaseException:
                processo.kill()
                processo.wait()
                raise
            finally:
                processo.stdout.close()
            if codigo:
                erros.seek(0)
                detalhe = erros.read().decode("utf-8", errors="replace")[-1200:]
                raise ValueError(f"O FFmpeg não conseguiu comprimir o vídeo. {detalhe}")
        return saida.read_bytes()
