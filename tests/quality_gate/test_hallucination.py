from groundtruth_review.quality_gate.hallucination import (
    line_in_changed_hunk,
    locate_quote_in_file,
    quote_exists,
)


def test_real_quote_is_found():
    evidence = ["def calculate_discount(self, price, promos):\n    return price"]
    assert quote_exists("def calculate_discount(self, price, promos):", evidence) is True


def test_whitespace_differences_are_ignored():
    evidence = ["rate = sum(p.rate for p in promos)"]
    # model re-joined/re-indented the quote — still the same code
    assert quote_exists("rate   =   sum(p.rate  for p in promos)", evidence) is True


def test_fabricated_quote_is_rejected():
    evidence = ["def calculate_discount(self, price, promos):\n    return price"]
    assert quote_exists("rate = sum(p.rate for p in promos or [])", evidence) is False


def test_too_short_quote_is_rejected_even_if_present():
    evidence = ["x = 1\ny = 2\n"]
    assert quote_exists("x = 1", evidence) is False


def test_checks_across_multiple_evidence_blocks():
    evidence = ["block one has nothing relevant", "block two has the_real_target_line(x, y)"]
    assert quote_exists("the_real_target_line(x, y)", evidence) is True


def test_empty_quote_is_rejected():
    assert quote_exists("", ["anything"]) is False


def test_line_inside_a_hunk_is_accepted():
    assert line_in_changed_hunk(12, [(10, 18)]) is True


def test_line_on_a_hunk_boundary_is_accepted():
    assert line_in_changed_hunk(10, [(10, 18)]) is True
    assert line_in_changed_hunk(18, [(10, 18)]) is True


def test_line_outside_every_hunk_is_rejected():
    assert line_in_changed_hunk(9, [(10, 18), (40, 44)]) is False
    assert line_in_changed_hunk(30, [(10, 18), (40, 44)]) is False


def test_a_file_with_no_hunks_rejects_every_line():
    assert line_in_changed_hunk(1, []) is False


_SAMPLE_SOURCE = "\n".join(
    [
        "import math",  # 1
        "",  # 2
        "def calculate_discount(price, promos):",  # 3
        "    if price <= 0:",  # 4
        "        return 0.0",  # 5
        "    rate = sum(p.rate for p in promos)",  # 6
        "    discounted = price * (1 - rate)",  # 7
        "    return max(0.0, discounted)",  # 8
        "def unrelated_helper(items):",  # 9
        "    return len(items) + 1",  # 10
    ]
)


def test_locate_quote_exact_match_inside_hunk():
    assert (
        locate_quote_in_file(
            "rate = sum(p.rate for p in promos)",
            _SAMPLE_SOURCE,
            reported_line=6,
            hunk_spans=[(4, 8)],
        )
        == 6
    )


def test_locate_quote_snaps_off_by_one_and_two_inside_hunk():
    assert (
        locate_quote_in_file(
            "rate = sum(p.rate for p in promos)",
            _SAMPLE_SOURCE,
            reported_line=5,
            hunk_spans=[(4, 8)],
        )
        == 6
    )
    assert (
        locate_quote_in_file(
            "rate = sum(p.rate for p in promos)",
            _SAMPLE_SOURCE,
            reported_line=8,
            hunk_spans=[(4, 8)],
        )
        == 6
    )


def test_locate_quote_snaps_from_adjacent_line_into_hunk_boundary():
    assert (
        locate_quote_in_file(
            "if price <= 0:",
            _SAMPLE_SOURCE,
            reported_line=3,
            hunk_spans=[(4, 8)],
        )
        == 4
    )


def test_locate_quote_refuses_to_snap_outside_hunk():
    # Line 3 matches the quote and is within snap_window=3 of reported_line=4,
    # but line 3 is outside the changed hunk [(4, 8)].
    assert (
        locate_quote_in_file(
            "def calculate_discount(price, promos):",
            _SAMPLE_SOURCE,
            reported_line=4,
            hunk_spans=[(4, 8)],
        )
        is None
    )


def test_locate_quote_respects_snap_window():
    # Line 6 is 4 lines away from reported_line=10, beyond default snap_window=3.
    assert (
        locate_quote_in_file(
            "rate = sum(p.rate for p in promos)",
            _SAMPLE_SOURCE,
            reported_line=10,
            hunk_spans=[(4, 10)],
            snap_window=3,
        )
        is None
    )


def test_locate_quote_multiline_exact_and_snapped():
    quote = "rate = sum(p.rate for p in promos)\n    discounted = price * (1 - rate)"
    assert (
        locate_quote_in_file(quote, _SAMPLE_SOURCE, reported_line=6, hunk_spans=[(4, 8)]) == 6
    )
    # Off by 1 (reported line 7 instead of 6, or line 5 instead of 6): snaps to 6, not 5!
    assert (
        locate_quote_in_file(quote, _SAMPLE_SOURCE, reported_line=5, hunk_spans=[(4, 8)]) == 6
    )
    assert (
        locate_quote_in_file(quote, _SAMPLE_SOURCE, reported_line=7, hunk_spans=[(4, 8)]) == 6
    )


def test_locate_quote_rejects_quote_from_wrong_file_or_too_short():
    assert (
        locate_quote_in_file(
            "some_other_file_function(x, y)",
            _SAMPLE_SOURCE,
            reported_line=6,
            hunk_spans=[(4, 8)],
        )
        is None
    )
    assert (
        locate_quote_in_file("x = 1", "x = 1\ny = 2", reported_line=1, hunk_spans=[(1, 2)])
        is None
    )
