#!/usr/bin/env python3
"""Submit the 31B fixed-tool early-delivery candidate once per UTC day."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import requests

from fetch_competition import client

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "artifacts/main_31b_fixed_early_20261115"
ARCHIVE = PACKAGE / "submission.zip"
RECORD = ROOT / "results/main_submission_31b_fixed_early_20261115.json"
COMPETITION = "gemma-4-developer-agent"


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    if not ARCHIVE.is_file():
        raise FileNotFoundError(ARCHIVE)
    if RECORD.exists():
        raise FileExistsError(f"Submission record already exists: {RECORD}")
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    record = {
        "created_utc": now(),
        "competition": COMPETITION,
        "artifact": str(ARCHIVE),
        "zip_sha256": digest,
        "stage": "checking_history",
        "candidate": "Gemma 4 31B fixed tool set with source-first early-delivery prompt",
        "preflight_scope": "local archive/path checks and project tests; competition ADK runtime is Kaggle-only",
        "response": None,
    }
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=2) + "\n")

    def save():
        record["updated_utc"] = now()
        RECORD.write_text(json.dumps(record, indent=2) + "\n")

    try:
        from kagglesdk.competitions.types.competition_api_service import (
            ApiCreateSubmissionRequest,
            ApiListSubmissionsRequest,
            ApiStartSubmissionUploadRequest,
        )
        with client() as api:
            service = api.competitions.competition_api_client
            history_request = ApiListSubmissionsRequest()
            history_request.competition_name = COMPETITION
            history = json.loads(str(service.list_submissions(history_request)))
            record["history_before"] = history
            today = datetime.now(timezone.utc).date().isoformat()
            same_day = [item for item in history.get("submissions", [])
                        if str(item.get("date", "")).startswith(today)]
            if same_day:
                record["stage"] = "stopped_existing_submission_today"
                save()
                raise RuntimeError("A submission already exists for the current UTC day")

            upload_request = ApiStartSubmissionUploadRequest()
            upload_request.competition_name = COMPETITION
            upload_request.file_name = "submission.zip"
            upload_request.content_length = ARCHIVE.stat().st_size
            upload_request.last_modified_epoch_seconds = int(ARCHIVE.stat().st_mtime)
            record["stage"] = "starting_upload"
            save()
            upload = service.start_submission_upload(upload_request)
            record["stage"] = "uploading"
            save()
            try:
                with ARCHIVE.open("rb") as stream:
                    response = requests.put(upload.create_url, data=stream, timeout=90)
            except requests.RequestException as exc:
                raise RuntimeError("Artifact upload transport failed: " + type(exc).__name__) from None
            record["upload_http_status"] = response.status_code
            if response.status_code not in {200, 201, 204}:
                raise RuntimeError("Artifact upload failed; HTTP " + str(response.status_code))

            create_request = ApiCreateSubmissionRequest()
            create_request.competition_name = COMPETITION
            create_request.blob_file_tokens = upload.token
            create_request.submission_description = (
                "31B fixed tool set with early source edit, exact-edit fallback, and source-only delivery checks; "
                "single prompt variable against the completed 31B fixed-workflow score of 0.13."
            )
            record["stage"] = "creating_submission"
            save()
            created = json.loads(str(service.create_submission(create_request)))
            record.update(stage="submission_response_received", response=created)
            save()
            print(json.dumps({"record": str(RECORD), "zip_sha256": digest, "response": created}))
    except Exception as exc:
        record["error_type"] = type(exc).__name__
        record["error_message"] = re.sub(r"https?://\S+", "[URL omitted]", str(exc))[:1200]
        save()
        print(json.dumps({"stage": record["stage"], "error_type": record["error_type"], "record": str(RECORD)}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
