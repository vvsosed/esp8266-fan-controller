// One stamp of the home-made board: one side's copper raised on a base plate, to ink and press face down on the
// copper-clad board before etching. The copper outlines are out/copper.scad, written by relief.py; this file is
// kept by hand. Both models: python3 stamp_gen.py --stl. One: openscad -D 'side="back"' -o back.stl stamp.scad
//
// Seen from above, the model is the stamp's face: the front stamp carries the front copper mirrored, the back stamp
// the back copper as KiCad's canvas draws it. Printed as it lies, base on the bed.

side = "front";     // "front" or "back": the side whose copper the stamp carries
relief = 1.5;       // mm the copper stands above the base
base = 3;           // mm: the base plate's thickness; its outline is the board's
guide = 3.2;        // mm: a hole this wide over each mounting hole, so M3 screws through them line the stamp up
corner = 5;         // mm along each edge the base is cut off over the board's top-left corner: the guide holes alone
                    // would let a stamp go on turned by 180 degrees
engrave = 0.6;      // mm: how deep FRONT or BACK is cut into the underside
grow = 0;           // mm the copper's outline moves out (negative: in), to make up for ink that spreads
assert(abs(grow) <= 0.25, "grow beyond 0.25 mm closes the 1 mm gaps or thins the 1 mm pads");

include <out/copper.scad>

front = side == "front";
assert(front || side == "back", "side is front or back");

// The copper, its outline moved by `grow`. delta keeps the corners as they are and adds no points, where r would
// round every convex one; the copper's curves are already chords within 5 um of the curve.
module copper() {
    if (grow == 0) {
        if (front) front_copper(); else back_copper();
    } else {
        offset(delta = grow) if (front) front_copper(); else back_copper();
    }
}

// The base's outline: the board, less the corner and the guide holes. The corner's triangle reaches 1 mm past the
// board's edges, so no edge of it lies on one of the board's; scale() turns it into the board from whichever corner.
module plate() {
    c = front ? CORNER_FRONT : CORNER_BACK;
    difference() {
        square(BOARD);
        translate(c) scale([c[0] == 0 ? 1 : -1, c[1] == 0 ? 1 : -1])
            polygon([[-1, -1], [corner + 1, -1], [-1, corner + 1]]);
        for (h = front ? HOLES_FRONT : HOLES_BACK)
            translate(h) circle(d = guide, $fn = 64);
    }
}

// FRONT or BACK, mirrored so that it reads looking at the underside.
module label() {
    translate(BOARD / 2) mirror([1, 0])
        text(front ? "FRONT" : "BACK", size = 10, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
}

// Every part is a 2-D shape extruded once, and only the label is cut in 3-D: CGAL, which OpenSCAD 2021 renders with,
// is slow on anything more.
difference() {
    linear_extrude(base) plate();
    translate([0, 0, -1]) linear_extrude(engrave + 1) label();
}
color("darkorange") translate([0, 0, base]) linear_extrude(relief) copper();     // the colour shows in previews only
