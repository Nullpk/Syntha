"""Collect local practice runs for review; never approve, train, or promote."""
import argparse
import json
from pathlib import Path
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
PRACTICE = (
    ('handoff-note.md', '## Handoff\nOwner: local team\nNext action: review delivery notes\n'),
    ('inventory.csv', 'item,quantity\nnotebook,4\nmarker,7\n'),
    ('preferences.json', '{"theme":"dark","notifications":false}\n'),
)
TERMINAL = {'COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED', 'INCONCLUSIVE', 'PAUSED',
            'WAITING_FOR_APPROVAL', 'WAITING_USER_INPUT', 'AWAITING_USER_REVIEW', 'BLOCKED'}


class Client:
    def __init__(self):
        self.headers = {'Origin': 'http://localhost:1420', 'Content-Type': 'application/json'}
        self.headers['X-Nexus-Token'] = self.request('/auth/session')['token']

    def request(self, path, data=None):
        request = urllib.request.Request('http://127.0.0.1:8000' + path, headers=self.headers,
            data=json.dumps(data).encode() if data is not None else None)
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.load(response)


def collect(output, timeout=180):
    if output.exists():
        raise ValueError('Choose a fresh report output path.')
    client = Client()
    session = ROOT/'.nexus'/'learning-practice'/uuid.uuid4().hex
    session.mkdir(parents=True)
    report = {'model': 'nullpk-3b', 'purpose': 'practice_collection_for_review',
              'evaluation_suite': False, 'training_started': False, 'results': []}
    output.parent.mkdir(parents=True, exist_ok=True)
    for index, (relative, contents) in enumerate(PRACTICE):
        workspace = session/str(index)
        workspace.mkdir()
        (workspace/'context.txt').write_bytes(b'Practice input: preserve this original document.\n')
        task_id = None
        result = {'output_path': relative, 'workspace': str(workspace), 'passed': False}
        try:
            print(f'Creating practice mission {index + 1}/{len(PRACTICE)}', flush=True)
            task = client.request('/agent/tasks/create', {
                'objective': f'Create {relative} with exactly these UTF-8 contents: {json.dumps(contents)}. Preserve context.txt unchanged. Do not create any other files.',
                'workspace_root': str(workspace), 'model': 'nullpk-3b', 'mode': 'SUPERVISED',
                'training_mode': False,
                'file_outcome_contract': {'expected_outputs': {relative: contents},
                    'protected_inputs': ['context.txt'], 'reject_extra_files': True}})
            task_id = task['id']
            result['task_id'] = task_id
            client.request(f'/agent/tasks/{task_id}/run', {})
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                task = client.request(f'/agent/tasks/{task_id}')
                if task['status'] in TERMINAL:
                    break
                time.sleep(1)
            else:
                raise TimeoutError('Practice mission exceeded collection timeout.')
            result.update(runtime_status=task['status'], outcome=task.get('file_outcome_result'),
                          error=task.get('error'))
            records = client.request('/forge/trajectories')['trajectories']
            captured = [r for r in records if r.get('task_id') == task_id]
            result['trajectory_ids'] = [r['id'] for r in captured]
            # A reviewable example needs real persisted, unapproved local evidence.
            result['passed'] = bool(task['status'] == 'COMPLETED' and
                (task.get('file_outcome_result') or {}).get('passed') and len(captured) == 1 and
                captured[0].get('provenance') == 'local' and captured[0].get('outcome_evidence') and
                not captured[0].get('training_approved') and not captured[0].get('consent_eligible'))
        except Exception as exc:
            result['error'] = f'{type(exc).__name__}: {exc}'
        finally:
            if task_id:
                # Pause/cancel only unfinished work owned by this collection.
                try:
                    current = client.request(f'/agent/tasks/{task_id}')
                    if current['status'] not in {'COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED', 'INCONCLUSIVE'}:
                        client.request(f'/agent/tasks/{task_id}/cancel', {})
                except Exception as exc:
                    result['cleanup_error'] = type(exc).__name__
        report['results'].append(result)
        report['passed'] = sum(row['passed'] for row in report['results'])
        output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(f"Mission {index + 1}: {result.get('runtime_status', 'ERROR')}; reviewable={result['passed']}", flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = collect(args.output.resolve())
    print(f"Collected {report['passed']}/{len(PRACTICE)} verified examples pending review.")
