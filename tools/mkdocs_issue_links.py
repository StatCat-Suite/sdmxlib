"""Markdown extension: link the tracker references the docs cite.

The design docs cite the GitLab tracker as a bare `#N` (an issue), `!N` (a
merge request) or `%N` (a milestone), and GitHub's as `GH-N`. The source keeps
them bare, as CLAUDE.md's "Issue references" asks; on the docs site this
extension links each one: a GitLab reference to its export under
`history/gitlab/`, a GitHub one to the issue.

`mkdocs.yml` lists it under `markdown_extensions` as
`tools.mkdocs_issue_links:IssueLinksExtension`, with the repository URL as its
`repo_url` option. The `just` docs recipes put the repository root on
`PYTHONPATH`, so the builder can import it.

## What is left alone

Fenced and inline code, an existing Markdown link (its text and its target, so
a page anchor whose slug starts with a digit keeps working), an autolink or bare
URL, an HTML tag, a heading's `#` markers, `50%`, and a hash-and-digits run inside a word or
a path such as `page.md#12`.
"""

import re
from typing import override

from markdown import Extension, Markdown
from markdown.preprocessors import Preprocessor

#: Where the history and the issues live, from `repo_url`.
_ARCHIVE = "{repo}/blob/main/history/gitlab/{kind}/{number}.md"
_GITHUB = "{repo}/issues/{number}"
_KINDS = {"#": "issues", "!": "merge_requests", "%": "milestones"}

#: A reference: `GH-N`, or one of `# ! %` and a number, not inside a word, a
#: path or a longer number, and not followed by a hyphen (an anchor slug).
REFERENCE = re.compile(r"(?<![\w/#&!%.\[-])(GH-|[#!%])(\d+)(?![\w-])")
#: Spans never rewritten: inline code, a link or image, an autolink, a URL, an HTML tag.
PROTECTED = re.compile(r"`[^`\n]*`|!?\[[^\]\n]*\]\([^)\n]*\)|<https?://[^>\n]*>|https?://\S+|<[^>\n]+>")
FENCE = re.compile(r"^\s*(```|~~~)")

#: The preprocessor's priority: above `pymdownx.snippets` (32) and every fence
#: and HTML preprocessor, so it reads the page source as written.
PRIORITY = 40


def link_references(markdown: str, repo: str) -> str:
    """`markdown` with every tracker reference outside code and links made a link.

    Args:
        markdown: A page's Markdown source.
        repo: The repository URL, `repo_url` in `mkdocs.yml`.

    Returns:
        The Markdown with the references linked.
    """

    def link(match: re.Match[str]) -> str:
        sigil, number = match.group(1), match.group(2)
        if sigil == "GH-":
            return f"[GH-{number}]({_GITHUB.format(repo=repo, number=number)})"
        return f"[{sigil}{number}]({_ARCHIVE.format(repo=repo, kind=_KINDS[sigil], number=number)})"

    out: list[str] = []
    fenced = False
    for line in markdown.split("\n"):
        if FENCE.match(line):
            fenced = not fenced
            out.append(line)
            continue
        if fenced:
            out.append(line)
            continue
        pieces: list[str] = []
        last = 0
        for span in PROTECTED.finditer(line):
            pieces.append(REFERENCE.sub(link, line[last : span.start()]))
            pieces.append(span.group(0))
            last = span.end()
        pieces.append(REFERENCE.sub(link, line[last:]))
        out.append("".join(pieces))
    return "\n".join(out)


class _LinkReferences(Preprocessor):
    """Runs `link_references` over the lines of one Markdown source."""

    def __init__(self, md: Markdown, repo: str) -> None:
        super().__init__(md)
        self.repo = repo

    @override
    def run(self, lines: list[str]) -> list[str]:
        """The source's lines with the references linked.

        Args:
            lines: The Markdown source, split on newlines.

        Returns:
            The same lines with the references linked.
        """
        return link_references("\n".join(lines), self.repo).split("\n")


class IssueLinksExtension(Extension):
    """Links `GH-N`, `#N`, `!N` and `%N` to the repository at `repo_url`.

    Args:
        repo_url: The repository URL, `repo_url` in `mkdocs.yml`. Empty leaves
            the Markdown as written.
    """

    def __init__(self, repo_url: str = "") -> None:
        super().__init__()
        self.repo = repo_url.rstrip("/")

    @override
    def extendMarkdown(self, md: Markdown) -> None:
        """Register the preprocessor on `md`.

        Args:
            md: The Markdown instance to extend.
        """
        if self.repo:
            md.preprocessors.register(_LinkReferences(md, self.repo), "issue_links", PRIORITY)
