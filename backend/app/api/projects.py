from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import serialize as S
from app.db.base import get_db
from app.db.models import Project, TargetDomain
from app.scanner.domains import normalize_domain

router = APIRouter(prefix="/api/projects", tags=["projects"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    niche: Optional[str] = None
    keywords: Optional[str] = None
    language: Optional[str] = None


class ProjectPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    niche: Optional[str] = None
    keywords: Optional[str] = None
    language: Optional[str] = None


class TargetIn(BaseModel):
    domain: str
    label: Optional[str] = None


def get_project(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


@router.get("")
def list_projects(db: Session = Depends(get_db)):
    return [S.project(p) for p in db.scalars(select(Project).order_by(Project.name))]


@router.post("", status_code=201)
def create_project(body: ProjectIn, db: Session = Depends(get_db)):
    p = Project(**body.model_dump())
    db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A project with this name already exists")
    return S.project(p)


@router.get("/{project_id}")
def read_project(project_id: int, db: Session = Depends(get_db)):
    p = get_project(db, project_id)
    d = S.project(p)
    d["target_domains"] = [S.target(t) for t in p.target_domains]
    return d


@router.patch("/{project_id}")
def update_project(project_id: int, body: ProjectPatch, db: Session = Depends(get_db)):
    p = get_project(db, project_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A project with this name already exists")
    return S.project(p)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    db.delete(get_project(db, project_id))
    db.commit()


@router.post("/{project_id}/targets", status_code=201)
def add_target(project_id: int, body: TargetIn, db: Session = Depends(get_db)):
    get_project(db, project_id)
    dom = normalize_domain(body.domain)
    if not dom:
        raise HTTPException(422, "Invalid domain")
    t = TargetDomain(project_id=project_id, domain=dom, label=body.label)
    db.add(t)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Target already exists")
    return S.target(t)


@router.delete("/{project_id}/targets/{target_id}", status_code=204)
def delete_target(project_id: int, target_id: int, db: Session = Depends(get_db)):
    t = db.get(TargetDomain, target_id)
    if not t or t.project_id != project_id:
        raise HTTPException(404, "Target not found")
    db.delete(t)
    db.commit()
