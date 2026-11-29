#!/usr/bin/env python3
"""build.py の「止める・出さない・番号」を確かめるテスト。

使い方: python3 generator/test_build.py
一時フォルダに generator/ と sites/sample/ を写し、data.yml を書き換えてビルドする。
リポジトリの _site/ や公開中のページには触らない。
"""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REAL_FORM = "https://forms.gle/test-form-for-unit-test"


def build(edit, slug="testco"):
    """sample を写して edit(data) で書き換え、ビルドした結果（終了コード・出力・HTML）を返す"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copytree(ROOT / "generator", tmp / "generator", ignore=shutil.ignore_patterns("__pycache__", "test_*.py"))
        shutil.copytree(ROOT / "sites" / "sample", tmp / "sites" / slug)
        p = tmp / "sites" / slug / "data.yml"
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        data["meta"]["slug"] = slug
        data["meta"]["site_url"] = f"https://example.invalid/{slug}/"
        edit(data)
        p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(tmp / "generator" / "build.py"), "--only", slug],
                           capture_output=True, text=True, env={"BUILD_DATE": "2026-11-30", "PATH": "/usr/bin:/bin"})
        page = tmp / "_site" / slug / "index.html"
        return r.returncode, r.stdout + r.stderr, page.read_text(encoding="utf-8") if page.exists() else None


def real_company(d):
    d["meta"]["sample"] = False
    d["meta"]["form_url"] = REAL_FORM


class FormUrl(unittest.TestCase):
    def test_empty_stops(self):
        code, out, html = build(lambda d: (real_company(d), d["meta"].update(form_url="")))
        self.assertEqual(code, 1, out)
        self.assertIsNone(html, "空なら作らない")
        self.assertIn("meta.form_url", out)

    def test_example_com_stops(self):
        for url in ["https://example.com/form/", "https://www.example.com/x", "https://example.org/"]:
            code, out, html = build(lambda d: (real_company(d), d["meta"].update(form_url=url)))
            self.assertEqual(code, 1, out)
            self.assertIsNone(html, url)
            self.assertIn("見本の住所", out)

    def test_not_https_stops(self):
        code, out, html = build(lambda d: (real_company(d), d["meta"].update(form_url="http://forms.gle/x")))
        self.assertEqual(code, 1, out)
        self.assertIsNone(html)

    def test_sample_is_built_with_warning(self):
        code, out, html = build(lambda d: None)
        self.assertEqual(code, 0, out)
        self.assertIsNotNone(html)
        self.assertIn("見本の住所", out)

    def test_real_url_builds(self):
        code, out, html = build(real_company)
        self.assertEqual(code, 0, out)
        self.assertIn(REAL_FORM, html)


class LineUrl(unittest.TestCase):
    def test_empty_line_hides_text(self):
        code, out, html = build(real_company)
        self.assertEqual(code, 0, out)
        self.assertNotIn("LINE", html)
        self.assertIn("フォームから。", html)

    def test_line_set_shows_text_and_button(self):
        code, out, html = build(lambda d: (real_company(d), d["meta"].update(line_url="https://lin.ee/test")))
        self.assertEqual(code, 0, out)
        self.assertIn("フォームかLINEから。", html)
        self.assertIn("LINEで質問・応募", html)

    def test_plain_line_text_without_url_stops(self):
        def edit(d):
            real_company(d)
            d["faq"].append({"q": "LINEでも聞けますか", "a": "LINEでも受け付けています"})
        code, out, html = build(edit)
        self.assertEqual(code, 1, out)
        self.assertIsNone(html)
        self.assertIn("line_url", out)


class Numbering(unittest.TestCase):
    def nums(self, html):
        return [int(n) for n in re.findall(r'class="no">(\d+) ', html)]

    def test_numbers_are_continuous(self):
        code, out, html = build(real_company)
        self.assertEqual(code, 0, out)
        n = self.nums(html)
        self.assertEqual(n, list(range(1, len(n) + 1)))
        contract = re.search(r'class="no">(\d+) 契約と費用', html).group(1)
        self.assertIn(f"「{contract} 契約と費用」", html, "応募資格の章からの案内も同じ番号")
        self.assertNotIn("\x00", html)

    def test_numbers_continue_when_sections_added_or_removed(self):
        def edit(d):
            real_company(d)
            d["voices"] = [{"label": "テスト県・30代", "title": "t", "text": "テストの声", "source": "店",
                            "store": "testco", "consent_on": "2026-11-01", "consent_scope": "求人ページ"}]
            d.pop("future", None)
        code, out, html = build(edit)
        self.assertEqual(code, 0, out)
        n = self.nums(html)
        self.assertEqual(n, list(range(1, len(n) + 1)))
        labels = re.findall(r'class="no">\d+ ([^<]+)', html)
        self.assertIn("働く人の声", labels)
        self.assertNotIn("その先", labels)


if __name__ == "__main__":
    unittest.main(verbosity=2)
