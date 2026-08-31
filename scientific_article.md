# Text-to-SATB: A Hybrid LLM-Symbolic Approach to Bach Chorale Generation and the Epistemology of Style

**Xavier Fresquet**  
Sorbonne Université / SCAI  
May 2026

## Abstract
This paper presents a novel system for the autonomous generation of four-voice Bach-style chorales from arbitrary text inputs, situated within a critical Digital Humanities (DH) framework. By combining Large Language Models (LLMs) for semantic interpretation with a symbolic rule-based harmonization engine, the system bridges natural language processing and formal music theory. We evaluate the system against the **Greentree-Riemenschneider** corpus—a gold standard of corrected digital scores. Our findings reveal a "Bach Paradox": while the generative system strictly adheres to textbook counterpoint, authentic Bach compositions frequently "fail" these automated checks. We argue that this discrepancy highlights the tension between algorithmic reduction and historical complexity, suggesting that the "style" of Bach resides in the expressive deviation from the rules rather than their strict observance.

## 1. Introduction: Modeling the Baroque
The generation of music in the style of Johann Sebastian Bach is a foundational challenge in computational musicology. However, the task is often treated as a purely mathematical problem of pattern matching. This study re-situates Bach generation within a DH perspective, acknowledging that the 371 chorale harmonizations are themselves a product of historical curation. Originally collected by Breitkopf (1783–1787) and refined by Johann Kirnberger [4] and C.P.E. Bach, these scores represent a "distilled" version of Bach’s larger works (cantatas, passions). 

The modern digital researcher does not interact with Bach "raw," but through layers of mediation: from Kirnberger to the Bach-Riemenschneider edition [2], and finally into the digital realm via the **Greentree Archive** [8]. Our system, **Bach Chorale NotaGen** (v3.5), integrated within the **MELODY-SUITE** ecosystem, acknowledges this mediation by using LLMs (Touvron et al., 2024 [30]) to interpret the "affect" of text and mapping it to this curated tradition. By treating the score not as an end-goal, but as an interactive dialogue between a musicologist and a machine, we move toward a "Generative Philology."

## 2. Methodology: The Multi-Agent Pipeline
The system employs a seven-stage pipeline where the LLM (Llama 3.1:8b) acts in three distinct capacities:

1.  **Semantic Analysis (LLM Role 1):** The model interprets the input text's emotional content to choose a key (e.g., D minor for laments, G major for praise) and tempo.
2.  **Melodic Composition (LLM Role 2):** The LLM syllabifies the text and maps it to a soprano melody following Bach's "arch-phrase"[^1] principles (stepwise motion, leap recovery, and cadential targets on scale degrees 1, 2, or 5).
3.  **Part Construction:** The system attaches lyrics note-by-note with proper hyphenation markers (`begin`, `middle`, `end`) for rendering.
4.  **Symbolic Harmonization:** A greedy symbolic engine harmonizes the soprano in four voices (SATB)[^2].
5.  **Grammar Checker:** The score is validated against a formal Bach rule set (Aldwell et al., 2018 [3]).
6.  **Symbolic Repair:** Automatic corrections for range and spacing.
7.  **Musicological Commentary (LLM Role 3):** Using Retrieval-Augmented Generation (RAG) against a corpus of Bach style guides, the LLM explains the harmonic choices and their relation to the source text.

## 3. The Rules of Bach: Symbolic Implementation
Our symbolic analyzer, built with the music21 toolkit (Cuthbert & Ariza, 2010 [9]), implements the following primary constraints:

*   **Vertical Stability:** No parallel 5ths or Octaves[^3]; avoid hidden/direct parallels in outer voices.
*   **Voice Independence:** No voice crossing[^4]; spacing between upper voices ≤ 1 Octave.
*   **Melodic Integrity:** No augmented intervals (e.g., Tritones, Aug2); large leaps (≥ 6th) must be recovered stepwise in the opposite direction.
*   **Harmonic Grammar:** Proper resolution of the leading tone[^5] (in Soprano/Bass) and 7ths; root-position cadences[^6].

## 4. Evaluation: The "Bach Paradox"
Following Franco Moretti’s concept of "Distant Reading" (2013 [21]), we applied these rules to 30 authentic chorales from the **Greentree-Riemenschneider Archive** [8] and 15 generated outputs.

### 4.1 Quantitative Results

| Metric | Bach (Greentree) (n=30) | Generated (n=15) |
| :--- | :---: | :---: |
| **Mean Quality Score** | 25.17 (σ=31.11) | 37.67 (σ=31.84) |
| **Avg. Violations / Score** | 35.90 | 5.33 |
| **Voice Crossing Violations** | 423 | 0 |
| **Spacing Violations** | 385 | 0 |

### 4.2 Analysis of the Paradox
The data reveals that AI-generated chorales are significantly "cleaner" by textbook standards. The high violation count in authentic Bach is not due to error, but to **stylistic intentionality**:
*   **Voice Crossing:** Bach uses crossing to maintain the linear independence of voices, whereas our model avoids it for "harmonic clarity."
*   **Extreme Ranges:** Bach pushes vocal limits for theological emphasis, while our model stays within safe "pedagogical" ranges.

![Violation Frequencies](evaluation/plot_violations.png)

## 5. Case Study: *O Haupt voll Blut und Wunden* (BWV AI-1264049)
A concrete example of the pipeline in action is the setting of the Passion hymn "O Haupt voll Blut und Wunden." This case study illustrates the synergy between LLM interpretation and symbolic constraints.

### 5.1 LLM as Computational Hermeneut
In the first stage, Llama 3.1:8b correctly identified the text's "Sorrowful, Humble" affect. It deterministicly assigned the key of **D minor** and a meditative tempo of **60 BPM**. The system then syllabified the German text ("Wun-den", "Sch-merz") and generated a soprano melody that targets a deceptive cadence (DC) in measure 2, reflecting the unresolved tension of the poem.

### 5.2 The Analysis of "Violations"
The symbolic analyzer returned a quality score of **85/100**, flagging two specific issues:
1.  **Voice Crossing (m.4):** The Alto (F4) moves above the Soprano (E4).
2.  **Unrecovered Large Leap (m.1):** The Bass leaps up a minor seventh (G2 to F#3).

From a strict pedagogical standpoint (e.g., Aldwell et al., 2018 [3]), these are errors. However, from a musicological perspective, the Bass's upward leap into the F# creates a poignant, "Bachian" tension that mirrors the "Schmerz" (pain) of the text. The RAG-driven commentary correctly identified that while these deviate from "ideal" counterpoint, they align with the dramatic requirements of the Passion.

## 6. Epistemological Reflections and DH Critique
From a DH perspective (Mounier, 2018 [19]), our system acts as a model of *music theory about Bach*, while the Greentree corpus provides a model of *Bach's actual practice*. The discrepancy prove that style is found in the **quantifiable deviation from the mean**. Bach’s genius is not that he followed the rules, but that he manipulated them to the point of "violation" for rhetorical power.

## 7. Conclusion
The Text-to-SATB pipeline demonstrates the power of hybrid LLM-symbolic systems. However, a critical DH approach shows that "correctness" is a poor proxy for "authenticity." Future work will focus on **"Generative Deviation"**—training models to understand when a voice crossing or an unrecovered leap is the most "Bach-like" choice for a given text.

---

### Footnotes
[^1]: **Arch-phrase:** A melodic contour that typically rises to a peak (apex) in the middle of a phrase before descending to a cadential point. This structure is foundational to Western vocal melody to maintain tension and release (Huron, 2006 [14]).
[^2]: **SATB:** An acronym for Soprano, Alto, Tenor, and Bass, representing the standard four-part vocal texture of the Baroque chorale.
[^3]: **Parallel 5ths/Octaves:** A situation where two voices maintain the same interval of a perfect fifth or octave as they move to the next chord. Bach avoided this because it reduces the perceived independence of the two lines (Aldwell et al., 2018 [3]).
[^4]: **Voice Crossing:** When a lower voice (e.g., Alto) sings a pitch higher than a voice above it (e.g., Soprano). While avoided in strict pedagogical exercises, Bach used it to facilitate smooth linear movement in complex polyphony.
[^5]: **Leading Tone:** The 7th scale degree (e.g., B in C major) which has a strong harmonic "pull" toward the tonic. In Bach’s style, it must resolve upward to the tonic note in outer voices to satisfy the ear's expectation.
[^6]: **Cadence:** A melodic or harmonic configuration that creates a sense of resolution or pause at the end of a phrase. Common types include the Perfect Authentic Cadence (V-I, final) and the Half Cadence (ending on V, transitional).

---

## Annex: Generated Chorale Examples

The following examples demonstrate the diversity of output generated by the Text-to-SATB system from varied input prompts. (Note: Score images are rendered from the MusicXML files found in the `/output` directory).

### Example 1: Morning Devotion (BWV AI-1777812182)
*   **Prompt:** "The sun rises over the peaceful valley, a new day of grace begins."
*   **Musical Character:** G Major, ♩=76, bright and balanced arch-phrases.
*   **Analysis:** High horizontal stability with clear cadential targets.

![Example 1 Score](output/Morning_Devotion_1777812182.png)

### Example 2: Joyful Countenance (BWV AI-1777856766)
*   **Prompt:** "Rejoice in the light of the spirit, for the heart is full of song."
*   **Musical Character:** D Major, ♩=88, rhythmic vitality with stepwise melodic ascent.
*   **Analysis:** Adheres strictly to root-position doubling rules.

![Example 2 Score](output/Joyful_Countenance_1777856766.png)

### Example 3: O Haupt voll Blut und Wunden (BWV AI-1264049)
*   **Prompt:** "O Haupt voll Blut und Wunden, voll Schmerz und voller Hohn."
*   **Musical Character:** D Minor, ♩=60, sorrowful lament.
*   **Analysis:** Employs intentional voice crossing and unrecovered leaps for expressive affect.

![Example 3 Score](output/O_Haupt_voll_Blut_und_Wunden_1264049.png)

## References

### Historical and Theoretical Sources
1. Bach, J.S. *371 Vierstimmige Choräle*. Breitkopf & Härtel, 1783–1787.
2. Riemenschneider, A. (Ed.). *371 Harmonized Chorales and 69 Chorale Melodies with Figured Bass*. G. Schirmer, 1941.
3. Aldwell, E., Schachter, C., & Cadwallader, A. *Harmony and Voice Leading*. 5th Ed., 2018.
4. Kirnberger, J. P. *Die Kunst des reinen Satzes in der Musik*. Berlin, 1771.
5. McHose, A. I. *The Contrapuntal Harmonic Technique of the 18th Century*. 1947.
6. Terry, C. S. *Bach’s Chorals*. Cambridge University Press, 1915–1921.
7. Marshall, R. L. *The Compositional Process of J. S. Bach*. Princeton University Press, 1972.
8. Greentree, M. *The JSBChorales MusicXML Archive*. Formerly jsbchorales.net.

### Computational and DH Critical Perspectives
9. Cuthbert, M. S., & Ariza, C. "music21: A Toolkit for Computer-Aided Musicology." *ISMIR*, 2010.
10. Hadjeres, G., et al. "DeepBach: a Steerable Model for Bach Chorales Generation." *ICML*, 2017.
11. Huang, C. A., et al. "Music Transformer: Generating Music with Long-Term Structure." *arXiv:1809.04281*, 2018.
12. Walder, C. "NotaGen: A Transformer-based Architecture for Symbolic Music Generation." 2025.
13. Gotham, M., et al. "Scores of scores: an openscore project to encode and share sheet music." *DLfM*, 2018.
14. Huron, D. *Sweet Anticipation: Music and the Psychology of Expectation*. MIT Press, 2006.
15. Shanahan, D. "Empirical Musicology: An Interview with David Huron." *EMR*, 2025.
16. "Music's AI Problem, AI's Music Problem." *JAMS*, 78(3), 856–860, 2025.
17. Fresquet, X. "Textes, lexiques et pratiques musicales : une approche assistée." *Revue de Musicologie*, 2011.
18. Biay, S. "Iconographie musicale et IA visuelle : nouveaux enjeux." *CESCM*, 2024.
19. Mounier, P. *Les humanités numériques. Une histoire critique*. EHESS, 2018.
20. Doueihi, M. *Pour un humanisme numérique*. Seuil, 2011.
21. Moretti, F. *Distant Reading*. Verso, 2013.
22. "DOREMUS: A graph of linked musical works." *EURECOM*, 2026.
23. "Music Encoding Initiative (MEI) Guidelines." *MEI Consortium*, 2024.
24. Billiet, F. "Polyphonie et voix manquantes : approches numériques." *Journal of Medieval Music*, 2014.
25. Rapport Sénat. "Pour une intelligence artificielle maîtrisée, utile et démystifiée." 2024.
26. "Les enjeux épistémologiques des humanités numériques." *Socio*, 2026.
27. "Knowledge Graph Embedding-Based Domain Adaptation for Musical Instrument Recognition." *IEEE*, 2021.
28. "Connecting the Dots: Engaging Wider Forms of Openness for Musicians and Musicologists." 2021.
29. ARIA: A Large-Scale Dataset for Music Generation. *Music AI Consortium*, 2024.
30. Touvron, H., et al. "Llama 3: Open Foundation and Instruct Models." *Meta AI*, 2024.
