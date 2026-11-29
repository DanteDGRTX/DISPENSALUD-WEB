"""One private, synchronizable stock warning per compartment replenishment."""
import hashlib
import secrets


def candidates(db, device_id, device):
    account = db.collection('users').document(device['ownerUid'])
    for slot in device['slots']:
        if not slot.get('treatmentId'):
            continue
        key = f"stock|{device_id}|{slot['slot']}|{slot.get('stockSetAt', 0)}|{slot['threshold']}"
        identifier = 'stock-' + hashlib.sha256(key.encode()).hexdigest()
        yield slot, account.collection('alerts').document(identifier), identifier


def read(tx, db, device_id, device):
    return [(slot['slot'], reference, identifier, reference.get(transaction=tx).exists)
            for slot, reference, identifier in candidates(db, device_id, device)]


def write(tx, device, candidates, now):
    from google.cloud import firestore
    for number, reference, identifier, exists in candidates:
        slot = device['slots'][number - 1]
        if exists or slot['stock'] > slot['threshold']:
            continue
        tx.create(reference, {'ownerUid': device['ownerUid'], 'id': identifier, 'schemaVersion': 1,
            'revision': 1, 'mutationId': secrets.token_hex(16), 'deleted': False,
            'updatedAt': firestore.SERVER_TIMESTAMP,
            'body': {'patientId': slot['patientId'], 'tipo': 'STOCK_BAJO', 'fecha': now, 'leida': False,
                     'mensaje': f"Compartimento {number}: quedan {slot['stock']} unidades estimadas. Pide a tu familiar que revise y reponga las pastillas."}})
