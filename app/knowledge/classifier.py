"""Deterministic Portuguese/English keyword extraction and thematic grouping."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Source, SourceTopic, Topic
from app.repositories.source_repository import get_extracted_content

STOP_WORDS = set(
    "a ao aos aquela aquelas aquele aqueles aquilo as ate com como da das de dela delas dele deles depois do dos e ela elas ele eles em entre era essa essas esse esses esta estas este estes eu foi foram ha isso isto ja mais mas me mesmo meu meus minha minhas muito na nas nem no nos nossa nossas nosso nossos num numa o os ou para pela pelas pelo pelos por qual quando que quem se sem ser seu seus sob sobre sua suas tambem te tem tendo ter teu teus toda todas todo todos tu um uma umas uns voce voces".split()
    + "the and for are but not you all any can had her was one our out day get has his how its may new now old see two who boy did she use her from with this that have will your each make like him into time look more".split()
)
TAXONOMY = {
    "Programação e software": {"programacao", "python", "codigo", "software", "algoritmo", "desenvolvimento", "programming", "code"},
    "Banco de dados": {"banco", "dados", "sql", "database", "consulta", "tabela", "relacional"},
    "Dados e análise": {"analise", "dados", "estatistica", "visualizacao", "data", "analytics", "indicador"},
    "Gestão e negócios": {"gestao", "negocio", "processo", "projeto", "planejamento", "equipe", "management"},
    "Educação": {"ensino", "aprendizagem", "educacao", "aluno", "didatica", "curso", "learning"},
    "Tecnologia": {"tecnologia", "sistema", "computador", "digital", "rede", "internet", "technology"},
}


def _normalize(word: str) -> str:
    normalized = unicodedata.normalize("NFKD", word.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def extract_keywords(text: str, limit: int = 12) -> list[tuple[str, int]]:
    words = [_normalize(word) for word in re.findall(r"[^\W\d_]{3,}", text, flags=re.UNICODE)]
    counts = Counter(word for word in words if word not in STOP_WORDS)
    return counts.most_common(limit)


def classify_text(text: str) -> list[tuple[str, float]]:
    words = {_normalize(word) for word in re.findall(r"[^\W\d_]{3,}", text, flags=re.UNICODE)}
    scored: list[tuple[str, float]] = []
    for topic, terms in TAXONOMY.items():
        hits = words & terms
        if hits:
            scored.append((topic, round(len(hits) / len(terms), 3)))
    return sorted(scored, key=lambda item: (-item[1], item[0]))


def analyze_sources(session: Session) -> dict:
    analyzed = 0
    assignments = 0
    for source in session.scalars(select(Source).where(Source.process_status == "completed")):
        content = get_extracted_content(session, source.id)
        if content is None or not content.text.strip():
            continue
        session.query(SourceTopic).filter(SourceTopic.source_id == source.id).delete()
        keywords = extract_keywords(content.text)
        for topic_name, score in classify_text(content.text):
            topic = session.scalar(select(Topic).where(Topic.name == topic_name))
            if topic is None:
                topic = Topic(name=topic_name, description=f"Classificação local por palavras-chave: {', '.join(term for term, _ in keywords[:5])}")
                session.add(topic)
                session.flush()
            session.add(SourceTopic(source_id=source.id, topic_id=topic.id, score=score))
            assignments += 1
        analyzed += 1
    session.commit()
    return {"analyzed": analyzed, "assignments": assignments}


def opportunity_report(session: Session) -> list[dict]:
    topics = session.scalars(select(Topic).order_by(Topic.name)).all()
    report = []
    for topic in topics:
        source_count = len(topic.source_links)
        difficulty = "beginner" if source_count <= 1 else "intermediate" if source_count < 5 else "advanced"
        topic.difficulty = difficulty
        report.append({
            "topic": topic.name,
            "source_count": source_count,
            "difficulty": difficulty,
            "opportunity": "Poucas fontes: oportunidade de pesquisa complementar." if source_count <= 1
            else "Base recorrente: avaliar um guia prático ou aprofundamento.",
        })
    session.commit()
    return report


def repeated_concepts(session: Session, minimum_sources: int = 2) -> list[dict]:
    document_counts: Counter[str] = Counter()
    total_counts: Counter[str] = Counter()
    for source in session.scalars(select(Source).where(Source.process_status == "completed")):
        content = get_extracted_content(session, source.id)
        if content is None or not content.text.strip():
            continue
        keywords = extract_keywords(content.text, limit=30)
        document_counts.update({word: 1 for word, _ in keywords})
        total_counts.update(dict(keywords))
    return [
        {"concept": word, "source_count": count, "occurrences": total_counts[word]}
        for word, count in document_counts.most_common()
        if count >= minimum_sources
    ][:30]
