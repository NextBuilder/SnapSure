import pytest

from snapsure.model import grade, grip, label, sticky


def test_labels_follow_u1_numbering():
    assert [label(n) for n in ("extruder", "extruder1", "extruder2", "extruder3")] == ["T1", "T2", "T3", "T4"]
    assert label("bed") == "—"


@pytest.mark.parametrize(
    ("park", "active", "grab", "kind"),
    [
        (False, False, True, "pogo"),
        (False, False, False, "detached"),
        (True, True, True, "seating"),
        (True, False, False, "docked"),
        (False, True, True, "attached"),
    ],
)
def test_grip_matches_firmware_pin_rules(park, active, grab, kind):
    assert grip({"park_pin": park, "active_pin": active, "grab_valid_pin": grab}) == kind


@pytest.mark.parametrize(
    ("score", "expected"), [(100, "healthy"), (85, "healthy"), (84.9, "watch"), (65, "watch"), (64.9, "service"), (0, "service")]
)
def test_grades(score, expected):
    assert grade(score) == expected


def test_sticky_grade_does_not_flicker_on_the_line():
    assert sticky(84, "healthy") == "healthy"
    assert sticky(81, "healthy") == "watch"
    assert sticky(85.5, "watch") == "watch"
    assert sticky(89, "watch") == "healthy"
    assert sticky(60, "watch") == "service"
