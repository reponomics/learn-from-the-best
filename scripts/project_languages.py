"""Exact membership in conservatively normalized BadgeApp language lists."""

import json
import re
import sqlite3
from contextlib import closing
from typing import TypedDict
from urllib.parse import parse_qs

LANGUAGE_SCHEMA = """
CREATE TABLE IF NOT EXISTS project_language_records (
    project_id INTEGER PRIMARY KEY, raw TEXT, state TEXT NOT NULL, annotations TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_languages (
    project_id INTEGER NOT NULL, language TEXT NOT NULL, label TEXT NOT NULL,
    position INTEGER NOT NULL, PRIMARY KEY (project_id, language)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS project_languages_lookup ON project_languages(language, project_id);
CREATE INDEX IF NOT EXISTS project_language_state ON project_language_records(state, project_id);
"""
CANONICAL_NAMES = "Python|JavaScript|TypeScript|Go|C|C++|C#|Java|Rust|Ruby|PHP|R|Shell|Bash|PowerShell|Makefile|Dockerfile|HTML|CSS|SCSS|Less|SQL|Swift|Kotlin|Scala|Perl|Lua|Haskell|Erlang|Elixir|Dart|Objective-C|Objective-C++|Fortran|Assembly|CMake|Meson|Nix|OCaml|MATLAB|Julia|Vim Script|Emacs Lisp|Common Lisp|Clojure|Groovy|Pascal|Delphi|Visual Basic|F#|CoffeeScript|Roff|TeX|Jupyter Notebook|Tcl|Vala|Scheme|Prolog|Zig|Svelte|Vue|QML"
LABELS = {name.casefold(): name for name in CANONICAL_NAMES.split("|")}
ALIASES = {"js": "javascript", "ts": "typescript", "py": "python", "golang": "go",
           "cpp": "c++", "csharp": "c#", "c sharp": "c#", "fsharp": "f#",
           "objective c": "objective-c", "objective-cpp": "objective-c++"}
SPECIAL_LANGUAGES = {"@unknown": ("unknown", "Unknown language"), "@none": ("none", "No implementation language")}
ESTIMATE = re.compile(r"\(\s*CII estimate\s*\)", re.IGNORECASE)


def language_key(value):
    key = value.strip().casefold()
    return ALIASES.get(key, key)


def validate_language(language):
    if language is None:
        return None
    if isinstance(language, tuple):
        if not language:
            raise ValueError("Choose at least one language.")
        return tuple(dict.fromkeys(validate_language(value) for value in language))
    if not isinstance(language, str) or not 1 <= len(language.strip()) <= 200 or "\x00" in language:
        raise ValueError("Choose one language of between 1 and 200 characters.")
    return language_key(language)


def parse_language_filter(query_string):
    params = parse_qs(query_string, keep_blank_values=True)
    if "language" not in params:
        return None
    values = tuple(dict.fromkeys(validate_language(value) for value in params["language"]))
    return values[0] if len(values) == 1 else values


def parse_languages(raw):
    if raw is not None and not isinstance(raw, str):
        raise ValueError("Recorded implementation_languages must be text or null.")
    if not raw or not raw.strip():
        return "unknown", [], []
    if raw.strip() == "-":
        return "none", [], []
    annotations, languages, seen = [], [], set()
    for token in raw.split(","):
        annotations.extend(ESTIMATE.findall(token))
        label = ESTIMATE.sub("", token).strip()
        if not label:
            continue
        key = validate_language(label)
        if key not in seen:
            languages.append({"id": key, "label": LABELS.get(key, label)})
            seen.add(key)
    return "reported", languages, annotations


def insert_languages(connection, record):
    raw = record.get("implementation_languages")
    state, languages, annotations = parse_languages(raw)
    project_id = record["id"]
    connection.execute("INSERT OR REPLACE INTO project_language_records VALUES (?, ?, ?, ?)",
                       (project_id, raw, state, json.dumps(annotations, ensure_ascii=False)))
    connection.execute("DELETE FROM project_languages WHERE project_id=?", (project_id,))
    connection.executemany("INSERT INTO project_languages VALUES (?, ?, ?, ?)",
                          [(project_id, item["id"], item["label"], position)
                           for position, item in enumerate(languages)])


def language_predicate(language, project_column="j.project_id"):
    language = validate_language(language)
    if language is None:
        return "1=1", []
    if isinstance(language, tuple):
        predicates = [language_predicate(value, project_column) for value in language]
        return "(" + " OR ".join(item[0] for item in predicates) + ")", [value for item in predicates for value in item[1]]
    if language in SPECIAL_LANGUAGES:
        return f"{project_column} IN (SELECT project_id FROM project_language_records WHERE state=?)", [SPECIAL_LANGUAGES[language][0]]
    return f"{project_column} IN (SELECT project_id FROM project_languages WHERE language=?)", [language]


def project_in_language(connection, project_id, language):
    if language is None:
        return True
    condition, values = language_predicate(language, "id")
    return connection.execute(f"SELECT 1 FROM projects WHERE id=? AND {condition}", [project_id, *values]).fetchone() is not None


def project_language_metadata(connection, project_id):
    record = connection.execute("SELECT raw,state,annotations FROM project_language_records WHERE project_id=?", (project_id,)).fetchone()
    if record is None:
        return None
    languages = [{"id": row[0], "label": row[1]} for row in connection.execute(
        "SELECT language,label FROM project_languages WHERE project_id=? ORDER BY position", (project_id,))]
    return {"raw": record[0], "state": record[1], "annotations": json.loads(record[2]), "languages": languages}


class LanguageOption(TypedDict):
    id: str
    label: str
    count: int


def language_options(connection):
    # Prefer the most frequent recorded spelling for labels outside the small
    # canonical list; the exact filter key is casefolded in every case.
    options: dict[str, LanguageOption] = {}
    for key, label, count in connection.execute("""SELECT language,label,count(*) FROM project_languages
            GROUP BY language,label ORDER BY language,count(*) DESC,label"""):
        item = options.setdefault(key, {"id": key, "label": label, "count": 0})
        item["count"] += count
    for key, (state, label) in SPECIAL_LANGUAGES.items():
        count = connection.execute("SELECT count(*) FROM project_language_records WHERE state=?", (state,)).fetchone()[0]
        if count:
            options[key] = {"id": key, "label": label, "count": count}
    return tuple(options.values())


def load_language_options(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        return language_options(connection)


def suggest_languages(options, query):
    if not isinstance(query, str) or len(query) > 200 or "\x00" in query:
        raise ValueError("Use at most 200 characters to find a language.")
    term = language_key(query)
    matches = [item for item in options if term in item["id"] or term in item["label"].casefold()]
    matches.sort(key=lambda item: (item["id"] != term, not item["id"].startswith(term), -item["count"], item["label"].casefold()))
    return {"languages": matches[:8], "total": len(matches), "has_more": len(matches) > 8}
