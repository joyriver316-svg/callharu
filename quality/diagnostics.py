"""Allowlisted diagnostics shared by S03 and S04. Never persist raw error bodies."""
import json
import re
from http.client import HTTPException as TransportError
from fastapi import HTTPException

PROVIDERS={'qwen':'SiliconFlow','gpt':'OpenAI'}
TRANSIENT={408,500,502,503,504}
STOP={400,401,402,403,404,422,429}
ERRORS=(HTTPException,KeyError,ValueError,TypeError,OSError,TransportError)


def decode_failure(raw):
    """Extract only the upstream signal emitted by core/calls/callback.py say()."""
    try:
        detail=json.loads(raw)['detail']
    except (KeyError,ValueError,TypeError):
        return None,None
    if not isinstance(detail,str):
        return None,None
    match=re.fullmatch(r'답변을 받지 못했습니다\.\s*\(([^()]*)\)',detail.strip())
    if not match:
        return None,None
    reason=match[1]
    code=re.fullmatch(r'HTTP ([45]\d\d)',reason)
    if code:
        return int(code[1]),'provider_http'
    if reason in ('TimeoutError','timeout','timed out'):
        return None,'provider_timeout'
    if reason in ('SSLError','SSLCertVerificationError','gaierror','ConnectionError',
                  'ConnectionResetError','ConnectionRefusedError','OSError','BrokenPipeError'):
        return None,'provider_connection'
    if reason in ('empty answer','unreadable answer'):
        return None,'provider_format'
    if reason.endswith(' is not set'):
        return None,'configuration'
    return None,None


def failure(exc):
    status=getattr(exc,'status_code',None)
    upstream=getattr(exc,'provider_status',None)
    signal=getattr(exc,'signal',None)
    code=upstream or status
    if not signal:
        if status:
            signal='app_http'
        elif isinstance(exc,TimeoutError):
            signal='local_timeout'
        elif isinstance(exc,(OSError,TransportError)):
            signal='local_connection'
        else:
            signal='invalid'
    timeout=code in (408,504) or signal in ('provider_timeout','local_timeout')
    transient=signal in ('provider_connection','local_connection') or (
        signal in ('app_http','provider_http') and code in TRANSIENT)
    return dict(status=status,providerStatus=upstream,signal=signal,timeout=timeout,
                retryable=timeout or transient,stop=code in STOP or signal=='configuration')
