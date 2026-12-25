#!/usr/bin/env python3
"""
BoardStudy Authentic Human Text Engine (Zero AI Fluff)
Generates authentic, human-authored text templates conforming strictly to GEMINI.md standards.
"""

from typing import Tuple, Optional

def get_intro_paragraphs(
    category: str,
    grade: str,
    subject: str,
    chapter_num: str,
    chapter_name: str,
    chapter_topics: str = "",
    pyq_year: str = "",
    pyq_sets: str = "1 & 2"
) -> Tuple[str, str]:
    """
    Returns (paragraph_1, paragraph_2) in the authentic human voice of BoardStudy.
    """
    cat = category.lower().strip()
    s = subject.lower().strip()
    g = grade.lower().strip()
    c_num = str(chapter_num).strip()
    c_name = chapter_name.strip()
    topics = chapter_topics.strip()

    # --- CATEGORY D: Solution (Hindi) (Category 691) ---
    # Must be checked BEFORE generic "hindi" or "solution" branches.
    if "solution" in cat and ("hindi" in cat or "हिंदी" in cat):
        g_hi = "10" if "10" in g else ("11" if "11" in g else "12")
        subj_hi = (
            "गणित" if ("math" in s or "गणित" in s)
            else ("भौतिकी" if ("phy" in s or "भौतिकी" in s)
                  else ("रसायन विज्ञान" if ("chem" in s or "रसायन" in s)
                        else ("जीव विज्ञान" if ("bio" in s or "जीव" in s)
                              else ("सामाजिक विज्ञान" if ("social" in s or "sst" in s or "सामाजिक" in s)
                                    else "विज्ञान"))))
        )
        p1 = (
            f"कक्षा {g_hi} छात्रों के लिए यहाँ पर कक्षा {g_hi} {subj_hi} अध्याय {c_num} {c_name} समाधान दिया गया हैं। "
            f"परीक्षा के दृष्टिकोण से ये सॉल्यूशंस बहुत ही महत्वपूर्ण हैं। यहाँ पर हमने एनसीईआरटी पाठ्यक्रम में दिय गय "
            f"प्रश्नावली के साथ साथ विविध प्रश्नावली के भी समाधान दिया हैं|"
        )
        p2 = (
            f"इस पेज पर {c_name} अध्याय में दिय गय सभी प्रश्नो का समाधान दिया हैं जो एनसीईआरटी के नवीनतम पाठ्यक्रम "
            f"में शामिल हैं| परीक्षा के समय अन्य किताबों की तुलना में एनसीईआरटी समाधान छात्रो के लिय बहुत ही मददगार साबित होगा। "
            f"बोर्डस्टडि पर आपको कक्षा {g_hi} से संबधित और भी अध्ययन समाग्री मिल जायगी।"
        )
        return p1, p2

    # --- CATEGORY C: Solutions (English) (Category 1011) ---
    if "solution" in cat:
        g_num = "10" if "10" in g else ("11" if "11" in g else ("9" if "9" in g else "12"))
        subj_name = "Math" if "math" in s else subject.strip()
        p1 = (
            f"Here, Class {g_num} {subj_name} Chapter {c_num} {c_name} Solutions are provided. "
            f"Subject matter experts have created these solutions to help students in their board exam. "
            f"They have created solutions in such a way that students can revise the entire solutions in "
            f"very little time and can score good marks in the board exam. Every solution is provided in "
            f"detail and in very simple language."
        )
        p2 = (
            f"Class {g_num} {subj_name} Chapter {c_num} {c_name} Solutions are very important for board exam. "
            f"Solving these {c_name} solutions will boost the confidence and students can score better in exam. "
            f"Solutions are provided according to latest NCERT syllabus. Experts created these step-by-step "
            f"solutions, which will definitely be helpful for students."
        )
        return p1, p2

    # --- CATEGORY E: Previous Year Questions (PYQ) (Category 977) ---
    if "pyq" in cat or "previous year" in cat:
        year_str = pyq_year if pyq_year else "2025"
        g_num = "10" if "10" in g else "12"
        if "hindi" in cat or "हिंदी" in cat:
            p1 = (
                f"कक्षा {g_num} {subject} PYQ {g_num}वी के छात्रो के लिय बहुत ही महत्वपूर्ण सामाग्री हैं। "
                f"परीक्षा की तैयारी के सबसे प्रभावी तरीकों में से एक है पिछले वर्षों के प्रश्नपत्रों का अभ्यास करना। "
                f"ये कक्षा {g_num} PYQ {year_str} परीक्षा पैटर्न, कठिनाई स्तर और पूछे जाने वाले प्रश्नों के प्रकार की स्पष्ट समझ प्रदान करेंगे।"
            )
            p2 = (
                f"छात्र कक्षा {g_num} {subject} PYQ {year_str} की मदद से अपने आगामी परीक्षा की तैयारी के लिए अच्छे से रणनीति बना सकते हैं।"
            )
            return p1, p2
        p1 = (
            f"This article contains the CBSE class {g_num} {subject} PYQ {year_str} (Set {pyq_sets}) with solutions. "
            f"Practicing this PYQ will increase confidence in students before exam and eventually students can score "
            f"higher marks in exam. These papers will give insight about exam pattern, difficulty level of question "
            f"asked in board exam and students can manage their time in a very efficient way during exam time."
        )
        p2 = (
            f"After completing Class {g_num} {subject} syllabus students should start practicing of class {g_num} "
            f"{subject} PYQ {year_str}. This will help students to evaluate themself before exam, finding important "
            f"topics for exam. Below we have given class {g_num} {subject} PYQ {year_str} SET {pyq_sets} with solutions."
        )
        return p1, p2

    # --- CATEGORY F: NEET (Category 346) ---
    # Checked BEFORE generic "notes" branch so "NEET Notes" does not route to CBSE Notes.
    if "neet" in cat:
        p1 = (
            f"Here we have shared NEET {subject} {c_name} Handwritten Notes. The {c_name} notes is a best resources "
            f"for students who are preparing for NEET exam because it compile the entire lesson into short and includes "
            f"every important topics."
        )
        p2 = (
            f"Notes are created according to the latest syllabus and included every important points. "
            f"Student should read notes very carefully and if you have any questions feel free to ask in comment section."
        )
        return p1, p2

    # --- CATEGORY G: Bihar Board (Category 97) ---
    if "bihar" in cat:
        p1 = (
            f"{subject} is an important subject for the class 12 Bihar Board. For scoring well in board exam "
            f"students should read this subject very carefully. Here we have shared Bihar Board class 12 "
            f"{subject} {c_name} Questions and Answers."
        )
        p2 = (
            f"For helping students our subject matters have created {c_name} Questions and Answers very carefully. "
            f"We have included every important question so that students can achieve maximum marks in exam."
        )
        return p1, p2

    # --- CATEGORY B: Notes (Hindi) (Category 5) ---
    if "hindi" in cat or "हिंदी" in cat:
        # Pattern B1: कक्षा 10 गणित एवं विज्ञान (Hindi Medium)
        if "10" in g or "दसवीं" in g or "10वीं" in g:
            subj_hi = (
                "गणित" if ("गणित" in s or "math" in s)
                else ("सामाजिक विज्ञान" if ("social" in s or "sst" in s or "सामाजिक" in s)
                      else "विज्ञान")
            )
            p1 = (
                f"कक्षा 10 एक बोर्ड कक्षा हैं और कक्षा 10 {subj_hi} में दिए गय अध्याय थोड़ा पेंचीदा भी हैं। "
                f"इसलिए छात्रों के समस्या को कम करने के लिए हमने बोर्डस्टडी एक्सपर्ट द्वारा तैयार कक्षा 10 "
                f"{subj_hi} अध्याय {c_num} {c_name} नोट्स दिया हैं। इसकी मदद से छात्र कक्षा 10 {subj_hi} "
                f"अध्याय {c_num} को बहुत जल्दी रिवाइज कर लेंगे एवं परीक्षा के समय लंबे और पेंचीदा किताबों से बच जाएँगे। "
                f"एनसीईआरटी कक्षा 10 {subj_hi} अध्याय {c_num} {c_name} नोट्स को इस तरीक़े से बनाया गया हैं "
                f"ताकि छात्रों को सभी जरूरी एवं फार्मूला अच्छे से एवं आसानी से समझ में आ जाए।"
            )
            p2 = (
                f"नोट्स को इस तरह से डिज़ाइन किया गया हैं की छात्र कम समय मे नोट्स पढ़कर परीक्षा में अच्छा स्कोर कर सके। "
                f"एनसीईआरटी कक्षा 10 {subj_hi} अध्याय {c_num} {c_name} नोट्स का उपयोग छात्र एवं शिक्षक दोनों कर सकते हैं। "
                f"इसमें {c_name} अध्याय के सभी कॉन्सेप्ट को विस्तार से समझाया गया हैं जिससे छात्रों को समझने में आसानी हो।"
            )
            return p1, p2

        # Pattern B2: कक्षा 11 एवं 12 (Hindi Medium)
        g_hi = "11" if "11" in g else "12"
        subj_hi = "गणित" if ("math" in s or "गणित" in s) else ("भौतिकी" if ("phy" in s or "भौतिकी" in s) else ("रसायन" if ("chem" in s or "रसायन" in s) else "जीव विज्ञान"))
        p1 = (
            f"कक्षा {g_hi} एक बोर्ड कक्षा हैं और कक्षा {g_hi} में दिय गय अध्याय थोड़ा पेंचीदा भी हैं। "
            f"इसलिय छात्रों के समस्या को कम करने के लिए हमने बोर्डस्टडी एक्सपर्ट द्वारा तैयार कक्षा {g_hi} "
            f"{subj_hi} अध्याय {c_num} {c_name} नोट्स दिया हैं। ये कक्षा {g_hi} छात्रों के लिए रामबाण हैं। "
            f"इसलिय कक्षा {g_hi} में अध्ययरत सभी छात्र एवं छात्राओं को इस नोट्स का लाभ उठाना चाहिय।"
        )
        p2 = (
            f"जेईई और बोर्ड दोनों एग्जाम के तैयारी के लिए कक्षा {g_hi} {subj_hi} अध्याय {c_num} "
            f"{c_name} नोट्स बहुत ही महत्वपूर्ण हैं। इसमें {c_name} अध्याय के सभी कॉन्सेप्ट को विस्तार से समझाया गया हैं "
            f"जिससे छात्रों को समझने में आसानी हो।"
        )
        return p1, p2

    # --- CATEGORY A: Notes (CBSE) English (Category 69) ---
    if "cbse" in cat or "notes" in cat:
        # Pattern A1: Class 10 Mathematics Notes
        if ("10" in g or "x" in g) and ("math" in s):
            p1 = (
                f"Mathematics can be both fantastic and challenging at the same time. "
                f"Specially in class 10 when students have to give board paper. "
                f"So our NCERT class 10 Mathematics chapter {c_num} {c_name} notes will provide "
                f"conceptual clarity to the students. It will work like a bridge for students "
                f"between class room theory lecture and solving exercise at home."
            )
            p2 = (
                f"These Class 10 Chapter {c_num} {c_name} Notes is a masterstroke for students "
                f"who want to pursue a career in science, like becoming an engineer, scientist etc. "
                f"Most of the concept given in class 11 maths have already been introduced in class 10 maths. "
                f"So these notes are also the foundation of class 11 math."
            )
            return p1, p2

        # Pattern A2: Class 9 Mathematics Notes
        if ("9" in g or "ix" in g) and ("math" in s):
            topic_str = topics if topics else f"the core formulas, diagrams, theorems, and definitions of {c_name}"
            p1 = (
                f"CBSE class 9 Maths Chapter {c_num} {c_name} is very interesting chapter. "
                f"Math can be nightmare for some students as it contains complex formula, diagram "
                f"and involves critical thinking. But some students also enjoy solving complex math problem."
            )
            p2 = (
                f"In {c_name} Notes students will learn about {topic_str}. "
                f"These concepts will strength the concept and prepare students for upcoming exam."
            )
            return p1, p2

        # Pattern A4: Class 11 Chemistry Notes
        if ("11" in g or "xi" in g) and ("chem" in s):
            topic_str = topics if topics else f"Concepts of {c_name}, state functions, laws, and important chemical derivations"
            p1 = (
                f"The NCERT class 11 chemistry Chapter {c_num} {c_name} notes will be very helpful "
                f"for students who are studying chemistry in class 11. Chemistry may be hard for students "
                f"but the given notes are created in very simple language and included every important points. "
                f"Most of the students feels that chemistry is a very theoretical subject and a students need "
                f"to remember a lots of information or concept."
            )
            p2 = (
                f"But our {c_name} notes are designed to cover crisp of every concept and important point. "
                f"The Chapter include various topics like {topic_str}."
            )
            return p1, p2

        # Pattern A3: Class 11 & Class 12 Mathematics Notes
        if ("11" in g or "12" in g) and ("math" in s):
            g_num = "11" if "11" in g else "12"
            p1 = (
                f"Some students find Math a very hard subject so here on BoardStudy, we have shared "
                f"class {g_num} Math Chapter {c_num} {c_name} notes. We have covered every topic in a "
                f"simple and easy way so anyone can understand the chapter and perform well in exam."
            )
            p2 = (
                f"Notes are very clean and colourful written by BoardStudy subject matter experts. "
                f"Every important concept, formula, diagram and derivation is shared in {c_name} notes "
                f"that will help you solve the problem. These notes are designed to make complex topics "
                f"easier which will definitely boost the students' confidence during the exam."
            )
            return p1, p2

        # Pattern A5: Class 11 & Class 12 Physics & Biology Notes
        if ("11" in g or "12" in g) and ("phy" in s or "bio" in s):
            subj_name = "physics" if "phy" in s else "biology"
            g_num = "11" if "11" in g else "12"
            p1 = (
                f"Class {g_num} is crucial for students because it creates the base for class 12. "
                f"So studying class {g_num} carefully is very important. Good notes can help in it. "
                f"So making it easy and helping students here we have shared class {g_num} {subj_name} "
                f"chapter {c_num} {c_name} handwritten notes. This will prove to be very helpful for class {g_num} students."
            )
            p2 = (
                f"With the help of {c_name} notes students can understand the chapter in a better way "
                f"because we have covered the whole syllabus with ease. Notes are prepared by very experienced "
                f"teachers in an organised way so students can rely on this notes for their exam preparation."
            )
            return p1, p2

        # Pattern A6: Class 9 Science Notes
        if ("9" in g) and ("sci" in s):
            p1 = (
                f"Here we have shared class 9 Science chapter {c_num} {c_name} Notes PDF. "
                f"We have organized the {c_name} notes very well so that students can understand the chapter in a better way."
            )
            p2 = (
                f"With the help of class 9 science chapter {c_num} {c_name} notes students can understand the chapter in a better way. "
                f"Student should read notes very carefully and if you have any questions feel free to ask in comment section."
            )
            return p1, p2

    # Fallback to standard human CBSE notes
    p1 = (
        f"The NCERT {grade} {subject} Chapter {c_num} {c_name} notes will be very helpful for students. "
        f"The given notes are created in very simple language and included every important points so that "
        f"students can understand concepts easily."
    )
    p2 = (
        f"With the help of {c_name} notes students can understand the chapter in a better way because we have "
        f"covered the whole syllabus with ease. Notes are prepared by experienced teachers in an organized way."
    )
    return p1, p2

def get_post_excerpt(grade: str, subject: str, chapter_num: str, chapter_name: str, category: str = "Notes (CBSE)") -> str:
    """Returns a concise, authentic 1-2 sentence excerpt."""
    cat = category.lower()
    s = subject.lower()
    if "hindi" in cat or "हिंदी" in cat:
        subj_hi = (
            "गणित" if ("math" in s or "गणित" in s)
            else ("भौतिकी" if ("phy" in s or "भौतिकी" in s)
                  else ("रसायन विज्ञान" if ("chem" in s or "रसायन" in s)
                        else ("जीव विज्ञान" if ("bio" in s or "जीव" in s)
                              else ("सामाजिक विज्ञान" if ("social" in s or "sst" in s or "सामाजिक" in s)
                                    else "विज्ञान"))))
        )
        kind_hi = "समाधान" if "solution" in cat else "हस्तलिखित नोट्स"
        return f"एनसीईआरटी {grade} {subj_hi} अध्याय {chapter_num} {chapter_name} के {kind_hi} पीडीएफ डाउनलोड करें। बोर्ड और प्रवेश परीक्षा की तैयारी के लिए उपयोगी।"
    kind = "Solutions" if "solution" in cat else ("PYQ" if "pyq" in cat else "Handwritten Notes")
    return f"NCERT {grade} {subject} Chapter {chapter_num} {chapter_name} {kind} PDF for CBSE Board Exam. Download free chapter revision notes with formulas and derivations."

def get_chapter_navigation_block(
    prev_chapter_title: Optional[str] = None,
    prev_chapter_url: Optional[str] = None,
    next_chapter_title: Optional[str] = None,
    next_chapter_url: Optional[str] = None
) -> str:
    """Generates the standardized Chapter Navigation Gutenberg blocks (omitted if no links provided)."""
    has_prev = bool(prev_chapter_title and prev_chapter_url)
    has_next = bool(next_chapter_title and next_chapter_url)
    if not (has_prev or has_next):
        return ""

    blocks = [
        '<!-- wp:separator {"className":"is-style-wide"} -->',
        '<hr class="wp-block-separator has-alpha-channel-opacity is-style-wide"/>',
        '<!-- /wp:separator -->\n',
        '<!-- wp:paragraph -->',
        '<p><strong>Chapter Navigation:</strong></p>',
        '<!-- /wp:paragraph -->\n'
    ]

    if has_prev:
        blocks.extend([
            '<!-- wp:paragraph -->',
            f'<p>👈 <strong>Previous Chapter:</strong> <a href="{prev_chapter_url}">{prev_chapter_title}</a></p>',
            '<!-- /wp:paragraph -->\n'
        ])
    if has_next:
        blocks.extend([
            '<!-- wp:paragraph -->',
            f'<p>👉 <strong>Next Chapter:</strong> <a href="{next_chapter_url}">{next_chapter_title}</a></p>',
            '<!-- /wp:paragraph -->'
        ])

    return "\n".join(blocks).strip()

