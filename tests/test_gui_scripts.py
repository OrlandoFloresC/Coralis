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
    srcs = {"index.html": inline, **{f: (GUI / f).read_text(encoding="utf-8") for f in ("workspace.js", "learn.js")}}
    files = {name: _names(src) for name, src in srcs.items()}
    lets = {name: set(re.findall(r"^(?:const|let|class)\s+([A-Za-z_$][\w$]*)", src, re.M)) for name, src in srcs.items()}
    names = list(files)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            clash = set(files[a]) & set(files[b])
            assert not clash, f"declared in {a} and {b}: {sorted(clash)}"
    for name, ns in files.items():   # a const/let declared twice in one script is a syntax error too
        dup = {n for n in lets[name] if ns.count(n) > 1}
        assert not dup, f"{name}: declared twice: {sorted(dup)}"


def test_every_script_is_loaded():
    html = (GUI / "index.html").read_text(encoding="utf-8")
    for f in ("workspace.js", "learn.js"):
        assert f'<script src="{f}"></script>' in html
