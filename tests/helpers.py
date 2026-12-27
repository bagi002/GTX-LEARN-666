import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from gtxlib.state import World  # noqa: E402
from gtxlib.store import Data, load_content, new_event_id, stamp  # noqa: E402

CONTENT = load_content(ROOT)
START = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)       # ponedjeljak, 10 h po lokalnom


class Case(unittest.TestCase):
    """Svaki test dobija svoj prazan repo, sa pravim sadržajem i fiksnim profilom."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / "data").mkdir()
        (self.root / "content").symlink_to(ROOT / "content")
        profile = {"timezone": "Europe/Sarajevo", "start_date": "2026-12-28",
                   "goal": {"level": "B1", "target_date": None}, "pace": {"minutes_per_day": 30, "rest_days": [6]},
                   "telegram": {"morning": "08:00", "quiz": "13:00", "reminder": "18:30", "evening": "20:30",
                                "checkin_weekdays": [1, 3, 5]}, "site": "https://primjer.test/"}
        (self.root / "data" / "profile.json").write_text(json.dumps(profile))
        self.data = Data(self.root)

    def world(self, day=0, hours=0):
        return World(self.data, CONTENT, START + timedelta(days=day, hours=hours))

    def event(self, day=0, hours=0, **fields):
        at = START + timedelta(days=day, hours=hours)
        base = {"id": new_event_id(at), "at": stamp(at), "source": "site", "kind": "practice", "minutes": 0}
        event = {**base, **fields}
        self.data.add_event(event)
        return event

    def answers(self, comp, correct, total, options=0):
        row = {"comp": comp, "correct": correct, "total": total}
        return [{**row, "options": options} if options else row]
