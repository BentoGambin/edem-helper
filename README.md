# Edem Helper

Ferramentas para auxiliar no uso do EDEM.

## Requisitos

- Os scripts `.pyw` precisam do [Python 3](https://www.python.org/downloads/) para Windows (o instalador oficial já inclui o tkinter). Basta dar dois cliques no arquivo.
- O `Nova Analise do EDEM.pyw`, e o `Copiar`/`Limpar` quando mantêm frames dos resultados, precisam também do `h5py` (o `numpy` é instalado junto):

  ```
  pip install h5py
  ```

- A calculadora `Edem Helper.html` não precisa de nada além do navegador.

## Edem Helper.html

Calculadora para auxiliar na configuração de cinemáticas no EDEM (MCU, MRU, MRUV, MCUV): converte ângulo/distância e intervalo de tempo em velocidades (RPM, rad/s, m/s) e acelerações. Basta abrir `Edem Helper.html` no navegador.

## Copiar Projetos do EDEM.pyw

Copia todos os projetos (`.dem`) de uma pasta e subpastas para outra pasta, mantendo a estrutura, levando apenas os arquivos de entrada (`.dem`, `.dfg`, `.efd`, `.ess`, `.ptf`), o `0.h5` inicial e, opcionalmente, os últimos N frames dos resultados (renumerados como 1 a N na cópia).

## Nova Analise do EDEM.pyw

Cria uma nova análise a partir de um `.dem` existente, com novo nome e pasta de destino (por padrão, a mesma da análise original). Sempre copia os arquivos de entrada e o `0.h5`. Opcionalmente:

- **Substituir materiais**: troca cada material de partícula (bulk) por outro da biblioteca de materiais do EDEM (`Documentos\Altair\EDEM\materialsDB.h5`), levando junto a partícula, a distribuição de tamanho e as interações com os demais materiais; as fábricas passam a criar a nova partícula. Os materiais dos equipamentos são mantidos. Todas as interações necessárias precisam existir na biblioteca.
- **Copiar resultados** de um intervalo de tempo (ex.: 1 a 5 s). Os frames são renumerados na nova análise. Fica desabilitado ao substituir materiais, pois os frames contêm as partículas do material original.

Requer o `h5py` (ver [Requisitos](#requisitos)).

## Limpar Resultados do EDEM.pyw

Apaga os resultados de todos os projetos (`.dem`) da pasta selecionada e subpastas, mantendo apenas o `0.h5` e, opcionalmente, os últimos N frames em cada pasta `<projeto>_data` (renumerados como 1 a N). Pede confirmação antes de apagar; os arquivos não vão para a lixeira.
