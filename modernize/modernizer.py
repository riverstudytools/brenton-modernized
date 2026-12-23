import os
import re
import json
import argparse
from typing import List, Dict, Any, Tuple

class USFMModernizer:
    def __init__(self, dict_dir: str = "dictionaries"):
        self.dict_dir = dict_dir
        self.protected_words = set()
        self.exact_replacements = {}
        self.context_rules = []
        self.e_verbs = set()
        self.load_dictionaries()

    def load_dictionaries(self):
        # 1. Load protected words
        protected_path = os.path.join(self.dict_dir, "protected_words.json")
        if os.path.exists(protected_path):
            with open(protected_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for category in data.values():
                    for word in category:
                        self.protected_words.add(word.lower())

        # 2. Load exact replacements
        exact_path = os.path.join(self.dict_dir, "exact_replacements.json")
        if os.path.exists(exact_path):
            with open(exact_path, "r", encoding="utf-8") as f:
                self.exact_replacements = json.load(f)

        # 3. Load context rules
        context_path = os.path.join(self.dict_dir, "context_rules.json")
        if os.path.exists(context_path):
            with open(context_path, "r", encoding="utf-8") as f:
                self.context_rules = json.load(f)

        # 4. Load e-verbs
        e_verbs_path = os.path.join(self.dict_dir, "e_verbs.json")
        if os.path.exists(e_verbs_path):
            with open(e_verbs_path, "r", encoding="utf-8") as f:
                self.e_verbs = set(word.lower() for word in json.load(f))

    def is_protected(self, token: str) -> bool:
        clean_token = re.sub(r'[^a-zA-Z]', '', token)
        return clean_token.lower() in self.protected_words

    def _apply_case_matching(self, replaced_segment: str, matched_str: str) -> str:
        """For a fixed-literal replacement (no backreferences), match the
        case of what it's replacing - the same convention Step 1 (exact
        replacements) already uses. This lets a single case-insensitive
        rule stand in for what used to require hand-authored upper/lower
        rule pairs, without changing behavior for rules whose replacement
        is already correctly cased for the case they specifically match."""
        if not replaced_segment:
            return replaced_segment
        if matched_str.isupper():
            return replaced_segment.upper()
        if matched_str and matched_str[0].isupper():
            return replaced_segment[0].upper() + replaced_segment[1:]
        return replaced_segment

    def _fix_reorder_case(self, replaced_segment: str, matched_str: str) -> str:
        """For rules whose replacement relocates captured (backreferenced)
        words rather than introducing new ones - e.g. 'said he' -> 'he
        said' - a word that was sentence-initial in the source may no
        longer be first after reordering, and vice versa. Lowercase every
        word's leading letter (leaving ALL-CAPS words alone), then
        re-apply the original match's leading capitalization to the very
        first character of the result."""
        if not replaced_segment:
            return replaced_segment

        def decap(word: str) -> str:
            if not word or word.isupper():
                return word
            return word[0].lower() + word[1:]

        words = replaced_segment.split(' ')
        result = ' '.join(decap(w) for w in words)
        if matched_str and matched_str[0].isupper() and result:
            result = result[0].upper() + result[1:]
        return result

    def process_text_segment(self, text: str, verse_ref: str, filename: str) -> Tuple[str, List[Dict[str, Any]]]:
        logs = []
        modified_text = text

        # Step 1: Exact Replacements (Overrides & Irregular Forms)
        for orig, replacement in self.exact_replacements.items():
            pattern = re.compile(rf'\b{re.escape(orig)}\b', re.IGNORECASE)
            matches = list(pattern.finditer(modified_text))
            for m in reversed(matches):
                matched_str = m.group(0)
                if self.is_protected(matched_str):
                    logs.append({
                        "file": filename,
                        "verse": verse_ref,
                        "original_segment": text,
                        "match": matched_str,
                        "proposed_change": "No change",
                        "risk_level": "BLOCKED",
                        "flag_reason": "Word matched protection dictionary"
                    })
                    continue

                final_rep = replacement
                if matched_str.isupper():
                    final_rep = replacement.upper()
                elif matched_str[0].isupper():
                    final_rep = replacement.capitalize()

                start, end = m.span()
                modified_text = modified_text[:start] + final_rep + modified_text[end:]
                logs.append({
                    "file": filename,
                    "verse": verse_ref,
                    "original_segment": text,
                    "match": matched_str,
                    "proposed_change": final_rep,
                    "risk_level": "LOW",
                    "flag_reason": "Exact dictionary replacement"
                })

        # Step 2: Silent 'e' Verb Suffix Engine (-est / -eth)
        e_verb_matches = list(re.finditer(r'\b([a-zA-Z]+)(est|eth)\b', modified_text))
        for m in reversed(e_verb_matches):
            full_word = m.group(0)
            stem = m.group(1)
            suffix = m.group(2)
            candidate_root = stem.lower() + 'e'

            if candidate_root in self.e_verbs and not self.is_protected(full_word):
                if suffix == 'est':
                    replacement = candidate_root
                elif suffix == 'eth':
                    replacement = candidate_root + 's'

                if full_word.isupper():
                    replacement = replacement.upper()
                elif full_word[0].isupper():
                    replacement = replacement.capitalize()

                start, end = m.span()
                modified_text = modified_text[:start] + replacement + modified_text[end:]
                logs.append({
                    "file": filename,
                    "verse": verse_ref,
                    "original_segment": text,
                    "match": full_word,
                    "proposed_change": replacement,
                    "risk_level": "LOW",
                    "flag_reason": f"e-verb engine match (Root: '{candidate_root}')"
                })

        # Step 3: Context Rules (Regex Patterns & Dynamic Phrases)
        for rule in self.context_rules:
            flags = re.IGNORECASE if rule.get("case_insensitive") else 0
            pattern = re.compile(rule["pattern"], flags)
            matches = list(pattern.finditer(modified_text))
            for m in reversed(matches):
                matched_str = m.group(0)
                words = re.findall(r'\b[a-zA-Z]+\b', matched_str)
                if any(self.is_protected(w) for w in words):
                    logs.append({
                        "file": filename,
                        "verse": verse_ref,
                        "original_segment": text,
                        "match": matched_str,
                        "proposed_change": "No change",
                        "risk_level": "BLOCKED",
                        "flag_reason": f"Protected word found in rule '{rule['id']}'"
                    })
                    continue

                try:
                    replaced_segment = m.expand(rule["replacement"])
                except Exception:
                    replaced_segment = rule["replacement"]

                if rule.get("reorder_case_fix"):
                    replaced_segment = self._fix_reorder_case(replaced_segment, matched_str)
                elif not re.search(r'\\\d', rule["replacement"]):
                    # Fixed-literal replacement (no backreferences): match
                    # case the way Step 1 does, so a single case-insensitive
                    # rule works for both 'quit' and 'Quit' without needing
                    # a hand-duplicated capitalized rule.
                    replaced_segment = self._apply_case_matching(replaced_segment, matched_str)

                start, end = m.span()
                modified_text = modified_text[:start] + replaced_segment + modified_text[end:]
                logs.append({
                    "file": filename,
                    "verse": verse_ref,
                    "original_segment": text,
                    "match": matched_str,
                    "proposed_change": replaced_segment,
                    "risk_level": rule.get("risk_level", "MEDIUM"),
                    "flag_reason": rule.get("description", f"Matched rule {rule['id']}")
                })

        return modified_text, logs

    def process_usfm_file(self, file_path: str, output_path: str, dry_run: bool = False) -> List[Dict[str, Any]]:
        filename = os.path.basename(file_path)
        with open(file_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        new_lines = []
        all_logs = []
        current_verse = "Header/Structure"

        for line in lines:
            v_match = re.match(r'^\\v\s+(\d+[\w\-]*)', line)
            if v_match:
                current_verse = f"Verse {v_match.group(1)}"

            # USFM line parsing: separate backslash tags from verse text
            parts = re.split(r'(\\[a-zA-Z0-9\+\-\*]+)', line)
            processed_line_parts = []

            for part in parts:
                if part.startswith("\\") or not part.strip():
                    processed_line_parts.append(part)
                else:
                    mod_text, logs = self.process_text_segment(part, current_verse, filename)
                    processed_line_parts.append(mod_text)
                    all_logs.extend(logs)

            new_lines.append("".join(processed_line_parts))

        if not dry_run:
            with open(output_path, "w", encoding="utf-8") as f:
                f.writelines(new_lines)

        return all_logs

def main():
    parser = argparse.ArgumentParser(description="Modernize Brenton Septuagint USFM files safely.")
    parser.add_argument("--input", default="input_usfm", help="Directory containing raw USFM files.")
    parser.add_argument("--output", default="output_usfm", help="Directory for modernized USFM files.")
    parser.add_argument("--dictionaries", default="dictionaries", help="Directory containing JSON config files.")
    parser.add_argument("--log", default="logs/audit_log.json", help="Path for JSON audit log output.")
    parser.add_argument("--dry-run", action="store_true", help="Run analysis and logging without writing output files.")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1,
                        help="Files to process in parallel (default: number of CPUs).")

    args = parser.parse_args()

    modernizer = USFMModernizer(dict_dir=args.dictionaries)
    os.makedirs(args.output, exist_ok=True)
    os.makedirs(os.path.dirname(args.log), exist_ok=True)

    all_logs = []
    usfm_files = [f for f in os.listdir(args.input) if f.endswith(".usfm") or f.endswith(".txt")]

    if not usfm_files:
        print(f"No USFM files found in '{args.input}'. Please place raw files there.")
        return

    print(f"Processing {len(usfm_files)} file(s)... Mode: {'DRY RUN' if args.dry_run else 'WRITE'}")

    tasks = [(args.dictionaries, os.path.join(args.input, f), os.path.join(args.output, f), args.dry_run)
             for f in usfm_files]
    if args.jobs > 1 and len(tasks) > 1:
        from multiprocessing import Pool
        with Pool(min(args.jobs, len(tasks))) as pool:
            results = pool.imap(_process_file, tasks)   # keeps file order, so the log is the same either way
            for file_name, logs in zip(usfm_files, results):
                all_logs.extend(logs)
                print(f"  Processed: {file_name} ({len(logs)} modifications/flags logged)")
    else:
        for file_name, task in zip(usfm_files, tasks):
            logs = modernizer.process_usfm_file(*task[1:])
            all_logs.extend(logs)
            print(f"  Processed: {file_name} ({len(logs)} modifications/flags logged)")

    with open(args.log, "w", encoding="utf-8") as f:
        json.dump(all_logs, f, indent=2)

    # Everything above is already applied to the output files (or, for
    # BLOCKED items, deliberately left untouched) - this block doesn't
    # change that. It just writes a smaller side file so HIGH-risk and
    # BLOCKED items are easy to spot-check without combing the full log.
    risk_counts: Dict[str, int] = {}
    for entry in all_logs:
        risk_counts[entry["risk_level"]] = risk_counts.get(entry["risk_level"], 0) + 1

    flagged = [e for e in all_logs if e["risk_level"] in ("HIGH", "BLOCKED")]
    flagged_path = os.path.join(os.path.dirname(args.log), "flagged_for_review.json")
    with open(flagged_path, "w", encoding="utf-8") as f:
        json.dump(flagged, f, indent=2)

    print(f"\nProcessing complete. Total items logged: {len(all_logs)}")
    print("Breakdown by risk level:")
    for level in ("LOW", "MEDIUM", "HIGH", "BLOCKED"):
        if level in risk_counts:
            print(f"  {level}: {risk_counts[level]}")
    print(f"Audit log saved to: {args.log}")
    if flagged:
        print(f"{len(flagged)} HIGH-risk/BLOCKED item(s) - see {flagged_path} for a quick-scan "
              f"shortlist (HIGH-risk items were still applied normally; this is just for review).")

_WORKER = None

def _process_file(task):
    """Pool worker: one USFMModernizer per process, built on first use."""
    global _WORKER
    dict_dir, in_file, out_file, dry_run = task
    if _WORKER is None:
        _WORKER = USFMModernizer(dict_dir=dict_dir)
    return _WORKER.process_usfm_file(in_file, out_file, dry_run=dry_run)

if __name__ == "__main__":
    main()