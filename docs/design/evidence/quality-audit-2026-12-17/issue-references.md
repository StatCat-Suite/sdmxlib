# Issue references by position, measured 2026-12-17

Counted at efe22a6d with the script below, run under the project's Python
(3.14, `uv run python`). A reference is `#N`, `!N` or `%N` not preceded by a
word character, `/` or `&`, or `GH-N`. A docstring is any string statement in
a module, class or function body, so attribute docstrings count. A `#:`
comment documents the attribute below it and is counted apart from plain
comments.

| Tree | Docstrings | `#:` doc comments | Plain comments | Other strings |
|---|---:|---:|---:|---:|
| `src/` | 969 | 480 | 438 | 83 |
| `tests/` | 1,502 | 133 | 508 | 194 |
| `tools/` | 41 | 2 | 6 | 9 |
| `bench/` | 49 | 9 | 12 | 4 |
| `cli/src/` | 1 | 0 | 0 | 0 |
| **Total** | **2,562** | **624** | **964** | **290** |

"Other strings" are error messages, SQL comments inside DDL strings and test
data; they are out of the docstring rule's scope.

`consistency.md` §4 counts 820 references in `src/` docstrings. It matches
GitLab `#N` only, and leaves out `GH-N`.

```python
"""Count issue references by where they sit."""
import ast, io, re, sys, tokenize, pathlib, collections
PAT = re.compile(r"(?<![\w/&])(?:#|!|%)\d+\b|\bGH-\d+\b")
for root in sys.argv[1:]:
    c=collections.Counter()
    for f in pathlib.Path(root).rglob("*.py"):
        src=f.read_text(); tree=ast.parse(src); doc=set()
        for n in ast.walk(tree):
            body=getattr(n,"body",None)
            if isinstance(body,list):
                for s in body:
                    if isinstance(s,ast.Expr) and isinstance(s.value,ast.Constant) and isinstance(s.value.value,str): doc.add(id(s.value))
        for n in ast.walk(tree):
            if isinstance(n,ast.Constant) and isinstance(n.value,str):
                c["docstring" if id(n) in doc else "string"]+=len(PAT.findall(n.value))
        for t in tokenize.generate_tokens(io.StringIO(src).readline):
            if t.type==tokenize.COMMENT:
                body=t.string[2:] if t.string.startswith("#:") else t.string[1:]
                c["#: doc comment" if t.string.startswith("#:") else "comment"]+=len(PAT.findall(body))
    print(root, dict(c))
```
