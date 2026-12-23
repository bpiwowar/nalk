# makefile.mk — the make targets of a Typst slide course (nalk).
#
# The course Makefile sets the options it needs, then includes this file. Its
# directory is Typst's root (lib/, .cache/, out/); the sources (lectures/,
# modules/, common/, widgets/) are there too, or in SRC:
#
#   BIB             := src/main.bib
#   include ../lib/nalk/typst/makefile.mk   (nalk as a git submodule,
#                                               here in ../lib/nalk)
#   include $(shell uvx --from nalk-slides nalk paths makefile)
#                                               (the released package)
#
# The targets run the `nalk` command (NALK): the released
# package (nalk-slides) through uvx by default, or, when this file is in a checkout of
# nalk (e.g. the course's submodule), that checkout's own version through
# `uv run --project` (edits are picked up at once; Rust edits rebuild the
# extension). See docs/course.md.
#
# Options (set before the include):
#   BIB              the Zotero / Better BibTeX bibliography (required)
#   COURSE_YAML      the course file (default: course.yaml here or above)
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
#   AUTHOR           AUTHOR=1: `make html` builds for the author (E opens the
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
#@option AUTHOR AUTHOR=1: `make html` builds for the author (E opens the sources, references link to Zotero) {unset}
#@option ZOTERO ZOTERO=1: the local Zotero app fetches the references cited by DOI / URL into the .bib, and gives the dev links {unset}
#@option OVERFLOW OVERFLOW=1: Touying's overflow check too (costly; also sees a content too wide), for check and the dev servers {unset}
#@option STRICT STRICT=1: `make check` fails on overflowing slides {unset}
TYPST_APP       := $(patsubst %/,%,$(dir $(lastword $(MAKEFILE_LIST))))
# the checkout of nalk this file is in, if any (textually: TYPST_APP may
# be a link)
NALK_DEV   := $(patsubst %/,%,$(dir $(TYPST_APP)))
#@option NALK the nalk command {uv run --all-packages --project <checkout> nalk in a checkout of nalk, else uvx --from nalk-slides nalk}
# (TYPST_SLIDES, its former name, still counts)
ifdef TYPST_SLIDES
NALK    ?= $(TYPST_SLIDES)
endif
# (a checkout: the uv workspace, with the slides plugin in lib/nalk-slides/)
ifneq ($(wildcard $(NALK_DEV)/lib/nalk-slides/src/nalk_slides/__init__.py),)
NALK    ?= uv run --quiet --all-packages --all-extras --project $(NALK_DEV) nalk
else
NALK    ?= uvx --from nalk-slides nalk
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
#@option COURSE_YAML the course file: lectures (titles, order, target times), sites, pages {course.yaml here or above}
COURSE_YAML     ?=
ifneq ($(strip $(COURSE_YAML)),)
export NALK_COURSE := $(abspath $(COURSE_YAML))
endif

# The course site (`nalk site`): the decks of the schedule, the pages
# (Jinja2 templates, the course file's `pages:` block: by default an index), the
# PDFs, deployed by rsync. A course has sites (`sites:` in the schedule,
# `nalk sites` lists them; by default `main`, without the `dev` entries,
# and `dev`, with everything). `make site`, `deploy`, `serve-course` are main's;
# each site has its own targets, `site-<site>`, `deploy-<site>`,
# `site-pdf-<site>`, `site-force-<site>`, `serve-<site>` (site-dev,
# deploy-dev...): they run the target with SITE=<site>.
#@option SITE the site the plain targets (`make site` / `deploy` / `serve-course`) build; the per-site targets (`site-<site>`...) set it
SITE            ?= main
#@option DESTDIR the site `make site` builds and `make deploy` publishes (SITE=main)
DESTDIR         ?= $(OUT)/site
#@option DESTDIR_DEV the dev site (with the decks tagged `dev`), `make site-dev` / `deploy-dev`
DESTDIR_DEV     ?= $(OUT)/site-dev
#@option SITE_DIR the directory of the site SITE {main: DESTDIR, dev: DESTDIR_DEV, another: <DESTDIR's directory>/<site>}
SITE_DIR        ?= $(call site-dir,$(SITE))
#@option SITE_DECKS the decks' sub-directory of the site (with STATIC and the PDFs), e.g. `slides`: the pages stay above it, next to what else the course publishes there {none: the site's root}
SITE_DECKS      ?=
#@option SITE_URL the site's public URL (`site.url` in the templates; the site's `url` in the schedule wins) {none}
SITE_URL        ?=
#@option SITE_URL_DEV the dev site's {none}
SITE_URL_DEV    ?=
#@option STATIC a directory copied as is into the decks' directory, e.g. the PDFs a lecture gives as `slides: - pdf: PATH` {none}
STATIC          ?=
#@option DEPLOY_DEST where `make deploy` rsyncs the site, e.g. host:/var/www/course/ (the site's `deploy` in the schedule wins) {none}
DEPLOY_DEST     ?=
#@option DEPLOY_DEST_DEV where `make deploy-dev` rsyncs the dev site {none}
DEPLOY_DEST_DEV ?=
#@option DEPLOY_PDF no: deploy without (re)compiling the PDFs
DEPLOY_PDF      ?= yes
#@option ZIP_OUT the archive `make zip` writes {$(SITE_DIR).zip}
ZIP_OUT         ?= $(SITE_DIR).zip
#@option COURSE_PORT port of `make serve-course` / `make serve-dev` (index + decks of a site)
COURSE_PORT     ?= 9010
#@option COURSE_IDLE seconds after which serve-course / serve-dev stop the dev server of a deck no page of which is open (0: never)
COURSE_IDLE     ?= 300

TS       := $(NALK)
GEN      := lib/refs-links.json
# nalk's Typst packages (`@local/nalk:<version>`...), in the layout
# of typst's `--package-path`: the engine serves them itself; plain typst
# needs `typst compile --package-path $(TYPST_PACKAGES) ...`
TYPST_PACKAGES := $(TYPST_APP)/packages

.PHONY: migrate-bib ALWAYS help update-makefile check-makefile unused-media optimize-images compute-svg-bb install-vscode open-slide images check-images setup outline outline-slides duplicates deps fix-refs timings timing-apply serve html build snapshots pdf handout check format convert space live-test clean migrate check-version

# `make help`: the text below, in sections. A line at column 0 is a section
# title, "  <target>  <description>" an entry, a deeper line its continuation.
# A course adds its own section with HELP_PROJECT (a define, exported; also
# taken from the environment, e.g. from a wrapper Makefile).
define HELP_TEXT
Typst slides (nalk) — decks: $(DECKS)

Set up
  setup           the widgets' packages, bibliography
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
  deps            what a module or slide needs (prereqs:, #needs) and the course
                  gives later, or not at all (STRICT=1: fail on it); the graph:
                  serve-course's /_deps, shift-D in a served deck
  fix-refs        the references cited that the .bib still lacks, fixed one by one
                  with the local Zotero (asks first; DRY=1: only say)
  timings         the slide times recorded while presenting (ctrl-alt-T in a served
                  deck), per deck and day: timings.jsonl
  timing-apply    write them into the slides as #timing("<day>", "4m30s")
                  (DECKS=… to select, DATE=YYYY-MM-DD one day, DRY=1 to only say,
                  DROP=1 to archive slides no longer found, their time lost)

Build the decks
  html / build    the web decks, $(OUT)/<deck>/
  pdf             printable PDFs, $(OUT)/<deck>.pdf (every step)
  handout         handouts, $(OUT)/<deck>-handout.pdf (the last step of each slide)
  snapshots       pictures of the React widgets for pdf / handout (headless Chromium,
                  nalk-slides[browser])
  clean           remove $(OUT)/

Check
  check           compile every deck, fail on errors; report overflowing
                  slides and `deps` (STRICT=1: fail on them; OVERFLOW=1:
                  Touying's check)
  live-test       browser checks of the viewer (nalk-slides[browser], pytest)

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

Course site (decks of the schedule + pages, by default an index): the main
site; `<target>-<site>` for another (sites: $(SITE_NAMES))
  serve-course    the site, live: pages + its decks on
                  http://localhost:$(COURSE_PORT) (main: nothing tagged `dev`)
  serve-<site>    the same for another site (serve-dev: with the ones tagged `dev`)
  site / site-<site>  the site in its directory (main: $(DESTDIR)/, dev:
                  $(DESTDIR_DEV)/, another: next to them)
  site-pdf / site-pdf-<site>  PDFs of the `pdf: true` decks into <decks>/pdf/
                  (MD5-cached; FORCE=1)
  site-force / site-force-<site>  the same, from an empty directory
  deploy / deploy-<site>  site + PDFs, rsync to the site's `deploy` (else
                  DEPLOY_DEST(_DEV)) (DRY=1: rsync -n; DEPLOY_PDF=no); a
                  missing destination: asks to create it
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

# The API version the sources are migrated to (.nalk-version, formerly
# .slide-app-version; missing = 1)
# against the engine's (VERSION): a warning, not an error. See docs/upgrading.md.
check-version:
	@have=$$(cat .nalk-version 2>/dev/null || cat .slide-app-version 2>/dev/null || echo 1); want=$$(cat $(TYPST_APP)/VERSION 2>/dev/null || echo 1); \
	  [ "$$have" -ge "$$want" ] || echo "warning: the course is at API $$have, the engine at $$want: run 'make migrate DRY=1' then 'make migrate' (docs/upgrading.md)" >&2

migrate:
	@SLIDES_BIB=$(BIB) $(TS) migrate $(if $(DRY),--dry-run)

setup:
	$(TS) setup $(BIB)

# the links of the references, refreshed when the bib changes (fails on a
# duplicate key)
# With ZOTERO, on every run (the sources may cite a new DOI / URL): cheap
# when nothing is missing (lib/zotero.json caches the lookups)
SYNC_FLAGS = $(if $(filter 1 yes true,$(ZOTERO)),--zotero --src=$(SRC))
# With ZOTERO, the dev servers (`make serve`, and those `serve-course` /
# `serve-dev` start) fetch the references cited while editing, as they come
export NALK_ZOTERO_BIB := $(if $(filter 1 yes true,$(ZOTERO)),$(BIB))
# With OVERFLOW, the dev servers start with Touying's overflow check on
export NALK_OVERFLOW := $(if $(filter 1 yes true,$(OVERFLOW)),1)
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
	@$(TS) timing apply $(DECKS) $(if $(DATE),--date=$(DATE)) $(if $(DRY),--dry-run) $(if $(DROP),--drop)

duplicates:
	@$(TS) outline --duplicates $(DECKS)

# the order of the whole course (whatever DECKS): read in the sources, quick
deps:
	@$(TS) deps $(if $(filter 1 yes true,$(STRICT)),--strict)

fix-refs:
	@$(TS) fix-refs --src=$(SRC) $(if $(DRY),--dry-run) $(BIB)

serve: $(GEN) images check-version
	$(TS) serve $(call deck-file,$(DECK)) --out=$(OUT) $(if $(SOCKET),--socket=$(SOCKET),--port=$(PORT))

html build: $(GEN) images check-version
	@$(TS) build --out=$(OUT) $(if $(AUTHOR),--author) $(foreach d,$(DECKS),$(call deck-file,$(d)))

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

# the viewer's browser tests (lib/nalk-slides/tests/browser/ of nalk, a
# checkout with the [browser] extra), against the course's DECK
live-test:
	cd $(NALK_DEV) && SLIDES_COURSE=$(CURDIR) SLIDES_DECK=$(DECK) uv run --package nalk-slides --extra browser pytest -m browser lib/nalk-slides/tests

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
# `nalk site`: deck list, flags and pages from the course file, the
# outlines the builds write; the site SITE (its rule, audience, URL, where it
# is deployed: `nalk sites`).
.PHONY: site-data pre-deploy site site-force site-pdf deploy zip serve-course
SITE_CMD   := $(TS) site
SITE_FLAGS  = $(if $(STATIC),--static=$(STATIC)) $(if $(SITE_DECKS),--decks=$(SITE_DECKS))
# the directory of the site $(1): main DESTDIR, dev DESTDIR_DEV, another next
# to DESTDIR (dist/production -> dist/<site>)
site-dir = $(if $(filter main,$(1)),$(DESTDIR),$(if $(filter dev,$(1)),$(DESTDIR_DEV),$(patsubst %/,%,$(dir $(DESTDIR)))/$(1)))
# where the decks, STATIC and the PDFs go
DECKS_DIR   = $(SITE_DIR)$(if $(SITE_DECKS),/$(SITE_DECKS))
# A key of the site $(1) in the course file (`nalk sites --get`), empty
# when it has none.
site-get = $(shell $(TS) sites --get $(1) $(2) 2>/dev/null)
# The site's URL and deploy destination: the schedule's, else (main, dev)
# SITE_URL(_DEV), DEPLOY_DEST(_DEV); computed once, when a recipe asks.
SITE_URL_OF = $(eval SITE_URL_OF := $(or $(call site-get,$(SITE),url),$(if $(filter main,$(SITE)),$(SITE_URL),$(if $(filter dev,$(SITE)),$(SITE_URL_DEV)))))$(SITE_URL_OF)
SITE_DEPLOY = $(eval SITE_DEPLOY := $(or $(call site-get,$(SITE),deploy),$(if $(filter main,$(SITE)),$(DEPLOY_DEST),$(if $(filter dev,$(SITE)),$(DEPLOY_DEST_DEV)))))$(SITE_DEPLOY)

# The course's hooks: it adds its rule with `::`. site-data refreshes the
# files the pages read (the course file's `pages.data`): cheap, it runs before
# every site build (the practicals need none: the notebooks plugin gives the
# pages `data.practicals`); pre-deploy runs before `deploy` / `deploy-dev` only.
site-data::
	@:

pre-deploy:: site-data
	@:

site: $(GEN) check-version | site-data
	@$(SITE_CMD) build --site=$(SITE) --out=$(SITE_DIR) $(SITE_FLAGS) $(if $(SITE_URL_OF),--url=$(SITE_URL_OF))

site-force:
	rm -rf $(SITE_DIR)
	@$(MAKE) --no-print-directory site

# compiled again only when the MD5 of what the last compilation read changed
site-pdf: $(GEN) snapshots
	@$(SITE_CMD) pdf --site=$(SITE) --out=$(DECKS_DIR)/pdf $(if $(FORCE),--force)

# Each site's targets: `<target>-<site>` is `make <target> SITE=<site>`, for
# every site of the course file (`nalk sites --names`, kept in
# $(OUT)/.sites until the course file changes; without a course file: main
# and dev). SITE_TARGETS: target[:name], `name-<site>` running `target`.
SITE_TARGETS  ?= site site-force site-pdf deploy serve-course:serve
_course_file  := $(or $(COURSE_YAML),$(firstword $(wildcard course.yaml ../course.yaml ../../course.yaml)))
SITE_NAMES    := $(if $(_course_file),$(shell \
	f='$(OUT)/.sites'; \
	if [ ! -s "$$f" ] || [ '$(_course_file)' -nt "$$f" ]; then \
	  mkdir -p '$(OUT)' && $(TS) sites --names > "$$f.tmp" 2>/dev/null \
	    && mv "$$f.tmp" "$$f"; \
	fi; cat "$$f" 2>/dev/null || echo main dev),main dev)
define site-target
.PHONY: $(2)-$(3)
$(2)-$(3):
	+@$$(MAKE) --no-print-directory SITE=$(3) $(1)
endef
$(foreach s,$(SITE_NAMES),$(foreach t,$(SITE_TARGETS),$(eval $(call site-target,$(firstword $(subst :, ,$(t))),$(lastword $(subst :, ,$(t))),$(s)))))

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

# the variable naming the deploy destination of a site without `deploy` in
# the schedule
deploy-var = $(if $(filter main,$(SITE)),DEPLOY_DEST,$(if $(filter dev,$(SITE)),DEPLOY_DEST_DEV))

# `pre-deploy` first (it may drop files the site copies), then the site and
# its PDFs in a sub-make, checked for local absolute paths, then rsync.
deploy: pre-deploy
	@test -n "$(SITE_DEPLOY)" || { echo "ERROR: the site $(SITE) has no deploy destination — give it as \`deploy:\` in the schedule's \`sites: {$(SITE): ...}\`$(if $(deploy-var), or set $(deploy-var) in the course Makefile (e.g.  $(deploy-var) := host:/var/www/course/))"; exit 1; }
	$(call check-deploy-dest,$(SITE_DEPLOY))
	@$(MAKE) --no-print-directory site $(if $(filter no,$(DEPLOY_PDF)),,site-pdf)
	@$(SITE_CMD) check --out=$(SITE_DIR)
	$(call rsync-site,$(SITE_DIR),$(SITE_DEPLOY))

zip: site
	@rm -f $(ZIP_OUT)
	@cd $(dir $(abspath $(SITE_DIR))) && zip -rq $(abspath $(ZIP_OUT)) $(notdir $(abspath $(SITE_DIR))) -x '*.pdf' '*/.*'
	@echo "Wrote $(ZIP_OUT)"

# The whole course: the pages (the index on /), each deck's own dev server
# (live reload, E…) started on its first request under /[SITE_DECKS/]<id>/
# (socket $(OUT)/<id>.sock), stopped once none of its pages has been open
# for COURSE_IDLE seconds; other files from STATIC, then the site (its
# pdf/; another site than main: main's too). Only what the site SITE lists
# (main: nothing tagged `dev`; serve-<site>: that site).
serve-course: $(GEN) | site-data
	$(SITE_CMD) serve --site=$(SITE) --port=$(COURSE_PORT) --idle=$(COURSE_IDLE) --sockets=$(OUT) $(SITE_FLAGS) $(if $(SITE_URL_OF),--url=$(SITE_URL_OF)) --static=$(SITE_DIR)$(if $(filter-out main,$(SITE)), --static=$(DESTDIR))

clean:
	rm -rf $(OUT) .cache/widgets .cache/images/raw
