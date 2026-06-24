from agenty.gate import quality_band, cost_median, c_beats_a_on_task, gate_verdict


def test_quality_band_is_min_max_fraction():
    # 3 runs of an 8-item checklist: 6,7,8 passed -> band (0.75, 1.0)
    grades = [[True]*6 + [False]*2, [True]*7 + [False]*1, [True]*8]
    assert quality_band(grades) == (0.75, 1.0)


def test_equal_quality_overlap_and_cheaper_wins():
    # bands overlap -> equal; C >=25% cheaper -> win
    assert c_beats_a_on_task((0.5, 0.9), (0.6, 0.8), c_cost=1000, a_cost=2000, n_items=8) is True


def test_c_worse_quality_by_more_than_one_item_loses_even_if_cheaper():
    # 8-item checklist: one item = 0.125. C band entirely >1 item below A.
    assert c_beats_a_on_task((0.20, 0.30), (0.70, 0.90), c_cost=500, a_cost=2000, n_items=8) is False


def test_equal_quality_but_not_cheaper_enough_loses():
    # bands overlap (equal), but C saves <25%
    assert c_beats_a_on_task((0.5, 0.9), (0.5, 0.9), c_cost=1800, a_cost=2000, n_items=8) is False


def test_c_better_quality_and_cheaper_wins():
    # C band entirely ABOVE A, and cheaper -> clean win
    assert c_beats_a_on_task((0.85, 1.0), (0.40, 0.55), c_cost=900, a_cost=2000, n_items=8) is True


def test_c_better_quality_but_pricier_is_not_a_rule_A_win():
    # Rule A is cost-at-equal-quality: a more-expensive C is NOT a win even if better.
    assert c_beats_a_on_task((0.85, 1.0), (0.40, 0.55), c_cost=2200, a_cost=2000, n_items=8) is False


def test_gate_verdict_requires_majority():
    per_task = {"t1": True, "t2": True, "t3": True, "t4": True, "t5": False, "t6": False}
    v = gate_verdict(per_task, n_tasks=6)
    assert v["c_wins"] == 4 and v["passes_gate"] is True   # >=4 of 6

    per_task2 = {"t1": True, "t2": True, "t3": False, "t4": False, "t5": False, "t6": False}
    assert gate_verdict(per_task2, n_tasks=6)["passes_gate"] is False
