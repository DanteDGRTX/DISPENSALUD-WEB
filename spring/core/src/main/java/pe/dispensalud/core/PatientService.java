package pe.dispensalud.core;

import java.util.UUID;
import pe.dispensalud.core.CareData.*;
import static pe.dispensalud.core.CareFailure.Kind.*;

public final class PatientService {
    private final CareRepository repository;
    public PatientService(CareRepository repository) { this.repository = repository; }
    public Snapshot list(String uid) { return repository.snapshot(uid); }
    public void save(String uid, String id, Patient patient, Version expected) {
        if (id == null || !id.matches("[A-Za-z0-9][A-Za-z0-9_-]{0,127}") ||
                id.toLowerCase().startsWith("demo-") || expected == null || expected.revision() < 0)
            throw new IllegalArgumentException("Identificador o versión inválidos.");
        if (expected.revision() == 0) {
            // IDs are issued with the form, before submission, and survive retries.
            try { UUID.fromString(id); UUID.fromString(expected.mutationId()); }
            catch (RuntimeException invalid) { throw new IllegalArgumentException("Borrador de creación inválido."); }
            PatientRecord existing = repository.findPatient(uid, id);
            if (existing != null) {
                if (!existing.deleted() && existing.version().revision() == 1 &&
                        existing.version().mutationId().equals(expected.mutationId()) && existing.body().equals(patient)) return;
                throw new CareFailure(CONFLICT, "La creación ya fue procesada o cambió. Actualiza para revisarla; no se duplicó el paciente.");
            }
            repository.writePatient(uid, id, patient, null, false, expected.mutationId());
        } else {
            PatientRecord current = current(uid, id, expected);
            repository.writePatient(uid, id, patient, current, false, UUID.randomUUID().toString());
        }
    }
    public void remove(String uid, String id, Version expected) {
        PatientRecord current = current(uid, id, expected);
        Snapshot data = repository.snapshot(uid);
        if (data.treatments().stream().anyMatch(t -> t.patientId().equals(id)) ||
            data.doses().stream().anyMatch(d -> d.patientId().equals(id)))
            throw new CareFailure(CONFLICT, "El paciente tiene tratamientos o historial. Conserva sus datos; no se ha eliminado.");
        repository.writePatient(uid, id, current.body(), current, true, UUID.randomUUID().toString());
    }
    private PatientRecord current(String uid, String id, Version expected) {
        if (!id.matches("[A-Za-z0-9][A-Za-z0-9_-]{0,127}") || id.toLowerCase().startsWith("demo-"))
            throw new IllegalArgumentException("Identificador inválido.");
        PatientRecord current = repository.findPatient(uid, id);
        if (current == null || current.deleted()) throw new CareFailure(NOT_FOUND, "Paciente no disponible.");
        if (expected == null || !current.version().equals(expected))
            throw new CareFailure(CONFLICT, "Otro dispositivo cambió el paciente. Actualiza y revisa antes de guardar.");
        return current;
    }
}
