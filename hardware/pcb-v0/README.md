# Custom board v0: layout and self-check

This is the first layout of our own circuit board. It is a carrier board (a board that the ESP32-S3 module mounts onto) with the watchdog cut circuit on it. It puts the safety circuit on one fixed board instead of loose breadboard wires. A script draws it as a KiCad file (KiCad is free circuit board design software). The board has not been made yet.

| File | What it is |
|---|---|
| `gen_pcb.py` | Writes `twincare_cut_v0.kicad_pcb`, `netlist.csv` and `bom.csv` (the bill of materials, the parts list) |
| `check_pcb.py` | Checks the board file against the netlist (the list of what connects to what) and simple design rules, and writes `check_report.txt` |
| `check_report.txt` | 15 of 15 checks pass. They check connections against the netlist, that every connection is complete, copper gaps of at least 0.20 mm and track widths. They also check distance from the board edge, and that the ARM line stays off the module's pin rows |
| `fig_pcb_v0.py` | Draws `pcb_v0_top.png` from the board file |

Not checked here: the ground zone fill (the copper area joined to ground) and KiCad's own design rule check. Both run in KiCad before any order.
