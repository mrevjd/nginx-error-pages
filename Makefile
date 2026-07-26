PYTHON ?= python3
RANGES ?= 300-308,400-599

all:
	$(PYTHON) generate.py --ranges $(RANGES)

# Pull the latest upstream code list into codes.json, then regenerate from it.
refresh:
	$(PYTHON) generate.py --refresh --ranges $(RANGES)

test:
	$(PYTHON) -m unittest discover -s tests

# The exclusions mirror HAND_MAINTAINED in generate.py. Keep them in sync.
clean:
	find . -maxdepth 1 -iname '[0-9][0-9][0-9].html' -not -iname '418.html' -not -iname '425.html' -exec rm \{\} \;

.PHONY: all refresh test clean
