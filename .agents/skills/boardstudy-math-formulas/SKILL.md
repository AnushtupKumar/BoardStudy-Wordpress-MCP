---
name: boardstudy-math-formulas
description: >-
  Generates mathematically verified formulas, MathML markup, and KaTeX LaTeX annotations for
  Gutenberg Math Blocks (wp:math) on BoardStudy (boardstudy.in). Strictly prevents mathematical errors,
  raw LaTeX collisions, and double-escape encoding bugs.
---

# BoardStudy Mathematical & Fact-Checking Runbook

Use this skill whenever inserting mathematical equations, scientific formulas, reaction mechanisms, or derivations into BoardStudy posts.

---

## 1. Strict Mathematical Verification Standards

All algebraic identities, geometric theorems, and numerical formulas must be verified before insertion into any post or payload:

* **Difference of Squares:**
  $$\left(x - y\right)\left(x + y\right) = x^2 - y^2 \quad \text{(Never } (x - y)(x - y)\text{)}$$
* **Geometric Construction of Square Root ($\sqrt{x}$):**
  $$x = \left(\frac{x+1}{2}\right)^2 - \left(\frac{x-1}{2}\right)^2$$
* **Radical Product Expansion:**
  $$(\sqrt{a} + \sqrt{b})(\sqrt{c} + \sqrt{d}) = \sqrt{ac} + \sqrt{bc} + \sqrt{ad} + \sqrt{bd}$$
* **Averages & Midpoints:**
  Always state as $\text{Average} = \frac{x + y}{2}$ (never equate to $y$).
* **Quadratic Formula:**
  $$x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}$$

---

## 2. Gutenberg Math Block Structure (`wp:math`)

Formulas must be wrapped in valid Gutenberg Math Blocks containing both visual MathML and KaTeX LaTeX annotations:

```html
<!-- wp:math {"latex":"(x - y)(x + y) = x^2 - y^2"} -->
<div class="wp-block-math"><math display="block"><semantics><mrow><mo stretchy="false">(</mo><mi>x</mi><mo>−</mo><mi>y</mi><mo stretchy="false">)</mo><mo stretchy="false">(</mo><mi>x</mi><mo>+</mo><mi>y</mi><mo stretchy="false">)</mo><mo>=</mo><msup><mi>x</mi><mn>2</mn></msup><mo>−</mo><msup><mi>y</mi><mn>2</mn></msup></mrow><annotation encoding="application/x-tex">(x - y)(x + y) = x^2 - y^2</annotation></semantics></math></div>
<!-- /wp:math -->
```

---

## 3. Encoding & Formatting Guardrails

> [!CAUTION]
> **No Double-Escaping:** Never double-escape `&` into `&amp;amp;` inside KaTeX `\begin{align*}` or tabular environments. Keep LaTeX clean:
> * Correct: `&` or `\\`
> * Incorrect: `&amp;amp;` or `&amp;`

> [!WARNING]
> **No Raw LaTeX Collisions:** Never paste raw unrendered LaTeX strings (e.g. `\frac{a}{b}`) directly into standard text paragraphs (`<p>`).
> All formulas must either be:
> 1. Formatted within a Gutenberg Math block (`<!-- wp:math -->`), OR
> 2. Encapsulated in clean inline KaTeX notation if supported.

---

## 4. Automation Tools & Script Integration

The workspace includes a math builder script [`scripts/math_builder.py`](file:///home/anushtup/Projects/BoardStudy%20Wordpress/scripts/math_builder.py):
* `build_math_block(latex_string, mathml_string)`: Assembles complete Gutenberg block markup.
* `get_important_topics_and_math(grade, subject, chapter_num, chapter_name)`: Returns pre-verified formulas and topic definitions for standard CBSE/NCERT chapters.

