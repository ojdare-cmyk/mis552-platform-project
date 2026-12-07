"""The price monitor keeps thin ZIP groups visible but only lets groups with enough jobs alert."""
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.shared.governance import MIN_ALERT_JOBS   # noqa: E402


def monitor_frame(app):
    return next(frame.value for frame in app.dataframe if "enough_data" in frame.value.columns)


def test_monitor_uses_the_fixed_minimum_and_keeps_thin_groups_visible():
    app = AppTest.from_file(str(ROOT / "app" / "app.py"), default_timeout=30).run()
    app.switch_page("app_pages/governance.py").run()
    assert not app.exception, [error.value for error in app.exception]
    frame = monitor_frame(app)
    assert (frame["jobs"] < MIN_ALERT_JOBS).any()                  # thin groups are listed, not dropped
    assert frame["enough_data"].equals(frame["jobs"] >= MIN_ALERT_JOBS)
    assert not frame.loc[~frame["enough_data"], "alert"].any()
    assert not [n for n in app.number_input if n.key == "monitor_min_jobs"]   # no threshold control
