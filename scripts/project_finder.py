"""Small, immutable project catalog for literal name and repository lookup."""

from contextlib import closing
from dataclasses import dataclass

from search_core import connect_database


@dataclass(frozen=True, slots=True)
class ProjectOption:
    id: int
    name: str | None
    repo_url: str | None
    normalized_name: str
    normalized_repo: str


def load_project_options(database):
    with closing(connect_database(database)) as connection:
        return tuple(ProjectOption(row["id"], row["name"], row["repo_url"],
                                   (row["name"] or "").casefold(),
                                   (row["repo_url"] or "").casefold())
                     for row in connection.execute("SELECT id, name, repo_url FROM projects"))


def project_rank(project, term):
    if project.normalized_name == term:
        return 0
    return 1 if project.normalized_name.startswith(term) else 2


def suggest_projects(options, query):
    term = query.strip()
    if not 2 <= len(term) <= 200 or "\x00" in query:
        raise ValueError("Enter between 2 and 200 characters for a project name or repository URL.")
    term = term.casefold()
    matches = [project for project in options
               if term in project.normalized_name or term in project.normalized_repo]
    matches.sort(key=lambda project: (project_rank(project, term), project.normalized_name, project.id))
    return {"projects": [{"id": project.id, "name": project.name, "repo_url": project.repo_url}
                         for project in matches[:8]],
            "total": len(matches), "has_more": len(matches) > 8}
