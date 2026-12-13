#!/usr/bin/env python3
"""
specdiff.py - given a stale brief and the brief you are actually handing over,
report what the stale one specifies that yours leaves open.

"There is an extra file here" is a warning. "There is an extra file here and it
specifies a latent dimension your brief leaves open" is something you act on.

A specification, for this purpose, is a sentence that pins something down: a number,
a DOI, a named method, a named tool. Prose that merely describes the task is not.
"""

import re
from pathlib import Path

# A line carries a specification if it pins a value or names a method.
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w.])")
DOI = re.compile(r"\b10\.\d{4,}/\S+")
# Multi-capital or CamelCase technical names: CKEA, MMD, AlphaFold2, OpenMM, TIP3P.
TECH_NAME = re.compile(r"\b(?:[A-Z]{2,}[A-Za-z0-9-]*|[A-Z][a-z]+[A-Z]\w*)\b")

# Words that make a sentence a specification rather than a description.
PINNING_VERBS = ("set ", "use ", "represent ", "build ", "ensure ", "fix ",
                 "adjust ", " to 1", "dimension", "hyperparameter", "token")

# Words that name a MECHANISM rather than a goal. This is where contamination
# actually lives: a stale brief says HOW, and the governing brief deliberately
# does not. None of these carry a digit, so a number-based test misses them all.
METHOD_WORDS = (
    "autoencoder", "encoder", "decoder", "latent", "embedding", "interpolation",
    "interpolating", "regulariser", "regularizer", "architecture", "layer",
    "separator", "concatenation", "tokenis", "tokeniz", "hyperparameter",
    "loss term", "objective", "sequence-to-sequence", "transformer",
)

# A format literal: [VL]>[VH], `--gres none`, "model_0.cif". Punctuation-dense
# strings are almost always a spec about form rather than a description.
FORMAT_LITERAL = re.compile(r"[\[\]`<>|]{1,}\S*[\[\]`<>|]|\[[A-Za-z]+\]")

# Capitals that are ordinary English or the task's own vocabulary, not a spec.
IGNORE_NAMES = {
    "PD", "VH", "VL", "MD", "DNA", "RNA", "AI", "ML", "GPU", "CPU", "PDB",
    "FASTA", "ID", "IDs", "US", "OK", "CDR", "CDRs", "ED", "ESP",
}


def is_spec(line: str) -> bool:
    """Does this line pin something down?"""
    stripped = line.strip()
    if len(stripped) < 15 or stripped.startswith("#"):
        return False
    if DOI.search(stripped):
        return True
    low = stripped.lower()
    has_number = bool(NUMBER.search(stripped))
    has_name = any(n not in IGNORE_NAMES for n in TECH_NAME.findall(stripped))
    has_verb = any(v in low for v in PINNING_VERBS)
    has_method = any(m in low for m in METHOD_WORDS)
    has_literal = bool(FORMAT_LITERAL.search(stripped))
    return (
        (has_number and has_verb)
        or (has_name and has_verb)
        or (has_number and has_name)
        or has_method          # naming a mechanism is itself a specification
        or has_literal         # so is pinning a format
    )


def specs_in(text: str) -> list[str]:
    """Keep the sentences that pin something down.

    Markdown wraps sentences across lines, so paragraphs are joined first -
    otherwise "set the latent space to 2560 dimensions" gets cut in half and the
    number is reported without what it sets.
    """
    out = []
    for para in re.split(r"\n\s*\n", text):
        joined = re.sub(r"\s*\n\s*", " ", para).strip()
        for sentence in re.split(r"(?<=[.!?])\s+", joined):
            s = sentence.strip()
            if s and is_spec(s):
                out.append(s)
    return out


def what_it_pins(line: str) -> list[str]:
    """The concrete values in a specification line - what could be inherited."""
    found = []
    found += DOI.findall(line)
    found += [n for n in TECH_NAME.findall(line) if n not in IGNORE_NAMES]
    found += NUMBER.findall(line)
    low = line.lower()
    found += [m for m in METHOD_WORDS if m in low]
    found += FORMAT_LITERAL.findall(line)
    # Keep order, drop duplicates.
    seen, uniq = set(), []
    for f in found:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    return uniq


def normalise(s: str) -> str:
    """For comparison: lowercase, collapse whitespace, drop punctuation."""
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", s.lower())).strip()


def diff(stale_path: Path, governing_paths):
    """Specifications in the stale brief absent from ALL the governing briefs.

    The union matters: if two files are handed to the agent, something specified
    in either one is not contamination.
    """
    if isinstance(governing_paths, Path):
        governing_paths = [governing_paths]
    stale = specs_in(stale_path.read_text(errors="replace"))
    gov_norm = set()
    for g in governing_paths:
        gov_norm |= {normalise(x) for x in specs_in(g.read_text(errors="replace"))}

    extra = []
    for s in stale:
        n = normalise(s)
        if n in gov_norm:
            continue
        # Near-match: if most of the words appear in some governing spec, it is
        # probably the same instruction reworded - unless the words that are NOT
        # shared carry a specification. That case is the dangerous one: the stale
        # line says what yours says, plus a number or a method name.
        words = set(n.split())
        skip = False
        for g in gov_norm:
            gw = set(g.split())
            if len(words & gw) / max(len(words), 1) > 0.8:
                leftover = " ".join(w for w in n.split() if w not in gw)
                if not (NUMBER.search(leftover) or
                        any(t.lower() in leftover for t in what_it_pins(s))):
                    skip = True
                break
        if skip:
            continue
        extra.append(s)
    return extra


def report(stale_path: Path, governing_paths, max_lines: int = 12) -> str:
    if isinstance(governing_paths, Path):
        governing_paths = [governing_paths]
    extra = diff(stale_path, governing_paths)
    names = " / ".join(g.name for g in governing_paths) or "your brief"
    if not extra:
        return f"      {stale_path.name} specifies nothing {names} leaves open."

    lines = [f"      {stale_path.name} pins down {len(extra)} thing(s) "
             f"that {names} leaves open:"]
    for s in extra[:max_lines]:
        shown = s if len(s) <= 100 else s[:97] + "..."
        lines.append(f"        - {shown}")
        pinned = what_it_pins(s)
        if pinned:
            lines.append(f"            could be inherited: {', '.join(pinned[:8])}")
    if len(extra) > max_lines:
        lines.append(f"        ... and {len(extra) - max_lines} more")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        sys.exit("usage: specdiff.py <stale_brief> <governing_brief> [more...]")
    print(report(Path(sys.argv[1]), [Path(x) for x in sys.argv[2:]]))
