# Resumo de validacao PEMFC

- Arquivo de dados: `dados/curva_experimental_pemfc_1kw_template.csv`
- Celulas do modelo: 41
- Area ativa usada: 200.000 cm2
- Pontos comparados: 6
- MAE: 0.087136 V/celula
- RMSE: 0.100783 V/celula
- MAPE: 12.560 %
- Erro percentual maximo: 26.764 %
- Bias: -0.050425 V/celula
- R2: -1.792896

- Grafico: `resultados_validacao\curva_experimental_pemfc_1kw_template_curva_validacao.png`
- Tabela ponto a ponto: `resultados_validacao\curva_experimental_pemfc_1kw_template_comparacao.csv`

Interpretacao curta:
- MAPE abaixo de 5% costuma ser bom para curva V-I preliminar.
- Entre 5% e 10% pode ser aceitavel, mas pede discussao.
- Acima de 10% indica necessidade de recalibrar parametros.