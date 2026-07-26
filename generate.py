"""Render styled nginx error pages from the status.js.org status code list."""

import argparse

import requests

CODES_URL = "https://status.js.org/codes.json"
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


def fetch_codes(url=CODES_URL):
    """Fetch the upstream list, keyed by int. Class entries ("4xx") are dropped."""
    response = requests.get(url)
    response.raise_for_status()
    return {int(k): v for k, v in response.json().items() if k.isdigit()}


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
    args = parser.parse_args(argv)

    try:
        allowed = parse_ranges(args.ranges)
    except ValueError as exc:
        parser.error(str(exc))

    codes = fetch_codes()
    render_pages(codes, allowed)

    with open("snippets/error_pages_content.conf", "w") as epc:
        for line in error_page_directives(codes, allowed):
            print(line, file=epc)


if __name__ == "__main__":
    main()
