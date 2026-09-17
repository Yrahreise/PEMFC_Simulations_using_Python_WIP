# Calibracao PEMFC

- Arquivo de dados: `dados/curva_experimental_pemfc_1kw_template.csv`

## Erro antes da calibracao
- MAE: 0.087136 V/celula
- RMSE: 0.100783 V/celula
- MAPE: 12.560 %
- R2: -1.792896

## Erro depois da calibracao
- MAE: 0.005462 V/celula
- RMSE: 0.006046 V/celula
- MAPE: 0.750 %
- R2: 0.989949

## Parametros calibrados
- i0: 2.4144182e-06
- r_contact: 0.1409375
- b_conc: 0.04
- i_limit: 2.51875
- sigma_ref: 0.05

- Resumo da curva calibrada: `resultados_validacao\curva_experimental_pemfc_1kw_template_calibrado_resumo_validacao.md`