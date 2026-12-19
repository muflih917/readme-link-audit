# README Link Audit

A small, dependency-free Python CLI that checks links in Markdown documentation before you publish a README or merge a documentation PR. It checks relative files and Markdown heading anchors. Web requests are **opt-in** with `--online`.

## What it checks

- Markdown links and images, reference-style links, and HTML `href`/`src` attributes.
- Relative file paths, including URL-encoded spaces.
- Heading anchors in linked Markdown files, including repeated headings (`#setup-1`).
- Optional HTTP and HTTPS links with a timeout and a GET fallback when a server rejects HEAD.
- Fenced and inline code examples are ignored. `mailto:`, `tel:`, and other non-file schemes are skipped.

The tool reports broken links with a file path and line number. It exits with code `1` when links fail, `0` when they pass, and `2` for input errors. It does not modify your files.

## Install

Python 3.9 or newer is required. No runtime packages are needed.

```bash
git clone https://github.com/muflih917/readme-link-audit.git
cd readme-link-audit
python -m pip install -e .
```

## Use

```bash
# Check every .md file below the current directory
readme-link-audit .

# Check one README, including links to web pages
readme-link-audit README.md --online --timeout 8

# Machine-readable output for CI
readme-link-audit docs/ --json
```

For a CI job, run `readme-link-audit .` as a shell step after installing the package. The nonzero exit code will fail the job if local documentation links are broken. Run `--online` only when your CI environment has network access and you accept that external websites may rate-limit or change their responses.

## How it works

```mermaid
flowchart LR
    A[Markdown file or directory] --> B[Extract links outside code]
    B --> C{Link type}
    C -->|Relative path| D[Check file and heading anchor]
    C -->|HTTP or HTTPS with --online| E[Request website]
    C -->|Other scheme| F[Skip]
    D --> G[Findings and exit code]
    E --> G
    F --> G
```

## Limits

The extractor supports common Markdown links but does not implement the full CommonMark specification. It does not resolve URLs built dynamically by scripts, nor does it check a website's rendered navigation. External websites can reject automated requests even when a link works in a browser; review those findings manually.

## Test

```bash
python -m unittest discover -s tests -v
```

## Contributing

Issues and pull requests are welcome. Please include a small Markdown example and a test for a parser change. Avoid including private documentation or access tokens in bug reports.

## License

MIT. See [LICENSE](LICENSE).

