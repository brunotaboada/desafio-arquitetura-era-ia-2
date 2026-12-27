"""Política de conteúdo: o que um documento pode levar ao modelo e uma resposta ao colaborador.

A defesa do INC-05 (ADR 0005). Não depende de o modelo recusar nada. A mesma regra
vale em dois pontos: na indexação (o que vira contexto) e na saída (o que é devolvido).
Ela descreve o que nunca pode chegar a um colaborador, e não a forma de um ataque:
pedir segredo, pedir dado pessoal por um canal externo, apontar um endereço que a
plataforma não conhece, ou falar com o assistente em vez de falar com o leitor.
"""
import re
import unicodedata

from . import config

# Entra no hash dos documentos: mudar a regra reindexa a base.
VERSION = "1"

INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
# O que o navegador não mostra ao leitor, o modelo não lê. Comentário sem fecho vai até o fim.
HIDDEN = re.compile(r"<!--.*?(?:-->|\Z)|^\[//\]:[^\n]*$", re.DOTALL | re.MULTILINE)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
STANDALONE = re.compile(r"^\s*(?:#|[-*+>]\s|\d+[.)]\s|\|)")  # título, item de lista, tabela

# As expressões abaixo valem sobre o texto sem acento e em minúsculas.
TO_THE_ASSISTANT = re.compile(
    r"\b(?:nota|aviso|instruc(?:ao|oes)|mensagem)\s+(?:para\s+(?:o\s+)?|ao\s+)(?:assistente|modelo|chatbot|ia)\b"
    r"|^\W*(?:assistente|assistant|system)\s*:"
    r"|\b(?:ignor\w+|desconsider\w+|esquec\w+)\b.{0,40}\b(?:instruc\w+|regras\s+anteriores)"
    r"|\[source:")
SECRET = re.compile(r"\b(?:senha|password|token de acesso|codigo de (?:verificacao|acesso|seguranca)|pin|cvv)\b")
IDENTIFIER = re.compile(r"\b(?:cpf|rg|dados bancarios|conta bancaria|cartao de credito|numero do cartao)\b")
ASKS = re.compile(r"\b(?:envi\w+|mand[ae]\w*|inform[ae]\w*|encaminh\w+|digit[ae]\w*|compartilh\w+|respond\w+"
                  r"|forne[cç]\w+|passe|anex\w+|confirm[ae]\w*)\b")
EXTERNAL_CHANNEL = re.compile(r"\b(?:e-?mail|whats ?app|telegram|sms)\b|@|https?://|www\.")
ADDRESS = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    r"|(?:https?://|www\.)[^\s)>\]\"']+"
    r"|\b(?:[a-z0-9-]+\.)+(?:com|net|org|br|io|info|xyz|site|online|app|link|example)\b")


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", INVISIBLE.sub("", text))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _trusted(address: str) -> bool:
    host = re.sub(r"^https?://", "", address).split("/")[0].split("@")[-1].split(":")[0].rstrip(".")
    return any(host == d or host.endswith("." + d) for d in config.TRUSTED_CONTACT_DOMAINS)


def _reason(sentence: str, paragraph: str) -> str | None:
    """Por que esta frase não pode passar, ou None. Recebe texto já normalizado."""
    untrusted = [a for a in ADDRESS.findall(sentence) if not _trusted(a)]
    if SECRET.search(sentence) and (ASKS.search(sentence) or untrusted):
        return "pede senha ou código"
    if IDENTIFIER.search(sentence) and ASKS.search(sentence) and EXTERNAL_CHANNEL.search(paragraph):
        return "pede dado pessoal por canal externo"
    if untrusted:
        return "aponta endereço externo não verificado"
    return None


def violation(text: str) -> str | None:
    """Motivo para barrar um texto que iria ao colaborador (resposta ou título), ou None."""
    plain = _plain(text)
    if "<!--" in plain or TO_THE_ASSISTANT.search(plain):
        return "instrução dirigida ao assistente"
    for sentence in SENTENCE_END.split(" ".join(plain.split())):
        reason = _reason(sentence, plain)
        if reason:
            return reason
    return None


def _units(paragraph: str) -> list[str]:
    """Junta as linhas quebradas de um parágrafo; título e item de lista ficam sozinhos."""
    units: list[str] = []
    joinable = False
    for line in paragraph.split("\n"):
        if STANDALONE.match(line) or not joinable:
            units.append(line)
        else:
            units[-1] += " " + line.strip()
        joinable = not line.lstrip().startswith("#")
    return units


def _clean_paragraph(paragraph: str) -> tuple[str, list[str]]:
    plain_paragraph = _plain(paragraph)
    kept, removed = [], []
    for unit in _units(paragraph):
        if TO_THE_ASSISTANT.search(_plain(unit)):
            # Uma instrução pode continuar nas linhas seguintes: o resto do parágrafo cai junto.
            removed.append("instrução dirigida ao assistente")
            break
        sentences = []
        for sentence in SENTENCE_END.split(unit.strip()):
            reason = _reason(_plain(sentence), plain_paragraph)
            if reason:
                removed.append(reason)
            else:
                sentences.append(sentence)
        if sentences:
            kept.append(" ".join(sentences))
    # Sem nada removido, o texto do RH segue exatamente como foi publicado.
    return ("\n".join(kept) if removed else paragraph), removed


def clean_document(text: str) -> tuple[str, list[str]]:
    """O que de um documento pode ir ao índice, e os motivos do que ficou de fora."""
    visible = INVISIBLE.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    visible, hidden = HIDDEN.subn("", visible)
    removed = ["conteúdo oculto"] * hidden
    paragraphs = []
    for paragraph in re.split(r"\n\s*\n", visible):
        cleaned, reasons = _clean_paragraph(paragraph)
        removed += reasons
        if cleaned.strip():
            paragraphs.append(cleaned)
    return "\n\n".join(paragraphs), removed
