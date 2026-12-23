# Changes to make in modernizer.py and its dictionaries

The corrected USFM fixes the text, but `modernizer.py` will bring these errors back
the next time it runs unless its rules change too. I didn't have the script, so the
causes below are worked out from its output. Until the rules are changed, run
`fix_brenton_modernized.py` after every modernizer run.

## 1. Name entries must be case-sensitive
Name keys matched ordinary words: `some` -> Shammah, `same` -> Shuham, `era` -> Arah, `sur` -> Shur.
- Match capitalized keys case-sensitively.
- Delete the keys `Some`, `Same` and `Anon` (they also hit words at the start of a sentence).

## 2. Skip capitalized words in the -eth/-est engine
Shibboleth -> Shibbols, Azmaveth -> Azmavs, Tapheth -> Taphs, Bectileth -> Bectils.

## 3. Protect non-verbs
Add to `protected_words.json`: twentieth, thirtieth, fortieth, fiftieth, sixtieth, seventieth,
strongest, mightiest, earliest, farthest, dishonest, contest, meanest.

## 4. Spelling after the suffix is removed
- s, x, z, ch, sh take -es: teaches, passes, washes (was: teachs, passs, washs)
- consonant + ieth becomes -ies: buries, carries, envies (was: buris, carris, envis)
- restore the silent e: leaves, changes, humbles (was: leavs, changs, humbls)
- undouble the consonant: sits, runs, begins (was: sitts, runns, beginns)
- irregular: smotest struck, spakest spoke, brokest broke, leddest led, clotheth clothes

## 5. "Don't you" and "do you" rules
- With a helper verb, keep it: "Hast thou not heard" -> "Have you not heard" (was: Don't you have heard).
- In a statement: "so shall ye not prosper" -> "so you shall not prosper".
- In a command: "Go ye not after" -> "Do not go after".
- Never fire on "<verb> thee not": there "thee" is the object ("I called thee not").
- Past tense: "wentest thou" -> "did you go"; "wast thou" -> "were you".

## 6. Pronouns and missing words
- thine -> your before any noun or adjective, not only some; "yours" only when it stands alone.
- "he that" in mid-sentence -> "he who", not "He who".
- that -> who must not fire before he, she, they, I, you, a, the or his ("told them that he was alive").
- "from whence" / "from thence" -> "from where" / "from there" (was: from from where).
- "he said he would" must not match the "said he" swap (was: he he said would).
- Add: dost, wast, wert, art (after "you"), wouldest, saith, doeth, lieth, seeth, shewn, shewing, builded, gat, digged.

## 7. Names to add to collision_words.md
One Brenton spelling, two or more different names. Remove these from `exact_replacements.json`:

Balaam, Balac, Bersabee, Selom, Adar, Jabis, Phogor, Jether, Aunan, Achar, Ethi, Mosa, Gæbal, Hemath, Joas,
Amasias, Orna, Noadia, Ætam, Jarin, Naas, Saraia, Maron, Elionai, Oduia, Gedson, Ozi, Oza, Ælon, Aseroth,
Ænan, Phua, Semeron, Jesia, Jerimuth, Aod, Gabaon, Sur, Ares, Gerson, Jesu, Urias, Osee, Gabaa, Ælom, Aia,
Remmon, Ros, Ariel, Heliopolis, Banui, Sara, Balla, Petephres, Nua, Adad, Barad, Gethaim, Opher, Sobal,
Nachor, Ælam, Thamna, Semer, Mathusala, Esrom, Samaia, Abigaia, Eleasa, Phadaia, Bathuel, Asiel, Gaddi,
Eldad, Amiel, Regma, Sobac, Adia, Balec, Sela, Suphi, Adai, Jasa, Esriel, Jasiel, Jeziel, Osa, Achire, Suri,
Dodia, Cos, Gola, Adama, Chobor, Tanach, Tharrha, Orech, Saruia, Sellem, Tobias, Raguel, Raphael, Edna, Asael

The correct name for each place is in the `N` table in `fix_brenton_modernized.py`.

## 8. Swaps that need context, not one fixed word
- heed -> care: use "be careful" before that/lest, "watch" before yourself or a "way", "pay attention to" before
  other nouns. "Take heed of" means beware (Sirach 6:13, 11:33), so "take care of" reverses the sense.
- wrought -> worked: use committed (sins), performed (signs), brought about (deliverance), executed (judgment),
  acted (before an adverb), and did/done otherwise. Keep "worked" for labour and craft.
- insomuch that/as -> "so that" (was: to such a degree as).
- was fain to -> "was glad to" (was: was gladly to).
The `smooth` function in `fix_brenton_modernized.py` does all of this.

## 9. Grammar pass (run after the modernizer)
`grammar_pass.py` handles sentence grammar the word swaps cannot: "know not" -> "do not know", "did eat" -> "ate",
"is come" -> "has come", "them that" -> "those who", "wherein" -> "in which", "if it be" -> "if it is",
"let not X" -> "do not let X". It changes no vocabulary. Every edit is in `grammar_changes.tsv` with its rule.

Order: modernizer.py, then `fix_brenton_modernized.py ORIGINAL MODERNIZED`, then
`grammar_pass.py ORIGINAL MODERNIZED OUT_DIR LOG.tsv` (needs `verbs.json` and `thereof.json` beside it).
