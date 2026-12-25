"""Generate six related handbook documents with planted cross-document facts.

Each document covers its own subject with its own vocabulary, as a real document
set would. Twenty-four planted "Heading: assertion" facts each appear in exactly
two documents, spread over different document pairs. Run with
``python -m benchmarks.multi_scenario.generate [--out DIR]``.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

SEED = 456
SECTIONS = 40

C, K, S, V, A = "CONTRADICTION", "CONSISTENT", "SCOPE_DIFFERENCE", "VERSION_DIFFERENCE", "AMBIGUOUS"

DOCS = {
    "operations-handbook.txt": {
        "title": "Operations Handbook",
        "subjects": ["the duty manager", "the building steward", "the opening team", "the closing team",
                     "the facilities lead", "the porter on shift", "the maintenance contractor",
                     "the reception supervisor"],
        "objects": ["the boiler log", "the key cabinet", "the alarm panel", "the delivery dock",
                    "the waste store", "the lighting schedule", "the plant room", "the lift inspection record",
                    "the heating controls", "the roof access hatch"],
        "places": ["the plant room", "the loading bay", "the east stairwell", "the service corridor",
                   "the basement store", "the main switch room"],
    },
    "safety-policy.txt": {
        "title": "Health and Safety Policy",
        "subjects": ["the safety officer", "each fire warden", "the first aider on duty",
                     "the risk assessor", "the evacuation lead", "the safety committee",
                     "the incident reviewer", "the hazard reporter"],
        "objects": ["the risk register", "the evacuation plan", "the incident form", "the hazard board",
                    "the assembly point sign", "the extinguisher record", "the chemical inventory",
                    "the near-miss log", "the defibrillator cabinet", "the emergency lighting test"],
        "places": ["the assembly point", "the fire exit route", "the first aid room",
                   "the chemical store", "the evacuation corridor", "the safety noticeboard"],
    },
    "membership-terms.txt": {
        "title": "Membership Terms",
        "subjects": ["a full member", "a concession member", "a junior member", "a family account holder",
                     "the membership office", "the accounts team", "a lapsed member", "a corporate member"],
        "objects": ["the direct debit mandate", "the membership card", "the renewal notice",
                    "the account statement", "the freeze request", "the refund claim",
                    "the transfer form", "the concession evidence", "the welcome pack", "the cancellation notice"],
        "places": ["the membership office", "the online account", "the accounts desk",
                   "the renewal portal", "the member lounge", "the postal address on file"],
    },
    "facilities-guide.txt": {
        "title": "Facilities Guide",
        "subjects": ["the pool attendant", "the gym instructor", "the studio coordinator",
                     "the equipment technician", "the lifeguard team", "the court supervisor",
                     "the spa attendant", "the climbing instructor"],
        "objects": ["the rowing machines", "the free weights rack", "the studio mats", "the spin bikes",
                    "the court nets", "the poolside hoist", "the steam room timer", "the climbing ropes",
                    "the lane ropes", "the treadmill belts"],
        "places": ["the main pool", "the fitness suite", "the dance studio", "the sports hall",
                   "the spa area", "the climbing hall"],
    },
    "staff-manual.txt": {
        "title": "Staff Manual",
        "subjects": ["a new starter", "a shift leader", "the rota planner", "a casual worker",
                     "the training coordinator", "a line manager", "the payroll clerk", "an apprentice"],
        "objects": ["the rota", "the timesheet", "the training record", "the uniform request",
                    "the holiday form", "the induction checklist", "the appraisal notes",
                    "the overtime claim", "the absence report", "the handover sheet"],
        "places": ["the staff room", "the training suite", "the payroll office", "the rota board",
                   "the locker corridor", "the manager's office"],
    },
    "visitor-faq.txt": {
        "title": "Visitor Questions and Answers",
        "subjects": ["a first-time visitor", "a parent with young children", "a tour group leader",
                     "a wheelchair user", "a visiting coach", "a guest of a member",
                     "a school party", "a weekend visitor"],
        "objects": ["the day ticket", "the visitor map", "the accessibility guide", "the cafe menu",
                    "the event calendar", "the lost item form", "the guest wristband",
                    "the parking voucher", "the feedback card", "the group booking form"],
        "places": ["the welcome desk", "the cafe", "the viewing gallery", "the family changing area",
                   "the front car park", "the garden terrace"],
    },
}

TEMPLATES = [
    "{Subject} reviews {object} in {place} {time}.",
    "{Subject} records any change to {object} {time}.",
    "Questions about {object} go to {subject} in {place}.",
    "{Subject} keeps {object} up to date and shares it {time}.",
    "If {object} is unclear, {subject} explains it in {place}.",
    "{Subject} checks {object} before anyone uses {place}.",
    "A copy of {object} is kept in {place} for {subject}.",
    "{Subject} signs {object} once the work in {place} is done.",
    "{Subject} reports problems with {object} {time}.",
    "Before using {place}, {subject} reads {object}.",
    "{Subject} discusses {object} at the meeting held {time}.",
    "Updates to {object} are announced in {place} {time}.",
    "{Subject} may ask for help with {object} in {place}.",
    "{Subject} returns {object} to {place} {time}.",
    "Feedback on {object} from {subject} is welcome {time}.",
    "{Subject} explains how {object} is used in {place}.",
]
TIMES = ["each morning", "at the end of the day", "every Monday", "during quiet hours",
         "at the weekly briefing", "after each session", "on the first day of the month",
         "before the evening shift", "when the season changes", "at each handover"]

O, SP, M, F, ST, VF = (
    "operations-handbook.txt", "safety-policy.txt", "membership-terms.txt",
    "facilities-guide.txt", "staff-manual.txt", "visitor-faq.txt",
)
PLANTED = [
    ("Pool capacity", F, SP, "The pool holds 45 swimmers.", "The pool holds 60 swimmers.", C),
    ("Locker rental fee", M, F, "Daily locker rental costs 3 dollars.", "Daily locker rental costs 5 dollars.", C),
    ("Fire drill frequency", SP, ST, "Fire drills take place every 3 months.", "Fire drills take place every 6 months.", C),
    ("Guest pass limit", M, VF, "Each member may bring 2 guests per visit.", "Each member may bring 4 guests per visit.", C),
    ("Kitchen opening time", O, VF, "The community kitchen opens at 07:30.", "The community kitchen opens at 09:00.", C),
    ("Library loan period", M, O, "Books may be borrowed for 14 days.", "Books may be borrowed for 21 days.", C),
    ("First aid kit checks", SP, O, "First aid kits are checked every week.", "First aid kits are checked every month.", C),
    ("Lost property retention", O, VF, "Lost property is kept for 30 days.", "Lost property is kept for 60 days.", C),
    ("Staff break length", ST, O, "A staff break lasts 20 minutes.", "A staff break lasts 30 minutes.", C),
    ("Sauna session length", F, VF, "A sauna session lasts 15 minutes.", "A sauna session lasts 25 minutes.", C),
    ("Annual closure date", O, M, "The center closes on 24 December 2025.", "The center closes on 2025-12-24.", K),
    ("Studio temperature", F, ST, "The yoga studio is kept at 20 degrees Celsius.", "The yoga studio is kept at 68 degrees Fahrenheit.", K),
    ("Climbing wall height", F, SP, "The climbing wall is 6 meters high.", "The climbing wall is 600 centimeters high.", K),
    ("Evening closing time", VF, ST, "The building closes at 22:00.", "The building closes at 10 pm.", K),
    ("Membership renewal date", M, ST, "Memberships renew on March 1.", "Memberships renew on 1 March.", K),
    ("Water tank volume", O, SP, "The rooftop water tank holds 2,000 liters.", "The rooftop water tank holds 2 cubic meters.", K),
    ("Parking permit price", M, VF, "Scope staff: parking permits cost 40 dollars.", "Scope visitors: parking permits cost 15 dollars.", S),
    ("Pool opening hours", F, VF, "Scope weekdays: the pool opens at 06:00.", "Scope weekends: the pool opens at 08:00.", S),
    ("Cleaning start time", O, ST, "Scope weekday: cleaning starts at 18:00.", "Scope weekend: cleaning starts at 20:00.", S),
    ("Entrance access time", SP, VF, "Version 1.0: access begins at 08:00.", "Version 2.0: access begins at 09:00.", V),
    ("Booking cutoff", F, M, "Version 3.0: bookings close on Friday.", "Version 4.0: bookings close on Monday.", V),
    ("Visitor sign-in method", SP, ST, "Version 1.0: visitors sign a paper register.", "Version 2.0: visitors sign in on a tablet.", V),
    ("Music room acoustics", F, VF, "The music room may sound echoey during rehearsals.",
     "The music room acoustics are described as lively, though the effect is unclear.", A),
    ("Garden shade", O, VF, "The garden may feel shaded in the afternoon.",
     "Shade in the garden is described as partial, though the extent is unclear.", A),
]


def _sentence(rng: random.Random, vocab: dict) -> str:
    subject = rng.choice(vocab["subjects"])
    text = rng.choice(TEMPLATES).format(
        Subject=subject[0].upper() + subject[1:], subject=subject,
        object=rng.choice(vocab["objects"]), place=rng.choice(vocab["places"]), time=rng.choice(TIMES),
    )
    return text


def generate(out: Path) -> None:
    rng = random.Random(SEED)
    out.mkdir(parents=True, exist_ok=True)
    placements: dict[str, dict[int, list[str]]] = {name: {} for name in DOCS}
    positions = {}
    for topic, left, right, left_text, right_text, _ in PLANTED:
        for doc, text in ((left, left_text), (right, right_text)):
            free = [s for s in range(2, SECTIONS) if s not in placements[doc]]
            section = rng.choice(free)
            placements[doc][section] = [f"{topic}: {text}"]
            positions.setdefault(topic, {})[doc] = section
    for name, vocab in DOCS.items():
        lines = [vocab["title"], ""]
        for section in range(1, SECTIONS + 1):
            lines.append(f"Section {section:02d}")
            for _ in range(4):
                lines.append(" ".join(_sentence(rng, vocab) for _ in range(rng.randint(4, 6))))
            lines.extend(placements[name].get(section, []))
            lines.append("")
        (out / name).write_text("\n".join(lines), encoding="utf-8")
    truth = [{"left": left, "right": right, "topic": topic, "label": label}
             for topic, left, right, _, _, label in PLANTED]
    (out / "truth.json").write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    (out / "positions.json").write_text(json.dumps(positions, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("datasets/multi"))
    generate(parser.parse_args().out)


if __name__ == "__main__":
    main()
