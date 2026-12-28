# Third-party notices

Lisa's own code is released under the [MIT License](LICENSE). The package also contains
text written by others. That text keeps its own terms, listed here. Facts were read from
the sources named below on 2026-12-28 (WHO-5) and 2026-12-05 (the rest).

## WHO-5 Well-Being Index: CC BY-NC-SA 3.0 IGO (not MIT)

- What is covered: the WHO-5 instruction line, the five items and the six answer labels in
  `src/lisa_companion/screening/measures.py`, and the same wording shown by `lisa checkin
  --measure who5` and the web app.
- Source: World Health Organization. *The World Health Organization-Five Well-Being Index
  (WHO-5).* Geneva: World Health Organization; 2024 (WHO/UCN/MSD/MHE/2024.1).
  <https://cdn.who.int/media/docs/default-source/mental-health/who-5_english-original4da539d6ed4b49389e3afe47cda2326a.pdf>
- Copyright: (c) World Health Organization 2024.
- Licence: Creative Commons Attribution-NonCommercial-ShareAlike 3.0 IGO (CC BY-NC-SA 3.0
  IGO), <https://creativecommons.org/licenses/by-nc-sa/3.0/igo>. Under the WHO's own
  statement in that document you may copy, redistribute and adapt the work for
  non-commercial purposes if it is cited; there must be no suggestion that WHO endorses any
  organization, product or service; the WHO logo may not be used; an adaptation must be
  licensed under the same or an equivalent Creative Commons licence.
- Citation (the WHO's suggested one): World Health Organization. The World Health
  Organization-Five Well-Being Index (WHO-5). Geneva: World Health Organization; 2024.
  License: CC-BY-NC-SA 3.0 IGO. Lisa shows this citation before the first WHO-5 question
  (terminal and web app), again on the results screen, and in the history report.
- Translations: the WHO asks for this disclaimer next to the suggested citation: "This
  translation was not created by the World Health Organization (WHO). WHO is not
  responsible for the content or accuracy of this translation. The original English
  edition shall be the binding and authentic edition". Lisa ships the English text only.
- Changes made by Lisa: none to the instruction line, the five items or the six answer
  labels, which are the 2024 WHO wording word for word. Only the presentation of the 0-5
  scale differs: the WHO form shows it as a grid from 5 to 0 with a worked example; Lisa
  lists the answers from 0 to 5 in the terminal, and the web app shows the labels without
  numbers (so "higher numbers mean better well-being" is not literally visible there).
  Scoring follows the form (raw 0-25, times 4 for a percentage). The cut-offs Lisa uses (50
  or below, and 28 or below) are from Topp CW et al., Psychother Psychosom 2015;84:167-176;
  the WHO document gives "below 50, or a raw score below 13" for further assessment.
- What this means for you: the MIT licence of the rest of Lisa does not widen the terms of
  the WHO-5 text. Do not use that text commercially (for example in a paid product or
  service) without the WHO's permission, keep this notice and the citation with it, and
  share any adapted version of it under the same or an equivalent licence. To ask the WHO
  for permission for commercial use, see <https://www.who.int/copyright>. If you need an
  MIT-only build, remove the `WHO5` entry from `MEASURES` in `measures.py` and the WHO-5
  wording with it. This is a plain-language summary, not legal advice.
- Not confirmed: the WHO-5 pages of the Psychiatric Research Unit (Mental Health Centre North
  Zealand, psykiatri-regionh.dk) could not be read by an automated client (bot check), so
  nothing here relies on them. Whether Lisa as a whole counts as an "adaptation" under the
  ShareAlike clause has not been decided by a lawyer or by the WHO.

## PHQ-9, GAD-7 and PHQ-2: no permission required

- What is covered: the questions, answer labels and difficulty question in `measures.py`.
- Sources: Kroenke, Spitzer & Williams 2001 (PHQ-9), <https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/>;
  Spitzer, Kroenke, Williams & Loewe 2006 (GAD-7), Arch Intern Med 166:1092-1097;
  Kroenke, Spitzer & Williams 2003 (PHQ-2), <https://pubmed.ncbi.nlm.nih.gov/14583691/>.
- Terms: developed by Drs. Robert L. Spitzer, Janet B.W. Williams, Kurt Kroenke and
  colleagues, with an educational grant from Pfizer Inc. The PHQ and GAD-7 instructions
  (<https://www.phqscreeners.com/images/sites/g/files/g10016261/f/201412/instructions.pdf>)
  say the measures are in the public domain and "No permission is required to reproduce,
  translate, display or distribute." Lisa shows that credit with each questionnaire, before the first question and again
  on the results screen.
- Not confirmed: the current Terms of Use on phqscreeners.com were not read.
  "Public domain" is that site's own wording, not a legal finding.

## Not bundled

- The research corpora (Reddit posts, a HappyDB slice, GoEmotions comments) are kept out of the
  wheel and sdist; see the [data card](src/lisa_companion/research/data/README.md).
- Python dependencies (NLTK, scikit-learn, joblib, cryptography, Streamlit) are installed
  separately and keep their own licences.
