"""Check a commit-msg file, PR title, or the commits in a GitHub push."""
import json
from pathlib import Path
import re
import subprocess
import sys

TITLE=re.compile(r'(?:feat|fix|docs|refactor|test|build|ci|chore|perf|style|revert)(?:\([^()\r\n]+\))?!?: \S.*')


def titles(path):
    if path.suffix!='.json':
        yield path.read_text(encoding='utf-8-sig').splitlines()[0]
        return
    event=json.loads(path.read_bytes())
    if 'pull_request' in event:
        yield event['pull_request']['title']
    elif 'commits' in event:
        for commit in event['commits']:
            yield commit['message'].splitlines()[0]
    else:
        yield subprocess.check_output(['git','log','-1','--format=%s'],encoding='utf8').strip()


if __name__=='__main__':
    for title in titles(Path(sys.argv[1])):
        if not TITLE.fullmatch(title) and not title.startswith(('Merge ','Revert "')):
            raise SystemExit(f'Expected type(scope): description, got {title!r}')
