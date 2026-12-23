# Retired

This home-made version of the board was retired on 2026-12-23. Only the factory board in `hardware/kicad/` is developed now.

The files stay as they were at commit `150ea2b`, the last one whose tests passed for this board. Later circuit changes
don't reach them, and CI no longer tests them. The committed board can still be built: see "Home-made board" in the main README.

The scripts here use the factory board's code and circuit data, which move on, so run them from that commit, with KiCad 10.0.9:

    git switch --detach 150ea2b
