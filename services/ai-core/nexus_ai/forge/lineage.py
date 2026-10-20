"""Validate curated snapshot bytes against current reviewed source records."""
import hashlib
import json
import re
from pathlib import Path
from nexus_ai.forge.dataset import DatasetSnapshot, DatasetCurator


def validate_snapshot(snapshot_id, dataset_path, snapshots_dir, recorder):
    if not snapshot_id or not re.fullmatch(r'[A-Za-z0-9_-]+', snapshot_id):
        raise ValueError('A valid curated snapshot ID is required.')
    root = Path(snapshots_dir).resolve()
    manifest = root / f'{snapshot_id}_manifest.json'
    if not manifest.is_file():
        raise ValueError('Dataset snapshot manifest was not found.')
    snapshot = DatasetSnapshot.model_validate_json(manifest.read_text(encoding='utf-8'))
    if snapshot.schema_version != '3.0.0' or snapshot.snapshot_id != snapshot_id:
        raise ValueError('Dataset snapshot is legacy or has a mismatched identity; curate again.')
    if Path(dataset_path).resolve() != Path(snapshot.train_path).resolve():
        raise ValueError('Dataset path does not match the selected snapshot.')
    seen = set()
    for split in ('train', 'validation', 'test'):
        path = getattr(snapshot, split + '_path')
        count = getattr(snapshot, split + '_count')
        digest = getattr(snapshot, split + '_hash')
        if not path:
            if count or digest:
                raise ValueError('Snapshot split metadata is inconsistent.')
            continue
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError('Snapshot files must stay inside the snapshot directory.')
        data = resolved.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'{split} dataset hash changed; curate again.')
        rows = [json.loads(line) for line in data.decode('utf-8').splitlines() if line.strip()]
        if len(rows) != count:
            raise ValueError('Snapshot row count does not match its manifest.')
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('metadata'), dict) or not isinstance(row.get('output'), str):
                raise ValueError('Snapshot contains a malformed training example.')
            source_id = row.get('metadata', {}).get('trajectory_id')
            if not source_id or source_id in seen:
                raise ValueError('Snapshot has a missing or duplicated source across dataset splits.')
            seen.add(source_id)
            source = recorder.get_trajectory(source_id)
            if source is None or not DatasetCurator.training_eligible(source):
                raise ValueError('A snapshot source is missing or no longer approved for training.')
            expected = [{'tool':s.tool_name, 'action':s.action, 'arguments':s.parameters, 'result':s.output}
                        for s in source.steps]
            if row.get('input') != '' or row.get('instruction') != source.objective or json.loads(row['output']) != expected:
                raise ValueError('Dataset content no longer matches its reviewed source.')
    if seen != set(snapshot.source_trajectory_ids) or len(seen) != len(snapshot.source_trajectory_ids) or not snapshot.train_count:
        raise ValueError('Snapshot source lineage is incomplete or training data is empty.')
    return snapshot.train_hash
