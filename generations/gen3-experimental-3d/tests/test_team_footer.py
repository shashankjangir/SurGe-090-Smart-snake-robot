"""Render the shared contact cards without starting robot controllers."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

from jinja2 import Environment, FileSystemLoader, select_autoescape


WEB = Path(__file__).resolve().parents[1] / 'backend' / 'web_dashboard'


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.actions = []
        self.text = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('class') == 'surge-team-action':
            self.actions.append((tag, attrs))

    def handle_data(self, data):
        self.text.append(data)


class TeamFooterTests(unittest.TestCase):
    def test_team_links_to_public_profiles(self):
        env = Environment(loader=FileSystemLoader(WEB / 'templates'),
                          autoescape=select_autoescape())
        for template in ('index.html', 'gen3.html'):
            with self.subTest(template=template):
                parsed = Elements(env.get_template('pages/' + template).render())
                self.assertEqual(len(parsed.actions), 3)
                self.assertEqual({attrs['href'] for _, attrs in parsed.actions}, {
                    'https://github.com/shashankjangir',
                    'https://github.com/bhaveshbanshiwal',
                    'https://github.com/chotiyamahima',
                })
                for tag, attrs in parsed.actions:
                    self.assertEqual(tag, 'a')
                    self.assertEqual(attrs['target'], '_blank')
                    self.assertEqual(attrs['rel'], 'noopener noreferrer')


if __name__ == '__main__':
    unittest.main()
