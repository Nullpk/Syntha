"""Import declarative workflows and instruction-only SKILL.md files."""
import hashlib
import json
import re
import time
import uuid
import yaml
from nexus_ai.forge.skill_compiler import CompiledSkill, SkillParameter, SkillStatus
from nexus_ai.tools.registry import tool_registry


def parse_package(content, filename, registry):
    if not isinstance(content, str) or len(content.encode('utf-8')) > 131072:
        raise ValueError('Skill files must be UTF-8 text smaller than 128 KiB.')
    digest = hashlib.sha256(content.encode('utf-8')).hexdigest()
    if filename.lower().endswith('.md'):
        match = re.match(r'\A---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)\Z', content, re.S)
        if not match:
            raise ValueError('SKILL.md requires YAML frontmatter with name and description.')
        metadata = yaml.safe_load(match.group(1))
        if not isinstance(metadata, dict):
            raise ValueError('Skill metadata must be an object.')
        instructions = match.group(2).strip()
        if not instructions or len(instructions) > 5000:
            raise ValueError('Skill instructions must contain 1–5000 characters.')
        tools = metadata.get('required_tools', [])
        skill = CompiledSkill(id='preview',name=metadata.get('name', ''),
            description=metadata.get('description', ''),instructions=instructions,
            required_tools=tools,skill_type='instructions',status=SkillStatus.DISABLED)
    elif filename.lower().endswith('.json'):
        data = json.loads(content)
        if not isinstance(data, dict) or data.get('format') != 'nexus-skill-v1':
            raise ValueError('JSON skills require format: nexus-skill-v1.')
        allowed = {'format','name','description','version','domain','inputs','required_tools','execution_steps'}
        if set(data) - allowed:
            raise ValueError('Unsupported package fields. Install hooks and bundled scripts are not supported.')
        skill = CompiledSkill(id='preview', status=SkillStatus.DISABLED,
            **{k:v for k,v in data.items() if k != 'format'})
        if not skill.execution_steps or len(skill.execution_steps) > 40:
            raise ValueError('A workflow needs 1–40 execution steps.')
        used = set(skill.required_tools)
        for step in skill.execution_steps:
            if set(step) - {'action','tool','template_parameters'} or not isinstance(step.get('tool'), str) or not step['tool']:
                raise ValueError('Each workflow step requires a tool and declarative template_parameters.')
            params = step.get('template_parameters', {})
            if not isinstance(params, dict):
                raise ValueError('Step template_parameters must be an object.')
            tool = tool_registry.get_tool(step['tool'])
            if tool:
                missing_parameters = [p.name for p in tool.parameters if p.required and p.name not in params]
                if missing_parameters:
                    raise ValueError('Workflow step is missing required arguments: ' + ', '.join(missing_parameters))
            for name in re.findall(r'\{\{\s*([A-Za-z0-9_]+)\s*\}\}', json.dumps(params)):
                if name not in skill.inputs:
                    raise ValueError(f'Undeclared skill input: {name}')
            used.add(step['tool'])
        skill.required_tools = sorted(used)
    else:
        raise ValueError('Choose a Nexus skill .json file or SKILL.md. Archives are not supported.')
    if not skill.name.strip() or len(skill.name) > 120 or not skill.description.strip() or len(skill.description) > 2000:
        raise ValueError('Provide a name (1–120 characters) and description (1–2000 characters).')
    missing = [name for name in skill.required_tools if tool_registry.get_tool(name) is None]
    permissions = set()
    for name in skill.required_tools:
        tool = tool_registry.get_tool(name)
        if tool:
            permissions.update(tool.required_permissions)
    skill.permissions = sorted(permissions)
    skill.package_sha256 = digest
    duplicate = next((s.id for s in registry.list_skills() if s.package_sha256 == digest), None)
    return skill, {'missing_tools':missing,'duplicate_id':duplicate,'sha256':digest,
                   'permissions':skill.permissions,'skill':skill.model_dump()}


def install_package(content, filename, expected_sha256, registry):
    skill, preview = parse_package(content, filename, registry)
    if preview['sha256'] != expected_sha256:
        raise ValueError('The package changed after preview. Preview it again.')
    if preview['duplicate_id']:
        raise ValueError('This exact skill package is already installed.')
    skill.id = 'skill_' + uuid.uuid4().hex[:12]
    skill.created_at = time.time()
    registry.save_skill(skill)
    return skill


def set_skill_enabled(skill_id, enabled, registry):
    skill = registry.get_skill(skill_id)
    if skill is None:
        raise ValueError('Skill not found.')
    if enabled:
        missing = [name for name in skill.required_tools if tool_registry.get_tool(name) is None]
        if missing:
            raise ValueError('Required tools are unavailable: ' + ', '.join(missing))
    updated = skill.model_copy(update={'status':SkillStatus.ACTIVE if enabled else SkillStatus.DISABLED})
    registry.save_skill(updated)
    return updated


def active_instructions(registry, max_chars=6000):
    chunks = []
    used = 0
    for skill in registry.list_skills():
        if skill.status != SkillStatus.ACTIVE or skill.skill_type != 'instructions':
            continue
        if any(tool_registry.get_tool(name) is None for name in skill.required_tools):
            continue
        text = f'[{skill.name}] {skill.description[:500]}\n{skill.instructions}'
        if used + len(text) > max_chars:
            continue
        chunks.append(text)
        used += len(text)
    return '\n\n'.join(chunks)
