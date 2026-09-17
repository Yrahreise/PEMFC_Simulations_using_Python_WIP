# Calibracao PEMFC

- Arquivo de dados: `dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv`

## Erro antes da calibracao
- MAE: 0.329880 V/celula
- RMSE: 0.395090 V/celula
- MAPE: 63.011 %
- R2: -1.778320

## Erro depois da calibracao
- MAE: 0.032854 V/celula
- RMSE: 0.041744 V/celula
- MAPE: 7.677 %
- R2: 0.968985

## Parametros calibrados
- i0: 8.0584219e-05
- r_contact: 0.1096875
- b_conc: 0.005
- i_limit: 4.1029199
- sigma_ref: 0.3
- e_offset: 0.2065625
- r_electronic: 0
- r_gdl: 0
- alpha: 1.2

- Resumo da curva calibrada: `resultados_validacao\curva_experimental_pemfc_real_schneider_cell11_rh100_80c_calibrado_resumo_validacao.md`