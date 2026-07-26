# nginx-error-pages

Styled HTTP status pages for nginx, generated from the [status.js.org](https://status.js.org) code
list.

Based on [denysvitali/nginx-error-pages](https://github.com/denysvitali/nginx-error-pages) (MIT),
with a different status code source, 3xx pages, and a Makefile driven build.

## Screenshots

### 502
![502 error page](screenshots/screenshot-1.png)

### 404
![404 error page](screenshots/screenshot-2.png)

### 418, I'm a Teapot
![418 error page](screenshots/screenshot-3.png)

## Requirements

- nginx with `ngx_http_sub_module`, used to substitute the hostname into page titles. It ships in
  the official nginx packages and Docker images, and in Debian/Ubuntu's `nginx-full`. Check with
  `nginx -V 2>&1 | grep -o with-http_sub_module`.
- Python 3 with `requests`, only if you want to regenerate the pages. Regenerating works offline,
  since the status code list is cached in `codes.json`; the network is only used to check for a
  newer list.

## Install

Clone to `/opt/nginx-error-pages`. The snippets set `root /opt/nginx-error-pages`, so either use
that path or edit `snippets/error_pages.conf` to match your own.

```bash
git clone https://github.com/mrevjd/nginx-error-pages.git /opt/nginx-error-pages

ln -s /opt/nginx-error-pages/snippets/error_pages.conf /etc/nginx/snippets/error_pages.conf
ln -s /opt/nginx-error-pages/snippets/error_pages_content.conf /etc/nginx/snippets/error_pages_content.conf
```

Add the include to each vhost:

```nginx
server {
        listen       80;
        listen       [::]:80;
        listen       443 ssl http2;
        listen       [::]:443 ssl http2;
        server_name  your-server;
        include snippets/ssl.conf;
        include snippets/error_pages.conf; # <== This
        root         /usr/share/nginx/html;

        location / {
                include snippets/reverse-proxy.conf;
                proxy_pass https://127.0.0.1:32400;
        }
}
```

Then reload:

```bash
nginx -t && systemctl reload nginx
```

## How it works

`snippets/error_pages_content.conf` maps each status to a page (`error_page 404 /404.html;` and so
on). `snippets/error_pages.conf` pulls that in and adds two locations:

- `/_errors/` serves the shared stylesheet, webfonts, and the teapot image.
- A regex location serves the pages themselves, marked `internal` so they are only reachable
  through an `error_page` redirect and never by requesting `/404.html` directly.

`sub_filter` swaps the `%{HOSTNAME}` placeholder in each page title for the request's `$host`.

## Regenerating the pages

```bash
make          # rewrite every NNN.html and error_pages_content.conf from codes.json
make refresh  # pull the latest upstream code list into codes.json, then regenerate
make test     # unit tests for the generator, no network needed
make clean    # remove the generated pages
```

Pages are built from `codes.json`, a cached copy of the
[status.js.org](https://status.js.org/codes.json) list, so a plain `make` is reproducible and
works offline. After generating, it checks upstream and tells you if the list has moved on:

```
note: upstream code list has changed since codes.json
      added:   451
      changed: 404, 503
      run `make refresh` to pull it in
```

Nothing is pulled in until you run `make refresh`, so an upstream reword can never silently
rewrite your pages. If the check cannot reach the network it prints a note and the build still
succeeds.

Restrict which codes get pages with `RANGES`, which accepts ranges and bare codes:

```bash
make RANGES=400-599      # 4xx and 5xx only
make RANGES=404,410,500  # just those three
```

To restyle, edit `templates/1xx.html` through `templates/5xx.html` and run `make`. Each template
uses the placeholders `$ERROR_CODE`, `$ERROR_NAME`, and `$ERROR_DESC`.

Two pages are hand written and are never regenerated: `418.html`, which has its own teapot layout,
and `425.html`, which is missing from the upstream code list. Both are listed in `HAND_MAINTAINED`
in `generate.py`, both are preserved by `make clean`, and both still get an `error_page` directive
so nginx serves them.

304 is deliberately left out of the `error_page` directives, since a 304 response carries no body.

## Preview with Docker

```bash
docker build -t nginx-error-pages .
docker run --rm -p 8080:80 nginx-error-pages
```

Then open <http://localhost:8080/404.html>. The preview container serves the pages as ordinary
static files, so they are not `internal` here and the title shows the literal `%{HOSTNAME}`.

## License

MIT, see [LICENSE](LICENSE). Original copyright Denys Vitali.
