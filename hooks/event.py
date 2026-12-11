"""Translate native event JSON; fail open, no filesystem access to host transcripts."""
import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from studio_context import event


def main():
    host=sys.argv[1]
    data=json.loads(sys.stdin.buffer.read(65537).decode('utf-8'))
    if host=='pi':
        if 'request' in data:
            from studio_host import native_request
            try:
                print(json.dumps(native_request(data['request'])))
            except (ValueError, KeyError, TypeError):
                print(json.dumps({'error':'Cannot complete this request. Verify the policy, exact revision and current files.'}))
            return
        output=event(data.get('prompt'),host,data.get('ref'),retrieve=data.get('retrieve',True),learn=data.get('learn',False),
                     focused=data.get('focused') is True,brand_hint=data.get('brand'))
        if output: print(json.dumps({'context':output}))
        return
    if data.get('hook_event_name')=='UserPromptSubmit':
        output=event(data.get('prompt'),host,data.get('session_id','hook'))
        if output:
            print(json.dumps({'hookSpecificOutput':{'hookEventName':'UserPromptSubmit','additionalContext':output}}))


if __name__=='__main__':
    # A malformed host event must never block the host or leak local paths.
    with contextlib.suppress(Exception):
        main()
