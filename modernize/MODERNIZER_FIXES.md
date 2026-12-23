# Modernizer fixes: what moved into the rules, and what the repair stage still does

The repair stage (`repair.py`) was written to correct the rules' mistakes after the fact. Most of those
mistakes are now fixed in the rules themselves. Each change was checked by running the whole modernizer and
confirming the final text didn't change (three verses changed, all for the better; see the end).

| | Verses the repair stage corrected |
|---|---|
| Before | 3,434 |
| Now | 455 |

## Fixed in the rules

1. **Names match only as written.** A capitalized single-word key in `exact_replacements.json` matches only
   as written or in capitals (book titles), so `some` no longer becomes Shammah, `same` Shuham, `era` Arah.
   (`rules.py`, `exact_pattern`)
2. **Names that stand for different people or places** (Bersabee: Bathsheba or Beersheba; Balaam; Jabis;
   Sara ...) get the right name for each book and chapter, from the table `N` in `repair.py`. The rules stage
   now tracks chapter and verse to do this. (`rules.py`, `process_text_segment(place=...)`)
3. **-eth / -est spelling** comes from `repair.modern_verb`: teaches, passes, buries, leaves, changes,
   humbles, sits, begins, lays, hides; irregulars like smotest -> struck. Non-verbs (twentieth, strongest,
   priest, honest) are left alone. The `eth_verbs_general` and `est_verbs_general_fallback` rules call it
   through `"function": "archaic_verb"`, and the -eth rule now reaches three-letter stems (layeth, hideth).
4. **Capitalized words in the -eth / -est rules**: short ones (Peleth, Daleth) are left alone. Longer ones
   are still stripped and then corrected by the repair stage, which knows each name.
5. **"Don't you"**:
   - not after a helper verb: "Hast thou not heard" -> "Have you not heard" (was: Don't you have heard)
   - statements: "so shall ye not prosper" -> "so you shall not prosper" (`syntax_shall_you_not_statement`)
   - commands: "Go ye not after" -> "Do not go after" (`syntax_command_verb_you_not`)
6. **thine** -> "your" before a noun, "yours" only when it stands alone ("the kingdom is thine").
7. **"he that"** mid-sentence -> "he who", not "He who". (A capitalized key matched in lowercase is lowercased.)
8. **from whence / from thence** -> from where / from there (was: from from where); **fain to** -> glad to.
9. **art** -> are wherever it is the verb (`art_verb_to_are`), not the noun ("skilled in every art") or the
   footnote abbreviation "Gr. art."
10. **Added words**: dost, wast, wert, wouldest, saith, doeth, lieth, seeth, shewn, shewing, builded, gat, digged.
11. **Questions with a past tense**: "Whither went ye?" -> "Where did you go?" (was: Where do you went?), using
    the past-tense table in `data/verbs.json` (`"function": "question_do"`); and "not" goes before the verb:
    "why did you go not forth" -> "why did you not go forth" (`question_do_verb_not`).

`test_idempotency.py` checks each of these against its expected output.

## Still done by the repair stage

These depend on the meaning of the verse, so they stay as context rules and verse lists in `repair.py`:

- **wrought**: committed (sins), performed (signs), brought about (deliverance), executed (judgment), acted
  (before an adverb), did / done otherwise; "worked" for labour and craft. (`wrought`, `W_*`)
- **heed**: "be careful" before that/lest, "watch" before yourself or a way, "pay attention to" before other
  nouns; "take heed of" means beware (Sirach 6:13, 11:33). (`smooth`)
- **insomuch that/as** -> "so that", or "inasmuch as" in three verses. (`smooth`)
- **that/which wrongly turned into "who"** in listed verses. (`WHO`)
- **"bore" that is the adjective "bare"** in listed verses, and other single-verse fixes, including
  "V-ed thee not" lines the "don't you" rule misreads ("I called thee not"). (`V`)
- **Long capitalized -eth names** the rules strip (Tapheth -> Topheth, Shibboleth). (`N`)

The grammar stage (`grammar.py`) is separate: it changes sentence grammar, never vocabulary.

## Changes to the text

Three verses changed when these fixes moved into the rules, all corrections:

- Psalm 51:3 (Brenton numbering): "Why do you do, O mighty man, boast" -> "Why do you, O mighty man, boast"
- Genesis 49:3: "\add art\add* my firstborn" -> "\add are\add* my firstborn"
- 1 Samuel 10:14: "Where do you went?" -> "Where did you go?"
