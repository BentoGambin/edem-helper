# Edem Helper

Ferramentas para auxiliar no uso do EDEM.

## Edem Helper.html

Calculadora para auxiliar na configuração de cinemáticas no EDEM (MCU, MRU, MRUV, MCUV): converte ângulo/distância e intervalo de tempo em velocidades (RPM, rad/s, m/s) e acelerações. Basta abrir `Edem Helper.html` no navegador.

## Copiar Projetos do EDEM.pyw

Copia todos os projetos (`.dem`) de uma pasta e subpastas para outra pasta, mantendo a estrutura, levando apenas os arquivos de entrada (`.dem`, `.dfg`, `.efd`, `.ess`, `.ptf`), o `0.h5` inicial e, opcionalmente, os últimos N frames dos resultados.

## Limpar Resultados do EDEM.pyw

Apaga os resultados de todos os projetos (`.dem`) da pasta selecionada e subpastas, mantendo apenas o `0.h5` e, opcionalmente, os últimos N frames em cada pasta `<projeto>_data`. Pede confirmação antes de apagar; os arquivos não vão para a lixeira.
