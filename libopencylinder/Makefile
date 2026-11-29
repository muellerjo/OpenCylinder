# libopencylinder — plain C99, no dependencies.
#   make            build libopencylinder.a
#   make test       unit tests + conformance vectors
#   make CC=clang test
CC      ?= cc
CFLAGS  ?= -std=c99 -O2 -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror
CFLAGS  += -Iinclude
SRC     := src/oc_time.c src/oc_decision.c
OBJ     := $(SRC:.c=.o)

all: libopencylinder.a

libopencylinder.a: $(OBJ)
	$(AR) rcs $@ $^

tests/%: tests/%.c libopencylinder.a ../conformance/decisions-v1.h
	$(CC) $(CFLAGS) -Wno-conversion $< libopencylinder.a -o $@

test: tests/test_unit tests/test_conformance
	./tests/test_unit
	./tests/test_conformance

clean:
	rm -f $(OBJ) libopencylinder.a tests/test_unit tests/test_conformance

.PHONY: all test clean
