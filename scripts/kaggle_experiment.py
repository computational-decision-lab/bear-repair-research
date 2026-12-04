#!/usr/bin/env python3
"""Push private authorized experiments or read status without logging credentials."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import time
from fetch_competition import client


def save_request_type():
    # The installed generated SDK predates Kaggle's accelerator field. Preserve
    # its serializer and add the supported machine_shape request hint, as used
    # by the existing ARC experiment launcher in this workspace.
    from kagglesdk.kernels.types.kernels_api_service import ApiSaveKernelRequest
    class SaveKernelRequest(ApiSaveKernelRequest):
        _machine_shape = None

        @staticmethod
        def to_field_map(self, ignore_defaults=True):
            fields=ApiSaveKernelRequest.to_field_map(self,ignore_defaults)
            if self._machine_shape:
                fields['machine_shape']=self._machine_shape
            return fields
    return SaveKernelRequest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    push = sub.add_parser('push')
    push.add_argument('directory', type=Path)
    push.add_argument('--record', type=Path, required=True)
    status = sub.add_parser('status')
    status.add_argument('kernel')
    args = parser.parse_args()
    if args.action=='push' and args.record.exists():
        raise FileExistsError('Use a new launch record; preserve previous responses, including rejected launches')
    with client() as api:
        if args.action == 'status':
            from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelSessionStatusRequest
            request = ApiGetKernelSessionStatusRequest()
            request.user_name, request.kernel_slug = args.kernel.split('/', 1)
            print(str(api.kernels.kernels_api_client.get_kernel_session_status(request)))
            return
        metadata = json.loads((args.directory / 'kernel-metadata.json').read_text())
        if not 5 <= len(metadata['title']) <= 50:
            raise ValueError('Kaggle titles must contain 5 to 50 characters')
        if not metadata['is_private']:
            raise ValueError('This helper only creates private experiments')
        request = save_request_type()()
        request._machine_shape=metadata.get('machine_shape')
        for field, value in {
            'slug': metadata['id'], 'new_title': metadata['title'],
            'text': (args.directory / metadata['code_file']).read_text(),
            'language': metadata['language'], 'kernel_type': metadata['kernel_type'],
            'is_private': True, 'enable_gpu': metadata['enable_gpu'], 'enable_tpu': False,
            'enable_internet': metadata['enable_internet'],
            'dataset_data_sources': metadata.get('dataset_sources', []),
            'kernel_data_sources': metadata.get('kernel_sources', []),
            'competition_data_sources': metadata.get('competition_sources', []),
            'model_data_sources': metadata.get('model_sources', []),
        }.items():
            setattr(request, field, value)
        serialized_shape=request.to_field_map(request).get('machine_shape')
        if metadata.get('enable_gpu') and serialized_shape!=metadata.get('machine_shape'):
            raise ValueError('GPU machine_shape was not serialized')
        try:
            response = api.kernels.kernels_api_client.save_kernel(request)
        except Exception as exc:
            response=getattr(exc,'response',None)
            if response is not None:
                print(json.dumps({'http_status':response.status_code,'response':response.text[:2000]}))
            raise
        record = {'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                  'response': json.loads(str(response)), 'metadata': metadata,
                  'machine_shape_serialized':serialized_shape,
                  'script_sha256': hashlib.sha256(request.text.encode()).hexdigest()}
        args.record.parent.mkdir(parents=True, exist_ok=True)
        args.record.write_text(json.dumps(record, indent=2) + '\n')
        print(json.dumps(record['response']))
        if record['response'].get('error') or not record['response'].get('versionNumber'):
            raise SystemExit('Kaggle did not start a session; the response is preserved in the launch record')


if __name__ == '__main__':
    main()
