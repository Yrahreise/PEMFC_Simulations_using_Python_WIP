# Resumo de validacao PEMFC

- Arquivo de dados: `dados/curva_experimental_pemfc_1kw_template.csv`
- Celulas do modelo: 41
- Area ativa usada: 200.000 cm2
- Pontos comparados: 6
- MAE: 0.005462 V/celula
- RMSE: 0.006046 V/celula
- MAPE: 0.750 %
- Erro percentual maximo: 1.216 %
- Bias: 0.000691 V/celula
- R2: 0.989949

- Grafico: `resultados_validacao\curva_experimental_pemfc_1kw_template_calibrado_curva_validacao.png`
- Tabela ponto a ponto: `resultados_validacao\curva_experimental_pemfc_1kw_template_calibrado_comparacao.csv`

Interpretacao curta:
- MAPE abaixo de 5% costuma ser bom para curva V-I preliminar.
- Entre 5% e 10% pode ser aceitavel, mas pede discussao.
- Acima de 10% indica necessidade de recalibrar parametros.