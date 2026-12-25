"""Generate a deterministic long handbook comparison fixture."""

import argparse
import json
import random
from pathlib import Path

SEED = 456

# Each case is deliberately specific and has the same assertion shape as the
# campus fixtures: plain facts, equivalent formats, scopes, versions, or ambiguity.
PLACES = ["the east lobby", "Cedar Room", "the ceramics studio", "Maple Court", "the service corridor", "the pool gallery", "the loading apron", "the music room", "the west stair", "the garden shed", "the reception desk", "the upper terrace"]
ROLES = ["the duty manager", "a facilities technician", "the evening coordinator", "the reception team", "a program leader", "the opening attendant", "the building steward", "the volunteer lead"]
TIMES = ["before 07:30", "at the midday handover", "after the last class", "on the first Monday of each month", "during the 16:00 round", "before doors open", "at closing time", "every other Thursday"]
TASKS = ["checks the sign-in folder", "updates the room use board", "clears the accessible route", "records the meter reading", "returns the shared trolley", "reviews the incident notebook", "sets out the portable barriers", "confirms the delivery shelf is clear"]
SENTENCE_TEMPLATES = [
    "{role} {task} at {time} in {place}.",
    "Staff should {task} in {place} before {time}.",
    "A short note about {place} is added to the handover book at {time}.",
    "During routine rounds, {role} checks that {place} is ready for its next booking.",
    "The usual sequence is to inspect {place}, speak with {role}, and record any follow-up.",
    "If a visitor needs help in {place}, {role} can explain the available route.",
    "The opening team walks through {place} and reports anything that needs attention.",
    "At the end of a session, users return loose equipment to the marked shelf in {place}.",
    "A recent staff note describes how {role} reorganised the sign-in table in {place}.",
    "For example, a wet-weather group may move its waiting point from {place} to the covered lobby.",
    "In spring, the grounds crew checks the path beside {place} after windy nights.",
    "During colder weeks, the evening team leaves extra drying cloths near {place}.",
    "The monthly walk-through gives {role} time to compare the noticeboard with the current schedule.",
    "When a delivery arrives, the receiving staff keep the public passage through {place} open.",
    "New volunteers practise the radio call routine with {role} before working near {place}.",
    "A paper copy of the day plan is available from the reception desk for anyone assigned to {place}.",
    "The caretaker replaces worn labels in {place} during the quieter part of the afternoon.",
    "Teams leave a clear summary for the next shift when work in {place} runs past its planned finish.",
    "On busy Saturdays, a greeter helps families find the right entrance to {place}.",
    "The autumn checklist asks staff to look for leaves and grit around {place}.",
    "For a small repair, the request card names the room, the observed issue, and the reporting person.",
    "The community desk keeps spare pencils and blank forms in a labelled drawer.",
    "A supervisor can arrange a second person to assist with awkward furniture moves.",
    "After a public event, the host collects lost property and places it in the usual cabinet.",
    "The weekly notice is read at the team huddle so that casual staff hear the same update.",
    "A quiet room is offered when a participant needs a few minutes away from a crowded activity.",
    "Staff use plain language when describing a route to someone who has not visited before.",
    "The building diary helps the next coordinator understand why a task was postponed.",
    "Once a month, the team reviews which supply requests can be combined into one order.",
    "The summer routine includes an extra look at shaded outdoor seating after afternoon programs.",
    "Before a workshop begins, the instructor confirms that tools are arranged for safe circulation.",
    "The reception team passes urgent maintenance messages directly to the duty manager.",
    "A written example is kept with the induction materials to show how to complete a room checklist.",
    "During school holidays, the grounds crew pays closer attention to the shared courtyard.",
    "Staff can borrow a step stool from the marked cupboard and return it after use.",
    "The evening coordinator asks the last group to leave the lobby seating tidy.",
    "A brief conversation at shift change often prevents duplicate work later in the day.",
    "The facilities team records which entrance was used when a contractor signs in.",
    "On rainy mornings, absorbent mats are checked near the public doors.",
    "The activity leader counts reusable materials before packing the workshop box.",
    "A calendar reminder prompts the office team to refresh the public information stand.",
]


C, K, S, V, A = "CONTRADICTION", "CONSISTENT", "SCOPE_DIFFERENCE", "VERSION_DIFFERENCE", "AMBIGUOUS"
PLANTED = [
    ("Pool capacity", "The pool holds 45 swimmers.", "The pool holds 60 swimmers.", C),
    ("Gym court seating", "The gym court seats 180 spectators.", "The gym court seats 150 spectators.", C),
    ("Locker rental fee", "Daily locker rental costs 3 dollars.", "Daily locker rental costs 5 dollars.", C),
    ("Sauna session length", "A sauna session lasts 15 minutes.", "A sauna session lasts 25 minutes.", C),
    ("Kitchen opening time", "The community kitchen opens at 07:30.", "The community kitchen opens at 09:00.", C),
    ("Bike rack spaces", "The front bike rack has 24 spaces.", "The front bike rack has 16 spaces.", C),
    ("Guest pass limit", "Each member may bring 2 guests per visit.", "Each member may bring 4 guests per visit.", C),
    ("Library loan period", "Books may be borrowed for 14 days.", "Books may be borrowed for 21 days.", C),
    ("Rooftop garden beds", "The rooftop garden has 12 raised beds.", "The rooftop garden has 18 raised beds.", C),
    ("Fire drill frequency", "Fire drills take place every 3 months.", "Fire drills take place every 6 months.", C),
    ("Studio mirror wall", "The dance studio mirror wall is 8 meters long.", "The dance studio mirror wall is 6 meters long.", C),
    ("Lost property retention", "Lost property is kept for 30 days.", "Lost property is kept for 60 days.", C),
    ("Annual closure date", "The center closes on 24 December 2025.", "The center closes on 2025-12-24.", K),
    ("Studio temperature", "The yoga studio is kept at 20 degrees Celsius.", "The yoga studio is kept at 68 degrees Fahrenheit.", K),
    ("Climbing wall height", "The climbing wall is 6 meters high.", "The climbing wall is 600 centimeters high.", K),
    ("Water tank volume", "The rooftop water tank holds 2,000 liters.", "The rooftop water tank holds 2 cubic meters.", K),
    ("Membership renewal date", "Memberships renew on March 1.", "Memberships renew on 1 March.", K),
    ("Evening closing time", "The building closes at 22:00.", "The building closes at 10 pm.", K),
    ("Running track length", "One lap of the indoor track is 200 meters.", "One lap of the indoor track is 0.2 kilometers.", K),
    ("Board meeting day", "The board meets on the first Tuesday of each month.", "The board meets monthly on its first Tuesday.", K),
    ("Parking permit price", "Scope staff: parking permits cost 40 dollars.", "Scope visitors: parking permits cost 15 dollars.", S),
    ("Pool opening hours", "Scope weekdays: the pool opens at 06:00.", "Scope weekends: the pool opens at 08:00.", S),
    ("Room booking deposit", "Scope members: room bookings need a 20 dollar deposit.", "Scope non-members: room bookings need a 50 dollar deposit.", S),
    ("Cleaning start time", "Scope weekday: cleaning starts at 18:00.", "Scope weekend: cleaning starts at 20:00.", S),
    ("Entrance access time", "Version 1.0: access begins at 08:00.", "Version 2.0: access begins at 09:00.", V),
    ("Booking cutoff", "Version 3.0: bookings close on Friday.", "Version 4.0: bookings close on Monday.", V),
    ("Visitor sign-in method", "Version 1.0: visitors sign a paper register.", "Version 2.0: visitors sign in on a tablet.", V),
    ("Equipment loan limit", "Version 2.1: members may borrow 3 items at once.", "Version 3.0: members may borrow 5 items at once.", V),
    ("Music room acoustics", "The music room may sound echoey during rehearsals.", "The music room acoustics are described as lively, though the effect is unclear.", A),
    ("Garden shade", "The garden may feel shaded in the afternoon.", "Shade in the garden is described as partial, though the extent is unclear.", A),
]

def generate(out: Path) -> None:
    rng = random.Random(SEED)
    out.mkdir(parents=True, exist_ok=True)
    # Hand-written test topics with fixed labels; shuffled so labels interleave.
    cases = list(PLANTED)
    rng.shuffle(cases)
    positions = list(range(2, 60))
    rng.shuffle(positions)
    assigned = list(zip(cases, sorted(positions[:30])))
    documents = {1: [], 2: []}
    for section in range(1, 61):
        # Version 2 is a revision of version 1: the filler text is shared and
        # only the planted test lines differ, as in a real document update.
        heading = f"Section {section:02d}: Operations and Community Use"
        paragraphs = []
        for _ in range(4):
            sentences = []
            for _ in range(rng.randint(5, 6)):
                template = rng.choice(SENTENCE_TEMPLATES)
                sentences.append(template.format(role=rng.choice(ROLES), place=rng.choice(PLACES), task=rng.choice(TASKS), time=rng.choice(TIMES)))
            paragraphs.append(" ".join(sentences))
        for version in (1, 2):
            docs = documents[version]
            docs.append(heading)
            docs.extend(paragraphs)
            for case, pos in assigned:
                if pos == section:
                    docs.append(f"{case[0]}: {case[1] if version == 1 else case[2]}")
            docs.append("")
    names = {1: "handbook-1.txt", 2: "handbook-2.txt"}
    for version, lines in documents.items():
        (out / names[version]).write_text("\n".join(lines), encoding="utf-8")
    truth = [{"left": names[1], "right": names[2], "topic": case[0], "label": case[3]} for case, _ in assigned]
    (out / "truth.json").write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    (out / "positions.json").write_text(json.dumps({case[0]: pos for case, pos in assigned}, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("datasets/long"))
    generate(parser.parse_args().out)


if __name__ == "__main__":
    main()
