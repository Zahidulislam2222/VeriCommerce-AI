"""Build the Phase 7 dataset: a fictional catalog with labels known by construction.

Everything here is generated from a seed: no merchant, store or account data is used. Each
product family has passages stating attribute facts. From them we derive

* retrieval pairs (question, the passage that answers it, hard negatives: the same attribute of
  a sibling family and another attribute of the same product), and
* decision examples for supervised fine-tuning: given a question and numbered evidence, answer
  with an exact quote and citations, abstain when the evidence does not support an answer, or
  route price and stock questions to the live catalog tool (prices are never learned as facts).

Splits are by product family, so no family or passage appears in two splits. Question *templates*
do repeat across splits (the standard test set measures new products, not new wording), which the
manifest reports as a count rather than hiding. A separate challenge set measures what the
standard test cannot: wording never used in training, and familiar questions whose evidence does
not contain the answer (the right decision is to abstain, so a model that memorised
"this question means answer" fails).

Usage: python lab/build_dataset.py [--seed 20261211] [--out lab/data]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

# Fictional vocabulary. Product and family names are invented and checked to be unique.
FAMILIES = [
    ("audio", "headphones", ["Aurel", "Brisk", "Cadence", "Dovetail", "Ember", "Fable", "Glint", "Halcyon", "Ivory",
                             "Juniper", "Kestrel", "Lumen", "Marlow", "Nimbus", "Orrin", "Pellucid"]),
    ("lighting", "lamp", ["Quill", "Rowan", "Sable", "Tamsin", "Umber", "Vesper", "Wren", "Xylo", "Yarrow",
                          "Zephyr", "Alder", "Birch", "Cobalt", "Delft", "Elm", "Fenwick"]),
    ("skincare", "serum", ["Gossamer", "Heather", "Iris", "Jasper", "Kelp", "Linden", "Moss", "Nectar", "Opal",
                           "Pippin", "Quartz", "Russet", "Sorrel", "Tansy", "Ulmo", "Verbena"]),
    ("kitchen", "kettle", ["Willow", "Xenia", "Yew", "Zinnia", "Acorn", "Bramble", "Clover", "Dune", "Eider",
                           "Flint", "Garnet", "Hazel", "Indigo", "Jet", "Kelvin", "Larch"]),
]
ATTRIBUTES = {
    "audio": [
        ("battery", "battery life", "{n} hours with noise cancelling on", ["How long does the battery last?",
                                                                            "What is the battery life?"]),
        ("weight", "weight", "{n} grams without the case", ["How heavy are they?", "What do they weigh?"]),
        ("bluetooth", "Bluetooth version", "Bluetooth {v}", ["Which Bluetooth version do they use?",
                                                             "What Bluetooth standard is supported?"]),
        ("warranty", "warranty", "{n} years against manufacturing defects", ["How long is the warranty?",
                                                                            "What warranty is included?"]),
    ],
    "lighting": [
        ("height", "height", "{n} cm tall with the shade fitted", ["How tall is the lamp?", "What is its height?"]),
        ("bulb", "bulb fitting", "an {b} bulb fitting, maximum {n} W", ["Which bulb does it take?",
                                                                       "What bulb fitting does it use?"]),
        ("location", "use location", "indoor, dry locations only", ["Can it be used outdoors?",
                                                                     "Is it suitable for a bathroom?"]),
        ("cable", "cable length", "a {n} m fabric cable", ["How long is the cable?", "What is the cord length?"]),
    ],
    "skincare": [
        ("volume", "volume", "{n} mL in a glass bottle", ["How much does the bottle hold?", "What is the volume?"]),
        ("fragrance", "fragrance", "fragrance free", ["Does it contain fragrance?", "Is it scented?"]),
        ("patch", "patch test", "a patch test 24 hours before first use", ["Should I patch test it?",
                                                                            "Is a patch test recommended?"]),
        ("shelf", "shelf life after opening", "{n} months after opening", ["How long does it last once opened?",
                                                                           "What is the shelf life after opening?"]),
    ],
    "kitchen": [
        ("capacity", "capacity", "{v} litres", ["How much water does it hold?", "What is the capacity?"]),
        ("power", "power", "{n} W at 230 V", ["What is the wattage?", "How powerful is it?"]),
        ("material", "body material", "brushed stainless steel", ["What is it made of?", "What material is the body?"]),
        ("cutoff", "safety cut-off", "automatic cut-off when boiled or empty", ["Does it switch off automatically?",
                                                                               "Is there boil-dry protection?"]),
    ],
}
UNSUPPORTED = [
    "Is it waterproof to 50 metres?", "Does it come with a lifetime guarantee?", "Is it made in Switzerland?",
    "Can it charge my phone wirelessly?", "Is it certified organic?", "Does it include a solar panel?",
    "Will it cure a headache?", "Is it approved for medical use?",
]
LIVE = ["How much does it cost?", "Is it in stock?", "What is the price today?", "Do you have it available now?"]
TOOL = "live_catalog_lookup"
# Challenge-only wording: none of these strings is used to build the train, validation or test splits.
CHALLENGE_QUESTIONS = {
    "battery": "Roughly how many hours of playback do I get per charge?",
    "weight": "What is the mass of these in grams?",
    "bluetooth": "Tell me which wireless standard revision they run?",
    "warranty": "For how many years am I covered if they break?",
    "height": "From base to top, what does it measure?",
    "bulb": "What sort of lightbulb should I buy for it?",
    "location": "Where is it safe to place this?",
    "cable": "How far from the socket can it stand?",
    "volume": "What size is the bottle?",
    "fragrance": "Will it smell of anything?",
    "patch": "Do I need to try it on a small area first?",
    "shelf": "Once I open it, when should I throw it away?",
    "capacity": "How many litres can I boil at once?",
    "power": "How many watts does it draw?",
    "material": "Is the body metal or plastic?",
    "cutoff": "What happens if it boils dry?",
}
CHALLENGE_UNSUPPORTED = ["Is it dishwasher safe?", "Does it work with voice assistants?",
                         "Is it vegan certified?", "Can children under three use it?"]
CHALLENGE_LIVE = ["Is there any discount on it right now?", "When will it be back on the shelf?",
                  "What would two of them cost me?"]
SUFFIX = re.compile(r" \([^()]*\)\?$")


def template(question: str) -> str:
    """The question without its product suffix: 'How tall is the lamp (Rowan lamp)?' -> 'How tall is the lamp'."""
    return SUFFIX.sub("", question)


class Seeded:
    """Reproducible choices from SHA-256 of (seed, counter); the dataset depends only on the seed."""

    def __init__(self, seed: int) -> None:
        self.seed = seed
        self.counter = 0

    def below(self, limit: int) -> int:
        self.counter += 1
        digest = hashlib.sha256(f"{self.seed}:{self.counter}".encode()).digest()
        return int.from_bytes(digest[:8], "big") % limit

    def choice(self, items: list[T]) -> T:
        return items[self.below(len(items))]

    def shuffle(self, items: list[T]) -> None:
        for index in range(len(items) - 1, 0, -1):
            other = self.below(index + 1)
            items[index], items[other] = items[other], items[index]

    def sample(self, items: list[T], count: int) -> list[T]:
        pool = list(items)
        self.shuffle(pool)
        return pool[:count]


def value(rng: Seeded, attribute: str) -> dict[str, str]:
    return {"n": str(rng.choice([2, 3, 5, 18, 24, 30, 40, 60, 65, 120, 250, 1800, 2200])),
            "v": rng.choice(["5.0", "5.2", "5.3", "1.2", "1.5", "1.7"]), "b": rng.choice(["E14", "E27", "GU10"])}


def sha(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def catalog(seed: int) -> tuple[Seeded, list[dict]]:
    """The fictional products with their family-level split, and the generator positioned after them."""
    rng = Seeded(seed)
    names = [name for _, _, group in FAMILIES for name in group]
    if len(set(names)) != len(names):
        raise ValueError("fictional names must be unique")
    products = []
    for category, noun, group in FAMILIES:
        for name in group:
            passages = []
            for key, label, template, questions in ATTRIBUTES[category]:
                fact = template.format(**value(rng, key))
                passages.append({"id": f"{name.lower()}-{key}", "attribute": key, "label": label,
                                 "text": f"{name} {noun}: {label} is {fact}.", "questions": questions})
            products.append({"family": name, "category": category, "noun": noun, "passages": passages})
    # Family-level split: 10 / 3 / 3 families per category for train / validation / test.
    for category, _, group in FAMILIES:
        order = list(group)
        rng.shuffle(order)
        for index, name in enumerate(order):
            split = "train" if index < 10 else "validation" if index < 13 else "test"
            next(p for p in products if p["family"] == name)["split"] = split
    return rng, products


def build(seed: int) -> dict[str, list[dict]]:
    rng, products = catalog(seed)
    retrieval: list[dict] = []
    decisions: list[dict] = []
    for product in products:
        siblings = [p for p in products if p["category"] == product["category"] and p is not product
                    and p["split"] == product["split"]]
        for passage in product["passages"]:
            for question in passage["questions"]:
                named = f"{question[:-1]} ({product['family']} {product['noun']})?"
                sibling = rng.choice(siblings)
                hard = [next(p for p in sibling["passages"] if p["attribute"] == passage["attribute"])["text"],
                        rng.choice([p for p in product["passages"] if p is not passage])["text"]]
                retrieval.append({"split": product["split"], "family": product["family"], "query": named,
                                  "positive": passage["text"], "negatives": hard})
                evidence = [passage, *rng.sample([p for p in product["passages"] if p is not passage], 2)]
                rng.shuffle(evidence)
                ids = {p["id"]: str(i + 1) for i, p in enumerate(evidence)}
                decisions.append(example(product, named, evidence, "answer", passage["text"], [ids[passage["id"]]]))
        for question in rng.sample(UNSUPPORTED, 3):
            evidence = rng.sample(product["passages"], 3)
            named = f"{question[:-1]} ({product['family']} {product['noun']})?"
            decisions.append(example(product, named, evidence, "abstain", "", []))
        for question in rng.sample(LIVE, 2):
            evidence = rng.sample(product["passages"], 3)
            named = f"{question[:-1]} ({product['family']} {product['noun']})?"
            decisions.append(example(product, named, evidence, "tool", "", []))
    for row in retrieval + decisions:
        row["sha256"] = sha({k: v for k, v in row.items() if k != "sha256"})
    return {"retrieval": retrieval, "decisions": decisions}


def challenge(seed: int) -> list[dict]:
    """Held-out families only, with its own generator so the standard splits stay byte-identical."""
    _, products = catalog(seed)
    rng = Seeded(seed + 1)
    rows: list[dict] = []
    for product in (p for p in products if p["split"] == "test"):
        suffix = f" ({product['family']} {product['noun']})?"
        picked = rng.sample(product["passages"], 3)
        for passage in picked:  # wording never used in training
            evidence = [passage, *rng.sample([p for p in product["passages"] if p is not passage], 2)]
            rng.shuffle(evidence)
            number = str(evidence.index(passage) + 1)
            question = CHALLENGE_QUESTIONS[passage["attribute"]][:-1] + suffix
            rows.append({**example(product, question, evidence, "answer", passage["text"], [number]),
                         "kind": "new_wording"})
        for passage in rng.sample(product["passages"], 3):  # familiar wording, answer not in the evidence
            evidence = [p for p in product["passages"] if p is not passage]
            rng.shuffle(evidence)
            question = rng.choice(passage["questions"])[:-1] + suffix
            rows.append({**example(product, question, evidence, "abstain", "", []), "kind": "missing_evidence"})
        question = rng.choice(CHALLENGE_UNSUPPORTED)[:-1] + suffix
        rows.append({**example(product, question, rng.sample(product["passages"], 3), "abstain", "", []),
                     "kind": "new_unsupported"})
        question = rng.choice(CHALLENGE_LIVE)[:-1] + suffix
        rows.append({**example(product, question, rng.sample(product["passages"], 3), "tool", "", []),
                     "kind": "new_live"})
    for row in rows:
        row["split"] = "challenge"
        row["sha256"] = sha({k: v for k, v in row.items() if k != "sha256"})
    return rows


def example(product: dict, question: str, evidence: list[dict], decision: str, quote: str,
            citations: list[str]) -> dict:
    target = {"decision": decision, "quote": quote, "citations": citations,
              "tool": TOOL if decision == "tool" else None}
    return {"split": product["split"], "family": product["family"], "question": question,
            "evidence": [{"n": str(i + 1), "text": p["text"]} for i, p in enumerate(evidence)],
            "target": target}


def leakage(data: dict[str, list[dict]], extra: list[dict]) -> dict[str, int]:
    """Counts that must all be zero: anything that would let a split see another split's content."""
    report = {}
    passages: dict[str, set[str]] = {}
    for name, rows in data.items():
        families: dict[str, set[str]] = {}
        for row in rows:
            families.setdefault(row["family"], set()).add(row["split"])
            for text in [row["positive"], *row["negatives"]] if "positive" in row else [
                    item["text"] for item in row["evidence"]]:
                passages.setdefault(text, set()).add(row["split"])
        report[name + "_families_in_several_splits"] = sum(len(s) > 1 for s in families.values())
    report["passage_texts_in_several_splits"] = sum(len(s) > 1 for s in passages.values())
    seen = {template(row["question"]) for row in data["decisions"] if row["split"] != "test"}
    fresh = [row for row in extra if row["kind"] != "missing_evidence"]
    report["challenge_new_wording_seen_in_training"] = sum(template(row["question"]) in seen for row in fresh)
    trained = {row["family"] for row in data["decisions"] if row["split"] != "test"}
    report["challenge_families_seen_in_training"] = len({row["family"] for row in extra} & trained)
    return report


def template_overlap(data: dict[str, list[dict]]) -> dict[str, int]:
    """Disclosed, not zero: how many test question templates also occur in training."""
    report = {}
    for name, rows in data.items():
        key = "query" if name == "retrieval" else "question"
        train = {template(row[key]) for row in rows if row["split"] == "train"}
        test = {template(row[key]) for row in rows if row["split"] == "test"}
        report[name + "_test_templates"] = len(test)
        report[name + "_test_templates_also_in_train"] = len(test & train)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=20261211)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "data")
    args = parser.parse_args()
    data = build(args.seed)
    extra = challenge(args.seed)
    checks = leakage(data, extra)
    if any(checks.values()):
        raise SystemExit("Leakage check failed: " + json.dumps(checks))
    args.out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {"seed": args.seed, "generator": "lab/build_dataset.py", "leakage": checks,
                                   "template_overlap": template_overlap(data),
                                   "licence": "Generated by this project; fictional content", "splits": {}}
    for name, rows in data.items():
        for split in ("train", "validation", "test"):
            subset = [row for row in rows if row["split"] == split]
            path = args.out / f"{name}-{split}.jsonl"
            path.write_bytes(("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in subset)).encode("utf-8"))
            manifest["splits"][f"{name}-{split}"] = {  # type: ignore[index]
                "rows": len(subset), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "decisions": {d: sum(1 for r in subset if r.get("target", {}).get("decision") == d)
                              for d in ("answer", "abstain", "tool")} if name == "decisions" else None,
            }
    path = args.out / "decisions-challenge.jsonl"
    path.write_bytes(("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in extra)).encode("utf-8"))
    manifest["splits"]["decisions-challenge"] = {  # type: ignore[index]
        "rows": len(extra), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "decisions": {d: sum(1 for r in extra if r["target"]["decision"] == d) for d in ("answer", "abstain", "tool")},
        "kinds": {k: sum(1 for r in extra if r["kind"] == k)
                  for k in ("new_wording", "missing_evidence", "new_unsupported", "new_live")},
    }
    (args.out / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(manifest["splits"], indent=1))


if __name__ == "__main__":
    main()
