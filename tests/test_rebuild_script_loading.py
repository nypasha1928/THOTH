import unittest
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs

WEB=Path(__file__).resolve().parents[1]/"web"
NEW=("combined-exit-controls.js","rebuild-presets-data.js","rebuild-presets.js")

class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts=[]
    def handle_starttag(self,tag,attributes):
        values=dict(attributes)
        if tag=="script" and "src" in values:
            self.scripts.append(values)

class ScriptLoadingTests(unittest.TestCase):
    def setUp(self):
        parser=Scripts()
        parser.feed((WEB/"index.html").read_text())
        self.scripts=parser.scripts
        self.by_name={Path(urlsplit(s["src"]).path).name:s for s in self.scripts}

    def test_base_and_new_scripts_are_deferred(self):
        for name in ("app.js",)+NEW:
            self.assertIn("defer",self.by_name[name],name)
            self.assertNotIn("async",self.by_name[name],name)

    def test_dependencies_load_in_document_order(self):
        names=[Path(urlsplit(s["src"]).path).name for s in self.scripts]
        expected=("app.js","strategy-catalog.js")+NEW
        positions=[names.index(name) for name in expected]
        self.assertEqual(positions,sorted(positions))

    def test_cache_version_is_updated(self):
        expected = {
            "combined-exit-controls.js": "ob168-reminder-1",
            "rebuild-presets-data.js": "standalone-ob-1",
            "rebuild-presets.js": "standalone-ob-1",
        }
        for name in NEW:
            self.assertEqual(
                parse_qs(urlsplit(self.by_name[name]["src"]).query).get("v"),
                [expected[name]],
            )

    def test_new_scripts_exist(self):
        for name in NEW:
            self.assertTrue((WEB/name).is_file(),name)
