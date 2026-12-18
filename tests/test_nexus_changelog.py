import json
from unittest import TestCase
from unittest.mock import patch

from scripts import nexus_changelog as changelog


class NexusChangelogTests(TestCase):
    def test_only_english_section_without_bilingual_footer(self):
        body = """## 荒野舞蹈工作台
### 安装与升级
| 播放 / Play | Ctrl + F5 |
## English
- **Free camera** is on by default.
### Installation
Merge the `natives` folder.
[中文说明](https://example.org/zh) · [English guide](https://example.org/en)
## Credits
Contributor list
"""
        self.assertEqual(changelog.english_notes(body.replace("\n", "\r\n")),
                         "Free camera is on by default.\nInstallation\nMerge the natives folder.")

    @patch("scripts.nexus_changelog.nexus")
    def test_no_english_section_waits_for_an_edit(self, nexus):
        for body in ("", "## What's Changed\n* Generated notes", "## 中文\nEnglish guide",
                     "## English\n- 中文说明 / Guide"):
            changelog.sync("1.2.3", body)
        nexus.assert_not_called()

    @patch("scripts.nexus_changelog.nexus")
    def test_preserve_existing_entries_on_later_pages(self, nexus):
        meta = {"page_size": 1, "total_count": 2}
        nexus.side_effect = [
            {"data": [{"version": "1.2.1", "entries": ["Older"]}], "meta": meta},
            {"data": [{"version": "1.2.2", "entries": ["Manual"]}], "meta": meta},
        ]
        changelog.sync("1.2.2", "## English\n- New wording")
        self.assertEqual(nexus.call_count, 2)
        nexus.assert_called_with(changelog.CHANGELOGS + "?page=2")

    @patch.dict("os.environ", NEXUS_API_KEY="test")
    @patch("scripts.nexus_changelog.urlopen")
    def test_post_english_text_once_even_after_lost_response(self, urlopen):
        body = "## 中文\n- 取景\n## English\n- Enable **Camera** → Free\n- Fix playback"
        response = urlopen.return_value.__enter__.return_value
        page = {"data": [], "meta": {"page_size": 20, "total_count": 0}}
        response.read.side_effect = [
            json.dumps(page), TimeoutError(),
            json.dumps({**page, "data": [{"version": "1.2.3", "entries": ["Published"]}]}),
        ]
        with self.assertRaises(TimeoutError):
            changelog.sync("1.2.3", body)
        changelog.sync("1.2.3", body)
        requests = [call.args[0] for call in urlopen.call_args_list]
        self.assertEqual([request.get_method() for request in requests], ["GET", "POST", "GET"])
        self.assertEqual(requests[1].full_url, changelog.CHANGELOGS)
        self.assertEqual(json.loads(requests[1].data), {
            "version": "1.2.3", "changelog": "Enable Camera → Free\nFix playback",
        })
