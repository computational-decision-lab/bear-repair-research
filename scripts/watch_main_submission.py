#!/usr/bin/env python3
"""Read official status into local records; never create another submission."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from fetch_competition import client


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ref',type=int)
    parser.add_argument('--minutes',type=float,default=0)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    from kagglesdk.competitions.types.competition_api_service import ApiGetSubmissionRequest
    args.output.mkdir(parents=True,exist_ok=True)
    history=args.output/'status_history.jsonl'
    latest=args.output/'latest.json'
    deadline=time.monotonic()+args.minutes*60
    failures=0
    while True:
        record={'checked_utc':datetime.now(timezone.utc).isoformat(),'ref':args.ref}
        try:
            with client() as api:
                request=ApiGetSubmissionRequest();request.ref=args.ref
                result=json.loads(str(api.competitions.competition_api_client.get_submission(request)))
            record['submission']=result
            failures=0
        except Exception as exc:
            # Do not print arbitrary SDK exception strings/URLs.
            record['transport_error_type']=type(exc).__name__
            failures+=1
        with history.open('a') as f:
            f.write(json.dumps(record)+'\n')
        if 'submission' in record:
            latest.write_text(json.dumps(record,indent=2)+'\n')
        summary={'checked_utc':record['checked_utc'],'ref':args.ref}
        if 'submission' in record:
            summary.update({k:record['submission'].get(k) for k in ['status','publicScore','errorDescription']})
        else:
            summary['transport_error_type']=record['transport_error_type']
        print(json.dumps(summary),flush=True)
        state=(record.get('submission') or {}).get('status','')
        if state and state not in {'PENDING','RUNNING','QUEUED','SUBMITTED','EVALUATING'}:
            return
        if time.monotonic()>=deadline or failures>=5:
            return
        time.sleep(min(60,max(0,deadline-time.monotonic())))


if __name__=='__main__':
    main()
