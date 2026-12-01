# Safety circuit timing model

`sim.py` is a time-stepped logic and timing model (5 µs step) of the v1.1 watchdog cut circuit: the MAX6746 watchdog, the latch, the AND gate and the override switch. It checks that a stopped life pulse cuts the dose signal inside the limit at the typical, minimum and maximum timing corners.

Result (17 Nov 2026): all 27 functional checks pass at all three corners. One design limit and three document errors are listed in `RESULTS.md`. Raw numbers are in `results.json` and waveforms in `waves.png`.

Run: `python3 sim.py` (needs numpy and matplotlib). The model does not cover breadboard parasitics, supply noise or ESD damage. The bench logs in `docs/data/` are the measured counterpart.
