"""SQLite schema. Changes to these models need an Alembic migration
(``alembic revision --autogenerate -m "..."`` from the backend folder)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    niche: Mapped[Optional[str]] = mapped_column(String(200))
    # Comma separated keywords used for topical relevance and query generation
    keywords: Mapped[Optional[str]] = mapped_column(Text)
    language: Mapped[Optional[str]] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    target_domains: Mapped[list["TargetDomain"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    domains: Mapped[list["DiscoveredDomain"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    backlinks: Mapped[list["Backlink"]] = relationship(back_populates="project", cascade="all, delete-orphan")

    @property
    def keyword_list(self) -> list[str]:
        return [k.strip().lower() for k in (self.keywords or "").split(",") if k.strip()]


class TargetDomain(Base):
    """A website you own and want backlinks for."""

    __tablename__ = "target_domains"
    __table_args__ = (UniqueConstraint("project_id", "domain", name="uq_target_project_domain"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    domain: Mapped[str] = mapped_column(String(255))
    label: Mapped[Optional[str]] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    project: Mapped[Project] = relationship(back_populates="target_domains")


class DiscoveredDomain(Base):
    __tablename__ = "discovered_domains"
    __table_args__ = (
        UniqueConstraint("project_id", "domain", name="uq_discovered_project_domain"),
        Index("ix_discovered_status", "status"),
        Index("ix_discovered_opp_status", "opportunity_status"),
        Index("ix_discovered_category", "category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    source: Mapped[str] = mapped_column(String(32), default="manual")  # manual|import|commoncrawl|query
    # Scan lifecycle: new|queued|scanning|scanned|failed|blocked
    status: Mapped[str] = mapped_column(String(16), default="new")
    category: Mapped[Optional[str]] = mapped_column(String(100))
    niche: Mapped[Optional[str]] = mapped_column(String(100))
    saved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # Outreach pipeline: none|prospect|contacted|negotiating|accepted|published|rejected|not_suitable
    opportunity_status: Mapped[str] = mapped_column(String(20), default="none")
    contact_name: Mapped[Optional[str]] = mapped_column(String(200))
    contact_email: Mapped[Optional[str]] = mapped_column(String(320))
    contact_url: Mapped[Optional[str]] = mapped_column(String(2048))
    publishing_requirements: Mapped[Optional[str]] = mapped_column(Text)
    latest_score: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    latest_spam_risk: Mapped[Optional[str]] = mapped_column(String(10))
    opportunity_count: Mapped[int] = mapped_column(Integer, default=0)
    last_scanned_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    project: Mapped[Project] = relationship(back_populates="domains")
    scans: Mapped[list["ScanResult"]] = relationship(
        back_populates="domain", cascade="all, delete-orphan", order_by="ScanResult.id.desc()"
    )
    opportunities: Mapped[list["PublishingOpportunity"]] = relationship(
        back_populates="domain", cascade="all, delete-orphan"
    )
    quality_scores: Mapped[list["QualityScore"]] = relationship(
        back_populates="domain", cascade="all, delete-orphan", order_by="QualityScore.id.desc()"
    )
    history: Mapped[list["ScanHistory"]] = relationship(back_populates="domain", cascade="all, delete-orphan")
    notes: Mapped[list["Note"]] = relationship(back_populates="domain", cascade="all, delete-orphan")


class ScanResult(Base):
    """One scan of one domain. Fields left NULL mean 'unavailable'."""

    __tablename__ = "scan_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    domain_id: Mapped[int] = mapped_column(ForeignKey("discovered_domains.id", ondelete="CASCADE"), index=True)
    scanned_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    final_url: Mapped[Optional[str]] = mapped_column(String(2048))
    http_status: Mapped[Optional[int]] = mapped_column(Integer)
    https_available: Mapped[Optional[bool]] = mapped_column(Boolean)
    response_ms: Mapped[Optional[int]] = mapped_column(Integer)
    title: Mapped[Optional[str]] = mapped_column(Text)
    meta_description: Mapped[Optional[str]] = mapped_column(Text)
    language: Mapped[Optional[str]] = mapped_column(String(16))
    language_source: Mapped[Optional[str]] = mapped_column(String(32))
    country: Mapped[Optional[str]] = mapped_column(String(8))
    country_source: Mapped[Optional[str]] = mapped_column(String(32))
    category: Mapped[Optional[str]] = mapped_column(String(100))
    robots_txt_found: Mapped[Optional[bool]] = mapped_column(Boolean)
    robots_allows_crawl: Mapped[Optional[bool]] = mapped_column(Boolean)
    meta_noindex: Mapped[Optional[bool]] = mapped_column(Boolean)
    sitemap_found: Mapped[Optional[bool]] = mapped_column(Boolean)
    sitemap_url_count: Mapped[Optional[int]] = mapped_column(Integer)
    dns_resolves: Mapped[Optional[bool]] = mapped_column(Boolean)
    ip_addresses: Mapped[Optional[list[str]]] = mapped_column(JSON)
    registration_date: Mapped[Optional[str]] = mapped_column(String(40))
    registrar: Mapped[Optional[str]] = mapped_column(String(255))
    rdap_status: Mapped[Optional[str]] = mapped_column(String(40))
    contact_emails: Mapped[Optional[list[str]]] = mapped_column(JSON)
    contact_pages: Mapped[Optional[list[str]]] = mapped_column(JSON)
    social_links: Mapped[Optional[list[str]]] = mapped_column(JSON)
    guideline_pages: Mapped[Optional[list[str]]] = mapped_column(JSON)
    internal_pages_count: Mapped[Optional[int]] = mapped_column(Integer)
    external_links_count: Mapped[Optional[int]] = mapped_column(Integer)
    pages_fetched: Mapped[int] = mapped_column(Integer, default=0)
    rendered_with_browser: Mapped[bool] = mapped_column(Boolean, default=False)
    blocked_reason: Mapped[Optional[str]] = mapped_column(Text)
    error: Mapped[Optional[str]] = mapped_column(Text)
    # Extra signals used by the quality analyzer (word counts, policy pages, ...)
    signals: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON)

    domain: Mapped[DiscoveredDomain] = relationship(back_populates="scans")


class PublishingOpportunity(Base):
    __tablename__ = "publishing_opportunities"
    __table_args__ = (
        UniqueConstraint("domain_id", "url", name="uq_opportunity_domain_url"),
        Index("ix_opportunity_type", "opportunity_type"),
        Index("ix_opportunity_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    domain_id: Mapped[int] = mapped_column(ForeignKey("discovered_domains.id", ondelete="CASCADE"), index=True)
    scan_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scan_results.id", ondelete="SET NULL"))
    url: Mapped[str] = mapped_column(String(2048))
    page_title: Mapped[Optional[str]] = mapped_column(Text)
    # guest_post|editorial|resource_page|directory|community|partnership|unknown
    opportunity_type: Mapped[str] = mapped_column(String(32), default="unknown")
    # yes|no|unclear  (based on verified page content, not keyword presence)
    accepts_submissions: Mapped[str] = mapped_column(String(10), default="unclear")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_only: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence: Mapped[Optional[list[str]]] = mapped_column(JSON)
    requirements: Mapped[Optional[list[str]]] = mapped_column(JSON)
    contact_email: Mapped[Optional[str]] = mapped_column(String(320))
    # Your workflow: new|saved|contacted|submitted|published|rejected|ignored
    status: Mapped[str] = mapped_column(String(16), default="new")
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    domain: Mapped[DiscoveredDomain] = relationship(back_populates="opportunities")
    notes: Mapped[list["Note"]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")


class QualityScore(Base):
    """Backlink Hunter's own score. Not Moz DA/PA, Ahrefs DR or any Google metric."""

    __tablename__ = "quality_scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    domain_id: Mapped[int] = mapped_column(ForeignKey("discovered_domains.id", ondelete="CASCADE"), index=True)
    scan_id: Mapped[Optional[int]] = mapped_column(ForeignKey("scan_results.id", ondelete="SET NULL"))
    score: Mapped[int] = mapped_column(Integer)
    spam_score: Mapped[int] = mapped_column(Integer)
    spam_risk: Mapped[str] = mapped_column(String(10))  # low|medium|high
    factors: Mapped[dict[str, Any]] = mapped_column(JSON)
    spam_flags: Mapped[Optional[list[str]]] = mapped_column(JSON)
    unavailable: Mapped[Optional[list[str]]] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(16), default="1")
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    domain: Mapped[DiscoveredDomain] = relationship(back_populates="quality_scores")


class Backlink(Base):
    __tablename__ = "backlinks"
    __table_args__ = (Index("ix_backlink_status", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    target_domain_id: Mapped[Optional[int]] = mapped_column(ForeignKey("target_domains.id", ondelete="SET NULL"))
    source_url: Mapped[str] = mapped_column(String(2048))
    target_url: Mapped[str] = mapped_column(String(2048))
    anchor_text: Mapped[Optional[str]] = mapped_column(Text)
    expected_rel: Mapped[str] = mapped_column(String(16), default="dofollow")  # dofollow|nofollow|sponsored|ugc
    # pending|active|missing|wrong_target|rel_changed|unreachable|blocked
    status: Mapped[str] = mapped_column(String(16), default="pending")
    actual_rel: Mapped[Optional[str]] = mapped_column(String(64))
    actual_anchor: Mapped[Optional[str]] = mapped_column(Text)
    actual_href: Mapped[Optional[str]] = mapped_column(String(2048))
    last_http_status: Mapped[Optional[int]] = mapped_column(Integer)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64))
    page_changed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    first_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    project: Mapped[Project] = relationship(back_populates="backlinks")
    checks: Mapped[list["BacklinkCheck"]] = relationship(
        back_populates="backlink", cascade="all, delete-orphan", order_by="BacklinkCheck.id.desc()"
    )
    notes: Mapped[list["Note"]] = relationship(back_populates="backlink", cascade="all, delete-orphan")


class BacklinkCheck(Base):
    __tablename__ = "backlink_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    backlink_id: Mapped[int] = mapped_column(ForeignKey("backlinks.id", ondelete="CASCADE"), index=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    status: Mapped[str] = mapped_column(String(16))
    http_status: Mapped[Optional[int]] = mapped_column(Integer)
    link_found: Mapped[bool] = mapped_column(Boolean, default=False)
    rel: Mapped[Optional[str]] = mapped_column(String(64))
    anchor: Mapped[Optional[str]] = mapped_column(Text)
    href: Mapped[Optional[str]] = mapped_column(String(2048))
    content_hash: Mapped[Optional[str]] = mapped_column(String(64))
    page_changed: Mapped[bool] = mapped_column(Boolean, default=False)
    message: Mapped[Optional[str]] = mapped_column(Text)

    backlink: Mapped[Backlink] = relationship(back_populates="checks")


class ScanHistory(Base):
    __tablename__ = "scan_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    domain_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("discovered_domains.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[Optional[str]] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="scan")  # scan|monitor|discovery
    status: Mapped[str] = mapped_column(String(16))  # ok|failed|blocked
    message: Mapped[Optional[str]] = mapped_column(Text)
    pages_fetched: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    domain: Mapped[Optional[DiscoveredDomain]] = relationship(back_populates="history")


class Note(Base):
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    domain_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("discovered_domains.id", ondelete="CASCADE"), index=True
    )
    opportunity_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("publishing_opportunities.id", ondelete="CASCADE"), index=True
    )
    backlink_id: Mapped[Optional[int]] = mapped_column(ForeignKey("backlinks.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    domain: Mapped[Optional[DiscoveredDomain]] = relationship(back_populates="notes")
    opportunity: Mapped[Optional[PublishingOpportunity]] = relationship(back_populates="notes")
    backlink: Mapped[Optional[Backlink]] = relationship(back_populates="notes")


class AppSetting(Base):
    """Small key/value store (for example: whether bulk scanning is unlocked)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
