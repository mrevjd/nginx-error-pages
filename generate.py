"""Render styled nginx error pages from a cached copy of the status.js.org code list."""

import argparse
import json
import sys

import requests

CODES_URL = "https://status.js.org/codes.json"
CODES_FILE = "codes.json"
DEFAULT_RANGES = "300-308,400-599"

# Written by hand: 418 has its own teapot layout, and 425 is absent from the
# upstream list. Regenerating either would destroy it, but both still need an
# error_page directive so nginx serves them.
HAND_MAINTAINED = frozenset({418, 425})

# A 304 response carries no body, so nginx rejects an error_page for it.
NO_BODY = frozenset({304})


def parse_ranges(spec):
    """Parse "300-308,400-599" into the set of status codes it covers."""
    parts = [part.strip() for part in spec.split(",") if part.strip()]
    if not parts:
        raise ValueError("no status codes in %r" % spec)

    codes = set()
    for part in parts:
        low, dash, high = part.partition("-")
        try:
            start = int(low)
            end = int(high) if dash else start
        except ValueError:
            raise ValueError("not a status code or range: %r" % part) from None
        if end < start:
            raise ValueError("range counts down: %r" % part) from None
        codes.update(range(start, end + 1))
    return codes


def should_generate_page(code, allowed):
    return code in allowed and code not in HAND_MAINTAINED


def error_page_directives(feed_codes, allowed):
    """nginx error_page lines for every code that has a page on disk."""
    codes = (set(feed_codes) | HAND_MAINTAINED) & allowed
    return ["error_page %d /%d.html;" % (code, code) for code in sorted(codes - NO_BODY)]


def numeric_codes(document):
    """Drop the "1xx", "2xx" class entries and key the rest by int."""
    return {int(key): value for key, value in document.items() if key.isdigit()}


def describe_changes(local, upstream):
    """Which entries upstream has added, dropped, or reworded since the cache."""
    local_keys, upstream_keys = set(local), set(upstream)
    return {
        "added": sorted(upstream_keys - local_keys),
        "removed": sorted(local_keys - upstream_keys),
        "changed": sorted(
            key for key in local_keys & upstream_keys if local[key] != upstream[key]
        ),
    }


def load_document(path=CODES_FILE):
    with open(path) as f:
        return json.load(f)


def fetch_document(url=CODES_URL):
    """Fetch the upstream list as (raw bytes, parsed).

    The bytes are what gets cached, so the file on disk stays byte-identical to
    upstream and a later comparison is not confused by reformatting.
    """
    response = requests.get(url)
    response.raise_for_status()
    return response.content, json.loads(response.content)


def report_upstream_changes(document, url=CODES_URL, stream=sys.stderr):
    """Warn if upstream has moved on. Best effort: an offline run still succeeds."""
    try:
        _, upstream = fetch_document(url)
    except (requests.RequestException, ValueError) as exc:
        # The full requests message drags in a urllib3 traceback, which buries
        # the point: the build succeeded, the check did not run.
        print(
            "note: could not check for a newer code list (%s)" % type(exc).__name__,
            file=stream,
        )
        return

    changes = describe_changes(document, upstream)
    if not any(changes.values()):
        return

    print("note: upstream code list has changed since %s" % CODES_FILE, file=stream)
    for label in ("added", "removed", "changed"):
        if changes[label]:
            print("      %-9s%s" % (label + ":", ", ".join(changes[label])), file=stream)
    print("      run `make refresh` to pull it in", file=stream)


def render_pages(codes, allowed):
    for code in sorted(codes):
        if not should_generate_page(code, allowed):
            continue
        with open("templates/%dxx.html" % (code // 100)) as f:
            content = f.read()
        content = content.replace("$ERROR_CODE", str(code))
        content = content.replace("$ERROR_NAME", codes[code]["message"])
        content = content.replace("$ERROR_DESC", codes[code]["description"])
        with open("%d.html" % code, "w") as output_file:
            output_file.write(content)
        print("Generated %d.html" % code)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ranges",
        default=DEFAULT_RANGES,
        help="status code ranges to generate (default: %(default)s)",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="fetch the latest code list into %s before generating" % CODES_FILE,
    )
    args = parser.parse_args(argv)

    try:
        allowed = parse_ranges(args.ranges)
    except ValueError as exc:
        parser.error(str(exc))

    if args.refresh:
        raw, document = fetch_document()
        with open(CODES_FILE, "wb") as f:
            f.write(raw)
        print("Updated %s" % CODES_FILE)
    else:
        document = load_document()

    codes = numeric_codes(document)
    render_pages(codes, allowed)

    with open("snippets/error_pages_content.conf", "w") as epc:
        for line in error_page_directives(codes, allowed):
            print(line, file=epc)

    if not args.refresh:
        sys.stdout.flush()  # keep the notice below the generated-page lines when piped
        report_upstream_changes(document)


if __name__ == "__main__":
    main()
