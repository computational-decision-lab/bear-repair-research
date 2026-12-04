#!/usr/bin/env python3
"""Submit the exact reviewed/preflighted main candidate once; never log tokens."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import requests

from fetch_competition import client

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT/'artifacts/main_20261113_official12b_v1'
RECORD = ROOT/'results/main_submission_20261113_v1.json'
PREFLIGHT = ROOT/'results/main_candidate_preflight_20261113_verified_v1.json'
COMPETITION = 'gemma-4-developer-agent'


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    from kagglesdk.competitions.types.competition_api_service import (
        ApiListSubmissionsRequest, ApiStartSubmissionUploadRequest,
        ApiCreateSubmissionRequest)
    if RECORD.exists():
        raise FileExistsError('Do not repeat a submission or overwrite its record; inspect actual status first')
    build = json.loads((PACKAGE/'build_record.json').read_text())
    preflight = json.loads(PREFLIGHT.read_text())
    archive = PACKAGE/'submission.zip'
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert digest == build['zip_sha256'] == preflight['zip_sha256']
    assert preflight['verified'] is True and preflight['model_calls'] == 0
    assert preflight['packaged_hashes'] == build['packaged_hashes']
    record = dict(created_utc=now(), competition=COMPETITION,
                  artifact=str(archive), zip_sha256=digest,
                  preflight_sha256=hashlib.sha256(PREFLIGHT.read_bytes()).hexdigest(),
                  stage='checking_history', response=None)
    # Exclusive record is also a guard against ambiguous network retries.
    with RECORD.open('x') as f:
        f.write(json.dumps(record,indent=2)+'\n')
    def save():
        record['updated_utc']=now()
        RECORD.write_text(json.dumps(record,indent=2)+'\n')
    try:
        with client() as api:
            service=api.competitions.competition_api_client
            history_request=ApiListSubmissionsRequest()
            history_request.competition_name=COMPETITION
            history=json.loads(str(service.list_submissions(history_request)))
            record['history_before']=history
            if history.get('submissions'):
                record['stage']='stopped_existing_submission_requires_inspection'
                save()
                raise RuntimeError('Existing submission found; inspect before spending the one-per-day allowance')
            request=ApiStartSubmissionUploadRequest()
            request.competition_name=COMPETITION
            request.file_name='submission.zip'
            request.content_length=archive.stat().st_size
            request.last_modified_epoch_seconds=int(archive.stat().st_mtime)
            record['stage']='starting_upload'; save()
            upload=service.start_submission_upload(request)
            record['stage']='uploading'; save()
            try:
                with archive.open('rb') as f:
                    response=requests.put(upload.create_url,data=f,timeout=60)
            except requests.RequestException as exc:
                # Exception text can contain a signed upload URL.
                raise RuntimeError('Artifact upload transport failed: '+type(exc).__name__) from None
            record['upload_http_status']=response.status_code
            if response.status_code not in {200,201,204}:
                raise RuntimeError('Artifact upload failed; HTTP '+str(response.status_code))
            request=ApiCreateSubmissionRequest()
            request.competition_name=COMPETITION
            request.blob_file_tokens=upload.token
            request.submission_description='Reviewed 12B single-agent control; 4 min/task, 40 tools, seed42. First official baseline; no claimed BEAR gain.'
            record['stage']='creating_submission'; save()
            # Intentionally no automatic retry after this call.
            created=json.loads(str(service.create_submission(request)))
            record.update(stage='submission_response_received',response=created)
            save()
            print(json.dumps({'record':str(RECORD),'zip_sha256':digest,'response':created}))
    except Exception as exc:
        record['error_type']=type(exc).__name__
        record['error_message']=re.sub(r'https?://\S+','[URL omitted]',str(exc))[:1200]
        save()
        print(json.dumps({'stage':record['stage'],'error_type':record['error_type'],
                          'error_message':record['error_message'],'record':str(RECORD)}))
        raise SystemExit(1) from None


if __name__=='__main__':
    main()
