"""
Content Production Lifecycle State Machine & Backlog Management
Stages:
IDEA -> RESEARCH -> BRIEF_READY -> WAITING_FOR_WRITER -> DRAFTING ->
CONTENT_REVIEW -> SEO_REVIEW -> APPROVED -> READY_TO_PUBLISH -> PUBLISHED -> UPDATE_REQUIRED
"""
from enum import Enum
from typing import Dict, Any, List, Optional


class ContentStatus(str, Enum):
    IDEA = "IDEA"
    RESEARCH = "RESEARCH"
    BRIEF_READY = "BRIEF_READY"
    WAITING_FOR_WRITER = "WAITING_FOR_WRITER"
    DRAFTING = "DRAFTING"
    CONTENT_REVIEW = "CONTENT_REVIEW"
    SEO_REVIEW = "SEO_REVIEW"
    APPROVED = "APPROVED"
    READY_TO_PUBLISH = "READY_TO_PUBLISH"
    PUBLISHED = "PUBLISHED"
    UPDATE_REQUIRED = "UPDATE_REQUIRED"


class ContentManager:
    LIFECYCLE_ORDER = [
        ContentStatus.IDEA,
        ContentStatus.RESEARCH,
        ContentStatus.BRIEF_READY,
        ContentStatus.WAITING_FOR_WRITER,
        ContentStatus.DRAFTING,
        ContentStatus.CONTENT_REVIEW,
        ContentStatus.SEO_REVIEW,
        ContentStatus.APPROVED,
        ContentStatus.READY_TO_PUBLISH,
        ContentStatus.PUBLISHED,
        ContentStatus.UPDATE_REQUIRED,
    ]

    @classmethod
    def can_transition(cls, current: str, target: str) -> bool:
        try:
            curr_enum = ContentStatus(current.upper())
            target_enum = ContentStatus(target.upper())
            if curr_enum == target_enum:
                return True
            # Allow forward step, reject backward unless revision/update
            curr_idx = cls.LIFECYCLE_ORDER.index(curr_enum)
            target_idx = cls.LIFECYCLE_ORDER.index(target_enum)
            if target_idx == curr_idx + 1:
                return True
            # Allow review rejection back to drafting
            if curr_enum in (ContentStatus.CONTENT_REVIEW, ContentStatus.SEO_REVIEW) and target_enum == ContentStatus.DRAFTING:
                return True
            # Allow published to update_required
            if curr_enum == ContentStatus.PUBLISHED and target_enum == ContentStatus.UPDATE_REQUIRED:
                return True
            # Allow update_required back to drafting
            if curr_enum == ContentStatus.UPDATE_REQUIRED and target_enum == ContentStatus.DRAFTING:
                return True
            return False
        except ValueError:
            return False
