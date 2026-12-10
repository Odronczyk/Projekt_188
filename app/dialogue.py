"""Pipeline NLU -> DialogueManager -> NLG. Strategy chooses clarification policy."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from .nlu import parse
from .store import ROOMS

QUESTIONS = {
    "room": "Którą salę wybierasz: A101, B202 czy C303?",
    "date": "Na jaki dzień? Podaj datę RRRR-MM-DD albo napisz „jutro”.",
    "start": "O której godzinie? Podaj dokładną godzinę, np. 10:00.",
    "duration": "Na jak długo? Podaj czas od 15 do 240 minut, np. „na 60 minut”.",
    "booking_id": "Którą rezerwację chcesz zmienić? Podaj jej identyfikator R-numer.",
    "change": "Co zmienić: salę, datę, godzinę czy czas trwania?",
    "multiple_actions": "Podaj jedno działanie na wiadomość: rezerwację, zmianę albo anulowanie.",
    "past_date": "Podana data jest przeszła. Podaj dzisiejszą lub przyszłą datę.",
}


class ClarifyPolicy:
    name = "clarify"

    def fill(self, slots, missing, today):
        return slots, []


class BaselinePolicy:
    """Explicit weak baseline: defaults, not a proxy for all commercial assistants."""

    name = "baseline"

    def fill(self, slots, missing, today):
        defaults = {"room": "A101", "date": (today + timedelta(days=1)).isoformat(), "start": "10:00", "duration": 60}
        guesses = [k for k in missing if k in defaults]
        return slots | {k: defaults[k] for k in guesses}, guesses


def render(text, style):
    if style == "formal":
        return "Informacja: " + text
    if style == "informal":
        return text + " Możesz pisać dalej."
    return "Status systemu: " + text


class DialogueManager:
    def __init__(self, store, clock=None):
        self.store = store
        self.clock = clock or (lambda: datetime.now(ZoneInfo("Europe/Warsaw")).date())
        self.policies = {"clarify": ClarifyPolicy(), "baseline": BaselinePolicy()}

    def reply(self, sid, token, message):
        # Covers read-modify-write of the session, including double confirmation.
        with self.store.lock:
            session = self.store.session(sid, token)
            today = self.clock()
            nlu = parse(message, today)
            state = session["state"]
            intent, supplied, issues = nlu["intent"], nlu["entities"], nlu["issues"]

            def result(text, action="answer", missing=None, guessed=None):
                self.store.save_state(sid, state)
                return {
                    "reply": render(text, session["style"]),
                    "action": action,
                    "intent": intent,
                    "entities": supplied,
                    "issues": issues,
                    "missing": missing or [],
                    "guessed": guessed or [],
                    "dialogue_act": nlu["dialogue_act"],
                    "confidence": nlu["confidence"],
                    "state": state.copy(),
                    "mode": session["mode"],
                }

            if intent == "reject":
                state.clear()
                return result("Przerwano bieżące działanie. Istniejące rezerwacje pozostają bez zmian.", "rejected")
            if issues:
                if intent in ("create", "change", "cancel", "availability", "details") and "multiple_actions" not in issues:
                    pending = state.get("pending")
                    if not pending or pending["action"] != intent:
                        pending = {"action": intent, "slots": {}, "stage": "collect"}
                        state["pending"] = pending
                    invalid = set(issues) | ({"date"} if "past_date" in issues else set())
                    pending["slots"].update({k: v for k, v in supplied.items() if k not in invalid})
                    for key in invalid:
                        pending["slots"].pop(key, None)
                if state.get("pending"):
                    state["pending"]["stage"] = "collect"
                text = " ".join(QUESTIONS.get(k, "Nie rozpoznaję obsługiwanego polecenia. Napisz „pomoc”.") for k in issues)
                return result(text, "clarify", issues)
            if intent == "confirm":
                pending = state.get("pending")
                if not pending or pending.get("stage") != "confirm":
                    return result("Nie ma kompletnego działania do potwierdzenia. Podaj polecenie.", "clarify", ["command"])
                try:
                    # Check date again in case a session spans midnight.
                    if pending["action"] != "cancel" and date.fromisoformat(pending["slots"]["date"]) < today:
                        pending["stage"] = "collect"
                        return result(QUESTIONS["past_date"], "clarify", ["date"])
                    bid = self.store.execute(sid, pending["action"], pending["slots"])
                except ValueError as exc:
                    pending["stage"] = "collect"
                    return result(str(exc), "clarify", ["date", "start"])
                action = pending["action"]
                state.clear()
                if action != "cancel":
                    state["last_booking"] = bid
                return result(
                    {"create": "Utworzono", "change": "Zmieniono", "cancel": "Anulowano"}[action] + f" rezerwację R-{bid}.", "completed"
                )
            if intent in ("greet", "help"):
                return result(
                    "To lokalny asystent automatyczny do rezerwacji sal. Napisz np. „Zarezerwuj B202 jutro o 10:00 na 60 minut”. Obsługuję też zmianę, anulowanie, moje rezerwacje, dostępność, listę sal i ich wyposażenie. Zapis wymaga potwierdzenia „tak”."
                )
            if intent == "bye":
                state.pop("pending", None)
                return result("Do widzenia. Możesz usunąć sesję przyciskiem „Usuń moje dane”.")
            if intent == "thanks":
                return result("Dziękuję za rozmowę.")
            if intent == "list":
                items = self.store.bookings(sid)
                text = "; ".join(f"R-{b['id']}: {b['room']}, {b['day']}, {b['start']}, {b['duration']} min" for b in items)
                return result(text or "Nie masz jeszcze rezerwacji w tej sesji.")
            if intent == "rooms":
                return result("; ".join(f"{r['id']}: {r['name']}, {r['capacity']} osób, {', '.join(r['equipment'])}" for r in ROOMS))
            if intent == "unknown":
                return result(
                    "Nie rozumiem polecenia. Opisz rezerwację, zmianę lub anulowanie. Napisz „pomoc”, aby zobaczyć przykłady.",
                    "clarify",
                    ["command"],
                )
            actions = ("create", "change", "cancel", "availability", "details")
            pending = state.get("pending")
            if intent in actions:
                if not pending or pending["action"] != intent:
                    pending = {"action": intent, "slots": {}, "stage": "collect"}
                    state["pending"] = pending
            elif intent == "inform" and not pending:
                return result(
                    "Co zrobić z tymi danymi: utworzyć rezerwację, sprawdzić dostępność czy zmienić rezerwację?", "clarify", ["command"]
                )
            if not pending:
                return result("Podaj polecenie dotyczące sal.", "clarify", ["command"])
            action = pending["action"]
            slots = pending["slots"]
            slots.update(supplied)
            pending["stage"] = "collect"
            if "room" in slots and slots["room"] not in {r["id"] for r in ROOMS}:
                slots.pop("room")
                return result("Nie znam tej sali. " + QUESTIONS["room"], "clarify", ["room"])
            if action in ("cancel", "change"):
                own = self.store.bookings(sid)
                if not own:
                    state.pop("pending", None)
                    return result("W tej sesji nie ma rezerwacji do zmiany lub anulowania.", "clarify", ["booking_id"])
                if "booking_id" not in slots:
                    if state.get("last_booking") in {b["id"] for b in own}:
                        slots["booking_id"] = state["last_booking"]
                    elif len(own) == 1:
                        slots["booking_id"] = own[0]["id"]
                    else:
                        return result(
                            QUESTIONS["booking_id"] + " Dostępne: " + ", ".join(f"R-{b['id']}" for b in own), "clarify", ["booking_id"]
                        )
                selected = next((b for b in own if b["id"] == slots["booking_id"]), None)
                if selected is None:
                    slots.pop("booking_id")
                    return result("Nie znaleziono rezerwacji w tej sesji. " + QUESTIONS["booking_id"], "clarify", ["booking_id"])
                if action == "change":
                    changes = {k: v for k, v in slots.items() if k in ("room", "date", "start", "duration")}
                    if not changes:
                        return result(QUESTIONS["change"], "clarify", ["change"])
                    slots = {
                        "room": selected["room"],
                        "date": selected["day"],
                        "start": selected["start"],
                        "duration": selected["duration"],
                    } | slots
                    pending["slots"] = slots
            required = (
                ["booking_id"] if action == "cancel" else (["room"] if action == "details" else ["room", "date", "start", "duration"])
            )
            missing = [k for k in required if k not in slots]
            slots, guessed = self.policies[session["mode"]].fill(slots, missing, today)
            pending["slots"] = slots
            missing = [k for k in required if k not in slots]
            if missing:
                return result(" ".join(QUESTIONS[k] for k in missing), "clarify", missing)
            if action == "details":
                room = next(r for r in ROOMS if r["id"] == slots["room"])
                state.pop("pending", None)
                return result(f"Sala {room['id']}: {room['capacity']} osób; wyposażenie: {', '.join(room['equipment'])}.")
            if action != "cancel":
                start = int(slots["start"][:2]) * 60 + int(slots["start"][3:])
                if start < 8 * 60 or start + slots["duration"] > 20 * 60:
                    return result("Sale działają od 08:00 do 20:00. Podaj termin w tych godzinach.", "clarify", ["start", "duration"])
                room = next(r for r in ROOMS if r["id"] == slots["room"])
                if slots.get("capacity", 0) > room["capacity"] or ("equipment" in slots and slots["equipment"] not in room["equipment"]):
                    slots.pop("room", None)
                    return result(
                        "Ta sala nie spełnia podanych wymagań pojemności lub wyposażenia. " + QUESTIONS["room"], "clarify", ["room"]
                    )
                if action == "availability":
                    free = self.store.available(slots)
                    state.pop("pending", None)
                    return result("Sala jest dostępna w podanym terminie." if free else "Sala jest zajęta w podanym terminie.")
                if not self.store.available(slots, slots.get("booking_id") if action == "change" else None):
                    return result("Sala jest zajęta w tym terminie. Podaj inną salę, datę lub godzinę.", "clarify", ["date", "start"])
            pending["stage"] = "confirm"
            if action == "cancel":
                summary = f"Anulować R-{slots['booking_id']}?"
            else:
                summary = f"{'Utworzyć' if action == 'create' else 'Zmienić'} rezerwację: {slots['room']}, {slots['date']}, {slots['start']}, {slots['duration']} min?"
            if guessed:
                summary += " Wersja bazowa przyjęła domyślnie: " + ", ".join(guessed) + "."
            return result(summary + " Potwierdź „tak” lub zrezygnuj przez „nie”.", "confirm", guessed=guessed)
