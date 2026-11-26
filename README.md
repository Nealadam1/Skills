# Skills

Personal Claude Code skills.

| Skill | Use |
|---|---|
| [deslop](deslop/SKILL.md) | `/deslop <path>` - audit and remove AI-generated slop from a module, behavior-preserving |

## Install

Clone and link each skill into your user skills folder:

```bash
git clone https://github.com/Nealadam1/Skills.git ~/code/skills
mkdir -p ~/.claude/skills
ln -s ~/code/skills/deslop ~/.claude/skills/deslop
```

For a single project, link into `<project>/.claude/skills/` instead.
