# Build the linux-auto CLI, the C ABI libraries, examples, and the FFI test.
# Blood 0.0.22 refuses `--emit staticlib` when package.blood lists -l flags, so
# the static archive is produced from a libs-free copy of the root manifest.

PREFIX ?= /usr/local
VERSION ?= 0.1.0
BLOOD ?= blood
CC ?= cc
CXX ?= c++
RUSTC ?= rustc

LIBDIR := lib
INCDIR := include
BUILDDIR := build

SO := $(LIBDIR)/liblinux_auto.so
A := $(LIBDIR)/liblinux_auto.a
PC := linux-auto.pc
CLI := linux-auto
C_TEST := $(BUILDDIR)/test_linux_auto
C_TEST_STATIC := $(BUILDDIR)/test_linux_auto_static
C_EXAMPLE := $(BUILDDIR)/ffi_c_example
CXX_EXAMPLE := $(BUILDDIR)/ffi_cpp_example
RUST_EXAMPLE := $(BUILDDIR)/ffi_rust_example

LDFLAGS_PRIVATE := -lssl -lcrypto -lX11 -lXtst -lbluetooth -lwayland-client -lxkbcommon -ldl -lpthread -lm

.PHONY: all cli lib pc examples test test-ffi test-blood test-blood-lib test-ui check lint clean install screenshots

all: cli lib pc

cli: $(CLI)

$(CLI): $(wildcard *.blood cli/*.blood native/*.c native/*.h native/protocols/*)
	$(BLOOD) build linux_auto.cli.main -o $(CLI)

lib: $(SO) $(A)

CABI_SRC := cabi/package.blood cabi/ffi.blood cabi/ffi_codec.blood cabi/ffi_session.blood cabi/ffi_transport.blood cabi/linux_auto_ffi.c include/linux_auto.h package.blood

$(SO): $(CABI_SRC)
	mkdir -p $(LIBDIR) $(BUILDDIR)
	$(BLOOD) build linux_auto.cabi --emit cdylib --rt-prefix la --emit-header $(BUILDDIR)/blood_exports.h -o $(SO)

$(A): $(CABI_SRC)
	mkdir -p $(LIBDIR) $(BUILDDIR)
	cp package.blood $(BUILDDIR)/package.blood.with-libs
	python3 -c "import pathlib; p=pathlib.Path('package.blood'); t=p.read_text(); s=t.find('libs: ['); e=t.find(']', s); p.write_text(t[:s]+'libs: []'+t[e+1:] if s>=0 and e>s else t)"
	$(BLOOD) build linux_auto.cabi --emit staticlib --rt-prefix la -o $(A); status=$$?; \
	  mv $(BUILDDIR)/package.blood.with-libs package.blood; \
	  exit $$status

pc: $(PC)

$(PC): linux-auto.pc.in
	sed -e 's|@PREFIX@|$(PREFIX)|g' -e 's|@VERSION@|$(VERSION)|g' linux-auto.pc.in > $(PC)

examples: $(C_EXAMPLE) $(CXX_EXAMPLE) $(RUST_EXAMPLE)

$(C_EXAMPLE): examples/ffi_c/main.c $(SO) include/linux_auto.h
	mkdir -p $(BUILDDIR)
	$(CC) -std=c11 -Wall -Wextra -I$(INCDIR) examples/ffi_c/main.c -L$(LIBDIR) -llinux_auto -o $@

$(CXX_EXAMPLE): examples/ffi_cpp/main.cpp $(SO) include/linux_auto.h
	mkdir -p $(BUILDDIR)
	$(CXX) -std=c++11 -Wall -Wextra -I$(INCDIR) examples/ffi_cpp/main.cpp -L$(LIBDIR) -llinux_auto -o $@

$(RUST_EXAMPLE): examples/ffi_rust/main.rs $(SO)
	mkdir -p $(BUILDDIR)
	if command -v $(RUSTC) >/dev/null 2>&1; then \
	  $(RUSTC) examples/ffi_rust/main.rs -o $@ -L $(LIBDIR) -llinux_auto -C link-arg=-Wl,-rpath,$(CURDIR)/$(LIBDIR); \
	else \
	  echo "rustc not found; skipping Rust example"; \
	fi

$(C_TEST): tests/ffi/test_linux_auto.c $(SO) include/linux_auto.h
	mkdir -p $(BUILDDIR)
	$(CC) -std=c11 -Wall -Wextra -I$(INCDIR) tests/ffi/test_linux_auto.c -L$(LIBDIR) -llinux_auto -o $@

$(C_TEST_STATIC): tests/ffi/test_linux_auto.c $(A) include/linux_auto.h
	mkdir -p $(BUILDDIR)
	$(CC) -std=c11 -Wall -Wextra -I$(INCDIR) tests/ffi/test_linux_auto.c $(A) $(LDFLAGS_PRIVATE) -o $@

check:
	$(BLOOD) check

lint:
	$(BLOOD) lint

test-blood:
	$(BLOOD) test --timeout 90

test-blood-lib:
	mkdir -p $(BUILDDIR)
	$(BLOOD) build linux_auto.example.main -o $(BUILDDIR)/blood_lib_example
	$(BUILDDIR)/blood_lib_example

test-ffi: $(C_TEST) $(C_TEST_STATIC) $(C_EXAMPLE) $(CXX_EXAMPLE) $(RUST_EXAMPLE)
	LD_LIBRARY_PATH=$(CURDIR)/$(LIBDIR):$$LD_LIBRARY_PATH ./$(C_TEST)
	./$(C_TEST_STATIC)
	LD_LIBRARY_PATH=$(CURDIR)/$(LIBDIR):$$LD_LIBRARY_PATH ./$(C_EXAMPLE)
	LD_LIBRARY_PATH=$(CURDIR)/$(LIBDIR):$$LD_LIBRARY_PATH ./$(CXX_EXAMPLE)
	if [ -x $(RUST_EXAMPLE) ]; then LD_LIBRARY_PATH=$(CURDIR)/$(LIBDIR):$$LD_LIBRARY_PATH ./$(RUST_EXAMPLE); fi

test-ui:
	PYTHONPATH=$(CURDIR)/ui python3 -m unittest discover -s tests/ui -t $(CURDIR) -p 'test_*.py'

test: test-blood test-ffi test-ui

screenshots:
	sh tools/screenshot-ui.sh

install: cli lib pc
	install -d $(DESTDIR)$(PREFIX)/bin \
	  $(DESTDIR)$(PREFIX)/lib \
	  $(DESTDIR)$(PREFIX)/include \
	  $(DESTDIR)$(PREFIX)/lib/pkgconfig \
	  $(DESTDIR)$(PREFIX)/share/linux-auto/ui \
	  $(DESTDIR)$(PREFIX)/share/applications \
	  $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps \
	  $(DESTDIR)$(PREFIX)/lib/systemd/user \
	  $(DESTDIR)$(PREFIX)/lib/udev/rules.d \
	  $(DESTDIR)$(PREFIX)/lib/udev \
	  $(DESTDIR)$(PREFIX)/share/licenses/linux-auto \
	  $(DESTDIR)$(PREFIX)/share/doc/linux-auto
	install -m 755 $(CLI) $(DESTDIR)$(PREFIX)/bin/linux-auto
	install -m 755 ui/linux-auto-ui $(DESTDIR)$(PREFIX)/bin/linux-auto-ui
	install -m 755 ui/linux-auto-car-shell $(DESTDIR)$(PREFIX)/bin/linux-auto-car-shell
	cp -a ui/linux_auto_ui $(DESTDIR)$(PREFIX)/share/linux-auto/ui/
	install -m 644 $(SO) $(DESTDIR)$(PREFIX)/lib/
	install -m 644 $(A) $(DESTDIR)$(PREFIX)/lib/
	install -m 644 include/linux_auto.h $(DESTDIR)$(PREFIX)/include/
	sed -e 's|@PREFIX@|$(PREFIX)|g' -e 's|@VERSION@|$(VERSION)|g' linux-auto.pc.in > $(DESTDIR)$(PREFIX)/lib/pkgconfig/linux-auto.pc
	install -m 644 pkgbuild/linux-auto.desktop $(DESTDIR)$(PREFIX)/share/applications/linux-auto.desktop
	install -m 644 pkgbuild/linux-auto.svg $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/linux-auto.svg
	install -m 644 pkgbuild/linux-auto.service $(DESTDIR)$(PREFIX)/lib/systemd/user/linux-auto.service
	install -m 644 pkgbuild/99-linux-auto-aoa.rules $(DESTDIR)$(PREFIX)/lib/udev/rules.d/99-linux-auto-aoa.rules
	install -m 755 pkgbuild/linux-auto-udev.sh $(DESTDIR)$(PREFIX)/lib/udev/linux-auto
	install -m 644 pkgbuild/hyprland-linux-auto.conf $(DESTDIR)$(PREFIX)/share/linux-auto/hyprland-linux-auto.conf
	install -m 644 LICENSE $(DESTDIR)$(PREFIX)/share/licenses/linux-auto/LICENSE
	install -m 644 LICENSES/MIT.txt $(DESTDIR)$(PREFIX)/share/licenses/linux-auto/MIT.txt
	install -m 644 docs/provenance.md $(DESTDIR)$(PREFIX)/share/doc/linux-auto/provenance.md
	install -m 644 README.md $(DESTDIR)$(PREFIX)/share/doc/linux-auto/README.md
	install -m 644 docs/omamobile.md $(DESTDIR)$(PREFIX)/share/doc/linux-auto/omamobile.md

clean:
	rm -rf $(LIBDIR) $(BUILDDIR) $(CLI) $(PC) examples/ffi_c/demo examples/ffi_rust/demo examples/ffi_rust/target
	find ui tests -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
