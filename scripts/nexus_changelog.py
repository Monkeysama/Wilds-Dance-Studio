"""Append the English section of a GitHub release once per Nexus version."""
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen


CHANGELOGS = "https://api.nexusmods.com/v3/mods/30034706306557/changelogs"


def english_notes(body):
    level = None
    entries = []
    for line in body.splitlines():
        line = line.strip()
        heading = re.fullmatch(r"(#{1,6})\s+(.+)", line)
        if heading:
            depth = len(heading[1])
            if level is None:
                if heading[2].casefold() in ("english", "en"):
                    level = depth
                continue
            if depth <= level:
                break
            line = heading[2]
        if level is None or not line:
            continue
        # The bilingual guide links follow the English text without a heading.
        if re.search(r"[\u3400-\u9fff]", line):
            continue
        line = re.sub(r"^[-*+]\s+", "", line)
        line = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", line)
        line = line.replace("**", "").replace("`", "").strip()
        if re.search("[A-Za-z]", line):
            entries.append(line)
    return "\n".join(entries)


def nexus(url, payload=None):
    headers = {"apikey": os.environ["NEXUS_API_KEY"], "Content-Type": "application/json"}
    data = json.dumps(payload).encode() if payload else None
    with urlopen(Request(url, data=data, headers=headers), timeout=30) as response:
        return json.load(response)


def sync(version, body):
    notes = english_notes(body)
    if not notes:
        print(f"No English section for {version}. Skipping changelog.")
        return

    # Nexus only appends. Preserve existing notes, including manual entries.
    page = 1
    while True:
        result = nexus(f"{CHANGELOGS}?page={page}")
        if any(item["version"] == version and item["entries"] for item in result["data"]):
            print(f"Nexus already has a changelog for {version}. Skipping.")
            return
        meta = result["meta"]
        if page * meta["page_size"] >= meta["total_count"]:
            break
        page += 1
    nexus(CHANGELOGS, {"version": version, "changelog": notes})
    print(f"Published English changelog for {version}.")


if __name__ == "__main__":
    sync(sys.argv[1], Path(sys.argv[2]).read_text(encoding="utf-8"))
