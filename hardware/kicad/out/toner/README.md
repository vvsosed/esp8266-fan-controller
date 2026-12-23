# Factory board toner sheets: read this before etching

**Etched and soldered the usual way, this board will not power up.** To make a board at home, use the home-made one in
`hardware/stamp/` (retired, but complete; the README's "Home-made board" section says how to make its sheets).

This layout relies on plated holes, which a home-made board doesn't have. Without them, tracks on the front that end
under a part stay open, among them the 12 V to the Mini-360. If you etch it anyway:

- Solder every leg that has copper on the front on both sides, including those under the headers, fan connectors,
  terminal block, button and Mini-360: mount these parts raised, or add jumper wires.
- Fit and solder a wire through each of the 24 vias. Their pads are 0.8 mm wide, so drill 0.4 mm. Three are under the
  ESP-12F: fit those first, trim them flat and insulate them from the module.
- The finest tracks are 0.85 mm and the finest gaps 0.25 mm. The two sides must line up to about 0.2 mm.
- Check every track, and check for shorts between 12 V, 3.3 V and ground, with a meter before powering up.

Print at 100 % and don't mirror: `front` is mirrored already, and `back` is right as it looks. Both 50 mm bars must
measure 50 mm.

These files were last made on 2026-12-23, from the layout with 1.0 mm signal tracks. No script or test keeps them current: if
`fan_controller.kicad_pcb` has changed since, don't use them.
