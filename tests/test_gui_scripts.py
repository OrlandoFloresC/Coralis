"""The window's scripts share one global scope: a name declared twice (index.html and learn.js) stops the
second script from loading at all («Aprende» went blank once because both had a `const NOTE_ES`)."""

import re
from pathlib import Path

GUI = Path(__file__).resolve().parents[1] / "src" / "omr_coral" / "gui"
_TOP = re.compile(r"^(?:const|let|var|class|function|async function)\s+([A-Za-z_$][\w$]*)", re.M)


def _names(src: str) -> list[str]:
    return _TOP.findall(src)


def test_no_global_name_declared_twice():
    html = (GUI / "index.html").read_text(encoding="utf-8")
    inline = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    files = {"index.html": _names(inline), "learn.js": _names((GUI / "learn.js").read_text(encoding="utf-8"))}
    lets = {"index.html": set(re.findall(r"^(?:const|let|class)\s+([A-Za-z_$][\w$]*)", inline, re.M)),
            "learn.js": set(re.findall(r"^(?:const|let|class)\s+([A-Za-z_$][\w$]*)",
                                       (GUI / "learn.js").read_text(encoding="utf-8"), re.M))}
    clash = set(files["index.html"]) & set(files["learn.js"])
    assert not clash, f"declared in both: {sorted(clash)}"
    for name, ns in files.items():   # a const/let declared twice in one script is a syntax error too
        dup = {n for n in lets[name] if ns.count(n) > 1}
        assert not dup, f"{name}: declared twice: {sorted(dup)}"
