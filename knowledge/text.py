"""Public catalogue text only. No patient records are read here."""
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import re
import unicodedata

class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0
    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}: self.hidden += 1
        if tag in {"p", "br", "div", "li"}: self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in {"script", "style"}: self.hidden = max(0,self.hidden-1)
        if tag in {"p", "div", "li"}: self.parts.append("\n")
    def handle_data(self, data):
        if not self.hidden: self.parts.append(data)

def clean_text(text):
    parser=_Text()
    parser.feed(str(text))
    value=unicodedata.normalize("NFC",unescape("".join(parser.parts)))
    return "\n".join(" ".join(line.split()) for line in value.splitlines() if line.strip())

def fingerprint(text):
    from django.conf import settings
    return sha256((settings.EMBEDDING_MODEL+":"+settings.EMBEDDING_REVISION+"\n"+clean_text(text)).encode()).hexdigest()

def split_text(text, max_chars=200):
    """Prefer paragraph and sentence boundaries; split a long sentence only if needed."""
    if max_chars < 20:
        raise ValueError("max_chars must be at least 20")
    units = []
    for paragraph in clean_text(text).splitlines():
        if len(paragraph) <= max_chars:
            units.append(paragraph)
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            if len(sentence) <= max_chars:
                units.append(sentence)
                continue
            current = ""
            for word in sentence.split():
                if len(word) > max_chars:
                    if current:
                        units.append(current)
                        current = ""
                    while len(word) > max_chars:
                        units.append(word[:max_chars])
                        word = word[max_chars:]
                candidate = (current + " " + word).strip()
                if len(candidate) > max_chars:
                    units.append(current)
                    current = word
                else:
                    current = candidate
            if current:
                units.append(current)
    chunks, current = [], ""
    for unit in units:
        candidate = (current + " " + unit).strip()
        if len(candidate) > max_chars:
            chunks.append(current)
            current = unit
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks
