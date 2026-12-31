"""Place the outbound leg of a KAT callback after the caller has been authorized."""
import uuid


def start_callback(client, caller, number, stream, seconds, token):
    payload = {
        'from': caller, 'to': number, 'streamUrl': stream, 'timeLimit': seconds,
        'metadata': {'purpose': 'callback', 'cb': token},
    }
    result = client.ask('POST', f'/group/{client.group()}/media-stream/calls',
                        payload, {'Idempotency-Key': uuid.uuid4().hex}) or {}
    return result.get('callId')
