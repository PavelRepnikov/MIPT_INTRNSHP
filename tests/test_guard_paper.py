from guard import figures, metrics, paper, planning


def test_print_table_keeps_physical_denominator_and_transition_counts_distinct():
    rows = paper.paired_rows(
        {
            "guard": {
                "assigned": 250,
                "wins": 3,
                "faults": 0,
                "kept": 2,
                "exact_wins": 1,
                "fault_to_win": 0,
            },
            "open": {
                "assigned": 250,
                "wins": 3,
                "faults": 1,
                "kept": 1,
                "exact_wins": 1,
                "fault_to_win": 2,
            },
        }
    ).splitlines()
    assert rows == [
        r"Open & 3 & 1.200\% & 1 & 1 & 1 & 2 \\",
        r"Guarded & 3 & 1.200\% & 0 & 2 & 1 & 0 \\",
    ]
    assert paper.interval({"crossed_95_pp": None}) == r"\mathrm{constant}"
    assert paper.interval({"crossed_95_pp": [-0.0071, 0]}) == "[-0.007, 0]"


def test_repeated_ties_and_zero_distances_render_in_print(tmp_path):
    entries = {f"{a}-{b}": {"effect_pp": 0, "crossed_95_pp": None} for a, b in metrics.CONTRASTS}
    progress = [
        {"rule": rule, "opportunities": k, "wins": 2, "faults": 0, "newly_inserted": 0}
        for rule in planning.RULES
        for k in range(5)
    ]
    traces = [
        ("A", "Guard follows Open", [43, 25], [43, 25, 0]),
        ("B", "Guard follows Original", [5, 0], [5, 4, 4]),
    ]
    plots = [
        figures.pipeline({"selected": 2, "layouts": 32}),
        figures.contrasts({"success": entries, "faults": entries}),
        figures.progress(progress),
        figures.paths(traces),
    ]
    for i, plot in enumerate(plots):
        path = tmp_path / f"{i}.pdf"
        plot.savefig(path)
        assert path.read_bytes().startswith(b"%PDF-")
