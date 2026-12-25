import json

# Read the gallery block
with open("/tmp/gallery_block_optimized.txt", "r", encoding="utf-8") as f:
    gallery_block = f.read().strip()

def make_math_block(latex: str, mathml_inner: str) -> str:
    attrs = json.dumps({"latex": latex})
    return (
        f'<!-- wp:math {attrs} -->\n'
        f'<div class="wp-block-math"><math display="block"><semantics>{mathml_inner}'
        f'<annotation encoding="application/x-tex">{latex}</annotation></semantics></math></div>\n'
        '<!-- /wp:math -->'
    )

blocks = []

# Intro Paragraph 1
p1 = (
    '<!-- wp:paragraph -->\n'
    '<p>Thermodynamics is an essential foundational branch of physical chemistry that '
    'explores the quantitative relationships between heat, work, and various forms of '
    'energy in chemical reactions and physical transformations. Mastering this chapter '
    'is vital for CBSE Class 11 examinations as well as competitive entrance tests like '
    'JEE and NEET, as it equips students with the principles needed to predict whether a '
    'chemical process can occur spontaneously and how much useful energy it can produce.</p>\n'
    '<!-- /wp:paragraph -->'
)
blocks.append(p1)

# Intro Paragraph 2
p2 = (
    '<!-- wp:paragraph -->\n'
    '<p>These comprehensive handwritten notes cover the complete NCERT Class 11 Chemistry '
    'syllabus for Chapter 5, including thermodynamic terms such as open, closed, and isolated '
    'systems, state functions, intensive and extensive properties, and reversible versus '
    'irreversible processes. The material thoroughly explains the First Law of Thermodynamics, '
    'work done in isothermal and adiabatic expansions, enthalpy and internal energy changes, '
    'heat capacities at constant volume and pressure, Hess\'s Law of Constant Heat Summation, '
    'the Second Law of Thermodynamics, entropy changes, and the Gibbs free energy criteria '
    'for spontaneity and chemical equilibrium.</p>\n'
    '<!-- /wp:paragraph -->'
)
blocks.append(p2)

# Rank Math TOC Block
toc = '<!-- wp:rank-math/toc-block {"title":"Table of Contents"} /-->'
blocks.append(toc)

# Primary Heading H2
h2_gallery = (
    '<!-- wp:heading -->\n'
    '<h2 class="wp-block-heading">Thermodynamics Notes</h2>\n'
    '<!-- /wp:heading -->'
)
blocks.append(h2_gallery)

# Spectra Image Gallery Block
blocks.append(gallery_block)

# Secondary Heading H2
h2_formulas = (
    '<!-- wp:heading -->\n'
    '<h2 class="wp-block-heading">Important Topics &amp; Formulas</h2>\n'
    '<!-- /wp:heading -->'
)
blocks.append(h2_formulas)

# Topic 1: First Law of Thermodynamics
p1_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>1. First Law of Thermodynamics:</strong> The First Law states that energy can neither '
    'be created nor destroyed; it can only be transformed from one form into another. The internal energy '
    'change of a closed system is the sum of heat absorbed by the system and work done on the system:</p>\n'
    '<!-- /wp:paragraph -->'
)
m1 = make_math_block(
    r"\Delta U = q + w",
    '<mrow><mi mathvariant="normal">Δ</mi><mi>U</mi><mo>=</mo><mi>q</mi><mo>+</mo><mi>w</mi></mrow>'
)
blocks.extend([p1_t, m1])

# Topic 2: Work in Reversible Isothermal Expansion
p2_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>2. Work Done in Reversible Isothermal Expansion:</strong> For an ideal gas undergoing a reversible '
    'isothermal expansion from initial volume V₁ to final volume V₂ at constant temperature T, the work done is given by:</p>\n'
    '<!-- /wp:paragraph -->'
)
m2 = make_math_block(
    r"w_{\text{rev}} = -2.303 \, nRT \log_{10}\left(\frac{V_2}{V_1}\right) = -2.303 \, nRT \log_{10}\left(\frac{P_1}{P_2}\right)",
    '<mrow><msub><mi>w</mi><mtext>rev</mtext></msub><mo>=</mo><mo>−</mo><mn>2.303</mn><mspace width="0.1667em"></mspace><mi>n</mi><mi>R</mi><mi>T</mi><msub><mi>log</mi><mn>10</mn></msub><mrow><mo fence="true">(</mo><mfrac><msub><mi>V</mi><mn>2</mn></msub><msub><mi>V</mi><mn>1</mn></msub></mfrac><mo fence="true">)</mo></mrow><mo>=</mo><mo>−</mo><mn>2.303</mn><mspace width="0.1667em"></mspace><mi>n</mi><mi>R</mi><mi>T</mi><msub><mi>log</mi><mn>10</mn></msub><mrow><mo fence="true">(</mo><mfrac><msub><mi>P</mi><mn>1</mn></msub><msub><mi>P</mi><mn>2</mn></msub></mfrac><mo fence="true">)</mo></mrow></mrow>'
)
blocks.extend([p2_t, m2])

# Topic 3: Enthalpy and Internal Energy
p3_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>3. Enthalpy and Reaction Enthalpy:</strong> Enthalpy (H = U + PV) represents the total heat content '
    'at constant pressure. For a chemical reaction involving gases, the enthalpy change is related to internal energy change by:</p>\n'
    '<!-- /wp:paragraph -->'
)
m3 = make_math_block(
    r"\Delta H = \Delta U + \Delta n_g RT",
    '<mrow><mi mathvariant="normal">Δ</mi><mi>H</mi><mo>=</mo><mi mathvariant="normal">Δ</mi><mi>U</mi><mo>+</mo><mi mathvariant="normal">Δ</mi><msub><mi>n</mi><mi>g</mi></msub><mi>R</mi><mi>T</mi></mrow>'
)
blocks.extend([p3_t, m3])

# Topic 4: Heat Capacity Relationship (Mayer's Relation)
p4_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>4. Relation Between Cₚ and Cᵥ (Mayer\'s Formula):</strong> For one mole of an ideal gas, '
    'the molar heat capacity at constant pressure exceeds that at constant volume by the universal gas constant:</p>\n'
    '<!-- /wp:paragraph -->'
)
m4 = make_math_block(
    r"C_p - C_v = R",
    '<mrow><msub><mi>C</mi><mi>p</mi></msub><mo>−</mo><msub><mi>C</mi><mi>v</mi></msub><mo>=</mo><mi>R</mi></mrow>'
)
blocks.extend([p4_t, m4])

# Topic 5: Hess's Law
p5_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>5. Hess\'s Law of Constant Heat Summation:</strong> The overall enthalpy change for a reaction '
    'is the sum of enthalpy changes of the individual steps, independent of whether the reaction occurs in one or multiple steps:</p>\n'
    '<!-- /wp:paragraph -->'
)
m5 = make_math_block(
    r"\Delta_r H^\ominus = \sum \Delta_f H^\ominus(\text{products}) - \sum \Delta_f H^\ominus(\text{reactants})",
    '<mrow><msub><mi mathvariant="normal">Δ</mi><mi>r</mi></msub><msup><mi>H</mi><mo>⊖</mo></msup><mo>=</mo><mo>∑</mo><msub><mi mathvariant="normal">Δ</mi><mi>f</mi></msub><msup><mi>H</mi><mo>⊖</mo></msup><mo stretchy="false">(</mo><mtext>products</mtext><mo stretchy="false">)</mo><mo>−</mo><mo>∑</mo><msub><mi mathvariant="normal">Δ</mi><mi>f</mi></msub><msup><mi>H</mi><mo>⊖</mo></msup><mo stretchy="false">(</mo><mtext>reactants</mtext><mo stretchy="false">)</mo></mrow>'
)
blocks.extend([p5_t, m5])

# Topic 6: Entropy & Second Law
p6_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>6. Entropy Change and Spontaneity (Second Law):</strong> Entropy (S) is a state function that measures '
    'system disorder. For a spontaneous process in an isolated system or universe, total entropy continuously increases:</p>\n'
    '<!-- /wp:paragraph -->'
)
m6 = make_math_block(
    r"\Delta S = \frac{q_{\text{rev}}}{T}, \quad \Delta S_{\text{total}} = \Delta S_{\text{sys}} + \Delta S_{\text{surr}} > 0",
    '<mrow><mi mathvariant="normal">Δ</mi><mi>S</mi><mo>=</mo><mfrac><msub><mi>q</mi><mtext>rev</mtext></msub><mi>T</mi></mfrac><mo separator="true">,</mo><mspace width="1em"></mspace><mi mathvariant="normal">Δ</mi><msub><mi>S</mi><mtext>total</mtext></msub><mo>=</mo><mi mathvariant="normal">Δ</mi><msub><mi>S</mi><mtext>sys</mtext></msub><mo>+</mo><mi mathvariant="normal">Δ</mi><msub><mi>S</mi><mtext>surr</mtext></msub><mo>&gt;</mo><mn>0</mn></mrow>'
)
blocks.extend([p6_t, m6])

# Topic 7: Gibbs Free Energy
p7_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>7. Gibbs Free Energy and Spontaneity Criterion:</strong> At constant temperature and pressure, '
    'a process is spontaneous if ΔG &lt; 0, non-spontaneous if ΔG &gt; 0, and at equilibrium if ΔG = 0:</p>\n'
    '<!-- /wp:paragraph -->'
)
m7 = make_math_block(
    r"\Delta G = \Delta H - T\Delta S",
    '<mrow><mi mathvariant="normal">Δ</mi><mi>G</mi><mo>=</mo><mi mathvariant="normal">Δ</mi><mi>H</mi><mo>−</mo><mi>T</mi><mi mathvariant="normal">Δ</mi><mi>S</mi></mrow>'
)
blocks.extend([p7_t, m7])

# Topic 8: Standard Gibbs Free Energy and Equilibrium
p8_t = (
    '<!-- wp:paragraph -->\n'
    '<p><strong>8. Standard Gibbs Free Energy and Equilibrium Constant:</strong> The standard free energy change '
    'is quantitatively linked to the chemical equilibrium constant K:</p>\n'
    '<!-- /wp:paragraph -->'
)
m8 = make_math_block(
    r"\Delta_r G^\ominus = -2.303 \, RT \log_{10} K",
    '<mrow><msub><mi mathvariant="normal">Δ</mi><mi>r</mi></msub><msup><mi>G</mi><mo>⊖</mo></msup><mo>=</mo><mo>−</mo><mn>2.303</mn><mspace width="0.1667em"></mspace><mi>R</mi><mi>T</mi><msub><mi>log</mi><mn>10</mn></msub><mi>K</mi></mrow>'
)
blocks.extend([p8_t, m8])

# Chapter Navigation Links
nav = (
    '<!-- wp:separator {"className":"is-style-wide"} -->\n'
    '<hr class="wp-block-separator has-alpha-channel-opacity is-style-wide"/>\n'
    '<!-- /wp:separator -->\n\n'
    '<!-- wp:paragraph -->\n'
    '<p><strong>Chapter Navigation:</strong></p>\n'
    '<!-- /wp:paragraph -->\n\n'
    '<!-- wp:paragraph -->\n'
    '<p>👈 <strong>Previous Chapter:</strong> <a href="https://boardstudy.in/ncert-class-11-chemistry-chemical-bonding-and-molecular-structure-handwritten-notes/">NCERT Class 11 Chemistry Chapter 4 Chemical Bonding and Molecular Structure Notes</a></p>\n'
    '<!-- /wp:paragraph -->\n\n'
    '<!-- wp:paragraph -->\n'
    '<p>👉 <strong>Next Chapter:</strong> <a href="https://boardstudy.in/ncert-class-11-chemistry-equilibrium-handwritten-notes-pdf/">NCERT Class 11 Chemistry Chapter 6 Equilibrium Notes</a></p>\n'
    '<!-- /wp:paragraph -->'
)
blocks.append(nav)

full_content = "\n\n".join(blocks)

post_data = {
    "title": "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes",
    "slug": "ncert-class-11-chemistry-chapter-5-thermodynamics-notes",
    "status": "draft",
    "categories": [69],
    "tags": [185, 285],
    "featured_media": 153019,
    "excerpt": "Download comprehensive and well-structured NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes with verified formulas, derivations, and key concepts for CBSE and competitive exams.",
    "content": full_content,
    "meta": {
        "rank_math_focus_keyword": "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes",
        "rank_math_description": "Get Comprehensive, Well-structured, Detailed Notes of NCERT Class 11 Chemistry Chapter 5 Thermodynamics with verified formulas and derivations for CBSE & NEET/JEE.",
        "site-sidebar-layout": "default",
        "ast-site-content-layout": "default"
    }
}

with open("/tmp/post_payload.json", "w", encoding="utf-8") as f:
    json.dump(post_data, f, indent=2)

print(f"Generated post payload: {len(full_content)} characters in content.")
