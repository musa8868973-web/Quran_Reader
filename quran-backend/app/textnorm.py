"""Search ke liye text normalisation: Arabic/Urdu/English teeno ke liye ek hi function.

Diacritics (harakat, Quranic marks), tatweel, alef/yeh/kaf/heh ke variants aur digits ek form mein aa jate hain,
taake user ka query aur database ka text aapas mein match ho sake. Ye sirf SEARCH ke liye hai,
display ke liye original text hi use hota hai.
"""
import re
import unicodedata

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_LETTERS = str.maketrans({
    "ٱ": "ا", "ى": "ي", "ی": "ي", "ې": "ي", "ے": "ي",
    "ک": "ك", "ہ": "ه", "ۃ": "ه", "ة": "ه", "ۀ": "ه",
})
# zero-width/direction marks, tatweel, end-of-ayah/hizb/sajda signs, small waw/yeh (Lm)
_STRIP = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\u0640\u06dd\u06de\u06e5\u06e6\u06e9\u08e2]")
_SPACES = re.compile(r"\s+")
_WORD = re.compile(r"\w+", re.UNICODE)


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = _STRIP.sub("", t).translate(_DIGITS).translate(_LETTERS).casefold()
    return _SPACES.sub(" ", t).strip()


_ALEF_HAMZA = re.compile("[اء]")


def arabic_key(text: str) -> str:
    """Quran ke Arabic text ke liye search key.

    Uthmani script mein bohat se alef sirf khanjar alef (dagger) se likhe hote hain (الصرط) jabke log
    الصراط likhte hain. Isliye alef aur hamza hata kar compare karte hain. Query aur index dono par
    yehi function lagta hai, to dono spellings match ho jati hain.
    """
    return _ALEF_HAMZA.sub("", normalize(text))


def tokens(text: str, arabic: bool = False) -> list[str]:
    return _WORD.findall(arabic_key(text) if arabic else normalize(text))


def has_arabic_script(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f" or "\u08a0" <= ch <= "\u08ff" for ch in text)


def has_latin(text: str) -> bool:
    return any("a" <= ch.lower() <= "z" for ch in text)
