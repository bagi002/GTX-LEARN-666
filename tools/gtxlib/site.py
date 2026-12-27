"""Pravi statički sajt: kopira site/ i dodaje dva JSON-a (stanje i sadržaj)."""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

from .state import World, title_of


def inline(text: str) -> str:
    out = html.escape(text, quote=False)
    out = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", out)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", out)


def markdown(source: str) -> str:
    """Mali podskup Markdowna koji koriste lekcije: naslovi, pasusi, liste, tabele, napomene."""
    out = []
    for block in re.split(r"\n\s*\n", source.strip()):
        lines = block.strip().splitlines()
        while lines and (m := re.match(r"(#{2,3})\s+(.*)", lines[0])):
            level = len(m[1])
            out.append(f"<h{level}>{inline(m[2])}</h{level}>")
            lines = lines[1:]
        if not lines:
            continue
        if all(l.startswith("|") for l in lines) and len(lines) > 1:
            rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in lines]
            head = "".join(f"<th>{inline(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[2:])
            out.append(f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
        elif all(re.match(r"[-*] ", l) for l in lines):
            out.append("<ul>" + "".join(f"<li>{inline(l[2:])}</li>" for l in lines) + "</ul>")
        elif all(l.startswith(">") for l in lines):
            out.append(f"<aside>{inline(' '.join(l.lstrip('> ') for l in lines))}</aside>")
        else:
            out.append(f"<p>{inline(' '.join(lines))}</p>")
    return "\n".join(out)


def build(world: World, out: Path) -> None:
    c, root = world.content, world.data.root
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(root / "site", out)
    state = world.full()
    state["repo"] = world.data.profile["repo"]
    state["skills_meta"], state["levels_meta"] = c.skills, c.levels
    state["titles"] = {r: title_of(c, r) for r in {e["ref"] for e in state["recent"] if e["ref"]}}
    content = {
        "questions": list(c.questions.values()),
        "words": list(c.words.values()),
        "texts": [{k: v for k, v in t.items() if k != "questions"} for t in c.texts.values()],
        "lessons": [{k: (markdown(v) if k == "body" else v) for k, v in l.items()} for l in c.lessons.values()],
    }
    for name, value in (("state", state), ("content", content)):
        (out / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
