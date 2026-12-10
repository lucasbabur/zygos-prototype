# Study design: does sperm–oocyte compatibility exist beyond gamete quality?

**Status:** proposal, for clinic and research partners. No data collected yet.

The prototype in this repository ranks pairs by `sqrt(q_sperm * q_oocyte)`. That ranks pairs, but it
can't learn compatibility: the best pair is always the best sperm with the best oocyte. Zygos may
only say "compatibility" if a model that sees both cells predicts a specific pair's outcome better than
the two cells' qualities combined. This document is the study that would test that.

## 1. Why this is measurable now: ICSI fixes the pair

In ICSI the embryologist picks one sperm and injects it into one oocyte, so every embryo has a known
pair. The lab only has to keep what it already sees: an image of the mature (MII) oocyte before
injection and an image or short clip of the sperm that was picked.

Donor-egg cycles help twice:
- Donors are young (ASRM recommends 21–34), which shrinks the oocyte-age confound that dominates
  autologous IVF data.
- When one donor's eggs go to several recipients, the same oocyte cohort meets different sperm
  sources. That is close to a natural experiment for the sperm side and for the interaction.

## 2. Unit, outcomes, covariates

| | Definition |
|---|---|
| Unit | One injected MII oocyte (one sperm–oocyte pair) |
| Primary outcome | Usable blastocyst by day 6 (Gardner ≥3BB or the clinic's freeze criterion) |
| Secondary | 2PN fertilization at 16–18 h; euploid blastocyst where PGT-A is done; implantation and live birth for transferred single embryos |
| Inputs | Pre-injection oocyte image; still or clip of the selected sperm; optional time-lapse to day 1 |
| Covariates | Donor age, AMH; sperm source age, concentration, motility, DNA fragmentation if measured; clinic, embryologist, culture system, cycle |
| Grouping | Donor, recipient couple and sperm source IDs, kept for grouped splits |

## 3. Models compared

1. Sperm-only, 2. oocyte-only: per-gamete quality (what the prototype has).
3. **Additive:** both qualities with no interaction (logistic on the two scores, plus covariates).
4. **Joint:** sees both images together and may learn interactions.

**Compatibility claim, and only this one:** model 4 beats model 3 on held-out data. The AUC
difference has a donor-grouped bootstrap 95% interval above 0, and the improvement replicates at a
second clinic that was never used for training. If 4 doesn't beat 3, the honest product is gamete
quality scoring, and the claim is dropped.

## 4. Splits and analysis

- Splits grouped by donor and by sperm source, so no person sits on both sides.
- External validation at a second clinic before any claim leaves the team.
- Calibration (slope, intercept, reliability plot) reported next to discrimination.
- Pre-registered analysis plan; the dataset is frozen before model 4 is trained.
- Sample size set by simulation before collection. Planning figure: several thousand injected oocytes
  from several hundred cycles, which is the scale of published embryo-selection models. Fix the exact
  number once a pilot gives the outcome rate and the score correlations.

## 5. Ethics, consent, data

- IRB / CEP approval and written consent from donors, intended parents and sperm sources for research
  use of images and outcomes.
- De-identified at the clinic; a data use agreement covers the transfer. US: HIPAA; Brazil: LGPD,
  CFM rules on donation anonymity, ANVISA reporting (SisEmbrio).
- Decision support only. No model output changes which pair is injected during the study.

## 6. Where the data comes from

Zygos Match already holds the donor file, the match and the cycle dates for each donor case. With
consent, the same record links to the lab's images and outcomes. That linkage is the asset no public
dataset has. Match is how a small team gets it without building an IVF lab.

## 7. Go / no-go

| After | Go if | Otherwise |
|---|---|---|
| Pilot (1 clinic, ~50 cycles) | Images captured for >90% of injections without slowing the bench; outcome linkage >95% | Fix capture before scaling |
| Main study | Model 4 beats model 3 as defined in section 3 | Publish the null result; sell quality scoring only |
| External clinic | The gain replicates | No compatibility claim in any material |
