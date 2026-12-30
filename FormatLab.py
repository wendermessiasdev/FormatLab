import base64
import html
import io
import math
import os
import re
import tempfile
import time
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import pyzipper
import streamlit as st
from moviepy.video.io.VideoFileClip import VideoFileClip
from PIL import Image, ImageOps, UnidentifiedImageError
from conversao_imagens import (
    PERFIS, converter_bytes, detectar_formato_imagem, processar_lote,
)
from compressao_video import (
    FORMATOS as FORMATOS_COMPRESSAO, QUALIDADES, RESOLUCOES,
    analisar_video, comprimir_video, planejar,
)
from extracao_quadros import extrair_quadros_gif, extrair_quadros_video

FAVICON = Path(__file__).resolve().parent / "web" / "favicon.svg"
st.set_page_config(page_title="FormatLab", page_icon=FAVICON, layout="wide")
st.markdown(
    """
    <style>
      div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
        color: #ce79ff !important;
      }
      div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
        background-color: #ad4af3 !important;
      }
      div[data-testid="stButton"], div[data-testid="stDownloadButton"] {
        width: min(100%, 340px) !important;
        max-width: 100%;
      }
      div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button {
        width: 100% !important;
        min-height: 44px;
        border-radius: 10px;
        padding: 0.55rem 0.9rem;
        font-weight: 650;
      }
      div[data-testid="stButton"] button:focus-visible,
      div[data-testid="stDownloadButton"] button:focus-visible {
        outline: 2px solid #ad4af3 !important;
        outline-offset: 2px;
      }
      button[data-testid="stBaseButton-primary"], button[kind="primary"] {
        background: #8734c5 !important;
        border-color: #8734c5 !important;
        color: white !important;
      }
      button[data-testid="stBaseButton-primary"]:hover:not(:disabled),
      button[kind="primary"]:hover:not(:disabled) {
        background: #7429af !important;
        border-color: #7429af !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

DIR_TEMP = tempfile.gettempdir()
PASTA_PROJETO = Path(__file__).resolve().parent
ARQUIVO_ASSINATURA = PASTA_PROJETO / "assinatura padrao" / "assinatura-messias-dev.svg"
FORMATOS_IMAGEM = ["png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff", "gif"]
FORMATOS_SAIDA = {
    "JPG": ("JPEG", "jpg"),
    "JPEG": ("JPEG", "jpeg"),
    "PNG": ("PNG", "png"),
    "WebP": ("WEBP", "webp"),
    "BMP": ("BMP", "bmp"),
    "TIFF": ("TIFF", "tiff"),
    "PDF (documento)": ("PDF", "pdf"),
}
EXTENSOES_VIDEO = ["avi", "mkv", "mov", "wmv", "flv", "webm", "mp4", "mpeg4"]


@lru_cache(maxsize=1)
def circuito_base64():
    return base64.b64encode((PASTA_PROJETO / "web" / "loader-circuito.gif").read_bytes()).decode("ascii")


@contextmanager
def carregando(mensagem):
    """Exibe o circuito enquanto a operação está em execução."""
    area = st.empty()
    area.markdown(
        f"""<div role="status" aria-live="polite" style="background:#121212;border:1px solid #30343b;
        border-radius:14px;padding:16px;text-align:center;margin:8px 0;color:#e5e9f0;">
        <img src="data:image/gif;base64,{circuito_base64()}" alt="" style="display:block;width:100%;max-width:420px;height:auto;margin:auto;">
        <div style="font-size:0.95rem;">{html.escape(mensagem)}</div></div>""",
        unsafe_allow_html=True,
    )
    try:
        yield
    finally:
        area.empty()


def nome_seguro(nome, fallback="arquivo"):
    """Retorna um nome simples, sem diretórios ou caracteres de controle."""
    nome = str(nome or "").replace("\\", "/").split("/")[-1]
    nome = re.sub(r"[\x00-\x1f<>:\"|?*]", "_", nome).strip(" .")
    return nome or fallback


def exibir_assinatura():
    if not ARQUIVO_ASSINATURA.is_file():
        st.caption("Assinatura visual não encontrada.")
        return

    assinatura = base64.b64encode(ARQUIVO_ASSINATURA.read_bytes()).decode("ascii")
    st.markdown(
        f"""
        <div style="width: 100%; margin: 2rem auto 1.25rem; padding: 0.75rem 0; text-align: center;">
          <img
            src="data:image/svg+xml;base64,{assinatura}"
            alt="Assinatura Messias.Dev"
            style="display: block; width: min(100%, 360px); height: auto; margin: 0 auto;"
          >
          <p style="margin: 0.4rem 0 0.2rem; color: var(--text-color); font-size: 0.9rem;">
            Código, proteção e confiança.
          </p>
          <a href="mailto:wendermessias.dev@gmail.com" style="color: #ffad0a; font-size: 0.9rem;">
            wendermessias.dev@gmail.com
          </a>
        </div>
        """,
        unsafe_allow_html=True,
    )


def nome_unico_zip(nome, nomes_usados):
    nome = nome_seguro(nome)
    raiz, extensao = os.path.splitext(nome)
    candidato = nome
    contador = 2
    while candidato.casefold() in nomes_usados:
        candidato = f"{raiz}_{contador}{extensao}"
        contador += 1
    nomes_usados.add(candidato.casefold())
    return candidato


def caminho_temporario(sufixo):
    arquivo = tempfile.NamedTemporaryFile(
        prefix="formatlab_", suffix=sufixo, dir=DIR_TEMP, delete=False
    )
    arquivo.close()
    return arquivo.name


def carregar_renomeador_imagens():
    pasta_web = PASTA_PROJETO / "web"
    pagina = (pasta_web / "renomear-imagens.html").read_text(encoding="utf-8")
    estilos = (pasta_web / "renomear-imagens.css").read_text(encoding="utf-8")
    javascript = (pasta_web / "renomear-imagens.js").read_text(encoding="utf-8")
    biblioteca_zip = (pasta_web / "vendor" / "zip.min.js").read_text(encoding="utf-8")
    return (
        pagina.replace("/*__RENOMEADOR_CSS__*/", estilos)
        .replace("/*__ZIPJS__*/", biblioteca_zip)
        .replace("/*__RENOMEADOR_JS__*/", javascript)
    )


def remover_temporarios(*caminhos):
    for caminho in caminhos:
        if caminho and os.path.exists(caminho):
            try:
                os.remove(caminho)
            except OSError:
                st.warning("Não foi possível remover um arquivo temporário; verifique a pasta temporária do sistema.")


def abrir_imagem_corrigida(arquivo):
    arquivo.seek(0)
    try:
        with Image.open(arquivo) as imagem:
            formato = imagem.format
            dpi = imagem.info.get("dpi")
            quadros = getattr(imagem, "n_frames", 1)
            imagem = ImageOps.exif_transpose(imagem)
            copia = imagem.copy()
            copia.load()
            return formato, dpi, quadros, copia
    except (UnidentifiedImageError, OSError, ValueError) as erro:
        raise ValueError(f"Não foi possível ler '{nome_seguro(arquivo.name)}': {erro}") from erro


def imagem_para_rgb(imagem):
    """Converte para RGB e coloca transparência sobre fundo branco."""
    if imagem.mode in ("RGBA", "LA") or "transparency" in imagem.info:
        imagem_rgba = imagem.convert("RGBA")
        fundo = Image.new("RGB", imagem.size, "white")
        fundo.paste(imagem_rgba, mask=imagem_rgba.getchannel("A"))
        imagem_rgba.close()
        return fundo
    return imagem.convert("RGB")


def converter_imagem(arquivo, formato_saida, perfil="Equilibrado", nitidez=False):
    return converter_bytes(arquivo.getvalue(), arquivo.name, formato_saida, perfil, nitidez)


def processar_zip_imagens(arquivos, senha, formato_saida, extensao_saida, perfil, nitidez=False):
    inicio = time.monotonic()
    barra = st.progress(0, text="Preparando o lote de imagens…")

    def atualizar(concluidas, total):
        decorrido = time.monotonic() - inicio
        restante = decorrido / concluidas * (total - concluidas)
        estimativa = f" · restante estimado {formatar_duracao(restante)}" if concluidas < total else ""
        barra.progress(concluidas / total, text=f"{concluidas} de {total} imagens{estimativa}")

    return processar_lote(arquivos, senha, formato_saida, extensao_saida, perfil, atualizar, nitidez)


def formatar_duracao(segundos):
    segundos = max(0, math.ceil(segundos))
    minutos, segundos = divmod(segundos, 60)
    return f"{minutos} min {segundos:02d} s" if minutos else f"{segundos} s"


def processar_pdf(arquivos_carregados, progresso=None):
    lista_imagens = []
    try:
        for indice, arquivo in enumerate(arquivos_carregados, 1):
            _, _, _, imagem = abrir_imagem_corrigida(arquivo)
            try:
                lista_imagens.append(imagem_para_rgb(imagem))
            finally:
                imagem.close()
            if progresso:
                progresso(indice, len(arquivos_carregados))
        if not lista_imagens:
            raise ValueError("Nenhuma imagem válida foi encontrada para criar o PDF.")
        buffer_pdf = io.BytesIO()
        primeira, *demais = lista_imagens
        primeira.save(
            buffer_pdf,
            format="PDF",
            save_all=True,
            append_images=demais,
            resolution=100.0,
        )
        return buffer_pdf.getvalue()
    finally:
        for imagem in lista_imagens:
            imagem.close()


def converter_video_para_arquivo(arquivo_video, caminho_saida):
    extensao = os.path.splitext(nome_seguro(arquivo_video.name))[1].lower()
    caminho_entrada = caminho_temporario(extensao or ".mp4")
    try:
        arquivo_video.seek(0)
        with open(caminho_entrada, "wb") as destino:
            destino.write(arquivo_video.getbuffer())
        with VideoFileClip(caminho_entrada) as clip:
            clip.write_videofile(caminho_saida, codec="libx264", audio_codec="aac", logger=None)
    finally:
        remover_temporarios(caminho_entrada)


def processar_video_unico(arquivo_video):
    caminho_saida = caminho_temporario(".mp4")
    try:
        converter_video_para_arquivo(arquivo_video, caminho_saida)
        with open(caminho_saida, "rb") as convertido:
            return convertido.read()
    finally:
        remover_temporarios(caminho_saida)


def processar_zip_videos(videos_carregados, senha):
    buffer_zip = io.BytesIO()
    total = len(videos_carregados)
    barra = st.progress(0)
    nomes_usados = set()
    with pyzipper.AESZipFile(
        buffer_zip,
        "w",
        compression=pyzipper.ZIP_DEFLATED,
        encryption=pyzipper.WZ_AES,
    ) as zipf:
        zipf.setpassword(senha.encode("utf-8"))
        for i, video in enumerate(videos_carregados):
            st.text(f"Convertendo vídeo {i + 1} de {total}: {nome_seguro(video.name)}")
            caminho_saida = caminho_temporario(".mp4")
            try:
                converter_video_para_arquivo(video, caminho_saida)
                with open(caminho_saida, "rb") as convertido:
                    nome = os.path.splitext(nome_seguro(video.name))[0] + ".mp4"
                    zipf.writestr(nome_unico_zip(nome, nomes_usados), convertido.read())
            finally:
                remover_temporarios(caminho_saida)
            barra.progress((i + 1) / total)
    st.text("✅ Todos os vídeos foram convertidos e compactados!")
    return buffer_zip.getvalue()


def gerar_zip_quadros(quadros, senha, nome_base="quadro", formato="PNG"):
    buffer_zip = io.BytesIO()
    base_segura = os.path.splitext(nome_seguro(nome_base, "quadro"))[0]
    with pyzipper.AESZipFile(
        buffer_zip,
        "w",
        compression=pyzipper.ZIP_STORED,
        encryption=pyzipper.WZ_AES,
    ) as zipf:
        zipf.setpassword(senha.encode("utf-8"))
        for idx, dados in quadros:
            zipf.writestr(f"{base_segura}_{idx:04d}.{formato.lower()}", dados)
    return buffer_zip.getvalue()


def chave_upload_lote(base):
    versao = st.session_state.get(f"versao_{base}", 0)
    return f"{base}_{versao}" if versao else base


def limpar_lote_upload(base, campos=()):
    """Recria o seletor vazio e descarta resultados e campos do lote."""
    versao = st.session_state.get(f"versao_{base}", 0)
    st.session_state.pop(chave_upload_lote(base), None)
    st.session_state[f"versao_{base}"] = versao + 1
    for campo in campos:
        st.session_state.pop(campo, None)


def botao_limpar_lote(base, arquivos, campos=()):
    st.button("🧹 Limpar lote", key=f"limpar_{base}", disabled=not arquivos,
              on_click=limpar_lote_upload, args=(base, campos))


def campo_senha_zip(rotulo, chave):
    senha = st.text_input(rotulo, type="password", key=chave, autocomplete="off")
    st.caption("Guarde a senha do ZIP em um local seguro. Ela será necessária para abrir o arquivo e não poderá ser recuperada pelo FormatLab.")
    return senha


def limpar_lote_imagens():
    """Descarta o lote da sessão e recria o seletor de arquivos vazio."""
    versao = st.session_state.get("versao_upload_imagens", 0)
    st.session_state.pop(f"upload_imagens_{versao}", None)
    st.session_state["versao_upload_imagens"] = versao + 1
    st.session_state.pop("resultado_imagens", None)
    st.session_state.pop("assinatura_lote_imagens", None)
    st.session_state.pop("assinatura_config_imagens", None)
    st.session_state.pop("metadados_lote_imagens", None)
    st.session_state.pop("detalhes_lote_imagens", None)
    st.session_state.pop("nome_img", None)
    st.session_state.pop("senha_img", None)


def aba_imagens():
    st.title("🖼️ Conversor de Imagens")
    st.markdown("Envie imagens, confira o formato detectado e escolha para qual formato deseja converter.")
    with st.container(key="area_upload_imagens"):
        arquivos = st.file_uploader(
            "Arraste suas imagens aqui",
            type=FORMATOS_IMAGEM,
            accept_multiple_files=True,
            key=f"upload_imagens_{st.session_state.get('versao_upload_imagens', 0)}",
        )
    assinatura = tuple((a.file_id, a.name, a.size) for a in arquivos)
    if assinatura != st.session_state.get("assinatura_lote_imagens"):
        st.session_state.pop("resultado_imagens", None)
        st.session_state.pop("metadados_lote_imagens", None)
        st.session_state["assinatura_lote_imagens"] = assinatura
    st.button("🧹 Limpar lote", on_click=limpar_lote_imagens,
              disabled=not arquivos, key="limpar_img")
    if arquivos:
        qtd = len(arquivos)
        if "metadados_lote_imagens" not in st.session_state:
            metadados = []
            for arquivo in arquivos:
                try:
                    formato, quadros = detectar_formato_imagem(arquivo)
                    metadados.append((formato, quadros, None))
                except ValueError as erro:
                    metadados.append((None, 0, str(erro)))
            st.session_state["metadados_lote_imagens"] = metadados
        metadados = st.session_state["metadados_lote_imagens"]
        formatos_detectados = [(formato, quadros) for formato, quadros, _ in metadados]
        invalidos = sum(erro is not None for _, _, erro in metadados)
        arquivos_validos = invalidos == 0
        st.markdown(f"**Lote com {qtd} {'imagem' if qtd == 1 else 'imagens'}**")
        detalhes = st.expander("Nomes e formatos das imagens", expanded=False,
                               key="detalhes_lote_imagens", on_change="rerun")
        if not detalhes.open:
            st.markdown("""<style>
              .st-key-area_upload_imagens [data-testid="stFileUploaderFile"] { display: none; }
            </style>""", unsafe_allow_html=True)
        if detalhes.open:
            with detalhes:
                st.dataframe([
                    {"Arquivo": nome_seguro(arquivo.name), "Formato": formato or "Inválido"}
                    for arquivo, (formato, _, _) in zip(arquivos, metadados)
                ], hide_index=True, width="stretch", height=min(320, max(100, 35 * (qtd + 1))))
                for _, _, erro in metadados:
                    if erro:
                        st.error(erro)
        if invalidos:
            st.error(f"{invalidos} arquivo(s) inválido(s). Abra a lista para conferir.")

        senha = ""
        bloquear = not arquivos_validos
        with st.sidebar:
            st.header("⚙️ Conversão de Imagens")
            formato_saida = st.selectbox(
                "Formato de saída — converter para:",
                list(FORMATOS_SAIDA),
                key="formato_saida",
            )
            tipo_saida, extensao_saida = FORMATOS_SAIDA[formato_saida]
            perfil = "Equilibrado"
            nitidez = False
            if tipo_saida != "PDF":
                perfil = st.selectbox("Perfil de conversão", list(PERFIS), index=1, key="perfil_img")
                st.caption("Rápido e Equilibrado usam JPEG e WebP com perdas. Máxima qualidade usa WebP sem perdas e pode demorar mais.")
            if tipo_saida == "WEBP":
                nitidez = st.checkbox("Aplicar nitidez leve ao WebP", key="nitidez_webp")
                st.caption("Realça bordas sem mudar a resolução. WebP já existente será recodificado quando a nitidez estiver ativa.")
            st.caption("Arquivos já no formato escolhido são preservados quando a nitidez está desligada.")
            if any(numero_quadros > 1 for _, numero_quadros in formatos_detectados):
                st.warning("Arquivos animados ou com várias páginas serão convertidos usando apenas o primeiro quadro/página. Se mantiver o mesmo formato, o arquivo original será preservado.")
            if qtd > 1 and tipo_saida != "PDF":
                st.warning("🔒 Senha obrigatória para o ZIP.")
                senha = campo_senha_zip("Senha do arquivo ZIP", "senha_img")
                if not senha:
                    st.error("Defina uma senha.")
                    bloquear = True
            nome_sugerido = (
                os.path.splitext(nome_seguro(arquivos[0].name))[0]
                if qtd == 1
                else "meu_pacote_imagens"
            )
            nome_final = st.text_input("Nome do arquivo final", value=nome_sugerido, key="nome_img")
        config = (tipo_saida, perfil, nitidez)
        if config != st.session_state.get("assinatura_config_imagens"):
            st.session_state.pop("resultado_imagens", None)
            st.session_state["assinatura_config_imagens"] = config
        formatos_origem = sorted(
            {formato for formato, _ in formatos_detectados if formato}
        )
        if formatos_origem:
            origem_resumida = ", ".join(formatos_origem)
            st.info(
                f"Formato de origem: {origem_resumida}\n"
                f"Formato de saída: {formato_saida}"
            )
        if qtd > 10:
            st.caption("Durante o processamento, a barra mostrará uma estimativa do tempo restante.")
        if st.button("🚀 Iniciar Processamento de Imagens", type="primary", disabled=bloquear, key="btn_img"):
            st.session_state.pop("resultado_imagens", None)
            try:
                inicio = time.monotonic()
                with carregando("Processando imagens…"):
                    if tipo_saida == "PDF":
                        barra_pdf = st.progress(0, text="Preparando imagens para o PDF…")

                        def atualizar_pdf(concluidas, total):
                            decorrido = time.monotonic() - inicio
                            restante = decorrido / concluidas * (total - concluidas)
                            texto = (f" · preparação restante estimada {formatar_duracao(restante)}"
                                     if concluidas < total else " · gerando PDF")
                            barra_pdf.progress(concluidas / total, text=f"{concluidas} de {total} imagens{texto}")

                        dados = processar_pdf(arquivos, atualizar_pdf)
                        barra_pdf.progress(1.0, text="PDF concluído")
                        resultado = ("📥 Baixar PDF", dados, f"{nome_seguro(nome_final)}.pdf", "application/pdf")
                    elif qtd == 1:
                        origem, _, = formatos_detectados[0]
                        dados = converter_imagem(arquivos[0], tipo_saida, perfil, nitidez)
                        if origem == tipo_saida and not nitidez:
                            st.info(
                                "O arquivo já está nesse formato; mantive o original sem recomprimir."
                            )
                        resultado = (f"📥 Baixar {formato_saida}", dados,
                                     f"{nome_seguro(nome_final)}.{extensao_saida}",
                                     "image/jpeg" if tipo_saida == "JPEG" else f"image/{extensao_saida}")
                    else:
                        dados = processar_zip_imagens(arquivos, senha, tipo_saida, extensao_saida, perfil, nitidez)
                        resultado = (f"📥 Baixar ZIP com arquivos {formato_saida}", dados,
                                     f"{nome_seguro(nome_final)}.zip", "application/zip")
                st.session_state["resultado_imagens"] = (
                    resultado, formatar_duracao(time.monotonic() - inicio)
                )
            except (ValueError, OSError, UnidentifiedImageError) as erro:
                st.error(str(erro))
            except Exception as erro:
                st.error(f"Falha ao processar as imagens: {erro}")
        if "resultado_imagens" in st.session_state:
            resultado, duracao = st.session_state["resultado_imagens"]
            rotulo, dados, nome, mime = resultado
            st.success(f"Processamento concluído em {duracao}.")
            st.download_button(rotulo, dados, nome, mime, type="primary", key="dl_resultado_img", on_click="ignore")


def aba_renomear_imagens():
    st.components.v1.html(carregar_renomeador_imagens(), height=780, scrolling=True)


def aba_converter_videos():
    st.markdown("Converta vídeos para MP4 com vídeo H.264 e áudio AAC.")
    arquivos_vid = st.file_uploader(
        "Arraste seus vídeos aqui",
        type=EXTENSOES_VIDEO,
        accept_multiple_files=True,
        key=chave_upload_lote("upload_videos"),
    )
    botao_limpar_lote("upload_videos", arquivos_vid, ("nome_vid", "senha_vid"))
    if arquivos_vid:
        qtd = len(arquivos_vid)
        senha_vid = ""
        bloquear_vid = False
        with st.sidebar:
            st.header("⚙️ Configurações de Vídeo")
            if qtd > 1:
                st.warning("🔒 Senha obrigatória para o ZIP de vídeos.")
                senha_vid = campo_senha_zip("Senha para o ZIP de vídeos", "senha_vid")
                if not senha_vid:
                    st.error("Defina uma senha.")
                    bloquear_vid = True
            nome_sugerido = (
                os.path.splitext(nome_seguro(arquivos_vid[0].name))[0]
                if qtd == 1
                else "meu_pacote_videos"
            )
            nome_final_vid = st.text_input("Nome do arquivo final", value=nome_sugerido, key="nome_vid")
        if st.button("🚀 Iniciar Conversão de Vídeos", type="primary", disabled=bloquear_vid, key="btn_vid"):
            try:
                with carregando("Processando vídeos. Arquivos grandes podem levar tempo…"):
                    if qtd == 1:
                        dados = processar_video_unico(arquivos_vid[0])
                        st.success("✅ Conversão concluída!")
                        st.download_button(
                            "📥 Baixar MP4", dados, f"{nome_seguro(nome_final_vid)}.mp4",
                            "video/mp4", type="primary", key="dl_mp4", on_click="ignore",
                        )
                    else:
                        dados = processar_zip_videos(arquivos_vid, senha_vid)
                        st.download_button(
                            "📥 Baixar ZIP de Vídeos", dados, f"{nome_seguro(nome_final_vid)}.zip",
                            "application/zip", type="primary", key="dl_zip_vid", on_click="ignore",
                        )
            except Exception as erro:
                st.error(f"❌ Falha ao converter os vídeos: {erro}")


def formatar_bytes(tamanho):
    for unidade in ("B", "KB", "MB", "GB"):
        if tamanho < 1024 or unidade == "GB":
            return f"{tamanho:.1f} {unidade}".replace(".", ",")
        tamanho /= 1024


def aba_comprimir_videos():
    st.markdown("Reduza o tamanho de vídeos com opções de formato, qualidade e resolução.")
    arquivos = st.file_uploader("Envie os vídeos para comprimir", type=EXTENSOES_VIDEO,
                                accept_multiple_files=True, key=chave_upload_lote("upload_compressao_video"))
    botao_limpar_lote("upload_compressao_video", arquivos,
                      ("resultado_compressao_video", "metadados_compressao_video", "senha_compressao_video"))
    if not arquivos:
        st.session_state.pop("resultado_compressao_video", None)
        st.session_state.pop("metadados_compressao_video", None)
        return

    ids = tuple((a.file_id, a.name, a.size) for a in arquivos)
    cache = st.session_state.get("metadados_compressao_video", {})
    cache = {a.file_id: cache[a.file_id] for a in arquivos if a.file_id in cache}
    try:
        with st.spinner("Analisando duração e resolução…"):
            for arquivo in arquivos:
                if arquivo.file_id not in cache:
                    cache[arquivo.file_id] = analisar_video(arquivo)
    except (ValueError, OSError, TimeoutError) as erro:
        st.error(f"Falha ao analisar o vídeo: {erro}")
        return
    except Exception as erro:
        st.error(f"Falha ao analisar o vídeo: {erro}")
        return
    st.session_state["metadados_compressao_video"] = cache

    formato = st.selectbox("Formato de saída", list(FORMATOS_COMPRESSAO), key="formato_compressao")
    qualidade = st.selectbox("Qualidade", list(QUALIDADES), index=1, key="qualidade_compressao")
    resolucao = st.selectbox("Resolução máxima", list(RESOLUCOES), key="resolucao_compressao")
    st.caption("H.264 tem ampla compatibilidade. H.265 e VP9 podem reduzir mais o tamanho e levar mais tempo. A estimativa varia com o conteúdo.")
    planos = [planejar(cache[a.file_id], formato, qualidade, resolucao) for a in arquivos]
    original = sum(a.size for a in arquivos)
    estimado = sum(p["estimativa"] for p in planos)
    coluna1, coluna2 = st.columns(2)
    coluna1.metric("Tamanho original", formatar_bytes(original))
    coluna2.metric("Saída estimada", formatar_bytes(estimado))
    if estimado >= original:
        st.warning("A estimativa não indica redução para este lote. Experimente uma resolução menor.")
    if len(arquivos) > 1:
        st.caption("O lote será entregue em um ZIP protegido por senha.")
        senha = campo_senha_zip("Senha do ZIP", "senha_compressao_video")
    else:
        senha = ""
    assinatura = (ids, formato, qualidade, resolucao)
    anterior = st.session_state.get("resultado_compressao_video")
    if anterior and anterior[0] != assinatura:
        st.session_state.pop("resultado_compressao_video", None)

    if st.button("🚀 Comprimir vídeo" if len(arquivos) == 1 else "🚀 Comprimir vídeos", type="primary",
                 disabled=len(arquivos) > 1 and not senha, key="btn_comprimir_video"):
        st.session_state.pop("resultado_compressao_video", None)
        try:
            extensao = FORMATOS_COMPRESSAO[formato][0]
            with carregando("Comprimindo vídeos…"):
                barra = st.progress(0, text="Preparando compressão…")
                def comprimir(indice, arquivo):
                    def atualizar(fracao):
                        barra.progress((indice + fracao) / len(arquivos),
                                       text=f"Vídeo {indice + 1} de {len(arquivos)} · {fracao:.0%}")
                    return comprimir_video(arquivo, cache[arquivo.file_id], formato, qualidade, resolucao, atualizar)

                if len(arquivos) == 1:
                    dados = comprimir(0, arquivos[0])
                    nome = os.path.splitext(nome_seguro(arquivos[0].name))[0] + "." + extensao
                    mime = "video/webm" if extensao == "webm" else "video/mp4"
                else:
                    buffer = io.BytesIO()
                    usados = set()
                    with pyzipper.AESZipFile(buffer, "w", compression=pyzipper.ZIP_STORED,
                                              encryption=pyzipper.WZ_AES) as zipf:
                        zipf.setpassword(senha.encode("utf-8"))
                        for indice, arquivo in enumerate(arquivos):
                            video = comprimir(indice, arquivo)
                            base = os.path.splitext(nome_seguro(arquivo.name))[0]
                            zipf.writestr(nome_unico_zip(base + "." + extensao, usados), video)
                    dados, nome, mime = buffer.getvalue(), "videos_comprimidos.zip", "application/zip"
                barra.progress(1.0, text="Compressão concluída")
            st.session_state["resultado_compressao_video"] = (assinatura, dados, nome, mime)
        except Exception as erro:
            st.error(f"Falha ao comprimir os vídeos: {erro}")
    resultado = st.session_state.get("resultado_compressao_video")
    if resultado and resultado[0] == assinatura:
        _, dados, nome, mime = resultado
        st.success(f"Compressão concluída · arquivo final {formatar_bytes(len(dados))}.")
        st.download_button("📥 Baixar resultado", dados, nome, mime, type="primary", key="dl_compressao_video", on_click="ignore")


def aba_videos():
    st.title("🎬 Vídeos")
    modo = st.radio("Ferramenta de vídeo", ["Converter para MP4", "Comprimir vídeo"],
                    horizontal=True, key="modo_ferramenta_video")
    if modo == "Comprimir vídeo":
        aba_comprimir_videos()
    else:
        aba_converter_videos()


def aba_quadros():
    st.title("📸 Extrair Quadros")
    st.markdown("Extraia imagens de GIFs ou vídeos na resolução original.")
    tipo_arquivo = st.radio(
        "Tipo de Arquivo", ["GIF (.gif)", "Vídeo (.mp4, .avi, .mkv, ...)"], key="tipo_quadro"
    )
    extensoes = ["gif"] if "GIF" in tipo_arquivo else EXTENSOES_VIDEO
    arquivo = st.file_uploader(
        "Faça o upload", type=extensoes, accept_multiple_files=False, key=chave_upload_lote("upload_quadros")
    )
    botao_limpar_lote("upload_quadros", arquivo, ("nome_quadro", "senha_q"))
    if arquivo:
        with st.sidebar:
            st.header("⚙️ Configurações de Extração")
            formato = st.selectbox("Formato da imagem", ["PNG", "JPG"], key="formato_quadro")
            st.caption("PNG preserva os pixels decodificados. JPG usa qualidade máxima e pode perder detalhes.")
            nitidez = st.checkbox("Aplicar nitidez leve", key="nitidez_quadro")
            st.caption("A nitidez leve pode realçar bordas. O foco perdido no vídeo original não é recuperado.")
            modo = st.radio(
                "Modo de Download", ["Escolher um quadro", "Último da sequência", "Todos os quadros em ZIP"], key="modo_quadro"
            )
            intervalo, quadro_especifico, instante = 1, None, None
            if modo == "Escolher um quadro":
                if "GIF" in tipo_arquivo:
                    quadro_especifico = st.number_input("Número do quadro (a partir de 0)", min_value=0, step=1)
                else:
                    instante = st.number_input("Instante do vídeo em segundos", min_value=0.0, value=0.0,
                                               step=0.04, format="%.3f")
            elif "GIF" in tipo_arquivo:
                intervalo = st.slider("Extrair a cada quantos quadros?", 1, 10, 1, key="intervalo_gif")
            else:
                intervalo = st.slider("Extrair a cada quantos segundos?", 1, 30, 1, key="intervalo_vid")
            senha_quadros = ""
            bloquear_q = False
            if modo == "Todos os quadros em ZIP":
                st.warning("🔒 Senha obrigatória para o ZIP.")
                senha_quadros = campo_senha_zip("Senha do ZIP", "senha_q")
                if not senha_quadros:
                    st.error("Defina uma senha.")
                    bloquear_q = True
            nome_base = st.text_input(
                "Nome base dos arquivos",
                value=os.path.splitext(nome_seguro(arquivo.name))[0],
                key="nome_quadro",
            )
        if st.button("🚀 Extrair Quadros", type="primary", disabled=bloquear_q, key="btn_quadro"):
            try:
                with carregando("Extraindo quadros…"):
                    if "GIF" in tipo_arquivo:
                        quadros = extrair_quadros_gif(arquivo, intervalo, formato, nitidez, quadro_especifico)
                    else:
                        quadros = extrair_quadros_video(arquivo, intervalo, formato, nitidez, instante)
                if not quadros:
                    st.warning("Nenhum quadro foi encontrado.")
                    return
                st.success(f"✅ {len(quadros)} quadro(s) extraído(s)!")
                base_segura = os.path.splitext(nome_seguro(nome_base, "quadro"))[0]
                if modo != "Todos os quadros em ZIP":
                    idx, dados = quadros[-1]
                    extensao = formato.lower()
                    indice = str(idx).replace(".", "-")
                    st.image(dados, caption="Prévia do quadro extraído")
                    st.download_button(
                        f"📥 Baixar quadro ({formato})", dados,
                        f"{base_segura}_quadro_{indice}.{extensao}",
                        "image/png" if formato == "PNG" else "image/jpeg", type="primary", key="dl_quadro", on_click="ignore",
                    )
                else:
                    dados = gerar_zip_quadros(quadros, senha_quadros, base_segura, formato)
                    st.download_button(
                        "📥 Baixar ZIP com Todos os Quadros", dados,
                        f"{base_segura}_quadros.zip", "application/zip", type="primary", key="dl_zip_quadro", on_click="ignore",
                    )
            except Exception as erro:
                st.error(f"❌ Erro no processamento: {erro}")


st.title("🛠️ FormatLab")
aba_imagens_ui, aba_renomear_ui, aba_videos_ui, aba_quadros_ui = st.tabs(
    ["🖼️ Imagens", "🏷️ Renomear Imagens", "🎬 Vídeos", "📸 Extrair Quadros"],
    on_change="rerun",
    key="ferramenta_ativa",
)

if aba_imagens_ui.open:
    with aba_imagens_ui:
        aba_imagens()
if aba_renomear_ui.open:
    with aba_renomear_ui:
        aba_renomear_imagens()
if aba_videos_ui.open:
    with aba_videos_ui:
        aba_videos()
if aba_quadros_ui.open:
    with aba_quadros_ui:
        aba_quadros()

st.sidebar.divider()
st.sidebar.caption("Foco em qualidade e processamento local à sessão do aplicativo.")
exibir_assinatura()
