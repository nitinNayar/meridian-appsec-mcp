# Meridian Display Controls · 1.2.0

**Synthetic library repository · Customer Experience Engineering · DOC-L1**

We maintain the shared Python package `meridian_display_controls`. Customer Processing imports it into its own process. The library has no network endpoint.

## Profile preview contract

We call `preview.sanitize_label()` our single-line display sanitizer. It takes a proposed display label, replaces line breaks with spaces and trims surrounding whitespace. If no visible label remains, it returns a rejection. The preview must use the returned label or omit the label on rejection.

| Submitted text | Documented result |
|---|---|
| `  Mira\nPatel  ` | `Mira Patel` |
| Spaces only | Rejected |

This contract covers presentation on a single-line profile card only. It makes no claim about HTML, SQL, other output contexts or monthly statements. This README is an author's description. No runtime test or AppSec approval is included.
