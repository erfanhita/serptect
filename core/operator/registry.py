"""
SerpTect — Persistent Project Registry
Tracks and manages client project identities, statuses, and workflow lifecycles.
"""

import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional

from core.intake.models import ProjectBrief


@dataclass
class ProjectRecord:
    project_id: str
    client_slug: str
    brand_name_fa: str
    brand_name_en: str
    primary_domain: str
    business_models: List[str]
    status: str = "ONBOARDED"  # ONBOARDED | IN_PROGRESS | AUDITED | STRATEGY_READY | DELIVERED
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_active_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    current_stage: str = "WF-01"
    completed_workflows: List[str] = field(default_factory=list)
    active_deliverable_version: int = 1
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectRecord":
        return cls(
            project_id=data.get("project_id", ""),
            client_slug=data.get("client_slug", ""),
            brand_name_fa=data.get("brand_name_fa", ""),
            brand_name_en=data.get("brand_name_en", ""),
            primary_domain=data.get("primary_domain", ""),
            business_models=data.get("business_models", ["ecommerce"]),
            status=data.get("status", "ONBOARDED"),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
            last_active_at=data.get("last_active_at", datetime.now(timezone.utc).isoformat()),
            current_stage=data.get("current_stage", "WF-01"),
            completed_workflows=data.get("completed_workflows", []),
            active_deliverable_version=int(data.get("active_deliverable_version", 1)),
            notes=data.get("notes", "")
        )


class ProjectRegistry:
    """Persistent catalog of all client projects inside SerpTect."""

    GENERIC_TOKENS = {
        "\u0641\u0631\u0648\u0634\u06af\u0627\u0647", "\u0633\u0627\u06cc\u062a", "\u0628\u0631\u0646\u062f", "\u0634\u0631\u06a9\u062a", "\u06a9\u0633\u0628\u200c\u0648\u06a9\u0627\u0631", "\u0622\u0646\u0644\u0627\u06cc\u0646", "\u0627\u06cc\u0646\u062a\u0631\u0646\u062a\u06cc",
        "\u067e\u0631\u0648\u0698\u0647", "\u06af\u0631\u0648\u0647", "\u062f\u0631", "\u0628\u0647", "\u0628\u0627", "\u0631\u0648", "\u0627\u0632", "\u0628\u0631\u0627\u06cc", "\u06a9\u0647", "\u0627\u06cc\u0646", "\u0622\u0646",
        "\u0648\u0636\u0639\u06cc\u062a", "\u0628\u06af\u0648", "\u0646\u0634\u0648\u0646", "\u0628\u062f\u0647", "\u0686\u0637\u0648\u0631\u0647",
        "shop", "store", "site", "brand", "company", "online", "project", "status"
    }

    def __init__(self, registry_file: Optional[Path] = None, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        if registry_file is None:
            self.registry_file = self.workspace_root / "data" / "projects_registry.json"
        else:
            self.registry_file = Path(registry_file).resolve()

        self.projects: Dict[str, ProjectRecord] = {}
        self.load()

    def load(self) -> None:
        """Loads registered projects from disk or auto-discovers existing tenants."""
        if self.registry_file.exists():
            try:
                with open(self.registry_file, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                    if isinstance(raw, dict):
                        for slug, item in raw.items():
                            if isinstance(item, dict):
                                self.projects[slug.lower()] = ProjectRecord.from_dict(item)
                return
            except Exception:
                pass

        self._auto_discover_existing_tenants()
        self.save()

    def _auto_discover_existing_tenants(self) -> None:
        """Discovers existing tenant folders in tenants/ (excluding _template)."""
        tenants_dir = self.workspace_root / "tenants"
        if not tenants_dir.exists():
            return

        for p in tenants_dir.iterdir():
            if p.is_dir() and not p.name.startswith(("_", ".")):
                brief_file = p / "project_brief.yaml"
                if brief_file.exists():
                    try:
                        import yaml
                        with open(brief_file, "r", encoding="utf-8") as bf:
                            brief_data = yaml.safe_load(bf)
                        if isinstance(brief_data, dict):
                            slug = str(brief_data.get("client_slug", p.name)).strip().lower()
                            b_prof = brief_data.get("business_profile", {})
                            record = ProjectRecord(
                                project_id=str(brief_data.get("project_id", f"prj_{slug}_001")),
                                client_slug=slug,
                                brand_name_fa=b_prof.get("brand_name_fa", slug),
                                brand_name_en=b_prof.get("brand_name_en", slug),
                                primary_domain=b_prof.get("primary_domain", f"https://{slug}.local"),
                                business_models=b_prof.get("business_models", ["ecommerce"]),
                                status="DELIVERED" if (p / "reports" / "seo_deliverable_report.md").exists() else "ONBOARDED",
                                current_stage="DELIVERED" if (p / "reports" / "seo_deliverable_report.md").exists() else "WF-01",
                                completed_workflows=["WF-01", "WF-04", "WF-08", "WF-18"] if (p / "reports" / "seo_deliverable_report.md").exists() else ["WF-01"]
                            )
                            self.projects[slug] = record
                    except Exception:
                        pass

    def save(self) -> None:
        """Atomically saves the project registry to disk."""
        self.registry_file.parent.mkdir(parents=True, exist_ok=True)
        temp_file = self.registry_file.with_suffix(".tmp")
        payload = {slug: rec.to_dict() for slug, rec in self.projects.items()}
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        temp_file.replace(self.registry_file)

    def register(self, brief: ProjectBrief, status: str = "ONBOARDED", stage: str = "WF-01") -> ProjectRecord:
        """Registers a newly onboarded project or updates an existing record."""
        slug = brief.client_slug.strip().lower()
        now_str = datetime.now(timezone.utc).isoformat()
        record = ProjectRecord(
            project_id=brief.project_id,
            client_slug=slug,
            brand_name_fa=brief.business_profile.brand_name_fa,
            brand_name_en=brief.business_profile.brand_name_en,
            primary_domain=brief.business_profile.primary_domain,
            business_models=brief.business_profile.business_models,
            status=status,
            created_at=now_str,
            last_active_at=now_str,
            current_stage=stage,
            completed_workflows=["WF-01"]
        )
        self.projects[slug] = record
        self.save()
        return record

    def get(self, slug_or_id: str) -> Optional[ProjectRecord]:
        """Gets a project record by slug or project_id."""
        clean = slug_or_id.strip().lower()
        if clean in self.projects:
            return self.projects[clean]
        for rec in self.projects.values():
            if rec.project_id.lower() == clean:
                return rec
        return None

    def list_all(self) -> List[ProjectRecord]:
        """Returns all registered projects sorted by last_active_at."""
        return sorted(self.projects.values(), key=lambda r: r.last_active_at, reverse=True)

    def update_status(
        self,
        slug: str,
        status: Optional[str] = None,
        stage: Optional[str] = None,
        completed_workflows: Optional[List[str]] = None,
        version: Optional[int] = None
    ) -> Optional[ProjectRecord]:
        """Updates project status, current stage, and completed workflows."""
        rec = self.get(slug)
        if not rec:
            return None

        if status:
            rec.status = status
        if stage:
            rec.current_stage = stage
        if completed_workflows:
            for wf in completed_workflows:
                if wf not in rec.completed_workflows:
                    rec.completed_workflows.append(wf)
        if version is not None:
            rec.active_deliverable_version = version

        rec.last_active_at = datetime.now(timezone.utc).isoformat()
        self.save()
        return rec

    def find_matching_project(self, query: str) -> List[ProjectRecord]:
        """
        Finds matching projects based on query (slug, brand_fa, brand_en, domain).
        Prioritizes exact substring matches, then highest token overlap score.
        """
        q = query.strip().lower()
        exact_matches = []
        token_matches = []

        q_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", q)) - self.GENERIC_TOKENS

        for rec in self.projects.values():
            slug_l = rec.client_slug.lower()
            dom_l = rec.primary_domain.lower()
            brand_fa_l = rec.brand_name_fa.lower()
            brand_en_l = (rec.brand_name_en or "").lower()

            # Exact equality
            if q == slug_l or q == rec.project_id.lower():
                return [rec]

            # Substring containment
            if brand_fa_l and brand_fa_l in q:
                exact_matches.append(rec)
                continue
            if slug_l and slug_l in q:
                exact_matches.append(rec)
                continue
            if brand_en_l and brand_en_l in q and len(brand_en_l) > 3:
                exact_matches.append(rec)
                continue

            dom_clean = dom_l.replace("https://", "").replace("http://", "").rstrip("/")
            if dom_clean and dom_clean in q:
                exact_matches.append(rec)
                continue

            # Token overlap scoring
            fa_tokens = set(re.findall(r"[\w\u0600-\u06FF]+", brand_fa_l)) - self.GENERIC_TOKENS
            en_tokens = set(re.findall(r"[\w]+", brand_en_l))
            slug_tokens = set(re.findall(r"[\w]+", slug_l))
            all_rec_tokens = fa_tokens | en_tokens | slug_tokens

            overlap = q_tokens.intersection(all_rec_tokens)
            if overlap:
                token_matches.append((len(overlap), rec))

        if exact_matches:
            return exact_matches

        if token_matches:
            token_matches.sort(key=lambda x: x[0], reverse=True)
            max_score = token_matches[0][0]
            top_matches = [rec for score, rec in token_matches if score == max_score]
            return top_matches

        return []

    def exists(self, slug: str) -> bool:
        """Returns True if the tenant slug is registered."""
        return slug.strip().lower() in self.projects
