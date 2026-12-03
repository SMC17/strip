# Surrogate eval rigor on measured polars (strip, UIUC LSAT)

**Measured data.** 4225 attached-flow points from 320 clean polars, 64 airfoils, 28 designer families, chord Re 1e5–5.5e5 (UIUC LSAT vol 1–6, fetched at use time, GPL, not committed; only derived statistics are). Inputs t/c, camber, α, log₁₀Re; targets C_l and C_d×10². MLP(32 tanh), 400 training rows, 5 seeds × 3 sampling designs.

| target / held-out | split | RMSE mean ± sd (sd over splits: seeds, or held-out groups) | R² mean (per split, then averaged) | seed-spread sd | RMSE by sampling design |
|---|---|---|---|---|---|
| CL/airfoil/n400 | random | 0.069 ± 0.004 | 0.984 | 0.002 | maximin 0.065, random 0.070, sobol_nearest 0.072 |
| CL/airfoil/n400 | group | 0.083 ± 0.064 | 0.956 | 0.003 | maximin 0.079, random 0.084, sobol_nearest 0.085 |
| CL/family/n400 | random | 0.069 ± 0.004 | 0.984 | 0.002 | maximin 0.065, random 0.070, sobol_nearest 0.072 |
| CL/family/n400 | group | 0.104 ± 0.084 | 0.931 | 0.005 | maximin 0.097, random 0.105, sobol_nearest 0.109 |
| CD_x100/airfoil/n400 | random | 1.117 ± 0.233 | 0.344 | 0.045 | maximin 0.940, random 1.051, sobol_nearest 1.360 |
| CD_x100/airfoil/n400 | group | 1.266 ± 0.801 | -0.988 | 0.082 | maximin 1.122, random 1.115, sobol_nearest 1.561 |
| CD_x100/family/n400 | random | 1.117 ± 0.233 | 0.344 | 0.045 | maximin 0.940, random 1.051, sobol_nearest 1.360 |
| CD_x100/family/n400 | group | 1.519 ± 0.891 | -1.132 | 0.055 | maximin 1.377, random 1.414, sobol_nearest 1.767 |
| CL/airfoil/n1500 | random | 0.063 ± 0.004 | 0.987 | 0.004 | random 0.063 |
| CL/airfoil/n1500 | group | 0.077 ± 0.064 | 0.961 | 0.001 | random 0.077 |
| CD_x100/airfoil/n1500 | random | 0.695 ± 0.043 | 0.743 | 0.043 | random 0.695 |
| CD_x100/airfoil/n1500 | group | 0.904 ± 0.756 | -0.209 | 0.095 | random 0.904 |

Family hold-out RMSE ÷ random-split RMSE: CL/airfoil/n400 **1.20×**, CL/family/n400 **1.50×**, CD_x100/airfoil/n400 **1.13×**, CD_x100/family/n400 **1.36×**, CL/airfoil/n1500 **1.22×**, CD_x100/airfoil/n1500 **1.30×**.

Untrained references on 4043 of the same points (gym oracle declines cambers above its range):

| reference | C_l RMSE | C_d×10² RMSE |
|---|---|---|
| mean predictor | 0.542 | 1.409 |
| gym section | 0.094 | 0.904 |
| neuralfoil small | 0.070 | 0.750 |

## Sensitivity mismatch (measured ∂/∂α secant slopes vs surrogate slope, held-out points)

| target / held-out | split | median rel. slope error | wrong-sign share | slope pairs (total) |
|---|---|---|---|---|
| CL/airfoil/n400 | random | 0.12 | 0.0% | 3721 |
| CL/airfoil/n400 | group | 0.13 | 0.0% | 3721 |
| CL/family/n400 | random | 0.12 | 0.0% | 3721 |
| CL/family/n400 | group | 0.15 | 0.0% | 3721 |
| CD_x100/airfoil/n400 | random | 1.10 | 25.4% | 3721 |
| CD_x100/airfoil/n400 | group | 1.37 | 28.0% | 3721 |
| CD_x100/family/n400 | random | 1.10 | 25.4% | 3721 |
| CD_x100/family/n400 | group | 1.44 | 30.7% | 3721 |
| CL/airfoil/n1500 | random | 0.10 | 0.0% | 3721 |
| CL/airfoil/n1500 | group | 0.12 | 0.0% | 3721 |
| CD_x100/airfoil/n1500 | random | 0.58 | 16.3% | 3721 |
| CD_x100/airfoil/n1500 | group | 0.87 | 20.2% | 3721 |

Capacity probe (random split, random design, 3 seeds; RMSE mean ± sd): is the error data- or feature-limited?

| target / hidden / n_train | RMSE |
|---|---|
| CL/hidden32/n400 | 0.071 ± 0.002 |
| CL/hidden32/n1500 | 0.063 ± 0.004 |
| CL/hidden32/n3000 | 0.062 ± 0.003 |
| CL/hidden64/n400 | 0.075 ± 0.003 |
| CL/hidden64/n1500 | 0.062 ± 0.005 |
| CL/hidden64/n3000 | 0.059 ± 0.004 |
| CD_x100/hidden32/n400 | 1.053 ± 0.132 |
| CD_x100/hidden32/n1500 | 0.695 ± 0.043 |
| CD_x100/hidden32/n3000 | 0.633 ± 0.078 |
| CD_x100/hidden64/n400 | 1.238 ± 0.105 |
| CD_x100/hidden64/n1500 | 0.664 ± 0.078 |
| CD_x100/hidden64/n3000 | 0.595 ± 0.078 |

Hardest held-out groups (RMSE, mean over seeds and designs):

* CL/airfoil/n400: M06-13-128 0.344, FX63-137 0.321, ESA 0.225, GOE417A 0.172, S1223 0.159 (median over groups 0.067)
* CL/family/n400: M 0.344, FX 0.333, ESA 0.225, GOE 0.172, TRAINER 0.156 (median over groups 0.070)
* CD_x100/airfoil/n400: FX63-137 3.742, M06-13-128 3.287, DH4009 2.648, GOE417A 2.335, LRN1007 2.178 (median over groups 1.003)
* CD_x100/family/n400: FX 3.691, M 3.287, DH 2.648, GOE 2.335, LRN 2.178 (median over groups 1.301)
* CL/airfoil/n1500: FX63-137 0.375, M06-13-128 0.318, ESA 0.219, S1223 0.182, GM15 0.144 (median over groups 0.062)
* CD_x100/airfoil/n1500: FX63-137 3.385, M06-13-128 3.194, S1210 2.112, NACA6409 2.084, DH4009 2.072 (median over groups 0.569)

Reading and limits: measured low-Re polars scatter by ~0.01–0.02 in C_d between tunnels, the measured slopes are secants of noisy points, and t/c + camber do not identify an airfoil, so some error is irreducible with these inputs. The numbers are for a surrogate of *measured sections* in this Reynolds band, not for 3-D wings, and they are not a validation of the gym oracle (see `neuralfoil_polar_validation.md` for that). No FAA / airworthiness claim.
