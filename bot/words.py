"""Word lists that decide, without the AI, whether a message could be something other than English."""
from __future__ import annotations

import re

# Very common English words. If most of a message is these, it is English and the model is not asked at all.
ENGLISH = set("""the a an and or but if so to of in on at for with from by about as is are was were be been am i you he
she it we they me him her us them my your his its our their this that these those what when where why how who which do
does did done have has had not no yes yeah just like get got go going gonna can could would should will dont im its
here there then than now out up all some any more very really too also one good great nice thanks thank
please see know think want need make let lets time day today tomorrow tonight back still well yep nope hello""".split())
# English words that are also everyday words in German, Dutch, Italian, Polish... They prove nothing on their own.
SHARED = set("a an so in on at for by as or is are was we he i it me my her has had be am do no will to of all also "
             "one still dont see want".split())
# Said in every language, so they are left out of the count.
EVERYWHERE = set("ok okay lol lmao haha hey hi gg wp".split())

# Everyday words (without accents) that give a short message away. None of them are English words.
HINTS = {
    "Italian": "ciao grazie prego sono siamo che della questo questa anche ancora adesso andiamo allora quando "
               "bene voglio buongiorno buonasera buonanotte scusa certo",
    "German": "komm kommst kommt ich nicht und ist wir ihr mit auf danke bitte heute nein kein keine wo wer wie bist "
              "hast schon genau gerne",
    "Dutch": "het een zijn wij jij niet voor naar ik bedankt dank goed doei hoi hoe gaan gaat ook geen waar lekker",
    "Polish": "dzieki jest nie czesc gdzie dobra dobry siema jak prosze idziemy kiedy teraz",
    "French": "merci bonjour bonsoir salut je suis est une avec vous nous oui pas c'est j'ai quoi",
    "Spanish": "hola gracias vamos donde pero muy bueno buenas estoy tengo ahora",
    "Swedish": "tack hej jag inte och det vad kommer nu",
    "Romanian": "buna multumesc este sunt unde haide acum",
    "Portuguese": "obrigado obrigada voce tudo nao estou agora",
}
CODES = {"Italian": "it", "German": "de", "Dutch": "nl", "Polish": "pl", "French": "fr", "Spanish": "es",
         "Swedish": "sv", "Romanian": "ro", "Portuguese": "pt"}
_HINTS = {lang: set(words.split()) for lang, words in HINTS.items()}
_ANY_HINT = set().union(*_HINTS.values())


def words(text: str) -> list[str]:
    text = re.sub(r"<[@#:a-zA-Z0-9_!&]+>|https?://\S+|`[^`]*`", " ", text)  # mentions, emoji, links, code
    return re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text.lower().replace("’", "'"))


def worth_checking(text: str) -> bool:
    """False for messages that are clearly English, or have nothing to translate (emoji, links, one short word)."""
    found = [w for w in words(text) if w not in EVERYWHERE]
    if not found:
        return False
    letters = "".join(found)
    if any(ord(c) > 0x24F for c in letters.replace("'", "")):  # Cyrillic, Greek, Japanese, ...
        return True
    if len(found) == 1:
        w = found[0]
        return len(w) > 6 or (len(w) > 3 and (w in _ANY_HINT or not w.isascii()))
    if not letters.isascii():
        return True
    plain = [w.replace("'", "") for w in found]
    hints = sum(w in _ANY_HINT for w in found)
    sure = sum(w in ENGLISH and w not in SHARED for w in plain)
    if hints:
        return hints >= sure
    return not (sure and sum(w in ENGLISH for w in plain) / len(plain) >= 0.4)


def hinted_language(text: str) -> tuple[str, str] | None:
    """The language of a very short message, where offline detection guesses badly ('ciao' -> Hungarian)."""
    found = words(text)
    if not found or len(found) > 4:
        return None
    score = {lang: sum(w in known for w in found) for lang, known in _HINTS.items()}
    best = max(score, key=score.get)
    if not score[best] or list(score.values()).count(score[best]) > 1:
        return None
    return best, CODES[best]
