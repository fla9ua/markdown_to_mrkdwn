# How to Update Documentation

The documentation site (https://fla9ua.github.io/markdown_to_mrkdwn/) is built with Sphinx and served by GitHub Pages.

## Where the content comes from

- **Top page:** `README.md` in the project root. `docs_src/index.rst` only includes it, so edit `README.md`, not `index.rst`.
- **API Reference:** generated from the docstrings in `markdown_to_mrkdwn/` via `sphinx.ext.autodoc`.

`README.md` is also the long description on PyPI, so one edit updates GitHub, PyPI and the docs site.

## Publishing

Push to `main`. The `CI Tests` workflow runs when `README.md`, `markdown_to_mrkdwn/**`, `tests/**`, `docs_src/**` or the workflows change, and when it succeeds, `Deploy Documentation to GitHub Pages` (`.github/workflows/deploy-docs.yml`) builds the site and deploys it. Nothing is committed back to the repository, and `docs_src/_build/` is git-ignored.

The deploy can also be run by hand from the Actions tab (`workflow_dispatch`).

## Building locally

```bash
pip install -r docs_src/requirements.txt
cd docs_src && make html
# open docs_src/_build/html/index.html
```

Use absolute URLs for links in `README.md`: relative links such as `LICENSE` do not resolve on PyPI or on the docs site.
