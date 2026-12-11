"""
Workflow Orchestration, Selective Re-run & Recovery Use Cases
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from core.pipeline import SEOPipeline
from core.db.repository import WorkflowRepository, AuditRepository


class WorkflowUseCases:
    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.wf_repo = WorkflowRepository(workspace_root=self.workspace_root)
        self.audit_repo = AuditRepository(workspace_root=self.workspace_root)

    def run_workflow(self, client_slug: str, force_rerun: bool = False, mock_crawl: bool = True) -> Dict[str, Any]:
        pipeline = SEOPipeline(
            workspace_root=self.workspace_root,
            client_slug=client_slug,
            mock_crawl=mock_crawl,
            force_rerun=force_rerun
        )
        summary = pipeline.execute()

        run_id = f"run_{client_slug}_{int(Path.cwd().stat().st_mtime)}"
        self.wf_repo.record_run(
            run_id=run_id,
            tenant_slug=client_slug,
            project_id=f"prj_{client_slug}_001",
            status="COMPLETED" if summary.get("failed", 0) == 0 else "FAILED",
            summary=summary
        )

        for task_id, res in summary.get("task_results", {}).items():
            self.wf_repo.record_stage(
                run_id=run_id,
                stage_id=task_id,
                status=res.get("status", "COMPLETED"),
                output={"output_keys": res.get("output_keys", [])}
            )

        self.audit_repo.log(client_slug, "APPLICATION", "RUN_WORKFLOW", "SUCCESS", {
            "executed": summary.get("executed"),
            "resumed": summary.get("resumed_from_checkpoint"),
            "failed": summary.get("failed")
        })

        return {
            "status": "SUCCESS",
            "run_id": run_id,
            "client_slug": client_slug,
            "pipeline_summary": summary
        }

    def run_selective_stage(self, client_slug: str, stage_id: str, force: bool = True) -> Dict[str, Any]:
        """
        Executes selective re-run:
        - If stage_id is WF-08 (Keyword Strategy): WF-08 and downstream WF-18 run; WF-01 and WF-04 are skipped from checkpoint!
        - If stage_id is WF-04 (Technical Audit): WF-04 and downstream WF-18 run; WF-08 is preserved!
        """
        clean_slug = client_slug.lower().strip()
        pipeline = SEOPipeline(
            workspace_root=self.workspace_root,
            client_slug=clean_slug,
            mock_crawl=True,
            force_rerun=False
        )

        # Checkpoint selective invalidation
        ckpt_path = self.workspace_root / "tenants" / clean_slug / "checkpoints" / "run_checkpoint.json"
        if ckpt_path.exists():
            try:
                ckpt_data = json.loads(ckpt_path.read_text(encoding="utf-8"))
                # Remove target stage and its downstream dependencies
                if stage_id == "WF-08":
                    ckpt_data.get("completed_tasks", {}).pop("WF-08", None)
                    ckpt_data.get("completed_tasks", {}).pop("WF-18", None)
                elif stage_id == "WF-04":
                    ckpt_data.get("completed_tasks", {}).pop("WF-04", None)
                    ckpt_data.get("completed_tasks", {}).pop("WF-18", None)
                elif stage_id == "WF-01":
                    ckpt_data["completed_tasks"] = {}

                ckpt_path.write_text(json.dumps(ckpt_data, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

        summary = pipeline.execute()
        return {
            "status": "SUCCESS",
            "selective_stage": stage_id,
            "client_slug": clean_slug,
            "summary": summary
        }

    def resume_failed_workflow(self, client_slug: str) -> Dict[str, Any]:
        return self.run_workflow(client_slug=client_slug, force_rerun=False, mock_crawl=True)

    def get_workflow_history(self, client_slug: str) -> Dict[str, Any]:
        stages = self.wf_repo.get_stages(run_id=f"run_{client_slug}")
        ckpt_path = self.workspace_root / "tenants" / client_slug / "checkpoints" / "run_checkpoint.json"
        ckpt_data = {}
        if ckpt_path.exists():
            try:
                ckpt_data = json.loads(ckpt_path.read_text(encoding="utf-8"))
            except Exception:
                pass

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "active_checkpoint": ckpt_data,
            "recorded_stages": stages
        }

    def get_pipeline_state(self, client_slug: str) -> Dict[str, Any]:
        ckpt_path = self.workspace_root / "tenants" / client_slug / "checkpoints" / "run_checkpoint.json"
        completed = []
        if ckpt_path.exists():
            try:
                d = json.loads(ckpt_path.read_text(encoding="utf-8"))
                completed = list(d.get("completed_tasks", {}).keys())
            except Exception:
                pass

        all_stages = ["WF-01", "WF-04", "WF-08", "WF-18"]
        stages_status = {}
        for s in all_stages:
            stages_status[s] = "COMPLETED" if s in completed else "PENDING"

        return {
            "status": "SUCCESS",
            "client_slug": client_slug,
            "stages_status": stages_status,
            "is_fully_completed": len(completed) == len(all_stages)
        }
