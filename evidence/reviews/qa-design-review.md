# QA / design review: Zygos prototype (round 2)

**Verdict: PASS**

- Reviewer: independent QA/design reviewer (did not build the app)
- Tested: live https://zygos-prototype.vercel.app (`GET /` → 200), landing https://lucasbabur.github.io/ivf-ai-landing/
- Repo revision: `8b12175020a1626bf522b64ac98255ee77bbb815`
- When: 2026-12-09, agent-browser (headless Chromium), session `zygos-qa`
- Viewports: 1440×900 and 375×812
- Screenshots: `evidence/qa/`

## What was exercised

| Step | Result | Evidence |
|---|---|---|
| Landing "Try the prototype" (nav + hero), click | Both links go to `https://zygos-prototype.vercel.app/`; the click opened the demo | `qa/landing-button-1440.png`, `qa/landing-button-375.png`, `qa/empty-1440.png` |
| Empty state | Clear "No sperm images yet" / "No pairs yet" copy that tells you what to do next | `qa/empty-1440.png`, `qa/empty-1440-full.png`, `qa/empty-375.png` |
| Score with nothing selected | Inline message: "Add at least one sperm and oocyte-side image, or press 'Use sample images'" | `qa/score-without-selection-1440.png` |
| Use sample images | 4 + 4 held-out thumbnails, counter 4 / 8, status line | `qa/samples-picked-1440.png`, `qa/samples-picked-375.png` |
| Loading (fetch delayed 4 s in-page) | Button turns to "Scoring…" with a spinner, results area shows skeleton rows and "Running both models and occlusion maps on 8 images…" | `qa/loading-1440.png`, `qa/loading-375.png` |
| Results | 16 ranked pairs, each showing the formula with real numbers, the limiting side, quality chips and saliency thumbnails; per-gamete cards with class probabilities, dataset label and occlusion maps; method section | `qa/results-1440.png`, `qa/results-1440-full.png`, `qa/results-375.png`, `qa/results-375-full.png` |
| Own upload (2 sperm + 2 oocyte images taken from `/api/samples`) | 4 pairs ranked, filenames carried into the results | `qa/upload-results-1440-full.png` |
| Non-image file (`notes.txt`) | Rejected client-side: "'notes.txt' is not an image." | `qa/error-1440.png`, `qa/error-375.png` |
| Corrupt `.png` (random bytes) | Server error shown as a styled card, "Those images could not be scored", naming the file and saying how to fix it | `qa/error-server-1440.png` |
| Keyboard only | Skip link first; every control reachable with Tab; visible 2 px coral focus ring (on the label for the hidden file inputs); Enter on "Use sample images" and Space on "Score every pair" both work; focus moves to the "Every pair, explained" heading afterwards | `qa/keyboard-focus-upload-1440.png` |
| Limitation and disclaimer | Both appear above the fold in a bordered callout, verbatim, and again in the footer | `qa/empty-1440.png`, `qa/empty-375.png` |
| Console / page errors | None during the whole journey | n/a (`agent-browser console` / `errors` came back empty) |
| Horizontal overflow at 375 | None (`scrollWidth` 375) | `qa/results-375-full.png` |
| Text contrast | Dimmest body text is 5.4:1 on the `rgb(10,5,6)` background (computed in-page) | `qa/empty-1440.png` |

## Findings

| # | Severity | Finding | Screenshot | Fix |
|---|---|---|---|---|
| 1 | major | The occlusion maps for gametes with P(good) ≈ 0 show bright hotspots on blank background even though the card says "covering one patch lowers P(good) by up to 0.00" (s03, s04). Each map is normalised per image, so it turns noise into a confident-looking "where the model looked" picture. The ranking rows reuse those maps as thumbnails (ranks 9–16). | `qa/finding-saliency-noise-1440.png` | Scale the maps on an absolute drop (for example 0 to 0.5 P(good)) instead of per-image min–max, or show a flat, dimmed map with the caption "no single patch changes this score" when the maximum drop is below about 0.02. |
| 2 | minor | "Use sample images" always loads o01–o04, and all four are labelled `good`. Two of them are predicted `not_good` (0.20, 0.09), and no `not_good` oocyte ever shows up, so the first demo looks like the oocyte model is wrong half the time. | `qa/finding-sample-set-1440.png` | Load a balanced default set, for example 2 `good` + 2 `not_good` oocytes and 2 normal + 2 abnormal sperm. |
| 3 | minor | At low values, rounding makes the formula contradict itself: rank 9 shows `√(0.00 × 0.86) = 0.01` and rank 12 shows `√(0.00 × 0.86) = 0.00`. | `qa/finding-tiny-score-rounding-1440.png` | Print q with three significant figures, or as "<0.01", whenever it is below 0.01. |
| 4 | minor | An unreadable upload displays as a broken `<img>`, with its alt text ("sperm image f…g") spilling over the thumbnail tile. | `qa/finding-broken-thumb-1440.png` | Handle `img.onerror` and swap in a placeholder tile with an error badge and the filename. |
| 5 | minor | Uploaded thumbnails all carry the same "upload" label, so you cannot tell files apart before scoring (the results do show filenames). | `qa/finding-upload-chip-label-1440.png` | Label each tile with its truncated filename, as the results rows already do. |
| 6 | minor | Oocyte-side images (4:3) are letterboxed inside the square frame on the per-gamete cards, leaving dark bands above and below. | `qa/finding-oocyte-letterbox-1440.png` | Use `object-fit: cover` on a square crop, or give the oocyte cards a 4:3 frame. |
| 7 | minor | Section numbers read 01, 02, 04 before scoring. "03 Each gamete" only appears once results exist. | `qa/empty-1440-full.png` | Always render 03 with an empty-state line, or number the sections dynamically. |
| 8 | minor | On mobile the results page is about 16,800 px tall. Sixteen pair cards of about 600 px each push "What each model saw" and "How the score works" far down. | `qa/results-375-full.png` | Show the top 5 pairs with a "Show all 16 pairs" toggle, or use a denser row layout below 640 px. |
| 9 | minor | Rank 1 looks the same as ranks 2–3 (same crimson border), so the "best pair" moment has no emphasis. With 0.91 vs 0.90 the near-tie is honest, but the top row should still read as the answer. | `qa/results-1440.png` | Add a "Top pair" tag and a stronger treatment on rank 1, and mention near-ties in the summary line, for example "s01 × o04 and s02 × o04 are within 0.01". |

## Judgement

A first-time visitor can finish the journey without help on desktop and on a 375 px phone. The landing button opens the demo, and "Use sample images" then "Score every pair" returns a ranked, explained list in a few seconds. Empty, loading and both error states are designed rather than left as defaults, with copy that tells you what to do next. The keyboard path works end to end, with visible focus and focus moved to the results. It looks finished and beautiful, and it clearly belongs to the same brand as the landing page: the same near-black ground and crimson glow, the high-contrast serif headline with an italic coral second phrase ("Two cells. *Ranked.*" next to the landing's "Two cells. *Better matched.*"), mono letter-spaced eyebrow labels, gradient pill buttons and the same logo mark. The honesty is the strongest part. The limitation sentence and the clinical disclaimer sit above the fold. Every row shows its own arithmetic and names the limiting gamete. The per-gamete cards set the model's prediction next to the dataset label, even where they disagree. The one real weakness is that the saliency maps for near-zero scores make noise look like evidence (finding 1). It does not block the journey, but it should be fixed before anyone treats the heat maps as an explanation. The rest is polish.

## Round 2

**Verdict: PASS.** The major finding (1) is fixed, and so are minors 2 and 3. Nothing regressed.

- Tested: live https://zygos-prototype.vercel.app (`GET /` → 200), repo at `3fbfc7d829e8c3563af860a1383f954b939cf7f4`
- When: 2026-12-09, agent-browser (headless Chromium), session `zygos-qa`, 1440×900 and 375×812
- Screenshots: `evidence/qa/round2-*.png` (all under 2 MB, each one read)

### Fixes from round 1

| # | Round-1 finding | Status | What I saw | Screenshot |
|---|---|---|---|---|
| 1 (major) | Saliency noise on near-zero gametes | **Fixed** | s03, s04 (P(good) <0.001), o05 (<0.001) and o06 (0.00811) now show a dimmed, flat map with no hotspot, captioned "no single patch changes this score", and the card text reads "no patch lowers P(good) by 0.02 or more". Active maps are on an absolute scale now: s01/s02 (drop up to 0.96) glow strongly, o01 (0.09) and o02 (0.22) only faintly. That is honest. Pair rows tag flat sides ("Sample o06 · flat") and add a line, "Flat map for Sample o06: no single patch changes this score.", and the thumbnails are dimmed to match. The same holds at 375 px. | `qa/round2-gamete-cards-1440.png`, `qa/round2-oocyte-cards-1440.png`, `qa/round2-flat-pair-rows-1440.png`, `qa/round2-gamete-card-flat-375.png`, `qa/round2-low-score-flat-375.png` |
| 2 (minor) | Unbalanced default sample set | **Fixed** | "Use sample images" now loads s01, s02 (`normal`), s03, s04 (`tapered`), o01, o02 (`good`) and o05, o06 (`not_good`). Both `not_good` oocytes are predicted `not_good`. The ranking now spreads from 0.73 down to <0.001, so the first demo shows the model telling good from bad. | `qa/round2-samples-picked-1440.png`, `qa/round2-results-1440.png` |
| 3 (minor) | Tiny values rounded into a contradiction | **Fixed** | Values under 0.01 are printed to three significant figures or as `<0.001`: `√(0.96 × 0.00811) = 0.09`, `√(<0.001 × 0.56) = 0.00501`, `√(<0.001 × 0.00811) = <0.001`. I checked each row by hand and none contradicts itself. Uploads with a q near 0.02 are still consistent too: `√(0.02 × 0.09) = 0.04`. | `qa/round2-low-score-rounding-1440.png`, `qa/round2-flat-pair-rows-1440.png`, `qa/round2-upload-results-1440.png` |

### Regression pass

| Step | Result | Screenshot |
|---|---|---|
| Empty state, 375 | Hero, limitation callout and disclaimer are above the fold, unchanged | `qa/round2-empty-375.png` |
| Samples → score, 1440 and 375 | 16 pairs ranked, best first. The formula, limiting side and chips are on every row. "Scored 16 pairs." | `qa/round2-results-1440.png`, `qa/round2-results-375.png` |
| Loading, 375 | Button turns to "Scoring…" with a spinner and a status line | `qa/round2-loading-375.png` |
| Own upload (s01, s05, o02, o03 fetched via `/api/samples`) | 4 pairs ranked with filenames. s05 (P(good) 0.017) gets a flat map, which is correct. | `qa/round2-upload-results-1440.png` |
| Non-image file (`notes.txt`), 1440 and 375 | "“notes.txt” is not an image." shown inline in coral. Earlier results and selections survive. | `qa/round2-error-1440.png`, `qa/round2-error-375.png` |
| Keyboard only | Tab order: skip link, logo, back link, sperm upload, oocyte upload, Use sample images, Score every pair. Each has a 2 px solid outline. Enter on "Use sample images" and Space on "Score every pair" both work, and focus then moves to the "Every pair, explained." heading. The remove (×) buttons are focusable (`tabIndex` 0) and labelled "Remove s01". | `qa/round2-keyboard-focus-1440.png` |
| Console / page errors | None (`console` and `errors` came back empty) | n/a |
| Horizontal overflow | None (`scrollWidth` 375 at 375, 1440 at 1440) | `qa/round2-results-375.png` |

### New findings (none blocking)

| # | Severity | Finding | Screenshot | Fix |
|---|---|---|---|---|
| R2-1 | minor | Pair-row thumbnail captions now append "· flat", and in the narrow desktop column that gets cut to "Sample s03 …" or "s05.png · f…". The filename is clipped and the word "flat" never shows in full. | `qa/round2-low-score-rounding-1440.png`, `qa/round2-upload-results-1440.png` | Drop "· flat" from the thumbnail caption, since the row line already says it and the tile is dimmed, or show it as a small badge on the tile. |
| R2-2 | minor | On the per-gamete cards the "no single patch changes this score" caption only appears under flat maps. That pushes the header and P(good) of those cards about 12 px lower than their neighbours, so the row no longer lines up. | `qa/round2-gamete-cards-1440.png`, `qa/round2-oocyte-cards-1440.png` | Overlay the caption inside the image frame, or reserve the caption line on every card. |
| R2-3 | minor | When both sides are `<0.001` (ranks 15–16) the text says "The sperm limits this pair: its P(good) is <0.001 against <0.001". The reader cannot check that from the numbers shown. | `qa/round2-gamete-card-flat-375.png` | When both q values are below the display floor, say "Both sides are below 0.001; neither model rates either gamete as good." |

Round-1 minors 4–9 were out of scope this round. Two are still visible in the screenshots: uploads are still labelled "upload" (finding 5, `qa/round2-error-1440.png`), and rank 1 and rank 2 tie at 0.73 with no top-pair emphasis (finding 9, `qa/round2-results-1440.png`).

### Judgement

The heat maps now tell the truth. A gamete the model rejects outright gets a grey, quiet tile with a plain sentence saying that covering any patch changes nothing. Only gametes whose score actually depends on a region light up, and how strongly they glow tracks the real drop in P(good). The default demo now puts good and bad gametes on both sides, so a first-time visitor sees the ranking work across the full range instead of watching the oocyte model look wrong. The small numbers add up when you read them. The full journey still runs without help on desktop and on a 375 px phone: samples, upload, the error state and keyboard-only use. The brand match with the landing page is intact, and no console errors appeared. What is left is polish (truncated "flat" captions, slightly misaligned card headers), not a reason to hold the release.
