"""Author and audit synthetic runtime-protocol demonstrations, never task-success records."""
import hashlib
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'services/ai-core/training_data/nullpk_protocol_v2'
ROUTER = ('Decide whether the current user wants an answer or an external operation. '
          'Return JSON with requested_result and intent CHAT or ACTION. '
          'A creation request requires ACTION; a request for an explanation requires CHAT. '
          'Do not invent values or operations.')
EXECUTOR = ('You are the Nexus execution agent. Return one JSON decision. To use tools: '
            '{"type":"TOOL_CALL","tool_calls":[{"tool_name":"name","arguments":{}}]}. '
            'When verified work is finished return {"type":"FINAL_ANSWER","proposed_result":"summary"}. '
            'Discover connected tools by exact catalog name before calling them. '
            'Do not claim that discovery or a proposed script completed an artifact.')


def rows():
    samples = []
    def add(kind, system, user, output):
        samples.append({'messages':[{'role':'system','content':system},{'role':'user','content':user},
                                    {'role':'assistant','content':json.dumps(output,separators=(',',':'))}],
                        'metadata':{'source':'agent_authored_synthetic_protocol','kind':kind,
                                    'executed_success_claim':False}})
    # Each application/object group belongs to one split; do not randomly split
    # near-identical paraphrases across train/validation/test.
    groups = [('Rhino','enclosure'),('Blender','lamp'),('FreeCAD','bracket'),('CAD editor','vase'),
              ('Rhino','tray'),('Blender','stool'),('FreeCAD','hinge'),('CAD editor','handle'),
              ('Rhino','planter'),('Blender','shelf'),('FreeCAD','gear'),('CAD editor','case')]
    for group_index,(app,artifact) in enumerate(groups):
        family = []
        samples = family
        for user in [f'Please create a {artifact} in {app}.',f'Let us build a {artifact} using the connected {app} tools.',
                     f'Make a 3D {artifact} in my {app} document.',f'Can you model a {artifact} in {app} for me?']:
            add('intent',ROUTER,user,{'requested_result':user,'intent':'ACTION'})
        for user in [f'Explain how to model a {artifact} in {app}.',f'What is {app} used for?',
                     f'Which modeling techniques suit a {artifact}?',f'How would I create a {artifact} myself?']:
            add('intent',ROUTER,user,{'requested_result':user,'intent':'CHAT'})
        # Synthetic catalogs deliberately vary identifiers so training teaches
        # selecting advertised tools rather than memorizing one installation ID.
        prefix=f'connected_{group_index}'
        inspect=f'{prefix}_inspect_document'
        draw=f'{prefix}_run_script'
        for user in [f'Inspect the current {app} document before creating the {artifact}.',
                     f'Check units and existing geometry in {app}.']:
            catalog=f'\nConnected catalog:\n{inspect}: Inspect active {app} document, units, and object list.\n{draw}: Execute a script in {app}.\nfile_read: Read a local text file.'
            add('discovery',EXECUTOR+catalog,user,{'type':'TOOL_CALL','tool_calls':[
                {'tool_name':'discover_tools','arguments':{'names':[inspect]}}]})
        schema=f'\nLoaded tool: {inspect}, arguments={{"include_units":boolean}}. Wrap MCP inputs in arguments.'
        add('mcp_call',EXECUTOR+schema,f'Read current document units in {app}; do not modify geometry.',
            {'type':'TOOL_CALL','tool_calls':[{'tool_name':inspect,'arguments':{'arguments':{'include_units':True}}}]})
        path=f'notes/{artifact}.txt'
        content=f'Project: {artifact}\nApplication: {app}\n'
        add('file_call',EXECUTOR+'\nTool write_file requires path:string and content:string.',
            f'Create {path} with exactly this text: {json.dumps(content)}',
            {'type':'TOOL_CALL','tool_calls':[{'tool_name':'write_file','arguments':{'path':path,'content':content}}]})
        add('completion',EXECUTOR,f'Observed write_file success for {path}. Independent exact-content check passed; protected inputs unchanged. All requested work is finished.',
            {'type':'FINAL_ANSWER','proposed_result':f'Created and verified {path}.'})
        for sample in family:
            sample['metadata']['family']=group_index
        yield family


def main():
    if DATA.exists():
        raise ValueError('Dataset directory already exists; preserve existing training inputs.')
    DATA.mkdir(parents=True)
    families=list(rows())
    unique=set()
    for family in families:
        retained=[]
        for row in family:
            fingerprint=json.dumps(row['messages'],sort_keys=True)
            if fingerprint not in unique:
                retained.append(row)
                unique.add(fingerprint)
        family[:] = retained
    train=[row for family in families[:9] for row in family]
    validation=[row for family in families[9:11] for row in family]
    test=families[11]
    # Training uses the separate train and validation files. A combined pool is
    # retained for inspection only and is not the input to this training run.
    pool=train+validation
    manifest={'provenance':'authored synthetic protocol demonstrations; not verified task trajectories',
              'authorization':'User requested training Nullpk weights on 2026-10-21',
              'frozen_file_outcome_cases_used':False,'splits':{}}
    seen=set()
    for split,data in [('train',train),('validation',validation),('test',test),('supervised_pool',pool)]:
        content=''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in data).encode('utf-8')
        (DATA/f'{split}.jsonl').write_bytes(content)
        if split != 'supervised_pool':
            for row in data:
                value=json.dumps(row['messages'],sort_keys=True)
                if value in seen: raise ValueError('Duplicate demonstration across splits')
                seen.add(value)
                decision=json.loads(row['messages'][-1]['content'])
                assert decision.get('intent') in ('CHAT','ACTION') or decision.get('type') in ('TOOL_CALL','FINAL_ANSWER')
                if row['metadata']['kind']=='discovery':
                    for name in decision['tool_calls'][0]['arguments']['names']:
                        assert name in row['messages'][0]['content']
        manifest['splits'][split]={'count':len(data),'sha256':hashlib.sha256(content).hexdigest()}
    (DATA/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps(manifest,indent=2))


if __name__ == '__main__':
    main()
