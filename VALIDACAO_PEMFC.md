# Validacao da simulacao PEMFC 1 kW

Objetivo: comparar o modelo com uma curva de fabricante ou experimental.

## Formato recomendado do CSV

Use `dados/curva_experimental_pemfc_1kw_template.csv` como base.

Colunas aceitas:

- `current_density_a_cm2`: densidade de corrente em A/cm2
- `voltage_cell_v`: tensao medida por celula em V
- `temperature_c`: temperatura da medicao em graus Celsius
- `source`: fabricante, artigo, ensaio ou pagina da tabela

Tambem e aceito usar dados de stack:

- `current_a`
- `voltage_stack_v`
- `n_cells`
- `temperature_c`

Nesse caso, o codigo converte automaticamente para V/celula.

## Como rodar

```powershell
python pemfc_simulator_1kw.py --validate dados/curva_experimental_pemfc_1kw_template.csv --target-voltage 24
```

Para calibrar os parametros do modelo contra a curva:

```powershell
python pemfc_simulator_1kw.py --calibrate dados/curva_experimental_pemfc_1kw_template.csv --target-voltage 24
```

Com dados reais ja incluidos:

```powershell
python pemfc_simulator_1kw.py --validate dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv --target-voltage 24
```

```powershell
python pemfc_simulator_1kw.py --calibrate dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv --target-voltage 24
```

Para gerar a curva de polarizacao em PNG:

```powershell
python pemfc_simulator_1kw.py --polarization --target-voltage 24 --polarization-temp-c 80
```

Na interface grafica, use o botao `CURVA POLARIZACAO`.
Se o CSV real estiver presente, a curva usa o OCV medido como ancora.

Saidas geradas em `resultados_validacao/`:

- tabela ponto a ponto com erro absoluto e percentual
- grafico modelo versus dados reais
- resumo em Markdown com MAE, RMSE, MAPE, bias e R2
- relatorio de calibracao com erro antes/depois
- CSV com parametros calibrados

## Criterio inicial

- MAPE abaixo de 5%: bom ajuste preliminar
- MAPE entre 5% e 10%: aceitavel com discussao
- MAPE acima de 10%: recalibrar parametros do modelo

Nao use o CSV de exemplo no artigo. Ele existe apenas para testar o fluxo.
