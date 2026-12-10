# makefile.mk — the make targets of a Typst slide course (cathedra).
#
# The course Makefile sets the options it needs, then includes this file. Its
# directory is Typst's root (lib/, .cache/, out/); the sources (lectures/,
# modules/, common/, widgets/) are there too, or in SRC:
#
#   SLIDES_SCHEDULE := ../../course.yaml
#   BIB             := ../src/main.bib
#   include cathedra/makefile.mk           (the link `cathedra setup` makes)
#   include cathedra/typst/makefile.mk     (cathedra as a git submodule)
#
# The targets run the `cathedra` command (CATHEDRA): the released
# package (cathedra-slides) through uvx by default, or, when this file is in a checkout of
# cathedra (e.g. the course's submodule), that checkout's own version through
# `uv run --project` (edits are picked up at once; Rust edits rebuild the
# extension). See docs/course.md.
#
# Options (set before the include):
#   BIB              the Zotero / Better BibTeX bibliography (required)
#   SLIDES_SCHEDULE  YAML with `lectures: [{id, title, target}]`: deck titles,
#                    order and target times for `make outline` (optional)
#   DECK             the deck `make serve` shows (default: the first one)
#   PORT             dev server port (default 8000)
#   SOCKET           serve on this Unix socket instead of PORT
#   MDX_SRC          slide-app MDX modules, for `make convert` (../src/modules)
#   MDX_MACROS       their MathJax macros (../src/lectures/common/macros.tex)
#   MDX_LECTURES     slide-app MDX decks, for `make convert LECTURE=` (../src/lectures)
#   OUT              output directory (out)
#   SRC              the sources' directory, under the course's (.)
#   DECKS            the decks html / pdf / check build (all of $(SRC)/lectures/:
#                    a deck <id> is lectures/<id>.typ or lectures/<id>/<id>.typ)
#   DEV              DEV=1: `make html` builds for the author (E opens the
#                    sources, references link to Zotero), as `make serve` does
#   ZOTERO           ZOTERO=1: the local Zotero app completes the .bib with the
#                    references cited by DOI / URL, and gives the dev links
#                    (lib/zotero.json); see docs/citations.md
#   OVERFLOW         OVERFLOW=1: Touying's overflow check too (costly; also
#                    sees a content too wide), for `make check` and the dev
#                    servers (shift-O turns it on or off in one)
#   STRICT           STRICT=1: `make check` fails on overflowing slides

#@option BIB the Zotero / Better BibTeX bibliography (required) {set by the course}
#@option SOCKET serve on this Unix socket instead of PORT {none}
#@option DEV DEV=1: `make html` builds for the author (E opens the sources, references link to Zotero) {unset}
#@option ZOTERO ZOTERO=1: the local Zotero app fetches the references cited by DOI / URL into the .bib, and gives the dev links {unset}
#@option OVERFLOW OVERFLOW=1: Touying's overflow check too (costly; also sees a content too wide), for check and the dev servers {unset}
#@option STRICT STRICT=1: `make check` fails on overflowing slides {unset}
TYPST_APP       := $(patsubst %/,%,$(dir $(lastword $(MAKEFILE_LIST))))
# the checkout of cathedra this file is in, if any (textually: TYPST_APP may
# be a link)
CATHEDRA_DEV   := $(patsubst %/,%,$(dir $(TYPST_APP)))
#@option CATHEDRA the cathedra command {uv run --project <checkout> --package cathedra-slides cathedra in a checkout of cathedra, else uvx --from cathedra-slides cathedra}
# (TYPST_SLIDES, its former name, still counts)
ifdef TYPST_SLIDES
CATHEDRA    ?= $(TYPST_SLIDES)
endif
# (a checkout: the uv workspace, with the slides plugin in cathedra-slides/)
ifneq ($(wildcard $(CATHEDRA_DEV)/cathedra-slides/src/cathedra_slides/__init__.py),)
CATHEDRA    ?= uv run --quiet --all-extras --project $(CATHEDRA_DEV) --package cathedra-slides cathedra
else
CATHEDRA    ?= uvx --from cathedra-slides cathedra
endif
#@option SRC the sources (lectures/, modules/, common/, widgets/); this directory stays Typst's root (lib/, .cache/, out/)
SRC             ?= .
export SLIDES_SRC := $(SRC)
# A deck <id>: $(SRC)/lectures/<id>/<id>.typ, or $(SRC)/lectures/<id>.typ
deck-file = $(firstword $(wildcard $(SRC)/lectures/$(1)/$(1).typ) $(SRC)/lectures/$(1).typ)
#@option DECKS the decks html / pdf / check build {every deck of $(SRC)/lectures/}
DECKS           ?= $(sort $(patsubst $(SRC)/lectures/%.typ,%,$(wildcard $(SRC)/lectures/*.typ)) \
                     $(foreach d,$(patsubst %/,%,$(wildcard $(SRC)/lectures/*/)),$(if $(wildcard $(d)/$(notdir $(d)).typ),$(notdir $(d)))))
#@option DECK the deck `make serve` shows {the first of DECKS}
DECK            ?= $(firstword $(DECKS))
#@option PORT dev server port
PORT            ?= 8000
#@option OUT output directory
OUT             ?= out
#@option MDX_SRC slide-app MDX modules, for `make convert`
MDX_SRC         ?= ../src/modules
#@option MDX_MACROS their MathJax macros
MDX_MACROS      ?= ../src/lectures/common/macros.tex
#@option MDX_LECTURES slide-app MDX decks, for `make convert LECTURE=`
MDX_LECTURES    ?= ../src/lectures
#@option MDX_BACKUP where `make convert` moves each MDX file it converted {none: left in place}
MDX_BACKUP      ?=
#@option SLIDES_SCHEDULE YAML listing the decks (`lectures:` with id, title, target): titles, order and target times for `make outline` {none}
SLIDES_SCHEDULE ?=
export SLIDES_SCHEDULE

# The course site (`cathedra site`): the decks of the schedule, the pages
# (Jinja2 templates, the schedule's `site:` block: by default an index), the
# PDFs, deployed by rsync. `dev: true` entries are in the dev site only.
#@option DESTDIR the site `make site` builds and `make deploy` publishes
DESTDIR         ?= $(OUT)/site
#@option DESTDIR_DEV the dev site (with the `dev: true` decks), `make site-dev` / `deploy-dev`
DESTDIR_DEV     ?= $(OUT)/site-dev
#@option SITE_DECKS the decks' sub-directory of the site (with STATIC and the PDFs), e.g. `slides`: the pages stay above it, next to what else the course publishes there {none: the site's root}
SITE_DECKS      ?=
#@option SITE_URL the site's public URL (`site.url` in the templates) {none}
SITE_URL        ?=
#@option SITE_URL_DEV the dev site's {none}
SITE_URL_DEV    ?=
#@option STATIC a directory copied as is into the decks' directory, e.g. the `externalPdf` files {none}
STATIC          ?=
#@option DEPLOY_DEST where `make deploy` rsyncs the site, e.g. host:/var/www/course/ {none}
DEPLOY_DEST     ?=
#@option DEPLOY_DEST_DEV where `make deploy-dev` rsyncs the dev site {none}
DEPLOY_DEST_DEV ?=
#@option DEPLOY_PDF no: deploy without (re)compiling the PDFs
DEPLOY_PDF      ?= yes
#@option ZIP_OUT the archive `make zip` writes {$(DESTDIR).zip}
ZIP_OUT         ?= $(DESTDIR).zip
#@option COURSE_PORT port of `make serve-course` / `make serve-dev` (index + decks)
COURSE_PORT     ?= 9010
#@option COURSE_IDLE seconds after which serve-course / serve-dev stop the dev server of a deck no page of which is open (0: never)
COURSE_IDLE     ?= 300

TS       := $(CATHEDRA)
# the engine's directory in the course: cathedra (a submodule or a link), or
# the former slide-app
ENGINE_DIR := $(firstword $(wildcard cathedra slide-app) cathedra)
GEN      := lib/refs-links.json $(ENGINE_DIR)

.PHONY: migrate-bib ALWAYS help update-makefile check-makefile unused-media optimize-images compute-svg-bb install-vscode open-slide images check-images setup outline outline-slides duplicates timings timing-apply serve html build snapshots pdf handout check format convert space live-test clean migrate check-version

# `make help`: the text below, in sections. A line at column 0 is a section
# title, "  <target>  <description>" an entry, a deeper line its continuation.
# A course adds its own section with HELP_PROJECT (a define, exported; also
# taken from the environment, e.g. from a wrapper Makefile).
define HELP_TEXT
Typst slides (cathedra) — decks: $(DECKS)

Set up
  setup           the engine link (cathedra), bibliography
  migrate-bib     slide-app `zotero` fields of the .bib -> lib/zotero.json
  install-vscode  VS Code task (show the slide under the cursor) and Tinymist settings

Write and preview
  serve           dev server for DECK=$(DECK) on http://localhost:$(PORT)
                  (live reload; H help, T outline + slide types, M todo markers,
                  E edit slide, shift-E include chain)
  open-slide      FILE=<.typ> LINE=<n>: move the running deck to that slide
  outline         deck structure, slide counts and time vs the schedule's target
  outline-slides  the same, with every slide and its file:line
  duplicates      the files #included more than once (by one deck or several)
  timings         the slide times recorded while presenting (ctrl-alt-T in a served
                  deck), per deck and day: timings.jsonl
  timing-apply    write them into the slides as #timing("<day>", "4m30s")
                  (DECKS=… to select, DATE=YYYY-MM-DD one day, DRY=1 to only say)

Build the decks
  html / build    the web decks, $(OUT)/<deck>/
  pdf             printable PDFs, $(OUT)/<deck>.pdf (every step)
  handout         handouts, $(OUT)/<deck>-handout.pdf (the last step of each slide)
  snapshots       pictures of the React widgets for pdf / handout (headless Chromium,
                  cathedra-slides[browser])
  clean           remove $(OUT)/

Check
  check           compile every deck, fail on errors; report overflowing
                  slides (STRICT=1: fail on them; OVERFLOW=1: Touying's check)
  live-test       browser checks of the viewer (cathedra-slides[browser], pytest)

Images and media
  images          fetch the missing images given by an origin (URL, Zotero) to
                  their path (commit them), downsampled
  check-images    list the heavy images of the course (> 1 MB or > 2400 px)
  optimize-images  PNG/JPEG/GIF -> WebP, capped in size, references rewritten
                  (DRY=1, PRUNE=1)
  compute-svg-bb  trim SVGs to their content: SVG=<files or dirs> (default
                  $(SRC)/modules $(SRC)/common), APPLY=1 writes
  unused-media    media files no .typ references (CLEAN=1 removes them)

Maintain the sources
  format          indent every .typ of the course (typstyle)
  space           blank lines between slides in every .typ (idempotent)
  migrate         migrate the sources to the engine's API version (DRY=1: diff
                  only, see docs/upgrading.md)
  convert         MODULE=<topic>: port $(MDX_SRC)/<topic>/<topic>.mdx
                  (MODULE=<dir>/<file>: <dir>/<file>.mdx; LECTURE=<id>: the deck
                  $(MDX_LECTURES)/<id>/<id>.mdx -> $(SRC)/lectures/<id>[/<id>].typ)
                  (overwrites hand edits of the .typ: check git diff;
                  MDX_BACKUP=<dir>: moves each converted .mdx there)
  update-makefile / check-makefile  refresh / verify the generated option list
                  of the Makefile

Course site (decks of the schedule + pages, by default an index)
  serve-course    the production site, live: pages + its decks on
                  http://localhost:$(COURSE_PORT) (no `dev: true` entry)
  serve-dev       the same for the dev site (with the `dev: true` ones)
  site / site-dev  $(DESTDIR)/ / $(DESTDIR_DEV)/ (dev: with the dev: true decks)
  site-pdf / site-pdf-dev  PDFs of the pdf: true decks into <decks>/pdf/
                  (MD5-cached; FORCE=1)
  site-force / site-dev-force  the same, from an empty directory
  deploy / deploy-dev  site + PDFs, rsync to DEPLOY_DEST(_DEV) (DRY=1: rsync -n;
                  DEPLOY_PDF=no); a missing DEPLOY_DEST: asks to create it
  zip             $(ZIP_OUT) (the site, PDFs excluded)
endef
export HELP_TEXT
HELP_PROJECT ?=
export HELP_PROJECT

# Colours, when the output is a terminal and NO_COLOR is unset
# (https://no-color.org): a section title in bold, a target in cyan.
# HELP_COLOR=yes|no forces it either way.
HELP_COLOR ?= auto
define HELP_AWK
/^[^ ]/ { print b $$0 r; next }
/^  [^ ]/ { t = substr($$0, 3); n = index(t, "  "); if (!n) n = length(t) + 1; print "  " c substr(t, 1, n - 1) r substr(t, n); next }
{ print }
endef
export HELP_AWK

help:
	@if [ "$(HELP_COLOR)" = yes ] || { [ "$(HELP_COLOR)" = auto ] && [ -t 1 ] && [ -z "$$NO_COLOR" ]; }; then \
		b=$$(printf '\033[1m'); c=$$(printf '\033[36m'); r=$$(printf '\033[0m'); \
	else b=; c=; r=; fi; \
	{ printf '%s\n' "$$HELP_TEXT"; \
	  [ -z "$$HELP_PROJECT" ] || printf '\n%s\n' "$$HELP_PROJECT"; \
	} | awk -v b="$$b" -v c="$$c" -v r="$$r" "$$HELP_AWK"

# The API version the sources are migrated to (.cathedra-version, formerly
# .slide-app-version; missing = 1)
# against the engine's (VERSION): a warning, not an error. See docs/upgrading.md.
check-version:
	@have=$$(cat .cathedra-version 2>/dev/null || cat .slide-app-version 2>/dev/null || echo 1); want=$$(cat $(TYPST_APP)/VERSION 2>/dev/null || echo 1); \
	  [ "$$have" -ge "$$want" ] || echo "warning: the course is at API $$have, the engine at $$want: run 'make migrate DRY=1' then 'make migrate' (docs/upgrading.md)" >&2

migrate:
	@SLIDES_BIB=$(BIB) $(TS) migrate $(if $(DRY),--dry-run)

# the engine, as the decks import it (/cathedra/lib/slides.typ: a link to
# the package's Typst files); a course with cathedra as a submodule in its
# directory imports /cathedra/typst/lib/slides.typ, and this rule does nothing
$(ENGINE_DIR):
	@$(TS) setup

setup:
	$(TS) setup $(BIB)

# the links of the references, refreshed when the bib changes (fails on a
# duplicate key)
# With ZOTERO, on every run (the sources may cite a new DOI / URL): cheap
# when nothing is missing (lib/zotero.json caches the lookups)
SYNC_FLAGS = $(if $(filter 1 yes true,$(ZOTERO)),--zotero --src=$(SRC))
# With ZOTERO, the dev servers (`make serve`, and those `serve-course` /
# `serve-dev` start) fetch the references cited while editing, as they come
export CATHEDRA_ZOTERO_BIB := $(if $(filter 1 yes true,$(ZOTERO)),$(BIB))
# With OVERFLOW, the dev servers start with Touying's overflow check on
export CATHEDRA_OVERFLOW := $(if $(filter 1 yes true,$(OVERFLOW)),1)
lib/refs-links.json: $(BIB) $(if $(filter 1 yes true,$(ZOTERO)),ALWAYS)
	$(TS) sync $(SYNC_FLAGS) $(BIB)

# the slide-app `zotero = {…}` fields of the .bib -> lib/zotero.json (local),
# the `file = {…}` fields (local paths) dropped
migrate-bib:
	$(TS) sync --migrate $(BIB)

ALWAYS:

outline: $(GEN)
	@$(TS) outline $(DECKS)

outline-slides: $(GEN)
	@$(TS) outline --slides $(DECKS)

timings:
	@$(TS) timing show

timing-apply: $(GEN)
	@$(TS) timing apply $(DECKS) $(if $(DATE),--date=$(DATE)) $(if $(DRY),--dry-run)

duplicates:
	@$(TS) outline --duplicates $(DECKS)

serve: $(GEN) images check-version
	$(TS) serve $(call deck-file,$(DECK)) --out=$(OUT) $(if $(SOCKET),--socket=$(SOCKET),--port=$(PORT))

html build: $(GEN) images check-version
	@$(TS) build --out=$(OUT) $(if $(DEV),--dev) $(foreach d,$(DECKS),$(call deck-file,$(d)))

# Pictures of the React widgets (#interactive) for the PDFs: one headless
# Chromium for all the decks, only for the pictures not in .cache/widgets yet.
# Without a browser, or if it fails, the PDFs show the widgets' fallbacks.
snapshots: $(GEN)
	@$(TS) snapshots $(foreach d,$(DECKS),$(call deck-file,$(d))) || echo "snapshots failed: the PDFs show the widgets' fallbacks"

# Images given by an origin and missing (#img(path("x.webp"), origin: …)):
# downloaded (.cache/images/raw), shrunk and written to their path, files of
# the course to commit. See docs/images.md.
images:
	@$(TS) images || echo "images: some images could not be fetched"

check-images:
	@$(TS) images --check

pdf: $(GEN) images snapshots check-version
	@$(TS) pdf --out=$(OUT) $(foreach d,$(DECKS),$(call deck-file,$(d)))

handout: $(GEN) images snapshots
	@$(TS) pdf --handout --out=$(OUT) $(foreach d,$(DECKS),$(call deck-file,$(d)))

# Overflowing slides are reported (the overflow markers; with OVERFLOW,
# Touying's check too); an error with STRICT.
check: $(GEN)
	@$(TS) check --out=$(OUT) $(if $(filter 1 yes true,$(STRICT)),--strict) $(if $(filter 1 yes true,$(OVERFLOW)),--touying-overflow) $(foreach d,$(DECKS),$(call deck-file,$(d)))

convert: $(GEN)
	@test -n "$(MODULE)$(LECTURE)" || { echo "usage: make convert MODULE=<topic>[/<file>] | LECTURE=<id>"; exit 2; }
	$(if $(MODULE),SLIDES_BIB=$(BIB) $(TS) convert --src $(MDX_SRC) --macros $(MDX_MACROS) $(if $(MDX_BACKUP),--backup $(MDX_BACKUP)) $(MODULE))
	$(if $(LECTURE),SLIDES_BIB=$(BIB) $(TS) convert --deck --src $(MDX_LECTURES) --macros $(MDX_MACROS) $(if $(MDX_BACKUP),--backup $(MDX_BACKUP)) $(LECTURE))

format:
	@command -v typstyle >/dev/null || { echo "format: needs typstyle (brew install typstyle)"; exit 2; }
	typstyle -i $(wildcard $(addprefix $(SRC)/,common/*.typ lectures/*.typ lectures/*/*.typ lectures/*/figures/*.typ modules/*/*.typ modules/*/figures/*.typ))

space:
	$(TS) space $(wildcard $(SRC)/modules/*/*.typ $(SRC)/lectures/*.typ $(SRC)/lectures/*/*.typ)

# the viewer's browser tests (cathedra-slides/tests/browser/ of cathedra, a
# checkout with the [browser] extra), against the course's DECK
live-test:
	cd $(CATHEDRA_DEV) && SLIDES_COURSE=$(CURDIR) SLIDES_DECK=$(DECK) uv run --package cathedra-slides --extra browser pytest -m browser cathedra-slides/tests

# The generated option list of the course Makefile, from the `#@option` lines
# above; the include line and what the course sets stay.
update-makefile:
	@$(TS) sync-makefile --file $(firstword $(MAKEFILE_LIST)) $(ARGS)

check-makefile:
	@$(TS) sync-makefile --file $(firstword $(MAKEFILE_LIST)) --check $(ARGS)

# Housekeeping on the course's media (the Typst variants of slide-app's CLI).
SVG ?= $(SRC)/modules $(SRC)/common
unused-media:
	@$(TS) unused-media $(if $(CLEAN),--clean)

optimize-images:
	@$(TS) optimize-images --typst --src $(SRC) $(if $(PRUNE),--prune) $(if $(DRY),--dry) $(ARGS)

compute-svg-bb:
	@$(TS) compute-svg-bb $(wildcard $(SVG)) $(if $(APPLY),--apply)

install-vscode:
	@$(TS) install-vscode --typst --course-dir . $(ARGS)

open-slide:
	@test -n "$(FILE)$(LINE)" || { echo "usage: make open-slide FILE=<file.typ> LINE=<n>"; exit 2; }
	@$(TS) open-slide $(FILE) $(LINE) --dir .

# ------------------------------------------------------------ the course site
# `cathedra site`: deck list, flags and pages from $(SLIDES_SCHEDULE), the
# outlines the builds write.
.PHONY: site-data pre-deploy site site-dev site-force site-dev-force site-pdf site-pdf-dev deploy deploy-dev zip serve-course serve-dev
SITE       := $(TS) site
SITE_FLAGS  = $(if $(STATIC),--static=$(STATIC)) $(if $(SITE_DECKS),--decks=$(SITE_DECKS))
# where the decks, STATIC and the PDFs go
DECKS_DIR     = $(DESTDIR)$(if $(SITE_DECKS),/$(SITE_DECKS))
DECKS_DIR_DEV = $(DESTDIR_DEV)$(if $(SITE_DECKS),/$(SITE_DECKS))

# The course's hooks: it adds its rule with `::`. site-data refreshes the
# files the pages read (the schedule's `site.data`): cheap, it runs before
# every site build (the practicals need none: the notebooks plugin gives the
# pages `data.practicals`); pre-deploy runs before `deploy` / `deploy-dev` only.
site-data::
	@:

pre-deploy:: site-data
	@:

site: $(GEN) check-version | site-data
	@$(SITE) build --out=$(DESTDIR) $(SITE_FLAGS) $(if $(SITE_URL),--url=$(SITE_URL))

site-dev: $(GEN) | site-data
	@$(SITE) build --dev --out=$(DESTDIR_DEV) $(SITE_FLAGS) $(if $(SITE_URL_DEV),--url=$(SITE_URL_DEV))

site-force:
	rm -rf $(DESTDIR)
	@$(MAKE) --no-print-directory site

site-dev-force:
	rm -rf $(DESTDIR_DEV)
	@$(MAKE) --no-print-directory site-dev

# compiled again only when the MD5 of what the last compilation read changed
site-pdf: $(GEN) snapshots
	@$(SITE) pdf --out=$(DECKS_DIR)/pdf $(if $(FORCE),--force)

site-pdf-dev: $(GEN) snapshots
	@$(SITE) pdf --dev --out=$(DECKS_DIR_DEV)/pdf $(if $(FORCE),--force)

# The deploy destination $(1) (host:dir or a local dir) must exist: rsync only
# creates its last level. If it does not, ask before creating it (mkdir -p,
# over ssh for host:dir); never without a yes on the terminal, and never with
# DRY=1. Checked before the build, so a missing directory fails fast.
define check-deploy-dest
	@dest='$(1)'; \
	case "$$dest" in \
	  [!/]*:*) host="$${dest%%:*}"; dir="$${dest#*:}"; where="$$dest (on $$host)"; \
	           run() { ssh "$$host" "$$1"; } ;; \
	  *)       host=; dir="$$dest"; where="$$dest"; run() { sh -c "$$1"; } ;; \
	esac; \
	[ -n "$$dir" ] || exit 0; \
	run "test -d '$$dir'"; st=$$?; \
	[ $$st -eq 0 ] && exit 0; \
	[ $$st -eq 255 ] && { echo "ERROR: cannot reach $$host to check $$dir"; exit 1; }; \
	echo "The deploy directory $$where does not exist."; \
	if [ -n "$(DRY)" ]; then echo "(DRY=1: not creating it; rsync -n may fail)"; exit 0; fi; \
	if ! ( : </dev/tty ) 2>/dev/null; then echo "ERROR: no terminal to ask; create it by hand"; exit 1; fi; \
	printf 'Create it (mkdir -p)? [y/N] ' >/dev/tty; read ans </dev/tty; \
	case "$$ans" in \
	  [yY]|[yY][eE][sS]) run "mkdir -p '$$dir'" && echo "Created $$where" ;; \
	  *) echo "Not created: deploy stopped."; exit 1 ;; \
	esac
endef

# rsync of the site $(1) to $(2): with SITE_DECKS, the decks' directory with
# --delete, then the pages alone (what else is there is the course's: left
# alone); else the whole site with --delete. DRY=1: rsync -n.
rsync-site = $(if $(SITE_DECKS),rsync --delete -az$(if $(DRY),n)v $(1)/$(SITE_DECKS)/ $(patsubst %/,%,$(2))/$(SITE_DECKS)/ && rsync -az$(if $(DRY),n)v --exclude=/$(SITE_DECKS)/ $(1)/ $(2),rsync --delete -az$(if $(DRY),n)v $(1)/ $(2))

# `pre-deploy` first (it may drop files the site copies), then the site and
# its PDFs in a sub-make, checked for local absolute paths, then rsync.
deploy: pre-deploy
	@test -n "$(DEPLOY_DEST)" || { echo "ERROR: DEPLOY_DEST is not set — define it in the course Makefile, e.g.  DEPLOY_DEST := host:/var/www/course/"; exit 1; }
	$(call check-deploy-dest,$(DEPLOY_DEST))
	@$(MAKE) --no-print-directory site $(if $(filter no,$(DEPLOY_PDF)),,site-pdf)
	@$(SITE) check --out=$(DESTDIR)
	$(call rsync-site,$(DESTDIR),$(DEPLOY_DEST))

deploy-dev: pre-deploy
	@test -n "$(DEPLOY_DEST_DEV)" || { echo "ERROR: DEPLOY_DEST_DEV is not set — define it in the course Makefile, e.g.  DEPLOY_DEST_DEV := host:/var/www/course-dev/"; exit 1; }
	$(call check-deploy-dest,$(DEPLOY_DEST_DEV))
	@$(MAKE) --no-print-directory site-dev $(if $(filter no,$(DEPLOY_PDF)),,site-pdf-dev)
	@$(SITE) check --out=$(DESTDIR_DEV)
	$(call rsync-site,$(DESTDIR_DEV),$(DEPLOY_DEST_DEV))

zip: site
	@rm -f $(ZIP_OUT)
	@cd $(dir $(abspath $(DESTDIR))) && zip -rq $(abspath $(ZIP_OUT)) $(notdir $(abspath $(DESTDIR))) -x '*.pdf' '*/.*'
	@echo "Wrote $(ZIP_OUT)"

# The whole course: the pages (the index on /), each deck's own dev server
# (live reload, E…) started on its first request under /[SITE_DECKS/]<id>/
# (socket $(OUT)/<id>.sock), stopped once none of its pages has been open
# for COURSE_IDLE seconds; other files from STATIC, then the site (its
# pdf/). Only what the production site lists: no `dev: true` entry
# (serve-dev: the dev site).
serve-course: $(GEN) | site-data
	$(SITE) serve --port=$(COURSE_PORT) --idle=$(COURSE_IDLE) --sockets=$(OUT) $(SITE_FLAGS) $(if $(SITE_URL),--url=$(SITE_URL)) --static=$(DESTDIR)

# serve-course for the dev site: the `dev: true` entries too
serve-dev: $(GEN) | site-data
	$(SITE) serve --dev --port=$(COURSE_PORT) --idle=$(COURSE_IDLE) --sockets=$(OUT) $(SITE_FLAGS) $(if $(SITE_URL_DEV),--url=$(SITE_URL_DEV)) --static=$(DESTDIR_DEV) --static=$(DESTDIR)

clean:
	rm -rf $(OUT) .cache/widgets .cache/images/raw
