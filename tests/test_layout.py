"""Check the public asset names and the two local quality entry points."""
import importlib
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Layout(unittest.TestCase):
    def test_portal_files(self):
        from app.assets import FILES, GROUPS
        self.assertEqual(sum(map(len, GROUPS.values())), len(FILES))
        self.assertEqual([], [name for name, f in FILES.items() if not f.is_file()])
        for name in ("site.css", "appointment.js", "voice_frames.js", "voice_diagnosis.js"):
            self.assertIn(name, FILES)
        html = (ROOT / "app/index.html").read_text(encoding="utf8")
        for name in re.findall(r'/portal/([a-zA-Z0-9_-]+[.](?:css|js))', html):
            self.assertIn(name, FILES)

    def test_quality_files(self):
        from quality import server, diagnosis
        self.assertEqual([], [name for name, f in server.FILES.items() if not f.is_file()])
        self.assertTrue((ROOT / "quality/web/index.html").is_file())
        self.assertTrue((diagnosis.APP / "api_test.html").is_file())
        self.assertTrue(diagnosis.ASSETS <= diagnosis.portal_files.keys())

    def test_legacy_quality_launchers(self):
        for launcher, module in (("local_mic", "server"), ("local_voice_diagnosis", "diagnosis")):
            with self.subTest(launcher=launcher):
                original_path = sys.path[:]
                try:
                    self.assertIs(importlib.import_module("scripts." + launcher),
                                  importlib.import_module("quality." + module))
                finally:
                    sys.path[:] = original_path

    def test_shared_assets(self):
        assets = ROOT / "shared/assets"
        for name in ("fonts/PretendardVariable.woff2", "fonts/Pretendard-OFL.txt",
                     "logos/haru-logo.png", "logos/haru.png", "icons/haru-symbol.svg"):
            self.assertTrue((assets / name).is_file(), name)
        css = ROOT / "talk/assets/talk.css"
        url = re.search(r"url\(([^)]+[.]woff2)\)", css.read_text("utf8")).group(1)
        self.assertEqual((css.parent / url).resolve(), assets / "fonts/PretendardVariable.woff2")

    def test_lab_files(self):
        browser = ROOT / "labs/browser"
        for name in ("index.html", "client.js", "settings.js", "pcm.js", "style.css"):
            self.assertTrue((browser / name).is_file(), name)
        mockup = ROOT / "labs/mockup"
        for name in ("server.py", "data.json", "registration.js", "registration.css", "registration.html"):
            self.assertTrue((mockup / name).is_file(), name)

    def test_launcher_paths(self):
        launchers = list((ROOT / "cmd").glob("*.cmd"))
        names = ("DEV", "Models", "Start", "Stop", "Install-Model-API", "Quality", "Mockup")
        self.assertTrue({f"Callharu-{name}.cmd" for name in names} <= {p.name for p in launchers})
        for launcher in [*launchers, ROOT / ".home/control.py"]:
            text = launcher.read_text("utf-8-sig")
            if launcher.suffix == ".cmd":
                self.assertIn('cd /d "%~dp0.."', text)
            for ref in re.findall(r"(?:scripts|labs|\.home)[/\\][\w./\\-]+[.]py", text):
                self.assertTrue((ROOT / ref.replace("\\", "/")).is_file(), (launcher.name, ref))
        from scripts.start.local import local_materials
        self.assertTrue((local_materials.ROOT / "sectors.json").is_file())

    def test_dependency_paths(self):
        for name, dep in [('Dockerfile','server'), ('infra/Dockerfile.dev-db-app','local')]:
            spec = f'requirements/{dep}.txt'
            self.assertTrue((ROOT / spec).is_file())
            docker = (ROOT / name).read_text('utf8')
            self.assertIn(f'COPY {spec} ./requirements/', docker)
            self.assertIn(f'-r {spec}', docker)
        self.assertTrue((ROOT / 'requirements/local-search.txt').is_file())
        from scripts.deploy.deploy_prod import FILES
        self.assertIn('requirements/server.txt', FILES)

    def test_talk_assets(self):
        entry = ROOT / "talk/index.html"
        for path in re.findall(r'(?:href|src)="([^"]+)"', entry.read_text(encoding="utf8")):
            self.assertTrue((entry.parent / path).is_file(), path)
