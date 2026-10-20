"""Run the isolated paired file-outcome suite; never train or promote a model."""
import argparse
import asyncio
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'services/ai-core'))


async def main(args):
    from nexus_ai.forge.outcome_service import evaluate_outcomes
    output = args.output.resolve()
    if output.exists():
        raise ValueError('Choose a fresh report output path.')
    report = await evaluate_outcomes('candidate' if args.adapter else 'base-self-comparison',args.baseline,args.adapter)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(report.model_dump_json(indent=2),encoding='utf-8')
    print(json.dumps({'candidate_passed':report.candidate_passed,'baseline_passed':report.baseline_passed,
        'total':report.total_test_cases,'regression_detected':report.regression_detected,
        'candidate_adapter_present':bool(report.adapter_sha256),'repeatability_verified':report.repeatability_verified},indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--adapter')
    parser.add_argument('--baseline',default='nullpk-3b')
    asyncio.run(main(parser.parse_args()))
