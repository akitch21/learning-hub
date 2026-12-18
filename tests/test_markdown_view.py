"""Regression tests for NiceGUI 4.2.0 Markdown rendering."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from components.markdown_view import render_markdown


class MarkdownRenderingTest(unittest.TestCase):
    def test_table(self):
        rendered = render_markdown('| Service | Role |\n| --- | --- |\n| S3 | Storage |\n')
        self.assertIn('<table>', rendered)
        self.assertIn('<th>Service</th>', rendered)
        self.assertIn('<td>Storage</td>', rendered)

    def test_mermaid(self):
        rendered = render_markdown('```mermaid\nflowchart TD\n    A --> B\n```\n')
        self.assertIn('class="mermaid-pre"', rendered)
        self.assertIn('class="mermaid"', rendered)
        self.assertIn('flowchart TD', rendered)

    def test_code_fence(self):
        rendered = render_markdown('```\nprint("hello")\n```\n')
        self.assertIn('<pre>', rendered)
        self.assertIn('<code>', rendered)
        self.assertIn('print(', rendered)

    def test_duplicate_heading_anchors(self):
        rendered = render_markdown('## 学習内容\n\n## 学習内容\n')
        self.assertIn('id="学習内容"', rendered)
        self.assertIn('id="学習内容-1"', rendered)

    def test_github_alert(self):
        rendered = render_markdown('> [!NOTE]\n> 注意事項\n')
        self.assertIn('class="alert note"', rendered)
        self.assertIn('注意事項', rendered)


if __name__ == '__main__':
    unittest.main()
