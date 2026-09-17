# Fonte dos dados reais PEMFC

Arquivo gerado:

- `curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv`

Origem:

- Schneider, P. et al. "In-Situ Characterization of Cathode Catalyst Degradation in PEM Fuel Cells", Scientific Data, 2024.
- Artigo: https://doi.org/10.1038/s41597-024-03662-w
- Dataset Figshare: https://doi.org/10.6084/m9.figshare.25450177.v1
- Licenca: CC BY 4.0

Dados usados:

- Arquivo baixado: `Cell_11.zip`
- Caminho interno: `03-IV-curve_RH100/0cycles/IV_data.csv`
- Condicoes reportadas pelo artigo: H2/ar, 80 C, 2 bara, 100% RH.
- Celula experimental: area ativa de 12 cm2.
- Total extraido: 22 pontos, incluindo OCV em 0 A/cm2.

Observacao:

- `U.C[V]` foi tratado como `voltage_cell_v`.
- `I.C[A/cm2]` foi tratado como `current_density_a_cm2`.
- Os pontos foram reordenados em densidade de corrente crescente.
