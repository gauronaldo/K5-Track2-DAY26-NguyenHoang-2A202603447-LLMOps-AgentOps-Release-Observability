"""B1 — test riêng cho StickyRouter: cohort phải cố định theo session, kể cả khi đổi tỉ lệ hoặc abort."""

from lab.canary import StickyRouter


def _sessions(n=400):
    return [f"TCK-{i:04d}" for i in range(n)]


def test_ramp_up_never_moves_open_sessions():
    """Tăng 5% -> 25% -> 50%: session đã mở giữ nguyên cohort ban đầu.

    Nếu assign() bốc thăm lại mỗi lượt theo tỉ lệ hiện tại, session có bucket trong [5, 50) sẽ bị chuyển
    từ stable sang canary khi tăng tỉ lệ -> test này fail.
    """
    r = StickyRouter()
    r.set_percent(5)
    first = {s: r.assign(s) for s in _sessions()}
    assert "canary" in first.values() and "stable" in first.values()
    for pct in (25, 50):
        r.set_percent(pct)
        for s, cohort in first.items():
            assert r.assign(s) == cohort, f"{s} đổi bundle giữa chừng khi tăng canary lên {pct}%"


def test_new_sessions_follow_current_percent():
    """Session mới sau khi tăng tỉ lệ được gán theo tỉ lệ mới (tỉ lệ canary tăng dần)."""
    r = StickyRouter()
    r.set_percent(5)
    early = [r.assign(s) for s in _sessions()[:200]]
    r.set_percent(50)
    late = [r.assign(s) for s in _sessions()[200:]]
    assert early.count("canary") < late.count("canary")
    # Gán đúng luật bucket < percent cho session mới.
    for s in _sessions()[200:]:
        assert r.assign(s) == ("canary" if r.bucket(s) < 50 else "stable")


def test_abort_drains_canary_and_routes_new_sessions_to_stable():
    r = StickyRouter()
    r.set_percent(30)
    opened = {s: r.assign(s) for s in _sessions(100)}
    expected_drain = sorted(s for s, c in opened.items() if c == "canary")
    drained = r.abort()
    assert drained == expected_drain and drained == sorted(drained)
    assert r.canary_percent == 0 and r.aborted
    # Session cũ vẫn giữ cohort (drain có kiểm soát, không cắt ngang hội thoại).
    for s, c in opened.items():
        assert r.assign(s) == c
    # Session mới, kể cả bucket rất nhỏ, đều đi stable; set_percent sau abort cũng không mở lại canary.
    r.set_percent(100)
    assert all(r.assign(s) == "stable" for s in _sessions(300)[100:])


def test_end_session_releases_assignment():
    r = StickyRouter()
    r.set_percent(100)
    assert r.assign("TCK-x") == "canary"
    r.end_session("TCK-x")
    r.set_percent(0)
    assert r.assign("TCK-x") == "stable"
