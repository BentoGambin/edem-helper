# Edem Helper

Ferramentas para auxiliar no uso do EDEM.

## Requisitos

- Os scripts `.pyw` precisam do [Python 3](https://www.python.org/downloads/) para Windows (o instalador oficial já inclui o tkinter). Basta dar dois cliques no arquivo.
- O `Duplicar Análise do EDEM.pyw`, o `Escala de Velocidade do EDEM.pyw`, o `Prévia HTML do EDEM.pyw`, e o `Limpar Resultados do EDEM.pyw` quando mantém frames dos resultados, precisam também do `h5py` (o `numpy` é instalado junto); o `Prévia HTML do EDEM.pyw` precisa ainda do `Pillow`:

  ```
  pip install h5py pillow
  ```

- A calculadora `Edem Helper.html` não precisa de nada além do navegador.

## Criar Atalhos.pyw

Cria atalhos no Menu Iniciar do Windows (pasta "Edem Helper"), cada um com o seu ícone, para todas as ferramentas acima, incluindo a calculadora. Não precisa de permissão de administrador. Se a pasta do Edem Helper for movida, basta executá-lo novamente. Os ícones ficam em `%LOCALAPPDATA%\Edem Helper`.

## Edem Helper.html

Calculadora para auxiliar na configuração de cinemáticas no EDEM (MCU, MRU, MRUV, MCUV): converte ângulo/distância e intervalo de tempo em velocidades (RPM, rad/s, m/s) e acelerações. Também calcula o RPM de um tambor para acompanhar a velocidade da correia (m/s) dado o diâmetro externo. Para elevadores de canecas, calcula o tempo para percorrer o trecho reto da correia (mm) a uma dada velocidade (m/s). Cada resultado tem um ícone para copiar o valor. Basta abrir `Edem Helper.html` no navegador.

## Duplicar Análise do EDEM.pyw

Cria uma cópia de uma análise (`.dem`) com novo nome e pasta de destino (por padrão, a mesma da análise original). Sempre copia os arquivos de entrada (`.dem`, `.dfg`, `.efd`, `.ess`, `.ptf`) e o `0.h5`. Opcionalmente:

- **Substituir materiais**: troca cada material de partícula (bulk) por outro da biblioteca de materiais do EDEM (`Documentos\Altair\EDEM\materialsDB.h5`), levando junto a partícula, a distribuição de tamanho e as interações com os demais materiais; as fábricas passam a criar a nova partícula. Os materiais dos equipamentos são mantidos. Todas as interações necessárias precisam existir na biblioteca.
- **Copiar resultados** de um intervalo de tempo (ex.: 1 a 5 s), escolhendo início e fim entre os tempos dos frames existentes; com início e fim iguais, copia só esse frame. A opção "pulando N frames" (padrão 0) copia um frame a cada N + 1, sempre mantendo o primeiro e o último do intervalo. A opção "mantendo todos os full saves" também copia todos os frames do intervalo salvos com dados completos (full save), mesmo os que seriam pulados. O formulário mostra o passo de tempo entre frames e a prévia dos tempos que serão copiados. Os frames são renumerados na nova análise. Fica desabilitado ao substituir materiais, pois os frames contêm as partículas do material original.

Requer o `h5py` (ver [Requisitos](#requisitos)).

## Limpar Resultados do EDEM.pyw

Apaga os resultados de todos os projetos (`.dem`) da pasta selecionada e subpastas, mantendo apenas o `0.h5` e, opcionalmente, os últimos N frames em cada pasta `<projeto>_data` (renumerados como 1 a N). Pede confirmação antes de apagar; os arquivos não vão para a lixeira.

## Escala de Velocidade do EDEM.pyw

Aplica um modelo de escala de cores da velocidade das partículas (Velocity, no EDEM Analyst) a um projeto `.dem`: escolha o projeto (**Procurar...**, ou **Projeto aberto no EDEM** para listar os projetos abertos no EDEM, com os projetos abertos no simulador marcados `(RODANDO)`, em cinza e não selecionáveis), o modelo na lista (com pré-visualização da escala) e clique em **Aplicar**. As cores são gravadas no `.dfg` do projeto, que é copiado antes para `.dfg.bak`. Se o projeto ainda não tiver uma escala de Velocity, ela é criada no elemento All Particles. Se ele estiver aberto no EDEM Analyst, a escala é recarregada lá automaticamente (File > Import Config e depois **Apply All** no painel de partículas, acionados pela ferramenta), sem janela de confirmação; em outro caso, feche e abra o projeto de novo.

A legenda é sempre ativada ("Show Legend") com 2 casas decimais, ponto flutuante decimal, alinhamento vertical, largura 0,03 e altura 0,5, na posição escolhida (Top Left, Top Right ou Bottom Left).

Com a opção **Adicionar texto** marcada (o texto aparece na janela como pré-visualização), se o projeto não tem nenhum texto na vista do Analyst, adiciona no canto superior esquerdo o texto `<material> - <vazão> T/h - <nome do projeto sem material e vazão>` (ex.: `Açúcar D10 - 1000 T/h - COM REDUCAO`). Material e vazão vêm do `0.h5`: a vazão é a soma das fábricas ativas de geração por massa. Textos já existentes não são alterados.

**Salvar legenda aberta como modelo** (ativo quando o projeto foi escolhido em **Projeto aberto no EDEM**): lê a legenda de Velocity atual do EDEM Analyst (File > Export Config, acionado pela ferramenta, então vale também o que ainda não foi salvo) e a adiciona à lista de modelos, pedindo um nome, e seleciona também a posição da legenda se ela for uma das posições da lista. Se as cores já existirem em algum modelo, avisa e não adiciona. Há suporte a legendas de 5 ou 7 cores. Os modelos novos ficam em `%LOCALAPPDATA%\Edem Helper\velocity_templates.json`.

Opção (ligada por padrão): define o máximo da escala como a velocidade máxima do modelo arredondada para inteiro, limitada a 10 m/s (mínimo 0), lida de todos os frames `<projeto>_data`. Partículas soltas (como as que caem por frestas da geometria) não definem a escala: se a máxima passar em 2 m/s ou mais da velocidade abaixo da qual estão 99,5% das partículas em cada frame, vale esta mais 0,5 m/s. Desligada, só as cores são trocadas.

Requer o `h5py` (ver [Requisitos](#requisitos)).

## Prévia HTML do EDEM.pyw

Exporta os frames dos resultados de um projeto como uma página HTML 3D animada, que abre em qualquer navegador sem o EDEM. Escolha o `.dem` e onde salvar; a página é aberta ao terminar. A janela de seleção abre na pasta do último `.dem` usado.

Escolhendo nela uma **prévia `.html`** já exportada, a página é refeita com a interface atual, mantendo os frames, a tabela de materiais e as notas salvas, sem precisar do projeto. O que é decidido na exportação (quais partículas são gravadas) não muda. Vale para prévias criadas com a janela de configurações; mais antigas precisam ser exportadas de novo.

Escolhido o projeto, uma janela pede a **resolução da posição**, os **bits para velocidade** (4, 6, 8, 12 ou 16 por componente), a velocidade máxima registrada (reduzida sozinha à maior velocidade dos frames escolhidos, o que afina o passo sem custo de bits; se ela passar em 2 m/s ou mais da velocidade abaixo da qual estão 99,5% das partículas, vale esta mais 0,5 m/s, e as partículas mais rápidas que a máxima registrada, como as que caem por frestas, não são gravadas nem desenhadas; a que em algum frame dos resultados passa do dobro dessa máxima ("explodiu", por exemplo presa na geometria) é apagada do primeiro frame em que passa da máxima em diante, desde que tenha andado menos de 20 diâmetros entre os dois últimos frames em que existe (presa, e não voando para longe)), o intervalo entre quadros completos, se grava também as partículas enterradas (desligado por padrão; para cortes, arquivo maior) e quais frames exportar (primeiro, último, 1 a cada N), e mostra o tamanho estimado do arquivo, calculado em segundo plano a partir de alguns frames (nos testes, até 10% abaixo do real). Ao lado, um gráfico de Pareto das velocidades de todos os frames escolhidos mostra a porcentagem de partículas por faixa de velocidade (escala logarítmica, para as poucas que "explodem" aparecerem), a porcentagem acumulada e o limite registrado; passe o mouse para ver quantas estão acima de cada velocidade. **Exportar** pede onde salvar.

Mostra as partículas coloridas pela velocidade (máximo da escala igual à maior velocidade de todos os frames arredondada, limitada à velocidade máxima registrada; clique no número do topo da legenda para mudar o máximo, até esse limite) e os equipamentos semitransparentes, que acompanham o movimento registrado nos resultados (correias não se deslocam, pois o EDEM não move a malha delas). A barra inferior reproduz o movimento (**Reproduzir**, controle de tempo e velocidade de 0,1× a 1×); a página abre no último frame e os frames sem partículas são omitidos. Ao abrir, os demais frames são preparados em segundo plano, sem travar a animação; o painel superior direito mostra o progresso. O botão direito num ponto da barra define o início da reprodução (marcado na barra), de onde ela também recomeça ao chegar ao fim; **Redefinir início** volta ao primeiro frame. Entre os frames salvos, as partículas seguem uma curva (cúbica) definida pela posição e velocidade nos dois frames (até 60 atualizações por segundo, ajustável no fim do painel superior direito), identificadas pelo ID do EDEM (quem se move até 3 diâmetros entre os dois frames segue em linha reta; o número é ajustável em **Movimento reto até**, no painel superior direito); partículas criadas entre os dois frames têm a posição inicial estimada pela velocidade; o equipamento móvel gira e desliza continuamente de um frame ao outro (um giro de mais de 180° entre frames salvos aparece como o giro menor no sentido contrário). Arrastar gira, botão direito (ou Shift) move, a roda aproxima; o ViewCube no canto escolhe as vistas. **Materiais dos equipamentos** ajusta a cor e a opacidade das malhas de cada material, e **Material das partículas** mostra diâmetro, densidade, Poisson, módulo de cisalhamento, contatos (restituição e atritos), massa no frame e vazão das fábricas. Os sensores de vazão mássica cilíndricos criados no EDEM Analyst (lidos do `.ess` do projeto; salve o projeto antes) são numerados em ordem de nome (o número aparece na vista, ligado a cada sensor) e podem ser vistos como **Volume** ou **Malha** (com opacidade ajustável), ou ocultados, com a vazão em t/h do frame e um gráfico no tempo: soma, sobre as partículas dentro do sensor, de massa × velocidade ao longo do eixo do cilindro, dividida pelo comprimento (valor instantâneo de cada frame salvo; não conferido com o do EDEM). Aceita SpaceMouse 3Dconnexion. A página também abre dentro do Teams, onde as notas não podem ser salvas. Um clique com o botão direito num equipamento abre **Adicionar nota** (Ctrl+Enter confirma; clique na nota para editar; texto vazio apaga). O botão direito no modelo ou no fundo tem **Criar Plano de Seção**: escolha no ponto clicado a seta dupla vertical ou horizontal (a direção, na tela, da normal do plano) e arraste o plano pela alça azul ou pelas bordas. O plano corta os equipamentos e oculta as partículas de um dos lados; o painel superior direito lista os planos (até 16), com **Deletar** e **Inverter** (troca o lado visível). Os planos não são salvos na página. Por padrão as partículas enterradas não são gravadas e um corte através do material mostra o interior vazio; para vê-lo, marque **Gravar partículas enterradas** ao exportar. **Esconder notas** / **Mostrar notas** oculta e reexibe as notas. **Salvar notas** (só aparece se houver notas ou alterações não salvas) sobrescreve a própria página: na primeira vez, selecione o mesmo arquivo (o navegador não deixa uma página gravar em disco sem isso); depois ele é lembrado, e o navegador pode apenas pedir permissão. Só no Chrome ou no Edge.

O arquivo cresce com o número de frames (41 frames com até 900 mil partículas ≈ 96 MB na resolução padrão, exportados em cerca de 20 s, processando vários frames em paralelo). Posições e velocidades (X, Y, Z) são gravadas como imagens WebP sem perdas: por padrão, a posição em passos de um quarto do raio da menor partícula e a velocidade com 8 bits entre zero e essa velocidade (no máximo 15 m/s; passo de cerca de 0,07 m/s para 9,5 m/s). Só um frame a cada 10 grava as posições inteiras; nos demais vai a diferença para a posição prevista pelo frame anterior (por isso saltar na barra de tempo pode reconstruir até 9 frames). Os valores iniciais da janela e outras opções (cores iniciais, atualizações por segundo, frames em paralelo) ficam no bloco **Settings** no início do script.

Cada partícula é desenhada como uma única esfera (partículas com várias esferas aparecem simplificadas). Partículas enterradas, invisíveis por fora, não são gravadas (a não ser com a opção para cortes), e durante o movimento são desenhados quadrados e só metade das partículas, para a página responder mais rápido. Cada partícula mantém o mesmo lugar na imagem de um frame para o outro, por isso o movimento não é gravado; o navegador precisa ter `DecompressionStream` e WebP (Edge, Chrome ou Firefox atuais). Num computador com duas placas de vídeo, se o navegador padrão não estiver em **Alto desempenho**, a ferramenta pergunta se deve configurar (o mesmo que Configurações > Sistema > Tela > Elementos gráficos).

Requer o `h5py` e o `Pillow` (ver [Requisitos](#requisitos)).
