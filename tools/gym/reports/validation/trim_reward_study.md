# Trim-at-required-CL reward vs fixed-alpha reward

Hill-climb (8 candidates/step) from the same parents and RNG under each reward. Trimmed L/D is wing-alone L1 (NeuralFoil section + lifting-line) at 22 m/s, 5 kg (conventions).

| reward used for search | median fixed-alpha L/D gain | median trimmed cruise L/D gain | median final alpha (deg) |
|---|---|---|---|
| fixed_alpha | +74.6% | -33.7% | 2.58 |
| trim_cl | -0.5% | +19.1% | 1.70 |

Per parent:

| parent | mode | alpha parent→child | fixed-alpha gain | trimmed gain |
|---|---|---|---|---|
| 0 | fixed_alpha | 2.0→1.05 | +194.3% | -22.5% |
| 0 | trim_cl | 2.0→-3.64 | -157.0% | +22.4% |
| 1 | fixed_alpha | 3.0→2.39 | +68.1% | -24.4% |
| 1 | trim_cl | 3.0→1.95 | +43.1% | +18.1% |
| 2 | fixed_alpha | 3.0→2.78 | +81.0% | -43.1% |
| 2 | trim_cl | 3.0→5.32 | -11.0% | +20.0% |
| 3 | fixed_alpha | 2.0→3.24 | +63.2% | -50.4% |
| 3 | trim_cl | 2.0→1.46 | +10.0% | +17.3% |
