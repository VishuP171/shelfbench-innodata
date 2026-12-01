# Walkthrough video script (about 4 minutes)

Record your screen with OBS, Loom, or Windows Game Bar (Win+G). Keep the terminal font large.
Before recording: `rm -rf output` so the demo starts clean, and set your API key in the terminal.

---

**0:00 - 0:30 | The problem** *(show README.md and docs/example_hard.jpg)*

> "Hi, I'm Vishaga. This is ShelfBench, my Track 2 entry. Retail shelf audits check four things:
> what's out of stock, what's on the wrong shelf, whether price tags are right, and how much shelf a brand
> gets. Vision-language models could do this from a phone photo, but real photos have no trustworthy answer keys,
> so we can't tell where models fail. ShelfBench generates shelf photos whose answers are correct by construction."

**0:30 - 1:15 | One command runs the whole pipeline** *(terminal)*

```bash
python -m shelfbench demo
```

> "One command generates 30 scenes across three difficulty levels, 180 tasks, then validates them,
> runs an offline computer-vision baseline, and writes a report."

While it runs, open `output/images/e000.jpg`, `m000.jpg` and `h000.jpg` side by side:

> "Easy is clean. Medium adds perspective, glare and a promo card. Hard adds more products per row, blur, heavy
> compression, and look-alike pack sizes, like a 1-litre and a 500 ml bottle of the same juice."

**1:15 - 2:00 | Six different tasks** *(terminal)*

```bash
python -m shelfbench show h000-price_check
python -m shelfbench show h000-facing_count
```

> "Every photo gives six tasks that each test a different skill: counting, out-of-stock detection,
> planogram compliance, reading price tags, share of shelf, and locating a product on the grid.
> The model must answer in strict JSON."

**2:00 - 2:50 | Why you can trust the answer keys** *(open output/validation/validation_report.md)*

> "The answer keys come from the scene state, but a separate pixel audit works them out again from the
> rendered mask, and the two have to agree: 240 out of 240 checks. Gold answers score exactly 1 and empty answers
> exactly 0. 420 deliberately wrong answers all lose points. And I broke the pipeline on purpose seven ways,
> for example a renderer that silently skips a product, or a price error that never gets printed.
> Every one was caught. Same seed, byte-identical images."

**2:50 - 3:40 | Model findings** *(terminal, then open output/report/findings.md and the charts)*

```bash
python -m shelfbench eval --model gemini:gemini-2.5-flash --per-cell 5 --workers 2
python -m shelfbench report
```

> "Now a real vision-language model, through the same harness." *(Read your own headline numbers from findings.md:
> overall score, strongest and weakest task, the easy-to-hard drop, look-alike counting accuracy.)*
> "The classical baseline is strong on clean shelves but breaks under perspective and can't read tags.
> The heatmap shows exactly which skill fails under which condition."

**3:40 - 4:00 | Wrap up**

> "Everything is seeded, resumable and runs in Docker. Any model can be plugged in, and the same
> approach extends to real photos labelled with the same six task formats. Thanks!"
