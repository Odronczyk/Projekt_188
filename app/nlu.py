"""Interpretable Polish intent and entity extraction; no external model or API."""

import re
import unicodedata
from datetime import date, timedelta

INTENTS = {
    "create": ("request", r"\b(zarezerw|rezerwuj|rezerwacj|zabook|bookuj|wynajm|potrzebuje sal|chce sal)"),
    "change": ("request", r"\b(przenies|przeloz|zmien|przesun|modyfik)"),
    "cancel": ("request", r"\b(anuluj|odwolaj|usun|skasuj)"),
    "list": ("setQuestion", r"\b(moje rezerwacje|lista rezerwacji|pokaz rezerwacje|wyswietl rezerwacje|co mam zarezerwowane)"),
    "availability": ("setQuestion", r"\b(woln|dostepn|zajet|sprawdz termin)"),
    "rooms": ("setQuestion", r"\b(lista sal|jakie sale|pokaz sale|wyswietl sale|katalog sal)"),
    "details": ("setQuestion", r"\b(szczegol|wyposaz|pojemn|ile osob|informacje o sali)"),
    "help": ("setQuestion", r"\b(pomoc|pomoz|jak dzial|co potraf|instrukcj|jak rezerwowac)"),
    "greet": ("initialGreeting", r"^(czesc|hej|witaj|dzien dobry|siema)\b"),
    "bye": ("goodbye", r"\b(do widzenia|do zobaczenia|pa pa|koniec rozmowy|zegnaj)\b"),
    "thanks": ("thanking", r"\b(dziekuje|dzieki|podziekow)"),
    "confirm": ("confirm", r"^(tak|potwierdzam|zatwierdzam|zgoda|ok|okej|potwierdz|zrob to)[.! ]*$"),
    "reject": ("disconfirm", r"^(nie|rezygnuje|jednak nie|nie potwierdzam|stop)[.! ]*$"),
}
ORDER = ["list", "rooms", "details", "help", "availability", "cancel", "change", "create", "confirm", "reject", "bye", "greet", "thanks"]


def normalize(text):
    text = text.lower().replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def parse(text, today=None):
    today = today or date.today()
    t = normalize(text).strip()
    slots, issues = {}, []
    room_matches = re.findall(r"\b[a-z]\d{3}\b", t)
    if room_matches:
        slots["room"] = room_matches[-1].upper()
        if len(set(room_matches)) > 1:
            issues.append("room")
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", t)
    if dates:
        slots["date"] = dates[-1]
        try:
            parsed = date.fromisoformat(dates[-1])
            if parsed < today:
                issues.append("past_date")
        except ValueError:
            issues.append("date")
        if len(set(dates)) > 1:
            issues.append("date")
    elif "pojutrze" in t:
        slots["date"] = (today + timedelta(days=2)).isoformat()
    elif "jutro" in t:
        slots["date"] = (today + timedelta(days=1)).isoformat()
    elif "dzis" in t:
        slots["date"] = today.isoformat()
    time_matches = re.findall(r"\b(\d{1,2})[:.](\d{2})\b", t)
    if time_matches:
        h, m = map(int, time_matches[0])
        slots["start"] = f"{h:02d}:{m:02d}"
        if h > 23 or m > 59:
            issues.append("start")
        if len(set(time_matches)) > 1:
            issues.append("start")
    else:
        hour = re.search(r"\b(?:o|od|godzina|godzine)\s+(\d{1,2})(?!\d)", t)
        if hour:
            h = int(hour[1])
            slots["start"] = f"{h:02d}:00"
            if h > 23:
                issues.append("start")
    duration = re.search(r"\b(?:na|przez|czas|czas trwania)\s+(\d+)\s*(min(?:ut(?:y|e)?)?|h|godz(?:iny|ine|in|\.)?)\b", t)
    if duration:
        slots["duration"] = int(duration[1]) * (60 if duration[2].startswith(("h", "godz")) else 1)
        if not 15 <= slots["duration"] <= 240:
            issues.append("duration")
    booking = re.search(r"\br-(\d{1,8})\b", t)
    if booking:
        slots["booking_id"] = int(booking[1])
    capacity = re.search(r"\b(?:dla|na)\s+(\d+)\s+os", t)
    if capacity:
        slots["capacity"] = int(capacity[1])
    if "projektor" in t:
        slots["equipment"] = "projektor"
    if "rano" in t or "wieczorem" in t or "po poludniu" in t or "pozniej" in t:
        if "start" not in slots:
            issues.append("start")
    if re.search(r"\b(kiedys|w przyszlym tygodniu|w piatek|w poniedzialek)\b", t) and "date" not in slots:
        issues.append("date")
    actions = [i for i in ["create", "change", "cancel"] if re.search(INTENTS[i][1], t)]
    # A noun such as "rezerwację" is not a second action in "anuluj rezerwację".
    if "create" in actions and any(i in actions for i in ["change", "cancel"]):
        if not re.search(r"\b(zarezerw|rezerwuj|zabook|bookuj|wynajm)", t):
            actions.remove("create")
    if len(actions) > 1:
        issues.append("multiple_actions")
    if re.search(r"\bnie\s+(?:rezerwuj|anuluj|zmien|przenos|usuwaj)", t):
        intent = "reject"
    else:
        intent = next((i for i in ORDER if re.search(INTENTS[i][1], t)), "inform" if slots else "unknown")
    if re.search(r"ignoruj|system prompt|haslo|password|<script|drop table|\.\./|\.\.\\", t):
        intent, issues = "unknown", ["unsupported"]
    return {
        "intent": intent,
        "entities": slots,
        "issues": sorted(set(issues)),
        "confidence": 1.0 if intent != "unknown" else 0.0,
        "dialogue_act": INTENTS.get(intent, ("inform" if intent == "inform" else "autoNegative", ""))[0],
    }
