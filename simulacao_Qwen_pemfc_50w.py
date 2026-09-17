import math
import os
import matplotlib
# Prefer TkAgg (tkinter) para janelas interativas no Windows; fallbacks em seguida
for _backend in ('TkAgg', 'Qt5Agg', 'WXAgg', 'Agg'):
    try:
        matplotlib.use(_backend)
        break
    except Exception:
        continue
import matplotlib.pyplot as plt
import time


class PEMFCSimulator:
    def __init__(self):
        # --- Constantes Físicas ---
        self.R = 8.314  # Constante dos Gases Ideais [J/(mol.K)]
        self.F = 96485  # Constante de Faraday [C/mol]

        # --- Parâmetros do Usuário/Ambiente ---
        self.temp_amb_c = 25  # 25°C Temperatura Ambiente [°C]
        # Temperatura de Operação do Stack (Crucial para a eficiência)
        self.temp_stack_k = 273.15 + 55  # ~55°C é um valor comum para PEMFC
        self.temp_amb_k = 273.15 + self.temp_amb_c
        self.umidade_relativa = 0.70  # 70%
        self.pressao_atm = 101325  # Pressão atmosférica padrão [Pa]

        # --- Parâmetros do Tanque ---
        self.vol_tanque = 0.007  # 7 Litros em [m3]
        self.pressao_tanque_bar = 300
        self.pressao_regulada_bar = 0.6  # Pressão de entrada no anodo [bar]

        # --- Parâmetros do Stack (Estimativa) ---
        self.num_celulas = 18  # Células em série (para operar em ~12V)
        self.area_ativa = 15.0  # Área da célula [cm2]

        # Cargas Parasitas (2 Ventoinhas @ 12V, 0.12A cada)
        self.potencia_ventoinhas = 2 * (12.0 * 0.12)  # ~2.88 Watts

        # --- Listas para Plotagem ---
        self.correntes = []
        self.tensoes = []
        self.potencias_liq = []

    def calcular_massa_h2(self):
        """Calcula a massa de H2 no tanque considerando Z (gás real)."""
        z_factor = 1.18
        pressure_pa = self.pressao_tanque_bar * 100000
        mols = (pressure_pa * self.vol_tanque) / (z_factor * self.R * self.temp_amb_k)
        massa_molar_h2 = 2.016  # g/mol
        massa_total_g = mols * massa_molar_h2
        return massa_total_g

    def pressao_parcial_oxigenio(self):
        """Calcula a pressão parcial de O2 na entrada do Stack."""
        p_sat = 0.61078 * math.exp((17.27 * self.temp_amb_c) / (self.temp_amb_c + 237.3)) * 1000
        p_vapor = self.umidade_relativa * p_sat
        p_ar_seco = self.pressao_atm - p_vapor
        p_o2 = 0.21 * p_ar_seco
        return p_o2

    def modelo_polarizacao(self, corrente_a):
        """Simula a tensão do Stack (VxI) com perdas de ativação, ôhmica e concentração."""
        if corrente_a <= 0:
            return self.num_celulas * 0.96, 0.0

        densidade_corrente = corrente_a / self.area_ativa  # A/cm2
        e_nernst = 1.229 - (0.85e-3 * (self.temp_stack_k - 298.15))
        v_act = 0.055 * math.log(densidade_corrente * 1000) if densidade_corrente > 0.001 else 0
        resistencia_interna = 0.25  # ohm.cm2
        v_ohm = densidade_corrente * resistencia_interna
        v_conc = 0.0
        if densidade_corrente > 0.6:
            v_conc = 0.05 * math.exp(3 * (densidade_corrente - 0.6))

        v_celula = e_nernst - v_act - v_ohm - v_conc
        v_stack = self.num_celulas * v_celula
        potencia_bruta = v_stack * corrente_a
        carga_parasita = self.potencia_ventoinhas if corrente_a > 0.5 else 0
        potencia_liquida = potencia_bruta - carga_parasita
        return max(0, v_stack), max(0, potencia_liquida)

    def plotar_curvas(self):
        """Gera o gráfico de Polarização (VxI) e Potência (PxI)."""
        if not self.correntes:
            print("Nenhum dado para plotar. Execute a simulação primeiro.")
            return

        try:
            fig, ax1 = plt.subplots(figsize=(10, 6))
        except Exception as e:
            print(f"⚠️  Falha ao criar a figura com backend atual ({matplotlib.get_backend()}): {e}")
            print("ℹ️  Tentando mudar o backend para 'Agg' e salvar o PNG sem interface gráfica...")
            try:
                matplotlib.pyplot.switch_backend('Agg')
                fig, ax1 = plt.subplots(figsize=(10, 6))
            except Exception as e2:
                print(f"⚠️  Falha ao criar figura com 'Agg': {e2}")
                return
        color = 'tab:blue'
        ax1.set_xlabel('Corrente (I) [A]')
        ax1.set_ylabel('Tensão (V) [V]', color=color)
        ax1.plot(self.correntes, self.tensoes, color=color, label='Tensão do Stack (V)', linewidth=2)
        ax1.tick_params(axis='y', labelcolor=color)
        ax1.grid(True, linestyle='--', alpha=0.6)

        ax2 = ax1.twinx()
        color = 'tab:red'
        ax2.set_ylabel('Potência Líquida (P) [W]', color=color)
        ax2.plot(self.correntes, self.potencias_liq, color=color, linestyle='-',
                 label='Potência Líquida (W)', linewidth=2)
        ax2.tick_params(axis='y', labelcolor=color)

        p_max = max(self.potencias_liq)
        i_mpp = self.correntes[self.potencias_liq.index(p_max)]
        v_mpp = self.tensoes[self.potencias_liq.index(p_max)]
        ax2.plot(i_mpp, p_max, 'go', markersize=10, label=f'MPP ({p_max:.1f}W @ {i_mpp:.1f}A)')

        diffs = [abs(p - 50.0) for p in self.potencias_liq]
        idx_nom = diffs.index(min(diffs))
        i_nom = self.correntes[idx_nom]
        v_nom = self.tensoes[idx_nom]
        p_nom = self.potencias_liq[idx_nom]
        ax2.plot(i_nom, p_nom, 'bs', markersize=10, label=f'Nominal ({p_nom:.1f}W @ {i_nom:.1f}A)')

        ax1.axvline(x=i_mpp, color='gray', linestyle=':', linewidth=1)
        ax1.axhline(y=v_mpp, color='gray', linestyle=':', linewidth=1)
        ax2.axhline(y=p_max, color='gray', linestyle=':', linewidth=1)

        plt.title('Curvas de Polarização e Potência do Stack de 50W (18 Células)', fontsize=13, fontweight='bold')
        fig.tight_layout()

        handles, labels = ax1.get_legend_handles_labels()
        handles2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(handles + handles2, labels + labels2, loc='lower left', fontsize=10, framealpha=0.95)

        caminho_script = os.path.dirname(os.path.abspath(__file__))
        caminho_png = os.path.join(caminho_script, "curva_pemfc.png")
        plt.savefig(caminho_png, dpi=150, bbox_inches='tight')
        print(f"\n✅ Gráfico salvo com sucesso em:")
        print(f"   {caminho_png}")

        backend_atual = matplotlib.get_backend()
        print(f"ℹ️  Backend gráfico em uso: {backend_atual}")
        if backend_atual.lower() != 'agg':
            try:
                plt.show()
            except Exception as e:
                print(f"⚠️  Não foi possível abrir a janela gráfica ({e}).")
                print("   A imagem foi salva; abra 'curva_pemfc.png' manualmente se necessário.")
        else:
            print("ℹ️  Ambiente sem suporte a janela gráfica. Abra o arquivo PNG gerado.")

    def executar(self):
        massa_h2 = self.calcular_massa_h2()
        print(f"--- Configuração Inicial ---")
        print(f"Tanque Tipo IV 7L @ 300 bar")
        print(f"Massa estimada de H2: {massa_h2:.2f} g")
        print(f"Umidade Relativa: {self.umidade_relativa*100}% | Temp: {self.temp_amb_c}°C")
        print(f"Carga Parasita (Ventoinhas): {self.potencia_ventoinhas:.2f} W")
        print("-" * 30)

        melhor_ponto_max = {'p': 0, 'v': 0, 'i': 0}
        ponto_nominal = {'p': 0, 'v': 0, 'i': 0}

        step = 0.05
        current_scan = step
        # Verificar se o backend é interativo
        interactive_backend = matplotlib.get_backend().lower() != 'agg'

        if interactive_backend:
            plt.ion()
            fig, ax1 = plt.subplots(figsize=(10, 6))
            ax2 = ax1.twinx()
            ax1.set_xlabel('Corrente (I) [A]')
            ax1.set_ylabel('Tensão (V) [V]', color='tab:blue')
            ax2.set_ylabel('Potência Líquida (P) [W]', color='tab:red')

            line_v, = ax1.plot([], [], color='tab:blue', linewidth=2)
            line_p, = ax2.plot([], [], color='tab:red', linewidth=2)

            while current_scan < 10.0:
                volts, pot_liq = self.modelo_polarizacao(current_scan)
                v_por_celula = volts / self.num_celulas if self.num_celulas else 0
                if v_por_celula < 0.5:
                    break

                self.correntes.append(current_scan)
                self.tensoes.append(volts)
                self.potencias_liq.append(pot_liq)

                if pot_liq > melhor_ponto_max['p']:
                    melhor_ponto_max = {'p': pot_liq, 'v': volts, 'i': current_scan}

                if abs(pot_liq - 50.0) < abs(ponto_nominal['p'] - 50.0):
                    ponto_nominal = {'p': pot_liq, 'v': volts, 'i': current_scan}

                # Atualizar linhas e eixos
                line_v.set_data(self.correntes, self.tensoes)
                line_p.set_data(self.correntes, self.potencias_liq)
                ax1.relim(); ax1.autoscale_view()
                ax2.relim(); ax2.autoscale_view()
                fig.canvas.draw()
                fig.canvas.flush_events()
                plt.pause(0.05)

                current_scan += step

            plt.ioff()
            plt.show()
        else:
            # Non-interactive: coletar dados e gerar PNG ao final
            while current_scan < 10.0:
                volts, pot_liq = self.modelo_polarizacao(current_scan)
                v_por_celula = volts / self.num_celulas if self.num_celulas else 0
                if v_por_celula < 0.5:
                    break

                self.correntes.append(current_scan)
                self.tensoes.append(volts)
                self.potencias_liq.append(pot_liq)

                if pot_liq > melhor_ponto_max['p']:
                    melhor_ponto_max = {'p': pot_liq, 'v': volts, 'i': current_scan}

                if abs(pot_liq - 50.0) < abs(ponto_nominal['p'] - 50.0):
                    ponto_nominal = {'p': pot_liq, 'v': volts, 'i': current_scan}

                current_scan += step

        print(f"\n--- Resultados da Simulação ---")
        print(f"\n[PONTO MÁXIMO (Pico Suportável - MPP)]")
        print(f"Potência Líquida Máxima: {melhor_ponto_max['p']:.2f} W")
        print(f"Tensão no Stack (Vmax):  {melhor_ponto_max['v']:.2f} V")
        print(f"Corrente Máxima (Imax):  {melhor_ponto_max['i']:.2f} A")

        print(f"\n[PONTO NOMINAL (Operação 50W)]")
        print(f"Potência Líquida: {ponto_nominal['p']:.2f} W")
        print(f"Tensão no Stack:  {ponto_nominal['v']:.2f} V")
        print(f"Corrente:         {ponto_nominal['i']:.2f} A")

        energia_total_wh = massa_h2 * 33.3
        energia_eletrica_disponivel = energia_total_wh * 0.5
        tempo_horas = energia_eletrica_disponivel / ponto_nominal['p'] if ponto_nominal['p'] > 0 else 0

        print(f"\n--- Autonomia Estimada ---")
        print(f"Com carga constante no Ponto Nominal ({ponto_nominal['p']:.1f}W):")
        print(f"Tempo de uso: {tempo_horas:.1f} horas (aproximadamente)")

        # --- Geração do Gráfico ---
        # Se já plotamos em tempo real com backend interativo, não chamar o plot final
        try:
            interactive_backend = matplotlib.get_backend().lower() != 'agg'
        except Exception:
            interactive_backend = False

        if not interactive_backend:
            self.plotar_curvas()


if __name__ == '__main__':
    sim = PEMFCSimulator()
    sim.executar()