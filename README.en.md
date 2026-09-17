# PEMFC Fuel Cell Simulations in Python

**Language / Idioma:** [Português (Brasil)](README.md) | **English**

Simulations developed with AI assistance. This is an experimental work in progress (WIP) undergoing validation; results have not yet been fully verified.

A repository for studying **proton exchange membrane fuel cells (PEMFCs)**, with **50 W** and **1 kW** reference models.

The programs support the study of polarization curves, electrical power, hydrogen consumption and, in the 1 kW model, thermal behavior and power conditioning through a DC-DC converter. The stated power ratings are reference settings for the models; calculated values depend on the parameters and operating conditions.

## Available simulators

| File | Model | Main features |
| --- | --- | --- |
| [simulacao_beti_pemfc_50w.py](simulacao_beti_pemfc_50w.py) | 50 W reference stack | Voltage and power curves, identification of the point closest to 50 W, maximum power within the sweep, and estimated operating time. |
| [simulacao_Qwen_pemfc_50w.py](simulacao_Qwen_pemfc_50w.py) | 50 W reference stack | Curves updated during the sweep in graphical mode, and PNG generation in the non-interactive workflow. |
| [pemfc_simulator_1kw.py](pemfc_simulator_1kw.py) | 1 kW reference system | Tkinter interface, adjustable output voltage from 24 to 48 V, temperature evolution, cooling fans, a Buck converter model, and comparison with experimental curves. |

## Requirements and installation

- Python 3 with **Tkinter/Tcl/Tk** support for the graphical interface.
- **NumPy** and **Matplotlib** libraries.
- VS Code with the Python extension, if used to run the programs.

In the VS Code terminal, using the same Python environment selected to run the files, install the dependencies:

```bash
python -m pip install numpy matplotlib
```

To check whether Tkinter is available:

```bash
python -m tkinter
```

This command should open a demonstration window. If the module is missing, install or enable Tcl/Tk support in your Python installation. The 1 kW program also imports Tkinter in its command-line modes.

## Running in VS Code

1. Open the repository folder through **File → Open Folder**.
2. Use **Python: Select Interpreter** in the Command Palette to select the environment containing the installed dependencies.
3. Open the desired simulation file.
4. Click **Run Python File** to run it.

You can also run the scripts from a terminal opened in the repository folder:

```bash
python simulacao_beti_pemfc_50w.py
```

```bash
python simulacao_Qwen_pemfc_50w.py
```

```bash
python pemfc_simulator_1kw.py
```

In the 1 kW simulator, set the voltage and duration in the window, then click **EXECUTAR SIMULAÇÃO** (Run simulation). The interface also provides **CURVA POLARIZAÇÃO** (Polarization curve), **VALIDAR CSV** (Validate CSV), and **CALIBRAR CSV** (Calibrate CSV). The application interface remains in Portuguese.

In the Qwen version, the interactive window may remain open after the sweep; close it to let the program continue and display the summary in the terminal. The `curva_pemfc.png` file is saved in the non-interactive workflow; the current interactive workflow does not save it automatically.

## What the models represent

The cell voltage is calculated from a reversible voltage and electrochemical losses:

```text
V_cell  = E_Nernst − η_activation − η_ohmic − η_concentration
V_stack = number_of_cells × V_cell
P_stack = V_stack × I_stack
```

### 50 W models

Both versions use 18 cells in series, an active area of 15 cm² per cell, and a stack temperature of 55 °C by default. The current sweep generates voltage and net power curves, subtracting the fan load according to the implemented rule.

The operating time estimate assumes a 7-liter tank at 300 bar, a fixed compressibility factor, and an electrical efficiency of 50%. Parameters are defined in each class's `__init__` method. Some declared environmental parameters are not coupled to the current polarization equation; the presence of a parameter in the code does not mean that it affects every output.

### 1 kW model

The simulator includes:

- Selection of the number of cells based on the desired voltage.
- Activation, electrical resistance, and mass transport losses.
- Temperature evolution using explicit Euler integration.
- A cooling and fan control model.
- Hydrogen flow rate estimation.
- A three-phase interleaved synchronous Buck converter model, with estimates of losses, efficiency, ripple, active phases, and the ZVS condition.

The converter is represented through simplified behavior and loss calculations. The ZVS indicator is a model estimate; the program does not resolve the waveforms of individual semiconductor switching events.

## Polarization curves, comparison, and calibration

Run the following commands from the repository folder.

**Generate a polarization curve as a PNG:**

```bash
python pemfc_simulator_1kw.py --polarization --target-voltage 24 --polarization-temp-c 80
```

**Compare the model with the included experimental CSV:**

```bash
python pemfc_simulator_1kw.py --validate dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv --target-voltage 24
```

**Fit the parameters to the experimental curve:**

```bash
python pemfc_simulator_1kw.py --calibrate dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv --target-voltage 24
```

**View the available options:**

```bash
python pemfc_simulator_1kw.py --help
```

Depending on the selected mode, the program writes PNG plots, CSV tables, error metrics, Markdown reports, and calibrated parameters to `resultados_validacao/`. Use `--output-dir another_folder` to keep new runs separate; files with the same names may be overwritten.

Calibration generates a comparison using the fitted parameters and saves those parameters as a CSV. It does not automatically change the default parameters in the code or apply the fit to subsequent transient simulation runs.

The CSV format and procedure details are documented in [VALIDACAO_PEMFC.md](VALIDACAO_PEMFC.md) (in Portuguese).

## Data and interpretation of results

- `dados/curva_experimental_pemfc_1kw_template.csv`: a sample file for testing the comparison workflow. **It must not be treated as experimental evidence.**
- `dados/curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv`: an experimental curve whose source, conditions, attribution, and license are documented in [FONTE_DADOS_REAIS_PEMFC.md](dados/FONTE_DADOS_REAIS_PEMFC.md) (in Portuguese).
- `dados/fontes_abertas/Cell_11.zip`: the source archive identified in the data documentation.
- `resultados_validacao/`: local outputs from comparison and calibration procedures; the presence of these files does not, by itself, demonstrate validation of the complete system.

Comparison with an experimental curve evaluates the cell voltage fit under the conditions of that dataset. A good fit to the same curve used for calibration does not constitute independent validation of the model, the 1 kW stack, the thermal dynamics, or the converter.

These models are intended for study and development. Estimates of power, operating time, efficiency, and ZVS need to be checked against measurements and the operating conditions of the equipment being modeled.

## File organization

```text
.
├── README.md
├── README.en.md
├── simulacao_beti_pemfc_50w.py
├── simulacao_Qwen_pemfc_50w.py
├── pemfc_simulator_1kw.py
├── VALIDACAO_PEMFC.md
├── dados/
│   ├── FONTE_DADOS_REAIS_PEMFC.md
│   ├── curva_experimental_pemfc_1kw_template.csv
│   ├── curva_experimental_pemfc_real_schneider_cell11_rh100_80c.csv
│   └── fontes_abertas/
│       └── Cell_11.zip
└── resultados_validacao/
```

To publish on GitHub, upload `README.md` and `README.en.md` along with the scripts, data, and documentation you wish to share, preserving their relative paths. Python environment folders such as `.venv/` and cache files such as `__pycache__/` are not required to use the repository.

## Attribution and licensing

See the script headers for existing references and credits. Attribution and licensing information for the experimental data must accompany its redistribution, as described in the documentation under `dados/`.

There is currently no `LICENSE` file in this project folder. The experimental data license does not determine the license of the simulator code.
