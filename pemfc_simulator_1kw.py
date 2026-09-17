"""
=============================================================================
SIMULADOR DE PEMFC (Proton Exchange Membrane Fuel Cell) - Baixa Temperatura
Potência: 1 kW | Tensão de saída: 24V a 48V (regulada por conversor DC-DC)
Autor: GitHub Copilot + Claude Opus 4.6
=============================================================================

Modelo baseado nas equações eletroquímicas clássicas:
  V_cell = E_Nernst - η_act - η_ohm - η_conc

Conversor DC-DC: Buck Intercalado Multifase (3 fases) com GaN MOSFETs e ZVS
  Topologia: 3-Phase Interleaved Synchronous Buck com soft switching
  Componentes: GaN HEMT (EPC2302 / GS66508T), indutores acoplados,
               capacitores cerâmicos de baixo ESR
  Vantagens vs Buck convencional:
    - Cancelamento de ripple por intercalação (até 100% em D=1/N)
    - Redução de ~60% no ripple de corrente na FC (longevidade da MEA)
    - Eficiência >98% com GaN (vs ~95% com Si)
    - ZVS elimina perdas de chaveamento no turn-on

Referências:
  - Larminie & Dicks, "Fuel Cell Systems Explained", Wiley
  - Barbir, "PEM Fuel Cells: Theory and Practice", Elsevier
  - O'Hayre et al., "Fuel Cell Fundamentals", Wiley
  - Erickson & Maksimovic, "Fundamentals of Power Electronics", Springer
  - Savio et al., "Digital Control of Multilevel Interleaved GaN Converter
    for Fuel Cell Traction Applications", IEEE ECCE 2024
  - Wang et al., "Variables decoupling and multi-objective optimization of
    all-SiC interleaved boost converters for fuel cell EVs", J. Power
    Electronics, Springer, 2025
  - Kaur et al., "Efficiency enhancement in a switched capacitor cell
    interleaved buck converter using GaN-FETs", IJPEDS, 2024
  - Giuffrida et al., "Design of a 75kW Three-Level DC/DC GaN Converter
    for Automotive Fuel-cell Application", IEEE ECCE 2024
  - Sharara & Ismail, "High-Efficiency GaN-Based Synchronous Buck Converters
    for 48V to 1V Direct Conversion", IEEE MWSCAS, 2024
=============================================================================
"""

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import unicodedata
import numpy as np
import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.backends._backend_tk import NavigationToolbar2Tk
from matplotlib.figure import Figure


# =============================================================================
# CONSTANTES FÍSICAS
# =============================================================================
F = 96485.0       # Constante de Faraday (C/mol)
R_GAS = 8.314     # Constante universal dos gases (J/(mol·K))
M_H2 = 2.016e-3   # Massa molar do H2 (kg/mol)

# =============================================================================
# PARÂMETROS DA CÉLULA UNITÁRIA (Single Cell)
# =============================================================================
# Referências: Dados experimentais típicos de MEAs comerciais (Gore, 3M,
# Chemours Nafion) publicados entre 2023-2025. V_cell ≈ 0.65V sob carga.
CELL_AREA = 200.0              # Área ativa da célula (cm²)
MEMBRANE_THICKNESS = 0.0178    # Espessura da membrana Nafion 117 (cm)
ALPHA = 0.45                   # Coeficiente de transferência de carga (ORR)
                               # 0.3-0.5 típico para reação de redução do O₂
N_ELECTRONS = 2                # Elétrons por reação
I0 = 1e-4                      # Densidade de corrente de troca (A/cm²)
I_LIMIT = 1.8                  # Densidade de corrente limite (A/cm²)
B_CONC = 0.045                 # Parâmetro empírico de concentração (V)
                               # Aumentado para refletir perdas de transporte
STOICH_H2 = 1.5                # Estequiometria do hidrogênio (excesso)

# Resistências adicionais (Ω·cm²) - Críticas para modelo realista!
# Ref: S. Shimpalee et al., Electrochimica Acta (2023-2024)
# Ref: Springer et al., J. Electrochem. Soc. (modelo de membrana)
# Validação: V_cell ≈ 0.65V a ~0.2 A/cm² (dado experimental típico)
R_CONTACT = 1.18               # Resistência de contato GDL/bipolar plate (Ω·cm²)
                               # Inclui: interface MEA-GDL + interface GDL-placa
                               # Valor típico medido por EIS: 0.5 - 1.5 Ω·cm²
R_ELECTRONIC = 0.05            # Resistência eletrônica das placas bipolares (Ω·cm²)
R_GDL = 0.08                   # Resistência da camada difusora de gás (Ω·cm²)
# ASR total típico de uma célula PEMFC real: 0.8 - 1.5 Ω·cm²
# Com estes valores: ASR ≈ 1.0 + 0.05 + 0.08 + ~0.16 (membrana) ≈ 1.29 Ω·cm²

# Pressões parciais (atm)
P_H2 = 1.5
P_O2 = 0.21  # ar atmosférico
P_H2O = 1.0

# =============================================================================
# PARÂMETROS TÉRMICOS
# =============================================================================
CELL_HEAT_CAPACITY = 500.0   # Capacidade térmica do stack (J/K)
H_CONV = 15.0                # Coeficiente de convecção (W/(m²·K))
A_SURF = 0.15                # Área superficial do stack para resfriamento (m²)
T_AMBIENT = 298.15           # Temperatura ambiente (K) = 25°C
T_COOLANT = 303.15           # Temperatura do líquido de resfriamento (K) = 30°C
COOLING_COEFF = 5.0          # Coeficiente de resfriamento ativo (W/K)

# =============================================================================
# PARÂMETROS DAS VENTOINHAS DE RESFRIAMENTO
# =============================================================================
N_FANS = 2                   # Número de ventoinhas
FAN_RPM_MIN = 0.0            # RPM mínimo (desligada)
FAN_RPM_MAX = 5000.0         # RPM máximo
FAN_COOL_COEFF = 0.012       # Coeficiente de resfriamento por RPM por ventoinha (W/(K·RPM))
FAN_POWER_MAX = 15.0         # Potência elétrica máx. por ventoinha (W) a RPM_MAX
T_TARGET = 348.15            # Temperatura alvo do stack (K) = 75°C (centro da faixa 70-80°C)
T_BAND_LOW = 343.15          # Limite inferior da faixa (K) = 70°C
T_BAND_HIGH = 353.15         # Limite superior da faixa (K) = 80°C

# Ganhos do controlador PID das ventoinhas
KP_FAN = 600.0               # Ganho proporcional (RPM/K)
KI_FAN = 15.0                # Ganho integral (RPM/(K·s))
KD_FAN = 50.0                # Ganho derivativo (RPM·s/K)

# =============================================================================
# PARÂMETROS DO CONVERSOR DC-DC BUCK INTERCALADO 3-FASES COM GaN MOSFETs
# =============================================================================
# Topologia: 3-Phase Interleaved Synchronous Buck com ZVS Soft Switching
# Baseado em: Savio et al. (IEEE ECCE 2024), Wang et al. (Springer 2025),
#             Kaur et al. (IJPEDS 2024), Sharara & Ismail (IEEE MWSCAS 2024)
#
# Dispositivos: GaN HEMT (e.g., EPC2302 / GS66508T classe 100V)
#   - R_DS(on) típico: 1.0 - 3.5 mΩ (vs 8 mΩ Si MOSFET)
#   - Q_G total: 3 - 12 nC (vs 40 nC Si MOSFET)
#   - t_rise / t_fall: 2-5 ns (vs 15-25 ns Si MOSFET)
#   - Sem diodo body reverso lento → dead-time mínimo (5-10 ns)
#   - Capacitância de saída C_oss muito baixa → ZVS mais fácil
#
# Vantagens da intercalação (N = 3 fases):
#   - Ripple de corrente na entrada: ΔI_total = ΔI_fase × F_cancel(D, N)
#     onde F_cancel → 0 quando D = k/N (k inteiro)
#   - Ripple de saída reduzido por fator N²
#   - Corrente por fase = I_total / N → MOSFETs menores
#   - Resposta transitória mais rápida (N × f_sw efetivo)
#   - Redundância: se 1 fase falha, opera com N-1
#
ILB_N_PHASES = 3                 # Número de fases intercaladas
ILB_F_SW = 500e3                 # Frequência de chaveamento por fase (Hz) = 500 kHz
                                 # GaN permite f_sw > 1 MHz; 500 kHz é conservador
ILB_L_PHASE = 4.7e-6            # Indutância por fase (H) = 4.7 µH
                                 # Menor que Buck conv. (22µH) pois f_sw é maior
                                 # e corrente por fase é I_total/3
ILB_L_COUPLING = 0.3            # Coeficiente de acoplamento magnético entre indutores
                                 # Indutores acoplados inversamente: reduz ripple
                                 # 0 = não acoplados, 0.5 = forte acoplamento
ILB_C_OUT = 4 * 47e-6           # Capacitância de saída (F) = 4 × 47µF MLCC cerâmicos
                                 # Cerâmicos X7R: ESR ultra-baixo (~1-3 mΩ)
ILB_R_DS_ON = 0.0015            # R_DS(on) do GaN HEMT (Ω) = 1.5 mΩ
                                 # EPC2302: 1.0 mΩ @ 25°C; GS66508T: 3.2 mΩ
                                 # Valor médio considerando 2 GaN em paralelo
ILB_R_DS_TEMP_COEFF = 0.004     # Coeficiente de temperatura R_DS(on) (%/°C)
                                 # GaN tem coeff. positivo (~0.4%/°C, melhor que Si ~0.7%)
ILB_R_L = 0.005                 # Resistência DC do indutor por fase (Ω) = 5 mΩ
                                 # Menor que Buck conv. pois indutância é menor
ILB_R_ESR = 0.003               # ESR total dos capacitores de saída (Ω) = 3 mΩ
                                 # Cerâmicos MLCC em paralelo: ESR muito baixo
ILB_V_DIODE_GAN = 0.0           # GaN não tem diodo body! Usa condução reversa do canal
                                 # Queda = I_rev × R_DS(on) ≈ negligível
ILB_T_DEAD = 5e-9               # Dead-time (s) = 5 ns (vs 50 ns Si)
                                 # GaN permite dead-time ultra-curto
ILB_Q_G = 6e-9                  # Carga de gate por GaN (C) = 6 nC
                                 # EPC2302: 3.6 nC; GS66508T: 12 nC → média ~6 nC
ILB_V_GATE = 5.0                # Tensão de drive do gate (V) = 5V (vs 10V Si)
                                 # GaN requer V_gs menor (threshold ~1.2V)
ILB_I_Q = 0.003                 # Corrente quiescente do controlador digital (A) = 3 mA
                                 # Controlador digital (FPGA/DSP) para N fases
ILB_MARGIN = 1.0                # Margem mínima V_in - V_out (V)
ILB_T_RISE = 3e-9               # Tempo de subida do GaN (s) = 3 ns
ILB_T_FALL = 3e-9               # Tempo de descida do GaN (s) = 3 ns
                                 # GaN: t_r ≈ t_f ≈ 2-5 ns (vs 15-25 ns Si)
ILB_C_OSS = 60e-12              # Capacitância de saída C_oss do GaN (F) = 60 pF
                                 # Muito menor que Si (~500 pF)
                                 # Importante para ZVS: E_oss = 0.5*C_oss*V²
ILB_ZVS_ENABLED = True          # Habilitar ZVS (Zero Voltage Switching)
                                 # Elimina perda de turn-on: P_sw_on → 0
ILB_PHASE_SHED_THRESH = 0.25    # Limiar para desativar fases (fração de I_max)
                                 # Se I_out < 25% I_max → desativar 1 fase
                                 # Se I_out < 12% I_max → desativar 2 fases
                                 # Phase shedding melhora eficiência em carga leve


# =============================================================================
# MODELO ELETROQUÍMICO DA PEMFC
# =============================================================================
class PEMFCModel:
    """
    Modelo eletroquímico e térmico de um stack PEMFC de baixa temperatura.
    """

    def __init__(self, target_voltage, target_power=1000.0, calibration=None):
        """
        Parâmetros:
            target_voltage: Tensão de saída desejada do stack (V)
            target_power: Potência alvo (W), padrão = 1000W = 1kW
        """
        self.target_voltage = target_voltage
        self.target_power = target_power
        calibration = calibration or {}

        self.cell_area = calibration.get("cell_area", CELL_AREA)
        self.membrane_thickness = calibration.get(
            "membrane_thickness", MEMBRANE_THICKNESS
        )
        self.alpha = calibration.get("alpha", ALPHA)
        self.n_electrons = calibration.get("n_electrons", N_ELECTRONS)
        self.i0 = calibration.get("i0", I0)
        self.i_limit = calibration.get("i_limit", I_LIMIT)
        self.b_conc = calibration.get("b_conc", B_CONC)
        self.r_contact = calibration.get("r_contact", R_CONTACT)
        self.r_electronic = calibration.get("r_electronic", R_ELECTRONIC)
        self.r_gdl = calibration.get("r_gdl", R_GDL)
        self.sigma_ref = calibration.get("sigma_ref", 0.065)
        self.e_offset = calibration.get("e_offset", 0.0)

        # Calcular número de células necessárias
        # Tensão típica de operação por célula: ~0.65V sob carga
        # (confirmado por dados experimentais de MEAs comerciais 2023-2025)
        self.v_cell_nominal = 0.65
        n_cells_min = int(np.ceil(target_voltage / self.v_cell_nominal))
        # Adicionar células extras (~10%) para garantir margem ao conversor
        # DC-DC Buck. Na prática, o stack deve produzir V > V_alvo.
        # Isso é padrão em projetos reais de stacks PEMFC.
        n_extra = max(2, int(np.ceil(n_cells_min * 0.10)))
        self.n_cells = n_cells_min + n_extra

        # Corrente nominal do stack
        self.i_stack_nominal = target_power / target_voltage  # A
        self.i_density_nominal = self.i_stack_nominal / self.cell_area  # A/cm²

    def membrane_conductivity(self, T):
        """Condutividade da membrana Nafion (modelo simplificado de Springer)."""
        # σ(T) = σ_ref * exp[1268 * (1/303 - 1/T)]
        return self.sigma_ref * np.exp(1268.0 * (1.0 / 303.0 - 1.0 / T))

    def nernst_voltage(self, T):
        """Tensão reversível de Nernst."""
        E = 1.229 - 0.85e-3 * (T - 298.15) + \
            (R_GAS * T) / (2.0 * F) * np.log(P_H2 * (P_O2 ** 0.5) / P_H2O)
        return E - self.e_offset

    def activation_loss(self, i_density, T):
        """Perdas por ativação (equação de Tafel)."""
        if i_density <= 0:
            return 0.0
        return (R_GAS * T) / (self.alpha * self.n_electrons * F) * \
            np.log(i_density / self.i0)

    def ohmic_loss(self, i_density, T):
        """
        Perdas ôhmicas totais da célula.
        Inclui: membrana (Nafion) + contato (GDL/placa) + eletrônica + GDL.
        Referência: Barbir, "PEM Fuel Cells", Cap. 4.
        """
        sigma = self.membrane_conductivity(T)
        R_membrane = self.membrane_thickness / sigma
        R_total = R_membrane + self.r_contact + self.r_electronic + self.r_gdl
        return i_density * R_total

    def concentration_loss(self, i_density):
        """Perdas por concentração/transporte de massa."""
        if i_density >= self.i_limit:
            return 0.5  # valor alto de penalidade
        if i_density <= 0:
            return 0.0
        return -self.b_conc * np.log(1.0 - i_density / self.i_limit)

    def cell_voltage(self, i_density, T):
        """Tensão de uma célula unitária."""
        E = self.nernst_voltage(T)
        eta_act = self.activation_loss(i_density, T)
        eta_ohm = self.ohmic_loss(i_density, T)
        eta_conc = self.concentration_loss(i_density)
        v = E - eta_act - eta_ohm - eta_conc
        return max(v, 0.0)

    def stack_voltage(self, i_density, T):
        """Tensão total do stack."""
        return self.n_cells * self.cell_voltage(i_density, T)

    def stack_power(self, i_density, T):
        """Potência do stack (W)."""
        v_stack = self.stack_voltage(i_density, T)
        i_total = i_density * self.cell_area
        return v_stack * i_total

    def hydrogen_flow_rate(self, i_density):
        """
        Vazão de hidrogênio (L/min no STP).
        n_H2 = (N_cells * I) / (2F)
        Com fator estequiométrico.
        """
        i_total = i_density * self.cell_area  # A
        n_h2_mol_s = (self.n_cells * i_total) / (2.0 * F)  # mol/s
        n_h2_mol_s *= STOICH_H2  # fator estequiométrico
        # 1 mol de H2 = 22.4 L no STP
        flow_L_min = n_h2_mol_s * 22.4 * 60.0  # L/min
        return flow_L_min

    def heat_generation(self, i_density, T):
        """
        Calor gerado pelo stack (W).
        Q_gen = N_cells * I * (E_thermo - V_cell)
        Onde E_thermo ≈ 1.48 V (tensão termoneutra)
        """
        E_thermo = 1.48  # V (tensão termoneutra do H2)
        v_cell = self.cell_voltage(i_density, T)
        i_total = i_density * self.cell_area
        q_gen = self.n_cells * i_total * (E_thermo - v_cell)
        return max(q_gen, 0.0)

    def temperature_derivative(self, T, i_density, fan_rpm=0.0):
        """
        dT/dt para o modelo térmico lumped.
        C * dT/dt = Q_gen - Q_conv - Q_cooling_passive - Q_fans
        """
        q_gen = self.heat_generation(i_density, T)
        q_conv = H_CONV * A_SURF * (T - T_AMBIENT)       # convecção natural
        q_cool = COOLING_COEFF * (T - T_COOLANT)          # resfriamento passivo
        # Resfriamento ativo das ventoinhas (N_FANS ventoinhas)
        q_fans = N_FANS * FAN_COOL_COEFF * fan_rpm * (T - T_AMBIENT)
        dTdt = (q_gen - q_conv - q_cool - q_fans) / CELL_HEAT_CAPACITY
        return dTdt

    def find_operating_current(self, T):
        """
        Encontra a densidade de corrente que produz a potência alvo
        na tensão alvo, para a temperatura dada.
        
        IMPORTANTE: A curva P(i) de uma PEMFC tem um máximo.
        Buscamos o ponto de operação no lado ESQUERDO do pico
        (região de operação eficiente, V_cell > 0.4V).
        """
        # Primeiro, encontrar o pico de potência para limitar a busca
        i_range = np.linspace(0.005, self.i_limit * 0.95, 1000)
        powers = np.array([self.stack_power(i, T) for i in i_range])
        
        # Encontrar índice do pico de potência
        i_peak_idx = np.argmax(powers)
        
        # Buscar apenas no lado esquerdo do pico (operação eficiente)
        # onde V_cell permanece razoável (> 0.3V)
        best_i = 0.005
        best_diff = abs(self.stack_power(best_i, T) - self.target_power)

        for k in range(min(i_peak_idx + 1, len(i_range))):
            i_test = i_range[k]
            v_cell = self.cell_voltage(i_test, T)
            if v_cell < 0.3:  # não operar abaixo de 0.3V/célula
                break
            p = self.stack_power(i_test, T)
            diff = abs(p - self.target_power)
            if diff < best_diff:
                best_diff = diff
                best_i = i_test

        return best_i


# =============================================================================
# CONVERSOR DC-DC BUCK INTERCALADO MULTIFASE COM GaN MOSFETs & ZVS
# =============================================================================
class InterleavedGaNBuckConverter:
    """
    Conversor Buck Síncrono Intercalado de 3 Fases com GaN HEMTs e ZVS.

    Topologia estado-da-arte para condicionamento de potência de PEMFC,
    baseada na literatura recente (2024-2025):

    - Savio et al., IEEE ECCE 2024: Multilevel interleaved GaN for FC
    - Wang et al., Springer 2025: All-SiC interleaved boost optimization
    - Kaur et al., IJPEDS 2024: Switched-capacitor interleaved GaN buck
    - Sharara & Ismail, IEEE MWSCAS 2024: GaN sync buck 48V→1V

    Características principais:
    1. N=3 fases intercaladas com defasagem de 120° (360°/N)
       → Cancelamento parcial/total de ripple na entrada e saída
    2. GaN HEMTs (EPC2302/GS66508T):
       → R_DS(on) ~1.5mΩ, Q_G ~6nC, dead-time 5ns
    3. Zero Voltage Switching (ZVS):
       → Elimina perda de turn-on dos MOSFETs
       → Requer: energia no indutor > energia em C_oss
    4. Indutores acoplados inversamente:
       → Redução adicional de ripple por acoplamento magnético
    5. Phase shedding em carga leve:
       → Desativa fases para manter alta eficiência em baixa carga
    """

    def __init__(self, v_out_target):
        self.v_out_target = v_out_target
        self.v_out = 0.0
        self.duty_cycle = 0.0
        self.efficiency = 0.0
        self.p_loss = 0.0
        self.i_ripple_phase = 0.0     # Ripple por fase
        self.i_ripple_total = 0.0     # Ripple total (após cancelamento)
        self.v_ripple = 0.0
        self.n_active_phases = ILB_N_PHASES
        self.zvs_achieved = False
        self.ripple_cancel_factor = 0.0

    def interleaving_ripple_factor(self, D, N):
        """
        Fator de cancelamento de ripple para N fases intercaladas.

        Para Buck intercalado com N fases e duty cycle D:
        F(D, N) = (1 - N*D') / (1 - D')  para k/N ≤ D ≤ (k+1)/N
        onde D' = D - k/N e k = floor(D*N)

        Quando D = k/N (k inteiro), cancelamento é total: F = 0.
        Ref: Erickson & Maksimovic, Cap. 6; Bae et al., IEEE Trans. 2015
        """
        if N <= 1:
            return 1.0
        # Normalizar D para [0, 1]
        D = np.clip(D, 0.0, 1.0)
        k = int(D * N)
        D_prime = D - k / N
        if D_prime <= 1e-10:
            return 0.0  # Cancelamento perfeito
        # Fórmula geral para fator de cancelamento
        # F = |sin(N * π * D)| / (N * |sin(π * D)|)
        sin_numer = abs(np.sin(N * np.pi * D))
        sin_denom = N * abs(np.sin(np.pi * D))
        if sin_denom < 1e-10:
            return 0.0
        return sin_numer / sin_denom

    def coupled_inductor_factor(self, D, coupling_k):
        """
        Fator de redução de ripple por acoplamento magnético inverso.

        Indutores acoplados inversamente reduzem ripple adicional.
        L_eff = L_self * (1 + coupling_k * D / (1-D))  para D < 0.5
        Ref: Pit-Leong Wong et al., IEEE Trans. 2001 (coupled inductors)
        """
        if coupling_k <= 0:
            return 1.0
        if D >= 1.0 or D <= 0.0:
            return 1.0
        # Fator de melhoria da indutância efetiva
        if D <= 0.5:
            L_ratio = 1.0 + coupling_k * D / (1.0 - D)
        else:
            L_ratio = 1.0 + coupling_k * (1.0 - D) / D
        return 1.0 / L_ratio  # Ripple ∝ 1/L_eff

    def determine_active_phases(self, i_out, v_out):
        """
        Phase shedding: desativa fases em carga leve para maximizar η.

        Em carga leve, as perdas fixas (gate drive, quiescente) dominam.
        Desativar fases reduz essas perdas proporcionalmente.
        """
        if v_out <= 0:
            return ILB_N_PHASES
        i_max = self.v_out_target * 2.0 / v_out  # corrente aprox. para 2kW (ref)
        i_max = max(i_max, 1.0)
        ratio = i_out / i_max

        if ratio < ILB_PHASE_SHED_THRESH / 2.0:
            return 1  # Carga muito leve: 1 fase ativa
        elif ratio < ILB_PHASE_SHED_THRESH:
            return 2  # Carga leve: 2 fases ativas
        else:
            return ILB_N_PHASES  # Carga normal: todas as fases

    def check_zvs_condition(self, i_L_phase, v_in):
        """
        Verifica se a condição de ZVS é satisfeita.

        ZVS requer que a energia armazenada no indutor durante o dead-time
        seja suficiente para descarregar C_oss do MOSFET que vai ligar:
            0.5 * L * I_min² > 0.5 * C_oss * V_in²
            → I_min > V_in * sqrt(C_oss / L)

        Com GaN (C_oss muito baixo ~60pF), ZVS é alcançado facilmente.
        """
        if not ILB_ZVS_ENABLED:
            return False
        # Corrente mínima no indutor para ZVS
        i_zvs_min = v_in * np.sqrt(ILB_C_OSS / ILB_L_PHASE)
        return i_L_phase > i_zvs_min

    def compute(self, v_in, i_out):
        """
        Calcula o ponto de operação do conversor intercalado.

        Parâmetros:
            v_in:  Tensão de entrada (saída do stack PEMFC) [V]
            i_out: Corrente de saída (carga) [A]

        Retorna: dict com v_out, duty_cycle, efficiency, perdas, ripple,
                 n_active_phases, zvs_achieved, ripple_cancel_factor
        """
        if v_in <= 0 or i_out <= 0:
            self._set_zero()
            return self._results()

        # Tensão de saída desejada
        v_out = min(self.v_out_target, v_in - ILB_MARGIN)
        if v_out <= 0:
            self._set_zero()
            return self._results()

        # --- Duty Cycle ideal ---
        D = v_out / v_in
        D = np.clip(D, 0.05, 0.95)

        # --- Phase shedding ---
        N_active = self.determine_active_phases(i_out, v_out)
        self.n_active_phases = N_active

        # --- Corrente por fase ---
        i_phase = i_out / N_active

        # --- Ripple de corrente por fase ---
        # ΔI_phase = (V_in - V_out) * D / (f_sw * L_phase)
        delta_i_phase = (v_in - v_out) * D / (ILB_F_SW * ILB_L_PHASE)
        self.i_ripple_phase = delta_i_phase

        # --- Fator de cancelamento por intercalação ---
        F_cancel = self.interleaving_ripple_factor(D, N_active)
        self.ripple_cancel_factor = F_cancel

        # --- Fator de redução por acoplamento magnético ---
        F_coupled = self.coupled_inductor_factor(D, ILB_L_COUPLING)

        # --- Ripple total na saída (após cancelamento) ---
        delta_i_total = delta_i_phase * F_cancel * F_coupled
        self.i_ripple_total = delta_i_total

        # --- Verificar ZVS ---
        i_L_min = i_phase - delta_i_phase / 2.0
        self.zvs_achieved = self.check_zvs_condition(max(i_L_min, 0), v_in)

        # =================================================================
        # MODELO DE PERDAS DETALHADO
        # =================================================================
        # Temperatura do die GaN (estimativa: T_amb + 30°C em operação)
        T_die = 55.0  # °C (GaN opera mais frio que Si por ter menos perdas)
        R_ds_on_T = ILB_R_DS_ON * (1.0 + ILB_R_DS_TEMP_COEFF * (T_die - 25.0))

        # --- PERDAS DE CONDUÇÃO POR FASE (×N_active) ---
        # GaN HS: P_cond_HS = D × R_DS(on) × I_phase²
        p_cond_hs_per = D * R_ds_on_T * (i_phase ** 2)
        # GaN LS: P_cond_LS = (1-D) × R_DS(on) × I_phase²
        p_cond_ls_per = (1.0 - D) * R_ds_on_T * (i_phase ** 2)
        # Indutor por fase: P_L = R_L × I_phase²
        p_inductor_per = ILB_R_L * (i_phase ** 2)
        # Total condução por fase
        p_cond_per_phase = p_cond_hs_per + p_cond_ls_per + p_inductor_per
        # Total condução (N fases ativas)
        p_cond_total = N_active * p_cond_per_phase

        # --- PERDAS NO CAPACITOR DE SAÍDA ---
        # Com intercalação, ripple RMS é muito reduzido
        i_rms_cap = delta_i_total / (2.0 * np.sqrt(3.0))
        p_esr = ILB_R_ESR * (i_rms_cap ** 2)

        # --- PERDAS DE CHAVEAMENTO ---
        if self.zvs_achieved:
            # ZVS: Turn-on loss ≈ 0 (C_oss é descarregado pelo indutor)
            # Apenas perda de turn-off permanece
            # P_sw_off = 0.5 × V_in × I_phase × t_fall × f_sw
            p_sw_per_phase = 0.5 * v_in * i_phase * ILB_T_FALL * ILB_F_SW
            # Perda de energia em C_oss (recuperada parcialmente no ZVS)
            p_coss = 0.0  # ZVS recupera a energia de C_oss
        else:
            # Hard switching (sem ZVS, caso de carga muito leve)
            # P_sw = 0.5 × V_in × I_phase × (t_rise + t_fall) × f_sw
            p_sw_per_phase = 0.5 * v_in * i_phase * (ILB_T_RISE + ILB_T_FALL) * ILB_F_SW
            # Perda em C_oss (não recuperada)
            p_coss = 0.5 * ILB_C_OSS * (v_in ** 2) * ILB_F_SW
        p_switching_total = N_active * (p_sw_per_phase + p_coss)

        # --- PERDAS DE GATE DRIVE ---
        # P_gate = 2 × Q_G × V_gate × f_sw  (por fase: 2 GaN HS+LS)
        p_gate_per_phase = 2.0 * ILB_Q_G * ILB_V_GATE * ILB_F_SW
        p_gate_total = N_active * p_gate_per_phase

        # --- PERDAS DE DEAD-TIME ---
        # GaN não tem diodo body! Durante dead-time, conduz pelo canal reverso.
        # Queda ≈ I_phase × R_DS(on) (vs V_diode ~0.5V no Si)
        # P_dead = 2 × I_phase × R_DS(on) × I_phase × t_dead × f_sw
        #        = 2 × R_DS(on) × I_phase² × t_dead × f_sw
        p_dead_per_phase = 2.0 * R_ds_on_T * (i_phase ** 2) * ILB_T_DEAD * ILB_F_SW
        p_dead_total = N_active * p_dead_per_phase
        # Nota: com GaN, P_dead é ~100× menor que com Si (sem V_diode=0.5V)

        # --- PERDA QUIESCENTE ---
        # Controlador digital (FPGA/DSP) + gate drivers + sensores
        p_quiescent = ILB_I_Q * v_in

        # --- TOTAL DE PERDAS ---
        p_total_loss = (p_cond_total + p_esr + p_switching_total +
                        p_gate_total + p_dead_total + p_quiescent)

        # --- POTÊNCIA E RENDIMENTO ---
        p_out = v_out * i_out
        p_in = p_out + p_total_loss
        efficiency = p_out / p_in if p_in > 0 else 0.0

        # --- Duty cycle compensado pelas perdas ---
        v_drop_per_phase = R_ds_on_T * i_phase * (D + (1.0 - D)) + ILB_R_L * i_phase
        D_real = (v_out + v_drop_per_phase) / v_in
        D_real = np.clip(D_real, 0.05, 0.95)

        # --- Ripple de tensão na saída ---
        # Com intercalação: frequência efetiva = N × f_sw
        # ΔV_out = ΔI_total / (8 × N × f_sw × C_out) + R_ESR × ΔI_total
        f_eff = N_active * ILB_F_SW  # Freq. efetiva de ripple
        delta_v_out = (delta_i_total / (8.0 * f_eff * ILB_C_OUT) +
                       ILB_R_ESR * delta_i_total)
        self.v_ripple = delta_v_out

        # Armazenar resultados
        self.v_out = v_out
        self.duty_cycle = D_real
        self.efficiency = efficiency
        self.p_loss = p_total_loss

        return self._results()

    def _set_zero(self):
        self.v_out = 0.0
        self.duty_cycle = 0.0
        self.efficiency = 0.0
        self.p_loss = 0.0
        self.i_ripple_phase = 0.0
        self.i_ripple_total = 0.0
        self.v_ripple = 0.0
        self.n_active_phases = ILB_N_PHASES
        self.zvs_achieved = False
        self.ripple_cancel_factor = 0.0

    def _results(self):
        return {
            'v_out': self.v_out,
            'duty_cycle': self.duty_cycle,
            'efficiency': self.efficiency,
            'p_loss': self.p_loss,
            'i_ripple_phase': self.i_ripple_phase,
            'i_ripple_total': self.i_ripple_total,
            'v_ripple': self.v_ripple,
            'n_active_phases': self.n_active_phases,
            'zvs_achieved': self.zvs_achieved,
            'ripple_cancel_factor': self.ripple_cancel_factor,
        }


# =============================================================================
# CONTROLADOR PID DAS VENTOINHAS
# =============================================================================
class FanController:
    """
    Controlador PID para as 2 ventoinhas de resfriamento do stack.
    Mantém a temperatura na faixa de 70-80°C.
    """

    def __init__(self):
        self.integral = 0.0
        self.prev_error = 0.0
        self.rpm = 0.0

    def update(self, T_current, dt):
        """
        Atualiza o RPM das ventoinhas com base no erro de temperatura.
        As ventoinhas só ligam quando T > T_BAND_LOW (70°C).
        """
        # Erro: positivo quando acima do alvo
        error = T_current - T_TARGET

        # Se temperatura abaixo de 70°C, desligar ventoinhas
        if T_current < T_BAND_LOW:
            self.integral = 0.0
            self.prev_error = 0.0
            self.rpm = 0.0
            return self.rpm

        # PID
        self.integral += error * dt
        # Anti-windup: limitar integral
        self.integral = np.clip(self.integral, 0.0, FAN_RPM_MAX / KI_FAN)

        derivative = (error - self.prev_error) / dt if dt > 0 else 0.0
        self.prev_error = error

        # Saída PID
        output = KP_FAN * error + KI_FAN * self.integral + KD_FAN * derivative

        # Limitar RPM
        self.rpm = np.clip(output, FAN_RPM_MIN, FAN_RPM_MAX)

        return self.rpm

    def fan_power_consumption(self):
        """Potência elétrica consumida pelas ventoinhas (W)."""
        # Potência proporcional ao cubo da velocidade (lei dos ventiladores)
        ratio = self.rpm / FAN_RPM_MAX
        return N_FANS * FAN_POWER_MAX * (ratio ** 3)


# =============================================================================
# VALIDACAO EXPERIMENTAL / FABRICANTE
# =============================================================================
@dataclass
class ExperimentalPolarizationPoint:
    """Ponto normalizado de curva de polarizacao para validacao."""
    current_density_a_cm2: float
    measured_v_cell: float
    temperature_k: float
    source: str = ""


def _normalize_csv_key(key):
    """Normaliza cabecalhos para aceitar CSV em PT-BR ou EN."""
    if key is None:
        return ""
    text = unicodedata.normalize("NFKD", key)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    for ch in (" ", "-", "/", "(", ")", "[", "]"):
        text = text.replace(ch, "_")
    while "__" in text:
        text = text.replace("__", "_")
    return text.strip("_")


def _parse_float(value):
    """Converte numero de CSV, aceitando virgula decimal."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(" ", "")
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    return float(text)


def _first_value(row, keys):
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def load_experimental_curve(csv_path, default_n_cells=None,
                            default_temp_c=75.0, cell_area=CELL_AREA):
    """
    Carrega curva experimental/fabricante e normaliza para V por celula.

    Colunas aceitas:
      - current_density_a_cm2 ou densidade_corrente_a_cm2
      - voltage_cell_v ou tensao_celula_v
      - current_a + voltage_stack_v + n_cells
      - temperature_c opcional
      - source opcional
    """
    csv_path = Path(csv_path)
    points = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        sample = handle.read(2048)
        handle.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel

        reader = csv.DictReader(handle, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("CSV sem cabecalho.")

        for line_number, raw_row in enumerate(reader, start=2):
            row = {
                _normalize_csv_key(key): (value.strip() if isinstance(value, str) else value)
                for key, value in raw_row.items()
            }

            j_value = _first_value(row, (
                "current_density_a_cm2", "current_density_a_cm2_",
                "densidade_corrente_a_cm2", "densidade_de_corrente_a_cm2",
                "j_a_cm2", "i_density_a_cm2"
            ))
            current_value = _first_value(row, (
                "current_a", "corrente_a", "i_a", "stack_current_a"
            ))
            v_cell_value = _first_value(row, (
                "voltage_cell_v", "cell_voltage_v", "tensao_celula_v",
                "v_cell", "v_cell_v"
            ))
            v_stack_value = _first_value(row, (
                "voltage_stack_v", "stack_voltage_v", "tensao_stack_v",
                "v_stack", "v_stack_v"
            ))
            n_cells_value = _first_value(row, (
                "n_cells", "num_cells", "numero_celulas", "celulas",
                "n_celulas"
            ))
            temp_value = _first_value(row, (
                "temperature_c", "temperatura_c", "temp_c", "t_c"
            ))
            source_value = _first_value(row, (
                "source", "fonte", "referencia", "fabricante"
            ))

            j_a_cm2 = _parse_float(j_value)
            current_a = _parse_float(current_value)
            measured_v_cell = _parse_float(v_cell_value)
            measured_v_stack = _parse_float(v_stack_value)
            n_cells = _parse_float(n_cells_value) or default_n_cells
            temp_c = _parse_float(temp_value)

            if j_a_cm2 is None and current_a is not None:
                j_a_cm2 = current_a / cell_area

            if measured_v_cell is None and measured_v_stack is not None:
                if not n_cells:
                    raise ValueError(
                        f"Linha {line_number}: informe n_cells para converter "
                        "voltage_stack_v em voltage_cell_v."
                    )
                measured_v_cell = measured_v_stack / n_cells

            if j_a_cm2 is None or measured_v_cell is None:
                raise ValueError(
                    f"Linha {line_number}: faltam densidade/corrente ou tensao."
                )

            if j_a_cm2 < 0 or measured_v_cell <= 0:
                raise ValueError(
                    f"Linha {line_number}: corrente deve ser nao negativa e "
                    "tensao deve ser positiva."
                )

            if temp_c is None:
                temp_c = default_temp_c

            points.append(ExperimentalPolarizationPoint(
                current_density_a_cm2=j_a_cm2,
                measured_v_cell=measured_v_cell,
                temperature_k=temp_c + 273.15,
                source=source_value or ""
            ))

    points.sort(key=lambda item: item.current_density_a_cm2)
    if len(points) < 3:
        raise ValueError("Use pelo menos 3 pontos para validar uma curva.")
    return points


def calculate_validation_metrics(model, points):
    """Calcula erros entre curva medida e curva simulada."""
    rows = []
    measured = []
    predicted = []

    for point in points:
        v_model = model.cell_voltage(
            point.current_density_a_cm2,
            point.temperature_k
        )
        error_v = v_model - point.measured_v_cell
        error_pct = 100.0 * error_v / point.measured_v_cell
        rows.append({
            "current_density_a_cm2": point.current_density_a_cm2,
            "temperature_c": point.temperature_k - 273.15,
            "measured_v_cell": point.measured_v_cell,
            "model_v_cell": v_model,
            "error_v": error_v,
            "abs_error_v": abs(error_v),
            "error_percent": error_pct,
            "abs_error_percent": abs(error_pct),
            "source": point.source,
        })
        measured.append(point.measured_v_cell)
        predicted.append(v_model)

    measured = np.array(measured, dtype=float)
    predicted = np.array(predicted, dtype=float)
    residuals = predicted - measured
    safe_measured = np.where(np.abs(measured) < 1e-9, 1e-9, np.abs(measured))
    ss_res = float(np.sum(residuals ** 2))
    ss_tot = float(np.sum((measured - np.mean(measured)) ** 2))

    metrics = {
        "n_points": len(points),
        "mae_v": float(np.mean(np.abs(residuals))),
        "rmse_v": float(np.sqrt(np.mean(residuals ** 2))),
        "mape_percent": float(np.mean(np.abs(residuals) / safe_measured) * 100.0),
        "bias_v": float(np.mean(residuals)),
        "max_abs_error_percent": float(np.max(np.abs(residuals) / safe_measured) * 100.0),
        "r2": float(1.0 - ss_res / ss_tot) if ss_tot > 0 else float("nan"),
    }
    return metrics, rows


def _write_validation_csv(path, rows):
    path = Path(path)
    fieldnames = [
        "current_density_a_cm2", "temperature_c", "measured_v_cell",
        "model_v_cell", "error_v", "abs_error_v", "error_percent",
        "abs_error_percent", "source"
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _write_validation_summary(path, csv_path, model, metrics, plot_path, table_path):
    text = [
        "# Resumo de validacao PEMFC",
        "",
        f"- Arquivo de dados: `{csv_path}`",
        f"- Celulas do modelo: {model.n_cells}",
        f"- Area ativa do modelo: {model.cell_area:.3f} cm2",
        "- Nota: se o CSV informa current_density_a_cm2, a area ativa nao "
        "e usada na conversao dos pontos experimentais.",
        f"- Pontos comparados: {metrics['n_points']}",
        f"- MAE: {metrics['mae_v']:.6f} V/celula",
        f"- RMSE: {metrics['rmse_v']:.6f} V/celula",
        f"- MAPE: {metrics['mape_percent']:.3f} %",
        f"- Erro percentual maximo: {metrics['max_abs_error_percent']:.3f} %",
        f"- Bias: {metrics['bias_v']:.6f} V/celula",
        f"- R2: {metrics['r2']:.6f}",
        "",
        f"- Grafico: `{plot_path}`",
        f"- Tabela ponto a ponto: `{table_path}`",
        "",
        "Interpretacao curta:",
        "- MAPE abaixo de 5% costuma ser bom para curva V-I preliminar.",
        "- Entre 5% e 10% pode ser aceitavel, mas pede discussao.",
        "- Acima de 10% indica necessidade de recalibrar parametros.",
    ]
    Path(path).write_text("\n".join(text), encoding="utf-8")


def _save_validation_plot(path, model, points, rows):
    fig = Figure(figsize=(8, 5), dpi=140)
    ax = fig.add_subplot(1, 1, 1)

    x_data = np.array([row["current_density_a_cm2"] for row in rows])
    y_measured = np.array([row["measured_v_cell"] for row in rows])
    y_model = np.array([row["model_v_cell"] for row in rows])

    t_mean = float(np.mean([point.temperature_k for point in points]))
    x_curve = np.linspace(max(0.001, x_data.min() * 0.8), x_data.max() * 1.1, 250)
    y_curve = np.array([model.cell_voltage(x, t_mean) for x in x_curve])

    ax.plot(x_curve, y_curve, color="#1f77b4", linewidth=2.0,
            label="Modelo PEMFC")
    ax.scatter(x_data, y_measured, color="#d62728", s=36,
               label="Experimental/fabricante", zorder=3)
    ax.plot(x_data, y_model, color="#1f77b4", marker="o", linewidth=1.0,
            alpha=0.55, label="Modelo nos pontos medidos")

    ax.set_title("Validacao da curva de polarizacao PEMFC")
    ax.set_xlabel("Densidade de corrente (A/cm2)")
    ax.set_ylabel("Tensao por celula (V)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path)


def validate_against_experimental_curve(csv_path, target_voltage=24.0,
                                        output_dir="resultados_validacao",
                                        default_n_cells=None,
                                        default_temp_c=75.0,
                                        calibration_params=None,
                                        suffix=""):
    """Executa validacao e salva tabela, grafico e resumo."""
    model = PEMFCModel(
        target_voltage=target_voltage,
        target_power=1000.0,
        calibration=calibration_params
    )
    if default_n_cells is None:
        default_n_cells = model.n_cells

    points = load_experimental_curve(
        csv_path,
        default_n_cells=default_n_cells,
        default_temp_c=default_temp_c,
        cell_area=model.cell_area
    )
    metrics, rows = calculate_validation_metrics(model, points)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(csv_path).stem
    suffix = f"_{suffix}" if suffix else ""
    table_path = output_dir / f"{stem}{suffix}_comparacao.csv"
    plot_path = output_dir / f"{stem}{suffix}_curva_validacao.png"
    summary_path = output_dir / f"{stem}{suffix}_resumo_validacao.md"

    _write_validation_csv(table_path, rows)
    _save_validation_plot(plot_path, model, points, rows)
    _write_validation_summary(summary_path, csv_path, model, metrics,
                              plot_path, table_path)

    return {
        "metrics": metrics,
        "rows": rows,
        "table_path": table_path,
        "plot_path": plot_path,
        "summary_path": summary_path,
        "n_cells": model.n_cells,
    }


def _params_from_vector(vector):
    return {
        "i0": 10.0 ** vector[0],
        "r_contact": vector[1],
        "b_conc": vector[2],
        "i_limit": vector[3],
        "sigma_ref": vector[4],
        "e_offset": vector[5],
        "r_electronic": vector[6],
        "r_gdl": vector[7],
        "alpha": vector[8],
    }


def fit_pemfc_parameters(points, target_voltage=24.0, max_iterations=80):
    """
    Ajusta parametros principais por busca coordenada deterministica.

    Parametros ajustados:
      i0, r_contact, b_conc, i_limit, sigma_ref.
    """
    max_j = max(point.current_density_a_cm2 for point in points)
    lower = np.array([
        -7.0,                  # log10(i0)
        0.00,                  # r_contact
        0.005,                 # b_conc
        max(max_j * 1.10, 0.2), # i_limit
        0.02,                  # sigma_ref
        0.00,                  # e_offset
        0.00,                  # r_electronic
        0.00,                  # r_gdl
        0.20,                  # alpha
    ], dtype=float)
    upper = np.array([
        -2.0,
        2.50,
        0.250,
        max(3.0, max_j * 1.20),
        0.300,
        0.250,
        0.150,
        0.200,
        1.20,
    ], dtype=float)
    x = np.array([
        np.log10(I0),
        R_CONTACT,
        B_CONC,
        max(I_LIMIT, lower[3]),
        0.065,
        0.05,
        R_ELECTRONIC,
        R_GDL,
        ALPHA,
    ], dtype=float)
    x = np.clip(x, lower, upper)
    step = np.array([0.75, 0.25, 0.030, 0.25, 0.030, 0.030,
                     0.020, 0.020, 0.100], dtype=float)

    def objective(vector):
        params = _params_from_vector(vector)
        model = PEMFCModel(
            target_voltage=target_voltage,
            target_power=1000.0,
            calibration=params
        )
        metrics, _ = calculate_validation_metrics(model, points)
        return metrics["rmse_v"]

    best_x = x.copy()
    best_score = objective(best_x)

    for _ in range(max_iterations):
        improved = False
        for idx in range(len(best_x)):
            for direction in (-1.0, 1.0):
                candidate = best_x.copy()
                candidate[idx] = np.clip(
                    candidate[idx] + direction * step[idx],
                    lower[idx],
                    upper[idx]
                )
                if np.allclose(candidate, best_x):
                    continue
                score = objective(candidate)
                if score < best_score:
                    best_score = score
                    best_x = candidate
                    improved = True

        if not improved:
            step *= 0.5
            if np.all(step < np.array([0.02, 0.005, 0.0005, 0.005,
                                        0.0005, 0.0005, 0.0005, 0.0005,
                                        0.002])):
                break

    params = _params_from_vector(best_x)
    model = PEMFCModel(
        target_voltage=target_voltage,
        target_power=1000.0,
        calibration=params
    )
    metrics, rows = calculate_validation_metrics(model, points)
    return params, metrics, rows


def _write_calibration_report(path, csv_path, baseline_metrics,
                              calibrated_metrics, params,
                              validation_summary_path):
    text = [
        "# Calibracao PEMFC",
        "",
        f"- Arquivo de dados: `{csv_path}`",
        "",
        "## Erro antes da calibracao",
        f"- MAE: {baseline_metrics['mae_v']:.6f} V/celula",
        f"- RMSE: {baseline_metrics['rmse_v']:.6f} V/celula",
        f"- MAPE: {baseline_metrics['mape_percent']:.3f} %",
        f"- R2: {baseline_metrics['r2']:.6f}",
        "",
        "## Erro depois da calibracao",
        f"- MAE: {calibrated_metrics['mae_v']:.6f} V/celula",
        f"- RMSE: {calibrated_metrics['rmse_v']:.6f} V/celula",
        f"- MAPE: {calibrated_metrics['mape_percent']:.3f} %",
        f"- R2: {calibrated_metrics['r2']:.6f}",
        "",
        "## Parametros calibrados",
    ]
    for key, value in params.items():
        text.append(f"- {key}: {value:.8g}")
    text.extend([
        "",
        f"- Resumo da curva calibrada: `{validation_summary_path}`",
    ])
    Path(path).write_text("\n".join(text), encoding="utf-8")


def _write_calibration_params_csv(path, params):
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["parameter", "value"])
        writer.writeheader()
        for key, value in params.items():
            writer.writerow({"parameter": key, "value": value})


def calibrate_against_experimental_curve(csv_path, target_voltage=24.0,
                                         output_dir="resultados_validacao",
                                         default_n_cells=None,
                                         default_temp_c=75.0,
                                         max_iterations=80):
    """Calibra o modelo contra a curva e salva relatorios."""
    base_model = PEMFCModel(target_voltage=target_voltage, target_power=1000.0)
    if default_n_cells is None:
        default_n_cells = base_model.n_cells

    points = load_experimental_curve(
        csv_path,
        default_n_cells=default_n_cells,
        default_temp_c=default_temp_c,
        cell_area=base_model.cell_area
    )
    baseline_metrics, _ = calculate_validation_metrics(base_model, points)
    params, calibrated_metrics, _ = fit_pemfc_parameters(
        points,
        target_voltage=target_voltage,
        max_iterations=max_iterations
    )

    validation = validate_against_experimental_curve(
        csv_path,
        target_voltage=target_voltage,
        output_dir=output_dir,
        default_n_cells=default_n_cells,
        default_temp_c=default_temp_c,
        calibration_params=params,
        suffix="calibrado"
    )

    output_dir = Path(output_dir)
    stem = Path(csv_path).stem
    params_path = output_dir / f"{stem}_parametros_calibrados.csv"
    report_path = output_dir / f"{stem}_relatorio_calibracao.md"
    _write_calibration_params_csv(params_path, params)
    _write_calibration_report(
        report_path,
        csv_path,
        baseline_metrics,
        calibrated_metrics,
        params,
        validation["summary_path"]
    )

    return {
        "baseline_metrics": baseline_metrics,
        "calibrated_metrics": calibrated_metrics,
        "params": params,
        "params_path": params_path,
        "report_path": report_path,
        "validation": validation,
    }


def _calibration_with_real_ocv(target_voltage, temperature_c,
                               real_ocv_v_cell, calibration=None):
    """Ajusta e_offset para igualar o OCV do modelo ao OCV medido."""
    params = dict(calibration or {})
    params["e_offset"] = 0.0
    reference_model = PEMFCModel(
        target_voltage=target_voltage,
        target_power=1000.0,
        calibration=params
    )
    ideal_ocv = reference_model.nernst_voltage(temperature_c + 273.15)
    params["e_offset"] = max(0.0, ideal_ocv - real_ocv_v_cell)
    return params, ideal_ocv


def _extract_real_ocv(points):
    """Retorna o ponto de menor corrente como OCV experimental."""
    if not points:
        return None
    return min(points, key=lambda point: point.current_density_a_cm2)


def generate_polarization_curve(target_voltage=24.0, temperature_c=75.0,
                                n_points=300, calibration=None,
                                real_ocv_v_cell=None):
    """Gera dados V-I/P-I para curva de polarizacao."""
    ideal_ocv = None
    if real_ocv_v_cell is not None:
        calibration, ideal_ocv = _calibration_with_real_ocv(
            target_voltage,
            temperature_c,
            real_ocv_v_cell,
            calibration
        )

    model = PEMFCModel(
        target_voltage=target_voltage,
        target_power=1000.0,
        calibration=calibration
    )
    temperature_k = temperature_c + 273.15
    j_values = np.linspace(0.0, model.i_limit * 0.98, n_points)
    v_cell = np.array([model.cell_voltage(j, temperature_k) for j in j_values])
    current_a = j_values * model.cell_area
    v_stack = v_cell * model.n_cells
    power_w = v_stack * current_a
    power_density = v_cell * j_values
    return {
        "model": model,
        "temperature_c": temperature_c,
        "current_density_a_cm2": j_values,
        "current_a": current_a,
        "v_cell": v_cell,
        "v_stack": v_stack,
        "power_w": power_w,
        "power_density_w_cm2": power_density,
        "real_ocv_v_cell": real_ocv_v_cell,
        "ideal_ocv_v_cell": ideal_ocv,
    }


def save_polarization_plot(path, target_voltage=24.0, temperature_c=75.0,
                           experimental_csv=None):
    """Salva curva de polarizacao para uso em artigo."""
    points = []
    real_ocv = None
    if experimental_csv and Path(experimental_csv).exists():
        points = load_experimental_curve(
            experimental_csv,
            default_temp_c=temperature_c
        )
        ocv_point = _extract_real_ocv(points)
        if ocv_point is not None:
            real_ocv = ocv_point.measured_v_cell
            temperature_c = ocv_point.temperature_k - 273.15

    curve = generate_polarization_curve(
        target_voltage,
        temperature_c,
        real_ocv_v_cell=real_ocv
    )
    fig = Figure(figsize=(8, 5), dpi=140)
    ax_v = fig.add_subplot(1, 1, 1)
    ax_p = ax_v.twinx()

    x = curve["current_density_a_cm2"]
    ax_v.plot(x, curve["v_cell"], color="#1f77b4", linewidth=2.0,
              label="Modelo: V celula (OCV real)" if real_ocv
              else "Modelo: V celula")
    ax_p.plot(x, curve["power_w"], color="#d62728", linewidth=1.8,
              label="Modelo: potencia stack")

    if points:
        ax_v.scatter(
            [p.current_density_a_cm2 for p in points],
            [p.measured_v_cell for p in points],
            color="#111111",
            s=24,
            label="Experimental",
            zorder=3
        )

    title = f"Curva de polarizacao PEMFC ({temperature_c:.0f} C)"
    if real_ocv is not None:
        title += f" | OCV real={real_ocv:.3f} V/celula"
    ax_v.set_title(title)
    ax_v.set_xlabel("Densidade de corrente (A/cm2)")
    ax_v.set_ylabel("Tensao por celula (V)", color="#1f77b4")
    ax_p.set_ylabel("Potencia do stack (W)", color="#d62728")
    ax_v.grid(True, linestyle="--", alpha=0.35)

    lines_v, labels_v = ax_v.get_legend_handles_labels()
    lines_p, labels_p = ax_p.get_legend_handles_labels()
    ax_v.legend(lines_v + lines_p, labels_v + labels_p, loc="best")
    fig.tight_layout()
    fig.savefig(path)
    return path


# =============================================================================
# SIMULAÇÃO TRANSIENTE
# =============================================================================
def run_simulation(target_voltage, duration_s, dt=0.5):
    """
    Executa a simulação transiente da PEMFC.

    Retorna dicionário com arrays de tempo, tensão, corrente,
    temperatura, potência e vazão de H2.
    """
    model = PEMFCModel(target_voltage, target_power=1000.0)
    fan_ctrl = FanController()
    buck = InterleavedGaNBuckConverter(target_voltage)

    n_steps = max(1, int(np.ceil(duration_s / dt)) + 1)
    time_arr = np.zeros(n_steps)
    voltage_arr = np.zeros(n_steps)
    current_arr = np.zeros(n_steps)
    temp_arr = np.zeros(n_steps)
    power_arr = np.zeros(n_steps)
    h2_flow_arr = np.zeros(n_steps)
    v_cell_arr = np.zeros(n_steps)
    fan_rpm_arr = np.zeros(n_steps)
    fan_power_arr = np.zeros(n_steps)
    # Conversor DC-DC Buck Intercalado GaN
    buck_vout_arr = np.zeros(n_steps)
    buck_duty_arr = np.zeros(n_steps)
    buck_eff_arr = np.zeros(n_steps)
    buck_ploss_arr = np.zeros(n_steps)
    buck_iout_arr = np.zeros(n_steps)
    buck_phases_arr = np.zeros(n_steps)
    buck_zvs_arr = np.zeros(n_steps)
    buck_ripple_cancel_arr = np.zeros(n_steps)

    # Condições iniciais
    T = T_AMBIENT + 5.0  # Começa um pouco acima da ambiente (aquecimento inicial)

    for k in range(n_steps):
        t = k * dt
        time_arr[k] = t

        # Encontrar corrente de operação para potência alvo
        i_density = model.find_operating_current(T)

        # Atualizar controlador das ventoinhas
        fan_rpm = fan_ctrl.update(T, dt)

        # Calcular variáveis do stack
        v_stack = model.stack_voltage(i_density, T)
        i_total = i_density * model.cell_area
        p_stack = v_stack * i_total
        h2_flow = model.hydrogen_flow_rate(i_density)
        v_cell = model.cell_voltage(i_density, T)

        # Calcular conversor DC-DC Buck
        # Corrente de saída do conversor = potência alvo / tensão de saída
        i_out_buck = target_voltage / target_voltage  # placeholder
        if target_voltage > 0:
            i_out_buck = 1000.0 / target_voltage  # corrente para 1kW na carga
        buck_result = buck.compute(v_stack, i_out_buck)

        # Armazenar resultados
        voltage_arr[k] = v_stack
        current_arr[k] = i_total
        temp_arr[k] = T - 273.15  # Converter para °C
        power_arr[k] = p_stack
        h2_flow_arr[k] = h2_flow
        v_cell_arr[k] = v_cell
        fan_rpm_arr[k] = fan_rpm
        fan_power_arr[k] = fan_ctrl.fan_power_consumption()
        buck_vout_arr[k] = buck_result['v_out']
        buck_duty_arr[k] = buck_result['duty_cycle']
        buck_eff_arr[k] = buck_result['efficiency']
        buck_ploss_arr[k] = buck_result['p_loss']
        buck_iout_arr[k] = i_out_buck
        buck_phases_arr[k] = buck_result['n_active_phases']
        buck_zvs_arr[k] = 1.0 if buck_result['zvs_achieved'] else 0.0
        buck_ripple_cancel_arr[k] = buck_result['ripple_cancel_factor']

        # Atualizar temperatura (Euler explícito) com resfriamento das ventoinhas
        dTdt = model.temperature_derivative(T, i_density, fan_rpm)
        T += dTdt * dt

        # Limitar temperatura (proteção)
        T = min(T, 273.15 + 95)   # máx 95°C (proteção de emergência)
        T = max(T, T_AMBIENT)

    results = {
        'time': time_arr,
        'voltage': voltage_arr,
        'current': current_arr,
        'temperature': temp_arr,
        'power': power_arr,
        'h2_flow': h2_flow_arr,
        'v_cell': v_cell_arr,
        'fan_rpm': fan_rpm_arr,
        'fan_power': fan_power_arr,
        'buck_vout': buck_vout_arr,
        'buck_duty': buck_duty_arr,
        'buck_eff': buck_eff_arr,
        'buck_ploss': buck_ploss_arr,
        'buck_iout': buck_iout_arr,
        'buck_phases': buck_phases_arr,
        'buck_zvs': buck_zvs_arr,
        'buck_ripple_cancel': buck_ripple_cancel_arr,
        'n_cells': model.n_cells,
        'target_voltage': target_voltage,
    }
    return results


# =============================================================================
# INTERFACE GRÁFICA (GUI) - TKINTER
# =============================================================================
class PEMFCSimulatorGUI:
    """
    Interface gráfica para o simulador de PEMFC.
    """

    def __init__(self, root):
        self.root = root
        self.root.title("⚡ Simulador PEMFC 1kW - Baixa Temperatura")
        self.root.geometry("1280x1020")
        self.root.configure(bg='#1a1a2e')
        self.root.resizable(True, True)

        self._create_styles()
        self._create_header()
        self._create_control_panel()
        self._create_plot_area()
        self._create_info_panel()
        self._create_status_bar()

    def _create_styles(self):
        """Configura estilos visuais."""
        self.style = ttk.Style()
        self.style.theme_use('clam')

        # Cores do tema
        self.bg_dark = '#1a1a2e'
        self.bg_medium = '#16213e'
        self.bg_light = '#0f3460'
        self.accent = '#e94560'
        self.text_color = '#ffffff'
        self.text_secondary = '#a8a8a8'

        self.style.configure('Title.TLabel',
                             background=self.bg_dark,
                             foreground=self.accent,
                             font=('Segoe UI', 18, 'bold'))
        self.style.configure('Header.TLabel',
                             background=self.bg_dark,
                             foreground=self.text_color,
                             font=('Segoe UI', 11, 'bold'))
        self.style.configure('Info.TLabel',
                             background=self.bg_medium,
                             foreground=self.text_color,
                             font=('Consolas', 10))
        self.style.configure('Control.TFrame',
                             background=self.bg_dark)
        self.style.configure('Run.TButton',
                             font=('Segoe UI', 12, 'bold'))

    def _create_header(self):
        """Cria o cabeçalho."""
        header_frame = tk.Frame(self.root, bg=self.bg_dark, pady=10)
        header_frame.pack(fill=tk.X)

        title = tk.Label(header_frame,
                         text="⚡ SIMULADOR PEMFC - 1kW",
                         font=('Segoe UI', 20, 'bold'),
                         fg=self.accent, bg=self.bg_dark)
        title.pack()

        subtitle = tk.Label(header_frame,
                            text="Proton Exchange Membrane Fuel Cell | Baixa Temperatura | Buck Intercalado 3Φ GaN+ZVS | 24V-48V",
                            font=('Segoe UI', 10),
                            fg=self.text_secondary, bg=self.bg_dark)
        subtitle.pack()

    def _create_control_panel(self):
        """Cria o painel de controle."""
        control_frame = tk.Frame(self.root, bg=self.bg_medium,
                                 padx=15, pady=10,
                                 highlightbackground=self.bg_light,
                                 highlightthickness=1)
        control_frame.pack(fill=tk.X, padx=10, pady=5)

        # --- Tensão de saída ---
        tk.Label(control_frame, text="🔌 Tensão de Saída (V):",
                 font=('Segoe UI', 11, 'bold'),
                 fg=self.text_color, bg=self.bg_medium).grid(
            row=0, column=0, padx=10, pady=5, sticky='e')

        self.voltage_var = tk.IntVar(value=24)
        voltage_frame = tk.Frame(control_frame, bg=self.bg_medium)
        voltage_frame.grid(row=0, column=1, padx=10, pady=5, sticky='w')

        self.voltage_scale = tk.Scale(voltage_frame,
                                       from_=24, to=48,
                                       orient=tk.HORIZONTAL,
                                       variable=self.voltage_var,
                                       length=250,
                                       resolution=1,
                                       font=('Consolas', 10),
                                       fg=self.text_color,
                                       bg=self.bg_medium,
                                       troughcolor=self.bg_light,
                                       highlightbackground=self.bg_medium,
                                       activebackground=self.accent,
                                       command=self._update_voltage_label)
        self.voltage_scale.pack(side=tk.LEFT)

        self.voltage_display = tk.Label(voltage_frame,
                                         text="24 V",
                                         font=('Consolas', 14, 'bold'),
                                         fg=self.accent, bg=self.bg_medium,
                                         width=6)
        self.voltage_display.pack(side=tk.LEFT, padx=10)

        # --- Duração da simulação ---
        tk.Label(control_frame, text="⏱️ Duração (segundos):",
                 font=('Segoe UI', 11, 'bold'),
                 fg=self.text_color, bg=self.bg_medium).grid(
            row=0, column=2, padx=10, pady=5, sticky='e')

        self.duration_var = tk.StringVar(value="600")
        duration_entry = tk.Entry(control_frame,
                                   textvariable=self.duration_var,
                                   font=('Consolas', 12),
                                   width=8,
                                   bg=self.bg_light,
                                   fg=self.text_color,
                                   insertbackground=self.text_color,
                                   justify='center')
        duration_entry.grid(row=0, column=3, padx=10, pady=5, sticky='w')

        # --- Botão EXECUTAR ---
        run_btn = tk.Button(control_frame,
                            text="▶ EXECUTAR SIMULAÇÃO",
                            font=('Segoe UI', 12, 'bold'),
                            bg=self.accent, fg='white',
                            activebackground='#c73050',
                            activeforeground='white',
                            relief=tk.FLAT,
                            padx=20, pady=5,
                            cursor='hand2',
                            command=self._run_simulation)
        run_btn.grid(row=0, column=4, padx=20, pady=5)

        pol_btn = tk.Button(control_frame,
                            text="📈 CURVA POLARIZAÇÃO",
                            font=('Segoe UI', 11, 'bold'),
                            bg='#16a085', fg='white',
                            activebackground='#1abc9c',
                            activeforeground='white',
                            relief=tk.FLAT,
                            padx=16, pady=5,
                            cursor='hand2',
                            command=self._show_polarization_curve)
        pol_btn.grid(row=0, column=5, padx=10, pady=5)

        validate_btn = tk.Button(control_frame,
                     text="🧪 VALIDAR CSV",
                     font=('Segoe UI', 11, 'bold'),
                     bg='#6c5ce7', fg='white',
                     activebackground='#5b4bd6',
                     activeforeground='white',
                     relief=tk.FLAT,
                     padx=16, pady=5,
                     cursor='hand2',
                     command=self._validate_from_csv)
        validate_btn.grid(row=0, column=6, padx=10, pady=5)

        calibrate_btn = tk.Button(control_frame,
                      text="⚙ CALIBRAR CSV",
                      font=('Segoe UI', 11, 'bold'),
                      bg='#8e44ad', fg='white',
                      activebackground='#7a3797',
                      activeforeground='white',
                      relief=tk.FLAT,
                      padx=16, pady=5,
                      cursor='hand2',
                      command=self._calibrate_from_csv)
        calibrate_btn.grid(row=0, column=7, padx=10, pady=5)

    def _create_plot_area(self):
        """Cria a área dos gráficos."""
        plot_frame = tk.Frame(self.root, bg=self.bg_dark)
        plot_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.fig = Figure(figsize=(12, 9), dpi=100, facecolor=self.bg_dark)
        self.fig.subplots_adjust(hspace=0.60, wspace=0.35,
                                 left=0.08, right=0.96,
                                 top=0.95, bottom=0.05)

        # 6 subplots (3x2): Tensão Stack+Saída, Corrente, Temperatura, Vazão H2,
        #                    RPM Ventoinhas, Conversor DC-DC
        self.ax_voltage = self.fig.add_subplot(3, 2, 1)
        self.ax_current = self.fig.add_subplot(3, 2, 2)
        self.ax_temp = self.fig.add_subplot(3, 2, 3)
        self.ax_h2 = self.fig.add_subplot(3, 2, 4)
        self.ax_fans = self.fig.add_subplot(3, 2, 5)
        self.ax_buck = self.fig.add_subplot(3, 2, 6)

        for ax in [self.ax_voltage, self.ax_current, self.ax_temp,
                   self.ax_h2, self.ax_fans, self.ax_buck]:
            ax.set_facecolor('#0d1117')
            ax.tick_params(colors='#a0a0a0', labelsize=8)
            ax.spines['bottom'].set_color('#333')
            ax.spines['top'].set_color('#333')
            ax.spines['left'].set_color('#333')
            ax.spines['right'].set_color('#333')
            ax.grid(True, alpha=0.2, color='#444')

        self._set_empty_plots()

        self.canvas = FigureCanvasTkAgg(self.fig, master=plot_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # Toolbar de navegação
        toolbar_frame = tk.Frame(plot_frame, bg=self.bg_dark)
        toolbar_frame.pack(fill=tk.X)
        toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame)
        toolbar.update()

    def _create_info_panel(self):
        """Cria o painel de informações do stack."""
        self.info_frame = tk.Frame(self.root, bg=self.bg_medium,
                                    padx=10, pady=8,
                                    highlightbackground=self.bg_light,
                                    highlightthickness=1)
        self.info_frame.pack(fill=tk.X, padx=10, pady=5)

        self.info_label = tk.Label(self.info_frame,
                                    text="ℹ️  Configure os parâmetros e clique em EXECUTAR SIMULAÇÃO",
                                    font=('Consolas', 10),
                                    fg=self.text_secondary,
                                    bg=self.bg_medium,
                                    justify=tk.LEFT)
        self.info_label.pack(anchor='w')

    def _create_status_bar(self):
        """Cria a barra de status."""
        status_frame = tk.Frame(self.root, bg=self.bg_light, pady=3)
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)

        self.status_label = tk.Label(status_frame,
                                      text="Pronto | PEMFC Simulator v3.0 | Modelo: Nernst+Tafel+Ohmic+Conc | Conversor Buck Intercalado 3Φ GaN + ZVS",
                                      font=('Segoe UI', 8),
                                      fg=self.text_secondary,
                                      bg=self.bg_light)
        self.status_label.pack(side=tk.LEFT, padx=10)

    def _set_empty_plots(self):
        """Configura gráficos vazios."""
        self.ax_voltage.set_title('Tensão do Stack (V)', color='#e0e0e0', fontsize=10, fontweight='bold')
        self.ax_voltage.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_voltage.set_ylabel('Tensão (V)', color='#a0a0a0', fontsize=8)

        self.ax_current.set_title('Corrente do Stack (A)', color='#e0e0e0', fontsize=10, fontweight='bold')
        self.ax_current.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_current.set_ylabel('Corrente (A)', color='#a0a0a0', fontsize=8)

        self.ax_temp.set_title('Temperatura (°C)', color='#e0e0e0', fontsize=10, fontweight='bold')
        self.ax_temp.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_temp.set_ylabel('Temperatura (°C)', color='#a0a0a0', fontsize=8)

        self.ax_h2.set_title('Vazão de H₂ (L/min)', color='#e0e0e0', fontsize=10, fontweight='bold')
        self.ax_h2.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_h2.set_ylabel('Vazão (L/min)', color='#a0a0a0', fontsize=8)

        self.ax_fans.set_title('Rotação Ventoinhas (RPM)', color='#e0e0e0', fontsize=10, fontweight='bold')
        self.ax_fans.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_fans.set_ylabel('RPM', color='#a0a0a0', fontsize=8)

        self.ax_buck.set_title('Conversor Buck Intercalado 3Φ GaN', color='#e0e0e0', fontsize=10, fontweight='bold')
        self.ax_buck.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_buck.set_ylabel('Rendimento (%)', color='#a0a0a0', fontsize=8)

    def _update_voltage_label(self, val):
        """Atualiza o display de tensão."""
        self.voltage_display.config(text=f"{int(float(val))} V")

    def _show_polarization_curve(self):
        """Abre a curva de polarizacao V-I/P-I em uma janela separada."""
        try:
            target_v = self.voltage_var.get()
            exp_path = Path(
                "dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv"
            )
            points = []
            real_ocv = None
            curve_temp_c = T_TARGET - 273.15
            if exp_path.exists():
                points = load_experimental_curve(
                    exp_path,
                    default_temp_c=80.0
                )
                ocv_point = _extract_real_ocv(points)
                if ocv_point is not None:
                    real_ocv = ocv_point.measured_v_cell
                    curve_temp_c = ocv_point.temperature_k - 273.15

            curve = generate_polarization_curve(
                target_voltage=target_v,
                temperature_c=curve_temp_c,
                real_ocv_v_cell=real_ocv
            )

            win = tk.Toplevel(self.root)
            win.title("Curva de Polarizacao PEMFC")
            win.geometry("920x620")
            win.configure(bg=self.bg_dark)

            fig = Figure(figsize=(9, 5.6), dpi=100, facecolor=self.bg_dark)
            ax_v = fig.add_subplot(1, 1, 1)
            ax_p = ax_v.twinx()

            for ax in (ax_v, ax_p):
                ax.set_facecolor('#0d1117')
                ax.tick_params(colors='#a0a0a0')
                for spine in ax.spines.values():
                    spine.set_color('#333')

            x = curve["current_density_a_cm2"]
            ax_v.plot(x, curve["v_cell"], color='#00d4ff', linewidth=2.0,
                      label='Modelo: tensão/célula (OCV real)' if real_ocv
                      else 'Modelo: tensão/célula')
            ax_p.plot(x, curve["power_w"], color='#ff4444', linewidth=1.8,
                      label='Modelo: potência stack')

            if points:
                ax_v.scatter(
                    [p.current_density_a_cm2 for p in points],
                    [p.measured_v_cell for p in points],
                    color='#ffcc00',
                    edgecolors='#111111',
                    s=34,
                    label='Experimental real',
                    zorder=3
                )

            ax_v.set_title(
                f'Curva de Polarização PEMFC ({target_v} V, {curve["temperature_c"]:.0f} °C)'
                + (f' | OCV real={real_ocv:.3f} V/célula' if real_ocv else ''),
                color='#e0e0e0',
                fontsize=12,
                fontweight='bold'
            )
            ax_v.set_xlabel('Densidade de corrente (A/cm²)',
                            color='#a0a0a0')
            ax_v.set_ylabel('Tensão por célula (V)', color='#00d4ff')
            ax_p.set_ylabel('Potência do stack (W)', color='#ff4444')
            ax_v.grid(True, alpha=0.25, color='#444')

            lines_v, labels_v = ax_v.get_legend_handles_labels()
            lines_p, labels_p = ax_p.get_legend_handles_labels()
            ax_v.legend(lines_v + lines_p, labels_v + labels_p,
                        fontsize=9, facecolor='#1a1a2e',
                        edgecolor='#333', labelcolor='#e0e0e0',
                        loc='upper right')

            fig.tight_layout()
            canvas = FigureCanvasTkAgg(fig, master=win)
            canvas.draw()
            canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

            toolbar_frame = tk.Frame(win, bg=self.bg_dark)
            toolbar_frame.pack(fill=tk.X)
            toolbar = NavigationToolbar2Tk(canvas, toolbar_frame)
            toolbar.update()

            self.status_label.config(
                text="Curva de polarização aberta | V-I/P-I | OCV real"
                if real_ocv else "Curva de polarização aberta | V-I/P-I"
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao gerar curva:\n{str(e)}")

    def _pick_csv_file(self, title):
        """Abre um seletor de arquivo para curvas experimentais."""
        return filedialog.askopenfilename(
            title=title,
            initialdir=str(Path("dados")),
            filetypes=[("CSV", "*.csv"), ("Todos os arquivos", "*.*")]
        )

    def _validate_from_csv(self):
        """Executa validacao a partir de um CSV escolhido pelo usuario."""
        csv_path = self._pick_csv_file("Selecionar curva experimental para validacao")
        if not csv_path:
            return

        try:
            target_v = float(self.voltage_var.get())
            result = validate_against_experimental_curve(
                csv_path,
                target_voltage=target_v,
                output_dir="resultados_validacao"
            )
            metrics = result["metrics"]
            self.status_label.config(text=f"Validação concluída | {Path(csv_path).name}")
            self.info_label.config(
                text=(
                    f"🧪 VALIDACAO CSV:  {Path(csv_path).name}  |  "
                    f"MAE: {metrics['mae_v']:.4f} V/célula  |  "
                    f"RMSE: {metrics['rmse_v']:.4f} V/célula  |  "
                    f"MAPE: {metrics['mape_percent']:.2f}%  |  "
                    f"R2: {metrics['r2']:.4f}"
                )
            )
            messagebox.showinfo(
                "Validação concluída",
                f"Arquivo: {csv_path}\n"
                f"MAE: {metrics['mae_v']:.6f} V/célula\n"
                f"RMSE: {metrics['rmse_v']:.6f} V/célula\n"
                f"MAPE: {metrics['mape_percent']:.3f} %\n"
                f"Resumo: {result['summary_path']}\n"
                f"Gráfico: {result['plot_path']}"
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao validar CSV:\n{str(e)}")

    def _calibrate_from_csv(self):
        """Executa calibracao a partir de um CSV escolhido pelo usuario."""
        csv_path = self._pick_csv_file("Selecionar curva experimental para calibracao")
        if not csv_path:
            return

        try:
            target_v = float(self.voltage_var.get())
            result = calibrate_against_experimental_curve(
                csv_path,
                target_voltage=target_v,
                output_dir="resultados_validacao"
            )
            before = result["baseline_metrics"]
            after = result["calibrated_metrics"]
            self.status_label.config(text=f"Calibração concluída | {Path(csv_path).name}")
            self.info_label.config(
                text=(
                    f"⚙ CALIBRACAO CSV:  {Path(csv_path).name}  |  "
                    f"MAPE antes: {before['mape_percent']:.2f}%  |  "
                    f"MAPE depois: {after['mape_percent']:.2f}%  |  "
                    f"RMSE depois: {after['rmse_v']:.4f} V/célula"
                )
            )
            messagebox.showinfo(
                "Calibração concluída",
                f"Arquivo: {csv_path}\n"
                f"MAPE antes: {before['mape_percent']:.3f} %\n"
                f"MAPE depois: {after['mape_percent']:.3f} %\n"
                f"RMSE antes: {before['rmse_v']:.6f} V/célula\n"
                f"RMSE depois: {after['rmse_v']:.6f} V/célula\n"
                f"Relatório: {result['report_path']}\n"
                f"Parâmetros: {result['params_path']}\n"
                f"Gráfico calibrado: {result['validation']['plot_path']}"
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao calibrar CSV:\n{str(e)}")

    def _run_simulation(self):
        """Executa a simulação e atualiza os gráficos."""
        try:
            target_v = self.voltage_var.get()
            duration = float(self.duration_var.get())

            if duration <= 0 or duration > 100000:
                messagebox.showerror("Erro", "Duração deve estar entre 1 e 100000 segundos!")
                return

            self.status_label.config(text=f"⏳ Simulando... Tensão={target_v}V | Duração={duration}s")
            self.root.update()

            # Executar simulação
            results = run_simulation(target_v, duration)

            # Atualizar gráficos
            self._update_plots(results)

            # Atualizar informações
            self._update_info(results)

            self.status_label.config(
                text=f"✅ Simulação concluída! | {results['n_cells']} células | "
                     f"Tensão alvo: {target_v}V | Potência: 1kW")

        except ValueError as e:
            messagebox.showerror("Erro de Entrada",
                                 f"Verifique os valores inseridos!\n{str(e)}")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro na simulação:\n{str(e)}")

    def _update_plots(self, results):
        """Atualiza os 4 gráficos com os resultados."""
        t = results['time']

        # Limpar gráficos
        for ax in [self.ax_voltage, self.ax_current, self.ax_temp,
                   self.ax_h2, self.ax_fans, self.ax_buck]:
            ax.clear()
            ax.set_facecolor('#0d1117')
            ax.tick_params(colors='#a0a0a0', labelsize=8)
            ax.grid(True, alpha=0.2, color='#444')

        # 1. TENSÃO (Stack bruto + Saída regulada)
        self.ax_voltage.plot(t, results['voltage'], color='#00d4ff',
                             linewidth=1.5, alpha=0.6, label='V_stack (bruto)')
        self.ax_voltage.plot(t, results['buck_vout'], color='#00ff88',
                             linewidth=2.0, label=f'V_out regulado ({results["target_voltage"]}V)')
        self.ax_voltage.axhline(y=results['target_voltage'], color=self.accent,
                                linestyle='--', alpha=0.7, label=f'Alvo: {results["target_voltage"]}V')
        self.ax_voltage.set_title('⚡ Tensão: Stack vs Saída Regulada (V)', color='#e0e0e0',
                                   fontsize=10, fontweight='bold')
        self.ax_voltage.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_voltage.set_ylabel('Tensão (V)', color='#a0a0a0', fontsize=8)
        self.ax_voltage.legend(fontsize=8, facecolor='#1a1a2e',
                                edgecolor='#333', labelcolor='#e0e0e0')

        # 2. CORRENTE
        self.ax_current.plot(t, results['current'], color='#ffa500',
                             linewidth=1.5, label='I_stack')
        self.ax_current.set_title('🔋 Corrente do Stack (A)', color='#e0e0e0',
                                   fontsize=10, fontweight='bold')
        self.ax_current.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_current.set_ylabel('Corrente (A)', color='#a0a0a0', fontsize=8)
        self.ax_current.legend(fontsize=8, facecolor='#1a1a2e',
                                edgecolor='#333', labelcolor='#e0e0e0')

        # 3. TEMPERATURA (com faixa alvo 70-80°C)
        self.ax_temp.axhspan(70, 80, alpha=0.15, color='#00ff88',
                             label='Faixa alvo (70-80°C)')
        self.ax_temp.plot(t, results['temperature'], color='#ff4444',
                          linewidth=1.5, label='T_stack')
        self.ax_temp.axhline(y=70, color='#00ff88', linestyle='--',
                             alpha=0.4)
        self.ax_temp.axhline(y=80, color='yellow', linestyle='--',
                             alpha=0.4)
        self.ax_temp.set_title('🌡️ Temperatura (°C)', color='#e0e0e0',
                                fontsize=10, fontweight='bold')
        self.ax_temp.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_temp.set_ylabel('Temperatura (°C)', color='#a0a0a0', fontsize=8)
        self.ax_temp.legend(fontsize=8, facecolor='#1a1a2e',
                             edgecolor='#333', labelcolor='#e0e0e0')

        # 4. VAZÃO DE H2
        self.ax_h2.plot(t, results['h2_flow'], color='#00ff88',
                        linewidth=1.5, label='Vazão H₂')
        self.ax_h2.set_title('💨 Vazão de H₂ (L/min @ STP)', color='#e0e0e0',
                              fontsize=10, fontweight='bold')
        self.ax_h2.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_h2.set_ylabel('Vazão (L/min)', color='#a0a0a0', fontsize=8)
        self.ax_h2.legend(fontsize=8, facecolor='#1a1a2e',
                           edgecolor='#333', labelcolor='#e0e0e0')

        # 5. ROTAÇÃO DAS VENTOINHAS
        self.ax_fans.plot(t, results['fan_rpm'], color='#aa55ff',
                          linewidth=1.5, label=f'RPM ({N_FANS} ventoinhas)')
        self.ax_fans.axhline(y=FAN_RPM_MAX, color='#ff6666', linestyle=':',
                              alpha=0.5, label=f'RPM máx ({int(FAN_RPM_MAX)})')
        # Potência consumida no eixo secundário
        ax_fans_pwr = self.ax_fans.twinx()
        ax_fans_pwr.plot(t, results['fan_power'], color='#ffcc00',
                          linewidth=1.0, linestyle='--', alpha=0.7, label='Potência fans')
        ax_fans_pwr.set_ylabel('Potência (W)', color='#ffcc00', fontsize=8)
        ax_fans_pwr.tick_params(axis='y', colors='#ffcc00', labelsize=7)
        ax_fans_pwr.spines['right'].set_color('#ffcc00')

        self.ax_fans.set_title('🌀 Rotação Ventoinhas (RPM)', color='#e0e0e0',
                                fontsize=10, fontweight='bold')
        self.ax_fans.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_fans.set_ylabel('RPM', color='#a0a0a0', fontsize=8)
        # Combinar legendas dos dois eixos
        lines1, labels1 = self.ax_fans.get_legend_handles_labels()
        lines2, labels2 = ax_fans_pwr.get_legend_handles_labels()
        self.ax_fans.legend(lines1 + lines2, labels1 + labels2,
                             fontsize=7, facecolor='#1a1a2e',
                             edgecolor='#333', labelcolor='#e0e0e0',
                             loc='center right')

        # 6. CONVERSOR DC-DC BUCK INTERCALADO 3Φ GaN
        # Rendimento no eixo principal
        self.ax_buck.plot(t, np.array(results['buck_eff']) * 100.0,
                          color='#00ff88', linewidth=1.5, label='Rendimento (%)')
        # Indicar ZVS com cor de fundo
        zvs_arr = np.array(results['buck_zvs'])
        for i in range(len(t) - 1):
            if zvs_arr[i] > 0.5:
                self.ax_buck.axvspan(t[i], t[i+1], alpha=0.05, color='#00ffcc')
        # Marcar fases ativas com linha tracejada
        self.ax_buck.set_ylim(90, 100)
        self.ax_buck.set_title('🔌 Buck Intercalado 3Φ GaN + ZVS (η & Duty)',
                                color='#e0e0e0', fontsize=10, fontweight='bold')
        self.ax_buck.set_xlabel('Tempo (s)', color='#a0a0a0', fontsize=8)
        self.ax_buck.set_ylabel('Rendimento (%)', color='#00ff88', fontsize=8)

        # Duty cycle no eixo secundário
        ax_buck_duty = self.ax_buck.twinx()
        ax_buck_duty.plot(t, np.array(results['buck_duty']) * 100.0,
                           color='#ff8800', linewidth=1.5,
                           linestyle='--', label='Duty Cycle (%)')
        # Fases ativas
        ax_buck_duty.plot(t, np.array(results['buck_phases']),
                           color='#aa55ff', linewidth=1.0,
                           linestyle=':', alpha=0.8, label=f'Fases ativas (/{ILB_N_PHASES})')
        ax_buck_duty.set_ylabel('Duty (%) / Fases', color='#ff8800', fontsize=8)
        ax_buck_duty.tick_params(axis='y', colors='#ff8800', labelsize=7)
        ax_buck_duty.spines['right'].set_color('#ff8800')
        ax_buck_duty.set_ylim(0, 100)

        # Combinar legendas
        lines_b1, labels_b1 = self.ax_buck.get_legend_handles_labels()
        lines_b2, labels_b2 = ax_buck_duty.get_legend_handles_labels()
        self.ax_buck.legend(lines_b1 + lines_b2, labels_b1 + labels_b2,
                             fontsize=7, facecolor='#1a1a2e',
                             edgecolor='#333', labelcolor='#e0e0e0',
                             loc='center left')

        self.canvas.draw()

    def _update_info(self, results):
        """Atualiza o painel de informações."""
        n = results['n_cells']
        v_final = results['voltage'][-1]
        i_final = results['current'][-1]
        t_final = results['temperature'][-1]
        p_final = results['power'][-1]
        h2_final = results['h2_flow'][-1]
        v_cell = results['v_cell'][-1]

        fan_rpm_final = results['fan_rpm'][-1]
        fan_pwr_final = results['fan_power'][-1]
        buck_vout = results['buck_vout'][-1]
        buck_duty = results['buck_duty'][-1] * 100.0
        buck_eff = results['buck_eff'][-1] * 100.0
        buck_ploss = results['buck_ploss'][-1]
        buck_iout = results['buck_iout'][-1]
        buck_phases = int(results['buck_phases'][-1])
        buck_zvs = results['buck_zvs'][-1] > 0.5
        buck_ripple_cancel = results['buck_ripple_cancel'][-1]

        zvs_str = "✅ ZVS ativo" if buck_zvs else "⚠️ Hard-switching"
        ripple_red = (1.0 - buck_ripple_cancel) * 100.0

        info_text = (
            f"📊 RESULTADOS (regime permanente):  |  "
            f"Células: {n}  |  "
            f"V_stack: {v_final:.1f} V  |  "
            f"V_cell: {v_cell:.3f} V  |  "
            f"I_stack: {i_final:.2f} A  |  "
            f"P_stack: {p_final:.1f} W  |  "
            f"Temp: {t_final:.1f} °C  |  "
            f"Vazão H₂: {h2_final:.3f} L/min  |  "
            f"Consumo H₂: {h2_final * 60:.1f} L/h\n"
            f"🔌 Buck Intercalado {ILB_N_PHASES}Φ GaN:  V_out: {buck_vout:.1f} V  |  "
            f"I_out: {buck_iout:.2f} A  |  "
            f"D: {buck_duty:.1f}%  |  "
            f"η: {buck_eff:.1f}%  |  "
            f"Perdas: {buck_ploss:.1f} W  |  "
            f"Fases: {buck_phases}/{ILB_N_PHASES}  |  "
            f"{zvs_str}  |  "
            f"Cancelam. ripple: {ripple_red:.0f}%  |  "
            f"f_sw: {ILB_F_SW/1e3:.0f} kHz/fase\n"
            f"🌀 Ventoinhas ({N_FANS}x):  RPM: {fan_rpm_final:.0f}  |  "
            f"Potência: {fan_pwr_final:.1f} W  |  "
            f"Faixa alvo: 70-80 °C"
        )
        self.info_label.config(text=info_text, fg='#00ff88')


# =============================================================================
# MAIN / CLI
# =============================================================================
def main():
    parser = argparse.ArgumentParser(
        description="Simulador PEMFC 1 kW com modo de validacao por CSV."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--validate",
        metavar="CSV",
        help="Valida o modelo contra curva experimental/fabricante em CSV."
    )
    mode_group.add_argument(
        "--calibrate",
        metavar="CSV",
        help="Calibra parametros do modelo contra curva experimental/fabricante."
    )
    mode_group.add_argument(
        "--polarization",
        action="store_true",
        help="Salva a curva de polarizacao V-I/P-I em PNG."
    )
    parser.add_argument(
        "--target-voltage",
        type=float,
        default=24.0,
        help="Tensao alvo do stack/conversor para dimensionar o modelo."
    )
    parser.add_argument(
        "--default-n-cells",
        type=int,
        default=None,
        help="Numero de celulas usado se o CSV trouxer tensao do stack."
    )
    parser.add_argument(
        "--default-temp-c",
        type=float,
        default=75.0,
        help="Temperatura usada quando o CSV nao informa temperatura."
    )
    parser.add_argument(
        "--output-dir",
        default="resultados_validacao",
        help="Pasta de saida para tabela, resumo e grafico."
    )
    parser.add_argument(
        "--calibration-iterations",
        type=int,
        default=80,
        help="Numero maximo de iteracoes da calibracao."
    )
    parser.add_argument(
        "--polarization-temp-c",
        type=float,
        default=80.0,
        help="Temperatura da curva de polarizacao."
    )
    args = parser.parse_args()

    if args.polarization:
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        plot_path = output_dir / "curva_polarizacao_modelo.png"
        exp_path = Path(
            "dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv"
        )
        save_polarization_plot(
            plot_path,
            target_voltage=args.target_voltage,
            temperature_c=args.polarization_temp_c,
            experimental_csv=exp_path if exp_path.exists() else None
        )
        print(f"Curva de polarizacao salva: {plot_path}")
        return

    if args.calibrate:
        result = calibrate_against_experimental_curve(
            args.calibrate,
            target_voltage=args.target_voltage,
            output_dir=args.output_dir,
            default_n_cells=args.default_n_cells,
            default_temp_c=args.default_temp_c,
            max_iterations=args.calibration_iterations
        )
        before = result["baseline_metrics"]
        after = result["calibrated_metrics"]
        print("Calibracao concluida.")
        print(f"MAPE antes: {before['mape_percent']:.3f} %")
        print(f"MAPE depois: {after['mape_percent']:.3f} %")
        print(f"RMSE antes: {before['rmse_v']:.6f} V/celula")
        print(f"RMSE depois: {after['rmse_v']:.6f} V/celula")
        print(f"Relatorio: {result['report_path']}")
        print(f"Parametros: {result['params_path']}")
        print(f"Grafico calibrado: {result['validation']['plot_path']}")
        return

    if args.validate:
        result = validate_against_experimental_curve(
            args.validate,
            target_voltage=args.target_voltage,
            output_dir=args.output_dir,
            default_n_cells=args.default_n_cells,
            default_temp_c=args.default_temp_c
        )
        metrics = result["metrics"]
        print("Validacao concluida.")
        print(f"Celulas do modelo: {result['n_cells']}")
        print(f"MAE: {metrics['mae_v']:.6f} V/celula")
        print(f"RMSE: {metrics['rmse_v']:.6f} V/celula")
        print(f"MAPE: {metrics['mape_percent']:.3f} %")
        print(f"R2: {metrics['r2']:.6f}")
        print(f"Resumo: {result['summary_path']}")
        print(f"Grafico: {result['plot_path']}")
        print(f"Tabela: {result['table_path']}")
        return

    root = tk.Tk()
    app = PEMFCSimulatorGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
