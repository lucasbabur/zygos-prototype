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
