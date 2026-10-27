"""Import declarative workflows, instruction-only SKILL.md files, and Codex-style skill zip packages."""
import base64
import hashlib
import io
import json
import os
import re
import time
import uuid
import zipfile
import yaml
from nexus_ai.forge.skill_compiler import CompiledSkill, SkillParameter, SkillStatus
from nexus_ai.tools.registry import tool_registry


def _parse_markdown_skill(content: str, default_name: str = 'Imported Skill') -> tuple:
    match = re.match(r'\A---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)\Z', content, re.S)
    if not match:
        raise ValueError('SKILL.md requires YAML frontmatter with name and description.')
    try:
        metadata = yaml.safe_load(match.group(1))
    except Exception as e:
        raise ValueError(f'Invalid YAML frontmatter: {e}')
    if not isinstance(metadata, dict):
        raise ValueError('Skill metadata must be an object.')
    instructions = match.group(2).strip()
    if not instructions or len(instructions) > 25000:
        raise ValueError('Skill instructions must contain 1–25000 characters.')
    tools = metadata.get('required_tools') or metadata.get('tools') or []
    if isinstance(tools, str):
        tools = [tools]
    name = str(metadata.get('name') or default_name).strip()
    description = str(metadata.get('description') or '').strip()
    return name, description, tools, instructions


def _parse_workflow_json(data: dict) -> CompiledSkill:
    if not isinstance(data, dict) or data.get('format') != 'nexus-skill-v1':
        raise ValueError('JSON skills require format: nexus-skill-v1.')
    allowed = {'format', 'name', 'description', 'version', 'domain', 'inputs', 'required_tools', 'execution_steps'}
    if set(data) - allowed:
        raise ValueError('Unsupported package fields. Install hooks and bundled scripts are not supported.')
    skill = CompiledSkill(id='preview', status=SkillStatus.DISABLED,
        **{k: v for k, v in data.items() if k != 'format'})
    if not skill.execution_steps or len(skill.execution_steps) > 40:
        raise ValueError('A workflow needs 1–40 execution steps.')
    used = set(skill.required_tools)
    for step in skill.execution_steps:
        if set(step) - {'action', 'tool', 'template_parameters'} or not isinstance(step.get('tool'), str) or not step['tool']:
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
    return skill


def _parse_zip_package(content, filename):
    if isinstance(content, str):
        if ',' in content and ';base64' in content[:60]:
            content_str = content.split(';base64,', 1)[1]
        else:
            content_str = content
        try:
            zip_bytes = base64.b64decode(content_str)
        except Exception:
            raise ValueError('Invalid base64 encoding for zip archive.')
    elif isinstance(content, bytes):
        zip_bytes = content
    else:
        raise ValueError('Zip archive content must be a base64 string or bytes.')

    if len(zip_bytes) > 10485760:
        raise ValueError('Zip archive must be smaller than 10 MiB.')

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except Exception:
        raise ValueError('Invalid or corrupt zip archive.')

    total_uncompressed = 0
    safe_names = []
    for info in zf.infolist():
        norm_name = os.path.normpath(info.filename).replace('\\', '/')
        if norm_name.startswith(('/', '../')) or '/../' in norm_name or norm_name == '..':
            raise ValueError('Zip archive contains invalid or unsafe file paths.')
        total_uncompressed += info.file_size
        if total_uncompressed > 26214400:
            raise ValueError('Uncompressed archive size exceeds limit of 25 MiB.')
        if not info.is_dir():
            safe_names.append(info.filename)

    if not safe_names:
        raise ValueError('Zip archive is empty.')

    # Find the primary skill entry file
    skill_md_candidates = [n for n in safe_names if os.path.basename(n).lower() == 'skill.md']
    json_candidates = [n for n in safe_names if os.path.basename(n).lower() in ('skill.json', 'workflow.json') or n.lower().endswith('.json')]
    md_candidates = [n for n in safe_names if n.lower().endswith('.md')]

    if skill_md_candidates:
        main_entry = skill_md_candidates[0]
    elif json_candidates:
        main_entry = json_candidates[0]
    elif md_candidates:
        main_entry = md_candidates[0]
    else:
        raise ValueError('Zip archive must contain a SKILL.md or .json skill workflow file.')

    bundled_files = [os.path.normpath(n).replace('\\', '/') for n in safe_names]
    return zf, main_entry, zip_bytes, bundled_files


def parse_package(content, filename, registry):
    bundled_files = []
    if filename.lower().endswith('.zip'):
        zf, main_entry, raw_bytes, bundled_files = _parse_zip_package(content, filename)
        digest = hashlib.sha256(raw_bytes).hexdigest()
        entry_lower = main_entry.lower()

        if entry_lower.endswith('.json'):
            raw_text = zf.read(main_entry).decode('utf-8')
            try:
                data = json.loads(raw_text)
            except Exception as e:
                raise ValueError(f'Failed to parse {main_entry} as JSON: {e}')
            skill = _parse_workflow_json(data)
        else:
            raw_text = zf.read(main_entry).decode('utf-8', errors='replace')
            default_name = os.path.splitext(os.path.basename(filename))[0].replace('-', ' ').title()

            # Support both YAML frontmatter and Codex-style markdown headers
            match = re.match(r'\A---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)\Z', raw_text, re.S)
            if match:
                name, description, tools, instructions = _parse_markdown_skill(raw_text, default_name=default_name)
            else:
                instructions = raw_text.strip()
                header_match = re.search(r'^#\s+(.+)$', instructions, re.M)
                name = header_match.group(1).strip() if header_match else default_name
                non_headers = [l.strip() for l in instructions.splitlines() if l.strip() and not l.strip().startswith('#')]
                description = non_headers[0][:300] if non_headers else f"Codex skill: {name}"
                tools = []

            # Include supporting reference / documentation files from the zip
            extra_refs = []
            for fn in bundled_files:
                if fn == main_entry:
                    continue
                if any(fn.lower().endswith(ext) for ext in ('.md', '.txt', '.json', '.yaml', '.yml')):
                    try:
                        ref_content = zf.read(fn).decode('utf-8', errors='replace').strip()
                        if ref_content and len(ref_content) < 65536:
                            clean_name = os.path.basename(fn)
                            extra_refs.append(f"\n\n### Supporting Reference: {clean_name}\n{ref_content}")
                    except Exception:
                        pass

            if extra_refs:
                combined_refs = "".join(extra_refs)
                if len(instructions) + len(combined_refs) <= 25000:
                    instructions += combined_refs

            skill = CompiledSkill(
                id='preview',
                name=name,
                description=description,
                instructions=instructions,
                required_tools=tools,
                skill_type='instructions',
                status=SkillStatus.DISABLED
            )
    elif filename.lower().endswith('.md'):
        if not isinstance(content, str) or len(content.encode('utf-8')) > 131072:
            raise ValueError('Skill files must be UTF-8 text smaller than 128 KiB.')
        digest = hashlib.sha256(content.encode('utf-8')).hexdigest()
        name, description, tools, instructions = _parse_markdown_skill(content)
        skill = CompiledSkill(
            id='preview',
            name=name,
            description=description,
            instructions=instructions,
            required_tools=tools,
            skill_type='instructions',
            status=SkillStatus.DISABLED
        )
    elif filename.lower().endswith('.json'):
        if not isinstance(content, str) or len(content.encode('utf-8')) > 131072:
            raise ValueError('Skill files must be UTF-8 text smaller than 128 KiB.')
        digest = hashlib.sha256(content.encode('utf-8')).hexdigest()
        data = json.loads(content)
        skill = _parse_workflow_json(data)
    else:
        raise ValueError('Choose a Nexus skill .json file, SKILL.md, or a .zip skill archive.')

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
    return skill, {
        'missing_tools': missing,
        'duplicate_id': duplicate,
        'sha256': digest,
        'permissions': skill.permissions,
        'files': bundled_files,
        'skill': skill.model_dump()
    }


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
    updated = skill.model_copy(update={'status': SkillStatus.ACTIVE if enabled else SkillStatus.DISABLED})
    registry.save_skill(updated)
    return updated


def active_instructions(registry, max_chars=12000):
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
