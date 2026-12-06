# A home-made variant of the board, for 3D-printed resist stamps

Date: 2026-12-05. Status: approved by the user on 2026-12-05; reviewed by a second reader, no open questions.

## Intent

A second board for the same controller that can be made at home: two stamps printed on an FDM printer put resist ink on a two-sided copper-clad blank, the blank is etched and drilled by hand, and the parts are soldered in. The circuit and the firmware are the ones of the factory board in `hardware/kicad/`.

Why: the factory board's copper is far too fine for a printed stamp (0.3 mm tracks, 0.25 mm gaps), and its vias and hole walls are plated by the fab. A stamp needs coarse copper, and a home board has no plating at all.

## Goals

- **Stamp rules.** Between copper of different nets, never less than 1.0 mm. No copper feature narrower than 1.0 mm. Tracks 2.0 mm wide or more, except the neck where a track meets a pad narrower than 2.0 mm (below).
- **Two-sided, no plating.** Every connection between the sides is something a person solders: a wire link, or a part's leg soldered on both sides.
- **Same circuit.** Parts and nets come from `hardware/kicad/netlist.py` (so from `docs/board/data.py`), with one deliberate difference: the four mounting holes are plain, not grounded.
- **Generated and checked like the factory board.** A script writes the KiCad project; KiCad's own rule check and tests enforce the rules above; the generated files are committed; CI runs the tests.
- **Printable stamps.** One model per side, the copper raised, mirrored so the print on the blank reads right.
- **A build sheet.** What to drill, where the wire links go, which legs get solder on both sides.

## Non-goals

- Any change to the factory board, its outputs, the firmware or the perfboard plan.
- A one-sided version, or a D1 mini version.
- Silkscreen and solder mask (a home board has neither).
- A drilling jig, an enclosure, advice on ink or etchant.

## Anti-goals (would make it a failure even if it "works")

- A gap under 1.0 mm between different nets anywhere, including between two pads of one part.
- Thin track beyond the necks: the 2.0 mm rule quietly becoming "mostly 2.0 mm".
- A joint nobody can solder: a front-side connection under a connector, a button, the terminal block or a standing part's body; a wire link under a part.
- The home board drifting from the factory circuit.
- The factory build, or CI, needing Freerouting or OpenSCAD.

## Constraints

- KiCad 10.0.8 (`pcbnew`, `kicad-cli`), as pinned in CI. Freerouting 2.5.0 and OpenSCAD are on the desk only.
- The ESP-12F stays, soldered by its edge pads: 1.0 mm wide, 1.0 mm apart, 15 of the 16 side pads connected. This is the finest feature of the board and the user confirmed the stamp can print it.
- Pins in 2.54 mm rows (headers, fan connectors, transistors) leave room for pads at most 1.54 mm wide across the row.
- 12 V paths carry about 1.5 A, as on the factory board.
- `main` takes pull requests only, with the `test` check green.

## Approaches

1. **Hand-written routes in the generator**, as the factory board is made. Reproducible and tested, but every track is typed in by coordinates: the slowest way to route a whole board.
2. **Freerouting routes everything.** Tried on a throwaway copy (the factory placement stretched to 100 × 70 mm): at 2.0 mm tracks it left 31 to 38 of 80 connections open, among them every ESP-12F pad, because it cannot leave 1 mm pads at 1 mm spacing with a 2 mm track. At 1.0 mm tracks it still left 3 open. Its fan-out stage also added a via at almost every one-sided pad. Not usable alone.
3. **Hand placement and fixed routes, Freerouting for the rest (chosen).** The layout file places the parts and draws what the autorouter cannot or should not decide: the ESP-12F fan-out and the 12 V and ground runs. Freerouting routes the remaining connections with vias made expensive and its fan-out stage off. Its result is saved as a routes file in the repo, so the generator and CI never run Freerouting.
4. **The user routes in KiCad's editor.** Best live feedback, but the result is no longer generated and the work lands on the user.

The user installed Freerouting and asked for it; the trial showed it needs the fixed part of approach 3.

## Design

### Where it lives

`hardware/stamp/`, a KiCad project of its own (`fan_controller_stamp`), with its own `layout.py`, generator, tests and `out/`. It reuses the factory project's modules (netlist, schematic writer, board builder, project writer) instead of copying them. How they are shared is the builder's choice; the proof that the factory board was not disturbed is its existing staleness test, which must stay green with no change to `hardware/kicad/`'s generated files.

### Copper rules

| Rule | Value |
|---|---|
| Gap between different nets (track, pad, link, hole edge) | ≥ 1.0 mm |
| Copper to board edge | ≥ 1.0 mm |
| Track width | ≥ 2.0 mm, necks excepted |
| Neck | as wide as the pad it meets, never under 1.0 mm |
| Smallest copper feature | 1.0 mm |
| Wire link | 2.5 mm pad, 0.8 mm hole |
| Ground fills | none; ground is routed as tracks |

A **neck** is the only track allowed under 2.0 mm. It starts on a pad of its own net whose narrow side is under 2.0 mm, is as wide as that side, and widens to 2.0 mm as soon as the neighbours allow. Start with a limit of 15 mm of neck per pad; the builder tightens it once the ESP-12F fan-out is drawn and reports the final number and the total length of sub-2 mm track.

Two same-net tracks may meet at any angle: a wedge that fills with ink only becomes more copper of that net.

### Pads

- Any pad with less than 1.0 mm to a neighbour is narrowed toward that neighbour until the gap is 1.0 mm, and made oval, at least 2.4 mm long the other way, so the copper lost across the row is made up along it. In 2.54 mm rows that means 1.5 mm across the row. Besides the headers, fan connectors and Q3 this catches C1 (2.5 mm pitch) and R3 (standing, 2.54 mm). Where the pin allows (0.64 mm square pins do), the hole shrinks to 1.0 mm so the ring across the row is 0.25 mm.
- Q3 (TO-220) sits in a 2.54 mm row with a 1.1 mm hole, and KiCad's library has no staggered-leg footprint for it. It keeps the row, so its ring across the row is only 0.2 mm; the oval's length carries the joint.
- The ESP-12F's six bottom pads (9 to 14, the flash pins, unused) get no copper: at the corners they are 0.86 mm from the side pads, and ink bridging two of them would short the module's flash. The schematic parity check must stay clean all the same.
- Every other pad keeps its library size if it already has 1.0 mm to its neighbours.
- The mounting holes are plain 3.2 mm holes with no copper within 3.5 mm of the centre, on both sides, so a screw head touches nothing.

### No plating

- **Back-only parts.** Parts that sit flush on the board cannot be soldered from the top: the headers J1 and J6 to J8, the fan connectors J3 to J5, the terminal block J2, the buttons SW1 and SW2, the Mini-360 U2, and the pad under the body of each standing part (D2's cathode, R3's lower leg). Their pads have copper on the back only, so nothing can connect to them on the front and the front stamp has nothing there. A front track still keeps 1.0 mm from their holes.
- **Both-side parts.** Lying resistors and D1, the TO-92s, Q3, the fuse F1 and C1 can be soldered on both sides. Their pads keep copper on both sides, and a leg soldered on both sides is a legitimate link between them.
- **Wire links** replace vias. None under any part's courtyard, none under the module. As few as the routing allows; the count is reported and then held by a test as a ceiling. Two is the floor: TX and RX run from the module's front pads to the back-only header J1 with no both-side part between.
- **Under the module** the front has only the module's pads: no track and no link, because nothing insulates the module's underside from bare copper. Back tracks may pass under it.

### Board and placement

- Target size 100 × 70 mm, four M3 holes 4 mm in from the corners. If the routing does not fit, the builder stops and reports the size it needs instead of growing the board: the blank size is the user's decision.
- Same arrangement as the factory board: the module at the top with its antenna past the edge, 12 V in on the left, fans along the bottom, sensor and serial headers on the right.
- The placement is written for 3 mm lanes (2 mm track plus 1 mm gap); the trial showed that stretching the factory placement is not enough.

### Routing

- `layout.py` holds the placement and the fixed routes: the ESP-12F fan-out (1.0 mm at the pad, widening to 2.0 mm), the 12 V nets and ground.
- An autoroute script builds the board with only the fixed routes, hands it to Freerouting (fan-out stage off, vias expensive), reads the result back and writes it as a generated routes file in the layout's own format. That file is committed. The script is run by hand when the placement or the fixed routes change; the generator and CI only read its output.
- Freerouting is a helper, not the judge. Whatever it leaves open or routes badly is fixed by adding hand routes and running it again; in the limit the board is routed by hand. The board is accepted by the checks below, not by Freerouting's report.

### Stamps

- The generator exports each side's copper as a 1:1 outline (pads solid, no drill marks) and writes an OpenSCAD file that extrudes it on a base plate. Looking at the stamp's face, the front stamp shows the front copper mirrored and the back stamp shows the back copper as KiCad's canvas draws it.
- Defaults, all parameters at the top of the OpenSCAD file: relief 1.5 mm, base 3 mm, base outline equal to the board outline, a 3.2 mm guide hole at each mounting hole (so M3 screws through pre-drilled mounting holes can line up both stamps; an edge frame works too), FRONT/BACK engraved on the back of the base, one corner of the base cut off over the same board corner on both stamps (the guide holes alone would let a stamp go on turned by 180°), and an outline offset (default 0) to compensate for ink spread.
- The outlines and the OpenSCAD file are committed. The STL files are built on request (a generator option), not on every run, because the installed OpenSCAD 2021.01 renders slowly. They are not committed: they are large, binary, and only useful on the desk with the printer.

### Build sheet

A generated text file in `out/`: the board size, a drill table (diameter, count), every wire link with its position, and every leg that must be soldered on both sides. With it go a 1:1 drill map and an assembly drawing (part outlines, references and values on the front), exported with `kicad-cli`.

### Checks

Run by the generator and the tests, in CI, with neither Freerouting nor OpenSCAD:

- KiCad's rule check clean at the rules above, no open connection, schematic parity clean.
- Every track under 2.0 mm is a neck as defined.
- No pad or link under 1.0 mm in either direction.
- Back-only pads have no front copper, and no front track ends on them.
- No link under a courtyard or the module; no front track under the module.
- The link count is at or under the recorded ceiling.
- The front stamp outline is mirrored and the back one is not, checked on a known off-centre pad.
- The committed project files and `out/` are current (the factory board's staleness test, repeated here).
- On a desk with OpenSCAD: each STL's footprint equals the board outline.

### Documentation

A "Home-made board" section in `README.md` (print, stamp, etch, drill, links, solder order) and a paragraph in `CLAUDE.md` beside the one on `hardware/kicad/`.

## Before starting

`hardware/kicad/fan_controller.kicad_pro` is modified in the working tree: KiCad has the factory project open and rewrote the file, as it does. The factory staleness test compares it with the generator's output, so it fails on the desk until `gen.py` is rerun there (which only undoes the editor's rewrite). Do that first, so the test can prove the factory board is untouched.

## Left to the builder

- How `hardware/stamp/` shares code with `hardware/kicad/`.
- The placement, the fan-out geometry, every route, the number of links.
- How Freerouting is told about fixed routes, via cost and back-only pads; how its result becomes the routes file.
- How the bottom ESP-12F pads lose their copper while parity stays clean; whether narrowed pads are edited after loading or saved as project footprints.
- The final neck limit and link ceiling, both reported.
- Where the stamp tests live and how CI discovers them.
