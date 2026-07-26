PYTHON ?= python3
RANGES ?= 300-308,400-599
ROOT   ?= /data/www/nginx-error-pages

all:
	$(PYTHON) generate.py --ranges $(RANGES) --root $(ROOT)

# The container serves pages from /opt, so the location blocks need that root.
docker-conf:
	$(PYTHON) generate.py --ranges $(RANGES) --root /opt/nginx-error-pages

clean:
	# find . -maxdepth 1 -iname '[0-9][0-9][0-9].html' -not -iname '418.html' -exec rm \{\} \;
	find . -maxdepth 1 -iname '[0-9][0-9][0-9].html' -not -iname '418.html' -not -iname '425.html' -exec rm \{\} \;

.PHONY: all docker-conf clean

