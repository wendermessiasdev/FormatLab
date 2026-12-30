# FormatLab

Versão 2.8.0

## Compressão de vídeo

Na aba **Vídeos**, selecione **Comprimir vídeo**. Escolha MP4 com H.264 ou H.265, ou WebM com VP9. Os níveis Alta, Equilibrada e Compacta ajustam a taxa de vídeo. A resolução máxima pode ser Original, 1080p, 720p ou 480p, sem ampliar vídeos menores.

O tamanho mostrado antes da compressão é uma estimativa baseada na taxa de bits. O resultado pode variar conforme o conteúdo e o áudio. H.265 e VP9 podem levar mais tempo e ter compatibilidade diferente entre dispositivos. Lotes são entregues em ZIP protegido por senha.

O FFmpeg é fornecido pelo pacote `imageio-ffmpeg`. Para testar a compressão, execute `python -m unittest -v test_compressao_video`.

Aplicativo Streamlit para conversão de imagens, criação de PDF, conversão de vídeos para MP4 e extração de quadros de GIFs e vídeos.

## Recursos

- Identifica o formato real de cada imagem enviada e permite escolher JPG/JPEG, PNG, WebP, BMP, TIFF ou PDF como saída.
- Converte PNG, JPG/JPEG, WebP, BMP, TIFF e GIF; arquivos que já estão no formato de destino são preservados sem recompressão.
- Em lotes, entrega um ZIP protegido por senha com todos os arquivos no formato escolhido.
- O botão **Limpar lote** remove os uploads e o resultado da sessão para receber um novo lote. Está disponível em imagens, renomeação, conversão e compressão de vídeos e extração de quadros de GIFs e vídeos. Arquivos já baixados no dispositivo permanecem intactos. GIF é aceito como entrada e não é oferecido como saída na conversão de imagens.
- Na conversão de imagens, a quantidade do lote permanece visível. Abra **Nomes e formatos das imagens** para consultar a lista; ela fica recolhida durante o processamento se estiver fechada.
- Reúne várias imagens em um PDF, corrigindo a orientação indicada pelos metadados EXIF.
- Renomeia várias imagens no próprio navegador, mostra a prévia dos nomes com sequência fixa de três dígitos e preserva a extensão original; os arquivos não são enviados ao Streamlit e o lote é baixado em ZIP AES-256 protegido por senha.
- Cria ZIPs AES criptografados para lotes de conversão de imagens, vídeos ou quadros processados no servidor. A senha é necessária para esses lotes.
- Converte vídeos para MP4 com vídeo H.264 e áudio AAC.
- Extrai quadros de GIFs por intervalo de quadros e de vídeos por intervalo de segundos. Também permite escolher um quadro ou instante específico.
- Salva quadros em PNG sem perdas adicionais ou JPG com qualidade 100 e sem subamostragem de cor. A nitidez leve é opcional e não recupera detalhes ausentes no vídeo original. PNGs podem ocupar mais espaço.
- A aba de renomeação usa `web/vendor/zip.min.js` (zip.js 2.8.15) localmente no navegador. As outras ferramentas recebem seus arquivos na memória da sessão do Streamlit; vídeos também são escritos temporariamente no diretório temporário do sistema durante a conversão. Os arquivos temporários de vídeo são removidos ao final do processamento normal.

## Requisitos

- Python 3.10 ou superior
- FFmpeg instalado e disponível no sistema

No Windows, instale o FFmpeg e inclua `ffmpeg` no `PATH`. Em ambientes Linux compatíveis com o arquivo `packages.txt`, a dependência de sistema está listada ali.

## Instalação e execução

Na pasta do projeto, crie e ative um ambiente virtual e execute:

```bash
python -m pip install -r requirements.txt
python -m streamlit run FormatLab.py
```

No Streamlit Community Cloud, selecione `FormatLab.py` como arquivo principal na implantação.

O limite padrão do Streamlit é de 200 MB por arquivo. Para alterá-lo, ajuste `server.maxUploadSize` em `.streamlit/config.toml`; o limite efetivo também depende da memória e das restrições do serviço onde o app estiver hospedado.

## Observações de qualidade

- Na aba Imagens, escolha o perfil Rápido, Equilibrado (padrão) ou Máxima qualidade. Rápido e Equilibrado usam JPEG e WebP com perdas. Máxima qualidade usa JPEG 100 com 4:4:4 e WebP sem perdas. PNG permanece sem perdas em todos os perfis.
- Para saída WebP, **Aplicar nitidez leve ao WebP** realça bordas na resolução original. A opção recodifica WebPs existentes e pode aumentar o tempo de processamento.
- Ao converter uma imagem com transparência para JPG ou BMP, o fundo transparente vira branco.
- GIFs animados e imagens com várias páginas são reduzidos ao primeiro quadro/página ao converter para outro formato ou para PDF; manter o mesmo formato preserva o arquivo original.
- A orientação EXIF é aplicada quando uma imagem é convertida ou inserida no PDF. Arquivos JPEG que já são válidos são preservados como estão.
- HEIC não é oferecido porque não há decodificador HEIC configurado neste projeto.
- Vídeos podem precisar de bastante memória, espaço temporário e tempo de processamento. Arquivos muito grandes podem exceder os recursos do ambiente.

Assinatura visual usada no rodapé da área principal: `assinatura padrao/assinatura-messias-dev.svg` (sem painel de fundo).

## Tempo de conversão

A prévia lê os cabeçalhos das imagens. A conversão de lotes usa até quatro tarefas simultâneas, conforme os núcleos disponíveis. O ZIP mantém a proteção AES e evita recomprimir formatos já compactados.

Para lotes acima de 10 imagens, a interface avisa sobre a estimativa. Durante a conversão, a barra calcula o tempo restante a partir das imagens concluídas. A estimativa varia com a resolução, o formato, o perfil e os recursos do servidor. O tempo de upload é separado e depende da conexão. Não há prazo fixo ou cancelamento automático.

O projeto continua em Python com Streamlit. O Pillow utiliza bibliotecas nativas para os principais codecs. Trocar a linguagem da interface, por si só, não elimina o custo de codificação. Para uso com muitos arquivos simultâneos, meça primeiro o servidor e considere uma fila de trabalhos com limites de memória.

Para verificar a conversão e medir um lote sintético localmente, execute `python -m unittest -v test_conversao_imagens` e `python benchmark_imagens.py`. O benchmark compara WebP sem perdas sequencial com WebP equilibrado e ZIP AES. Os resultados têm qualidade de saída diferente e não substituem uma medição com suas fotos.
