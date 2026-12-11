# Skills Interface (`skills/`)

This repository ships **without** proprietary or personal operational skills.

Each skill lives in its own subdirectory under `skills/<skill-slug>/` and contains a `SKILL.md` file with YAML frontmatter:

```markdown
---
name: sample-seo-check
description: Example educational skill demonstrating the SkillRegistry contract.
category: general
---
```

You can also point `SERPTECT_GLOBAL_SKILLS_DIR` to an external read-only skills directory at runtime if needed.
