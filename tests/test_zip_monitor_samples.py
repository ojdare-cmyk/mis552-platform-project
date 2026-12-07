"""Sparse neighborhood data must not produce pricing-disparity alerts."""
from app.shared.governance import zip_price_monitor


def jobs_for(prices):
    return [dict(issue="Faucet", zip_code=zip_code, final_price=price)
            for zip_code, price in prices]


def test_single_expensive_job_is_visible_but_cannot_alert():
    jobs = jobs_for([("85701", 100), ("85701", 100), ("85706", 250)])
    rows = {row["zip_code"]: row for row in zip_price_monitor(jobs)}
    sparse = rows["85706"]
    assert sparse["gap"] > 0.20
    assert sparse["jobs"] == 1
    assert not sparse["enough_data"]
    assert not sparse["alert"]


def test_alert_starts_at_the_requested_zip_sample_size():
    jobs = jobs_for([("85701", 100)] * 3 + [("85706", 250)] * 2)
    default = {row["zip_code"]: row for row in zip_price_monitor(jobs)}
    stricter = {row["zip_code"]: row for row in zip_price_monitor(jobs, min_jobs=3)}
    assert default["85706"]["enough_data"] and default["85706"]["alert"]
    assert not stricter["85706"]["enough_data"]
    assert not stricter["85706"]["alert"]


def test_stricter_threshold_does_not_hide_sparse_groups():
    jobs = jobs_for([("85701", 100), ("85701", 100), ("85706", 250)])
    rows = zip_price_monitor(jobs, min_jobs=5)
    assert {row["zip_code"] for row in rows} == {"85701", "85706"}
    assert all(not row["enough_data"] and not row["alert"] for row in rows)


def test_sample_counts_do_not_mix_different_issues():
    jobs = jobs_for([("85701", 100), ("85701", 100), ("85706", 250)])
    jobs.append(dict(issue="Roof", zip_code="85706", final_price=250))
    rows = zip_price_monitor(jobs)
    sparse = next(row for row in rows if row["zip_code"] == "85706")
    assert sparse["jobs"] == 1 and not sparse["alert"]
