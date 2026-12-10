#import "@local/cathedra:0.2.0": *
#import "@local/cathedra-academic:0.2.0": academic

#let course-data = if generated {
  (
    ref-links: json("/lib/refs-links.json"),
    zotero-sources: json("/lib/zotero-sources.json"),
    widget-shots: json("/.cache/widgets/manifest.json").pairs().map(((k, v)) => (k, path(v))).to-dict(),
  )
} else { (:) }

#let (theme: course-theme, title-slide: title-slide) = academic(
  course: [A Demo Course],
  data: course-data,
)
