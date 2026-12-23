import hashlib
import json

from django.db import transaction

from .models import AuditEvent
from .models import AuditChainHead


def event_payload(event):
    return {
        'actor_id': event.actor_id,
        'election_id': event.election_id,
        'action': event.action,
        'object_type': event.object_type,
        'object_id': event.object_id,
        'details': event.details,
        'created_at': event.created_at.isoformat(),
    }


def calculate_event_hash(previous_hash, event):
    canonical = json.dumps(
        {'previous_hash': previous_hash, 'event': event_payload(event)},
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def verify_audit_chain():
    previous_hash = ''
    event_count = 0
    for event in AuditEvent.objects.order_by('pk').iterator():
        if event.previous_hash != previous_hash:
            return {'valid': False, 'event_count': event_count, 'invalid_event_id': event.pk}
        expected_hash = calculate_event_hash(previous_hash, event)
        if event.event_hash != expected_hash:
            return {'valid': False, 'event_count': event_count, 'invalid_event_id': event.pk}
        previous_hash = event.event_hash
        event_count += 1

    head = AuditChainHead.objects.filter(pk=1).first()
    if head is None or head.last_hash != previous_hash:
        return {'valid': False, 'event_count': event_count, 'invalid_event_id': None}
    return {'valid': True, 'event_count': event_count, 'invalid_event_id': None}


def record_audit_event(
    *,
    actor,
    action,
    object_type,
    object_id='',
    election=None,
    details=None,
):
    with transaction.atomic():
        return AuditEvent.objects.create(
            actor=actor,
            election=election,
            action=action,
            object_type=object_type,
            object_id=str(object_id) if object_id is not None else '',
            details=details or {},
        )
