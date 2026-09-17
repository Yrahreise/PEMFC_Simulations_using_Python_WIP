# Resumo de validacao PEMFC

- Arquivo de dados: `dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv`
- Celulas do modelo: 41
- Area ativa do modelo: 200.000 cm2
- Nota: se o CSV informa current_density_a_cm2, a area ativa nao e usada na conversao dos pontos experimentais.
- Pontos comparados: 22
- MAE: 0.032854 V/celula
- RMSE: 0.041744 V/celula
- MAPE: 7.677 %
- Erro percentual maximo: 45.827 %
- Bias: 0.000397 V/celula
- R2: 0.968985

- Grafico: `resultados_validacao\curva_experimental_pemfc_real_schneider_cell11_rh100_80c_calibrado_curva_validacao.png`
- Tabela ponto a ponto: `resultados_validacao\curva_experimental_pemfc_real_schneider_cell11_rh100_80c_calibrado_comparacao.csv`

Interpretacao curta:
- MAPE abaixo de 5% costuma ser bom para curva V-I preliminar.
- Entre 5% e 10% pode ser aceitavel, mas pede discussao.
- Acima de 10% indica necessidade de recalibrar parametros.