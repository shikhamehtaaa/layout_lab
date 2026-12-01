from core.checker import Box, check_layout
from core.models import Opening, Room


def room_10x10():
    return Room(width_in=120, length_in=120, ceiling_in=144,
                openings=[Opening(kind="door", wall="south", offset_in=6, width_in=32)])


def box(label, cat, x, y, w, d, h=30):
    return Box(label, label, cat, x, y, w, d, h)


def test_sofa_against_north_wall_fits():
    r = check_layout(room_10x10(), [box("sofa", "sofa", 30, 86, 72, 34)])
    assert r.ok, r.errors


def test_overlap_is_an_error():
    r = check_layout(room_10x10(), [box("sofa", "sofa", 30, 86, 72, 34),
                                    box("table", "coffee_table", 40, 80, 40, 20)])
    assert not r.ok and any("overlaps" in e for e in r.errors)


def test_rug_may_sit_under_furniture():
    r = check_layout(room_10x10(), [box("rug", "rug", 30, 30, 60, 84, 0.5),
                                    box("sofa", "sofa", 30, 86, 72, 34)])
    assert r.ok, r.errors


def test_outside_room_is_an_error():
    r = check_layout(room_10x10(), [box("sofa", "sofa", 60, 86, 72, 34)])
    assert any("sticks out" in e for e in r.errors)


def test_door_swing_blocked():
    r = check_layout(room_10x10(), [box("chair", "armchair", 10, 5, 28, 28)])
    assert any("door" in e for e in r.errors)


def test_taller_than_ceiling():
    r = check_layout(room_10x10(), [box("shelf", "bookshelf", 0, 100, 30, 12, h=150)])
    assert any("ceiling" in e for e in r.errors)


def test_coffee_table_too_far_warns():
    r = check_layout(room_10x10(), [box("sofa", "sofa", 30, 86, 72, 34),
                                    box("table", "coffee_table", 46, 40, 40, 20)])
    assert any("from the sofa" in w for w in r.warnings)


def test_poche_clearance_warning_between_sofa_and_table():
    # 8" gap: below Poché's 14" coffee table clearance but not touching
    r = check_layout(room_10x10(), [box("sofa", "sofa", 30, 86, 72, 34),
                                    box("table", "coffee_table", 46, 58, 40, 20)])
    assert any("Poché" in w for w in r.warnings)
