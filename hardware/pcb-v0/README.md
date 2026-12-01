# Custom board v0: layout and self-check

A carrier board for the ESP32-S3 module with the watchdog cut circuit, drawn as a KiCad file by a script. It has not been fabricated.

| File | What it is |
|---|---|
| `gen_pcb.py` | Writes `twincare_cut_v0.kicad_pcb`, `netlist.csv` and `bom.csv` |
| `check_pcb.py` | Checks the board file against the netlist and simple design rules and writes `check_report.txt` |
| `check_report.txt` | 15 of 15 checks pass: nets match, every net connected, clearance at least 0.20 mm, track widths, edge clearance, the ARM net kept off the module rows |
| `fig_pcb_v0.py` | Draws `pcb_v0_top.png` from the board file |

Not checked here: the ground zone fill and KiCad's own design rule check. Both run in KiCad before any order.
