> These stay out of `exact_replacements.json`, which applies everywhere. Many are now handled safely per book, chapter or
> verse in `data/names.tsv`; add new ones there.

Excluded collision words

Brenton spellings found so far that map to more than one distinct Hebrew name across different verses/chapters, so they're left out of exact_replacements.json entirely rather than force a guess. Check any new chapter's candidate names against this list before adding.
Plain-English-word risk (not names, but dangerous to touch)

    Or — the conjunction "or"; also used for the person Hur (1 Chr 2:50)
    Sin — the common word "sin"; also the wilderness of Zin (Num 34:3)

Confirmed 2+ referent collisions

    Saba — Seba / Sheba
    Mosoch — Meshech / Mash
    Masse — Mesha / Massa
    Charrhan — Haran (place) / Cheran (person)
    Sophar — Zepho / Shepho
    Omar — Omar / Onam
    Asom — Husham / Hushim / Hashum (3-way)
    Enoch — the patriarch / Hanoch (multiple books)
    Jemuel — Jemuel / Hamul
    Sara — Sarai / Serah
    Taam — Gaham / an unnamed Ephraimite (LXX-only expansion, Gen 46:20)
    Saul — Shaul / King Saul
    Judas — Judah / risk of NT Judas if corpus ever extends there
    Achiezer — Ahiezer / Iezer
    Salamiel — Shelumiel / Shemuel
    Jesus — renders "Jeshua" throughout Ezra/Nehemiah; far too dangerous to touch globally
    Phares — Perez / Parosh
    Cades — Keros / risk of colliding with the place Kadesh
    Semei — Shimei / Shammai / Shemaiah (3-way, extremely frequent word)
    Sabatha — Sabtah / Zobebah
    Ada — Adah / Elah
    Salem — Shallum / risk of colliding with the place Salem (Jerusalem)
    Jothor — Jether / risk of colliding with Moses' father-in-law Jethro (future Exodus coverage)
    Seruch — Serug / Segub
    Elisa — Elishah / Elishua
    Sogar — Zuar / Geshan
    Apphin — Huppim / Appaim
    Marisa — Mesha / Mareshah conflated in one verse (1 Chr 2:42)
    Joakim — Jehoiakim / Jokim
    Amaria — Amariah (very frequent, priestly line) / Omri (1 Chr 7:8)
    Aminadab — Amminadab / Abinadab
    Aser — Asher (tribe/patriarch, very frequent) / Assir (1 Chr 6:7)
    Abiud — Abihu / Abijah
    Uri — unchanged elsewhere / Iri (1 Chr 7:7) / Hurai (1 Chr 11:32) — 3-way
    Esebon — Heshbon (place) / Ezbon (person, 1 Chr 7:7)
    Jazer — would-be Ezer / risk of colliding with the place Jazer
    Cainan — Kenan (Gen 5) / the LXX-only second Cainan (Gen 10/11, no MT/English counterpart at all)
    Jeul — Ishvi (Gen 46) / Jehu the Anathothite (1 Chr 12:3)
    Issaar — Jezer (Num 26) / Izhar (1 Chr 5/6, very frequent)
    Phallus — Pallu / "Pelonite" (gentilic root, 1 Chr 27:10)
    Jodae — Jedaiah (Ezra/Neh) / Jehoiada (1 Chr 11, 27, very frequent)
    Gaber — Gibbar (Ezra 2) / Gareb (1 Chr 11:40)
    Anan — Hanan (frequent) / Anani (1 Chr 3:24) / Hanani (1 Chr 25:25) — 3-way
    Asam — Ozem (1 Chr 2:15) / Hashem (1 Chr 11:34)
    Oziel — Uzziel (very frequent) / Azriel (1 Chr 27:19)
    Josaphat — Jehoshaphat (king) / Joshaphat the Mithnite (1 Chr 11:43)
    Jediel — Jahdiel (1 Chr 5:24) / Jediael (multiple other places)
    Josia — Josiah (king) / Joshaviah (1 Chr 11:46)
    Abai — Abdi (1 Chr 6:29) / Ibri (1 Chr 24:27)
    Ozia — Uzziah / Jaaziah / Azaziah / Uzzia — 4-way, very unstable word
    Eli — the priest Eli (1 Samuel) / Ilai the Ahohite (1 Chr 11:29) — excluded proactively given how famous "Eli" is
    Nachor — Nahor (Abraham's grandfather, in the original file) / Naharai the Beerothite (1 Chr 11:39)
    Berchia — risk of colliding with Berechiah (Barachia/Barachias already mapped) / actually Beracah (1 Chr 12:3)
    Samaias — Shemaiah (very frequent) / Ishmaiah (1 Chr 12:4)
    Achim — Ahiam (1 Chr 11:35) / Jachin (1 Chr 24:17)
    Eleazer — excluded on sight: one letter off from Eleazar (Aaron's son), too risky to keep separate
    Jonathan — excluded on sight: the famous Jonathan (David's friend) vs. Jehohanan (1 Chr 26:3), too risky to touch
    Jozabath — Jozabad (established, frequent) / Jehozabad (1 Chr 26:4)
    Jedia — Jedaiah (1 Chr 24:7) / Jehdeiah (1 Chr 24:20) — collides with itself in the same chapter
    Isaari — too close to the already-dangerous Issaar/Izhar cluster; excluded proactively
    Salomoth — too close to the crowded Salma/Shelomith/Shelomoth cluster; excluded proactively
    Josias — part of the unstable "Jos-" cluster (Josia, Josaphat); excluded proactively
    Semeia — too close to the dangerous Semei (Shimei/Shammai/Shemaiah) cluster; excluded proactively
    Asriel — ambiguous between the established Asriel (Manasseh's line) and a possible Azarel in 1 Chr 25:18; left out, uncertain rather than confirmed
    Samaoth — Shammoth (1 Chr 11:27) / Shamhuth (1 Chr 27:8)
    Samæas — part of the Samaias/Semei danger cluster; excluded proactively

Real textual/manuscript variants (not spelling issues — don't "fix" these)

    A second/extra "Cainan" in the LXX genealogy (Gen 10:24, 11:12-13) with no MT/English counterpart
    An LXX-only expansion of Ephraim's sons in Gen 46:20 (matches 1 Chr 7, not in the reference translation used)
    Gen 36:39 "Arad the son of Barad" vs. the standard text's repeated "Hadad"
    1 Chr 27:9 "Hoduias" vs. the standard text's "Ira" — real content mismatch, not resolved
