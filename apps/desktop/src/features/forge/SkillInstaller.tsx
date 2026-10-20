import React, { useState } from 'react';
import { api } from '../../services/api';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';

export function SkillInstaller({ skills, refresh }: { skills: any[]; refresh: () => void }) {
  const [source, setSource] = useState<{content: string; filename: string} | null>(null);
  const [preview, setPreview] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [runId, setRunId] = useState('');
  const [args, setArgs] = useState('{}');
  const [workspace, setWorkspace] = useState('');
  const [runOutput, setRunOutput] = useState('');
  const action = async (work: () => Promise<void>) => {
    setBusy(true); setMessage('');
    try { await work(); } catch (e: any) { setMessage(e.message || 'Skill operation failed.'); }
    finally { setBusy(false); }
  };
  const choose = async (file?: File) => {
    setPreview(null); setSource(null); setMessage('');
    if (!file) return;
    await action(async () => {
      if (file.size > 131072) throw new Error('Choose a skill file smaller than 128 KiB.');
      const content = await file.text();
      const result = await api.previewSkill(content, file.name);
      setSource({content, filename:file.name}); setPreview(result);
    });
  };
  return <div className="space-y-4 text-[12px]">
    <Card className="p-4 space-y-3">
      <h4 className="font-semibold">Import and install a skill</h4>
      <p>Choose SKILL.md instructions or a Nexus workflow JSON file. Skills install disabled. Bundled scripts, archives, and install hooks are not supported.</p>
      <input aria-label="Import skill file" type="file" accept=".md,.json" disabled={busy} onChange={e => choose(e.target.files?.[0])} />
      {preview && <div className="space-y-2">
        <p className="font-semibold">{preview.skill.name} · {preview.skill.skill_type} · {preview.skill.version}</p>
        <p>{preview.skill.description}</p>
        <p>Required tools: {preview.skill.required_tools.join(', ') || 'None declared'}</p>
        <p>Permissions used by tools: {preview.permissions.join(', ') || 'None declared'}</p>
        {!!preview.missing_tools.length && <p>Unavailable tools: {preview.missing_tools.join(', ')}. Install is allowed, but enabling is blocked until these tools are available.</p>}
        <details><summary className="cursor-pointer">Inspect package content</summary><pre className="whitespace-pre-wrap break-all max-h-80 overflow-auto">{source?.content}</pre></details>
        {preview.duplicate_id ? <p>Already installed as {preview.duplicate_id}.</p> : <Button size="sm" disabled={busy} onClick={() => action(async () => {
          if (!source) return;
          await api.installSkill(source.content,source.filename,preview.sha256);
          setPreview(null); setSource(null); refresh(); setMessage('Installed disabled. Enable the skill below when ready.');
        })}>Install disabled</Button>}
      </div>}
      <p role="status">{busy ? 'Working…' : message}</p>
    </Card>
    {skills.length === 0 && <p>No skills installed yet.</p>}
    {skills.map(skill => <Card key={skill.id} className="p-4 space-y-2">
      <div className="flex flex-wrap justify-between gap-2"><h4 className="font-semibold">{skill.name}</h4><span>{skill.status}</span></div>
      <p>{skill.description}</p>
      <p>{skill.skill_type || 'workflow'} · {skill.version} · Tools: {skill.required_tools?.join(', ') || 'None declared'}</p>
      <details><summary className="cursor-pointer">Inspect installed skill</summary><pre className="whitespace-pre-wrap break-all max-h-80 overflow-auto">{skill.instructions || JSON.stringify({inputs:skill.inputs,steps:skill.execution_steps},null,2)}</pre></details>
      <div className="flex gap-2">
        <Button size="sm" disabled={busy} onClick={() => action(async () => {
          await api.setSkillEnabled(skill.id, skill.status !== 'ACTIVE'); refresh();
        })}>{skill.status === 'ACTIVE' ? 'Disable' : 'Enable'}</Button>
        {skill.skill_type !== 'instructions' && <Button size="sm" disabled={busy || skill.status !== 'ACTIVE'} onClick={() => {setRunId(skill.id);setArgs('{}');setRunOutput('');}}>Run workflow</Button>}
      </div>
      {runId === skill.id && <div className="space-y-2">
        <label className="block">Workspace folder<input aria-label="Skill workspace folder" value={workspace} onChange={e => setWorkspace(e.target.value)} className="block w-full p-2 border rounded bg-[var(--bg-surface)]" /></label>
        <label className="block">Input arguments (JSON)<textarea aria-label="Skill input arguments" rows={4} value={args} onChange={e => setArgs(e.target.value)} className="block w-full p-2 border rounded bg-[var(--bg-surface)]" /></label>
        <Button size="sm" disabled={busy || !workspace.trim()} onClick={() => action(async () => {
          const parsed = JSON.parse(args);
          if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error('Arguments must be a JSON object.');
          const result = await api.executeSkill(skill.id,parsed,workspace.trim());
          setRunOutput(JSON.stringify(result,null,2)); refresh();
        })}>Execute workflow</Button>
        <pre role="status" className="whitespace-pre-wrap break-all max-h-60 overflow-auto">{runOutput}</pre>
      </div>}
    </Card>)}
  </div>;
}
