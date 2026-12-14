# Romeo migration compatibility snapshots

These seven files remain local fallbacks because Romeo does not currently provide
complete behavior-equivalent modules for them. Their historical source was
AOOMEE commit 370a13085514ccca924f43d13c6d3acfa5671dbe.

They are registered in the repository-level upstream_sources.json and included
in the scheduled, read-only upstream watch. When the original AOOMEE repository
is reachable, the watcher searches its Git tree by exact filename, records the
discovered path and Git blob identity, and reports whether the upstream file
differs from the local fallback.

**The watcher does not overwrite these files.** If the repository is missing,
private, rate-limited, the filename is ambiguous, or the file is structurally
different, the existing local snapshot continues to be staged. A candidate
must be inspected for rule semantics, app business impact, Loon syntax and
existing local optimizations before it can replace a production source.

| Snapshot | Retained behavior / review constraint |
|---|---|
| 51cg.plugin | 51 吃瓜 web cleanup; preserve the targeted player and page selectors |
| 91porn.plugin | 91Porn web cleanup; preserve player preroll and page-specific scope |
| cmcc.plugin | User-provided China Mobile splash rule; not eligible for automatic upstream replacement |
| huazhu.plugin | Exact two-endpoint Huazhu startup/popup variant |
| chelaile2.plugin | Locally verified CheLaiLe 7.6.6 flow-position rules; newer 7.6.7 Surge source is tracked separately for conversion review |
| qunar-legacy.plugin | Legacy Loon URL Rewrite syntax compatibility variant; do not collapse into the newer Qunar plugin without validating both formats |
| youtube-zh.lpx | Chinese localized YouTube enhancement; current English upstream is tracked separately and must be reconciled without losing localization or local argument/runtime behavior |

The former AOOMEE JavaScript dependencies remain vendored under
scripts/romeo_legacy/. Their exact local paths are consumed by the plugin
sources and are not downloaded from Telegram posts or unverified mirrors.

The source-watch report is generated at source-watch-report.json. The
production build continues to stage the local files from this directory until
a reviewed replacement is explicitly committed.
