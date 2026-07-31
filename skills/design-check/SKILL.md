---
name: design-check
description: >
  Independently verify someone else's process calculation -- a vendor
  datasheet, a colleague's sizing, a consultant's report, an old design being
  reused. Use for "check this vendor datasheet", "does this pump curve match
  the duty", "verify these PSV calculations", "squad check this sizing", "the
  supplier says 45 m2, is that right", "review this calc sheet before I sign
  it". Recomputes from the stated inputs, tabulates every difference, and
  explains each one before judging it. Do NOT use to produce a new size (that
  is quick-size), to rate installed equipment against new conditions (that is
  rate-existing), or to run a design study (that is process-design).
---

# Design Check

Someone hands you a number and asks whether it is right. The job is not to
produce your own number and declare the difference an error — it is to find out
**why** the two differ, and only then say whether that difference matters.

An unexplained discrepancy is not a finding. It is an unfinished check.

## 1. Load the tools

One ToolSearch call. Pick by what is being checked:

```
select:mcp__pes__size_pump,mcp__pes__size_shell_tube_exchanger,mcp__pes__size_relief_valve,mcp__pes__estimate_fluid_properties
```

## 2. Transcribe before you calculate

Write out every input **and** every output from the document, verbatim, with the
units as printed. Do not convert yet, and do not fill gaps from your own
judgement. Then establish the basis, because most disagreements live here rather
than in the arithmetic:

- Which standard and edition — API 610, API 520 7th vs 8th, TEMA class.
- Clean or fouled. Design or normal case. Rated or duty point.
- What margin is already inside their number. A vendor quoting 45 m2 may have
  applied 10% over-surface; comparing your bare 41 m2 against it is not a
  finding.
- Which case governs, if several are listed.

**If the basis is not stated, that is the first finding**, ahead of any number.
A calculation you cannot reproduce because the basis is missing has failed the
check regardless of whether the answer happens to be right.

## 3. Recompute on their inputs

Use **their** stated inputs, not the ones you would have chosen. If you think an
input is wrong, that is a separate finding — record it, then still run the
numbers their way so the comparison isolates one variable at a time.

If they omitted an input the tool needs, use the standard default, label it
assumed, and note that their result is not reproducible without it.

## 4. Tabulate the differences

| Quantity | Theirs | Mine | Delta | Probable cause |
|---|---|---|---|---|

Every row gets a cause. "Unexplained" is an acceptable entry only after you have
tried the obvious candidates: a different margin, a different fouling
allowance, gauge vs absolute, a different governing case, a unit conversion,
a different Kd or K-factor, or a property evaluated at a different temperature.

## 5. Method uncertainty — do not cry wolf

A difference inside the method's own band is **agreement**, not an error. Say so
explicitly, or the report reads as a list of faults that aren't there:

- **Shell & tube.** PES uses Kern, not Bell-Delaware. Overall U lands within
  roughly 40% of a rigorous method, tube-side film h within ~35%, and shell-side
  dP is over-predicted by about 1.6-2.6x in gas service. A vendor's HTRI area
  20% below your Kern area is the expected outcome, not a finding. Shell dP is
  the worst offender — never open a finding on it alone.
- **Relief.** PES's gas Kb always assumes a conventional valve regardless of
  `valve_type`. If the vendor sized a bellows valve, the areas legitimately
  differ and yours is not the right one.
- **Pump.** Above 20 cP, PES applies no Hydraulic Institute viscosity
  correction, so your shaft power will read **low** against a vendor who applied
  it. The vendor is right and you are not.
- **Two-phase relief.** PES refuses it by design. You cannot check a two-phase
  PSV here. Say that rather than checking the vapour phase and implying it
  covers the case.

Report these as "consistent within method uncertainty (state the band)".

## 6. What is worth escalating

Rank findings, don't just list them:

- **Material** — changes the equipment selection, the safety case, or the
  purchase. An undersized relief orifice. A pump that cannot make the duty. An
  NPSHa below NPSHr. A missing governing scenario.
- **Worth querying** — probably fine, but the basis is undocumented or an
  assumption looks aggressive.
- **Noted** — inside method uncertainty, or a presentation issue. Do not inflate
  these to pad the report.

A missing case outranks a wrong number. If the vendor sized the PSV for blocked
outlet and never screened fire case, the fire-case omission is the finding —
their blocked-outlet arithmetic being correct is beside the point.

## 7. Answer format

- **Verdict** — one line. Confirmed / confirmed with queries / not reproducible
  / material discrepancy.
- **Difference table** from section 4.
- **Findings, ranked**, material first, each with the input or assumption that
  explains it.
- **What to ask them** — the specific question, in the form you would put in an
  email. "Please confirm whether the 45 m2 includes over-surface allowance, and
  state the fouling resistances used" beats "please clarify the basis".
- **What this check does not cover** — the parts you could not verify, and why.

## 8. Rules

- Never conclude "the vendor is wrong" without naming the input or assumption
  that produces the difference.
- Never present your number as the correct one when a rigorous method beats the
  bundled one. On shell & tube, the vendor's HTRI result outranks your Kern
  result — you are screening their answer for blunders, not replacing it.
- Cite the `references` and `equations` each tool returns, and cite the clause
  **they** worked to. Two different code editions are a finding in themselves.
- A PES `status: "error"` still returns numbers. Read `warnings` before putting
  anything in the table.
- If they used a method the engine cannot reproduce, say the check is out of
  scope and name what it would take. A partial check presented as complete is
  worse than no check.
- Check the arithmetic last. Basis, cases and assumptions are where real errors
  live; arithmetic errors are rare and easy.
