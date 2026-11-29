package pe.dispensalud.core.agents;

import java.util.*;
import pe.dispensalud.core.CareData.*;

/** Goal-oriented deterministic reflex agents. No LLM, clinical decisions or writes. */
public final class AgentSystem {
    public enum State { WAITING, PERCEIVING, COMPLETED }
    public interface Agent {
        String name();
        String goal();
        State state();
        void perceive(Inspection world, Mailbox mailbox);
    }
    public static final class Mailbox {
        private final List<Message> messages = new ArrayList<>();
        public void send(String sender, String recipient, String kind, String reference) {
            messages.add(new Message(sender, recipient, kind, reference));
        }
        public List<Message> forAgent(String name) {
            return messages.stream().filter(m -> m.recipient().equals(name)).toList();
        }
        public List<Message> trace() { return List.copyOf(messages); }
    }
    public abstract static class ReactiveAgent implements Agent {
        private State state=State.WAITING;
        public final State state() { return state; }
        public final void perceive(Inspection world, Mailbox mailbox) {
            if (state != State.WAITING || mailbox.forAgent(name()).stream().noneMatch(m -> m.kind().equals("OBSERVE"))) return;
            state=State.PERCEIVING; mailbox.send(name(),"coordinator","STATE",state.name());
            observe(world,mailbox);
            state=State.COMPLETED; mailbox.send(name(),"coordinator","STATE",state.name());
            mailbox.send(name(),"coordinator","DONE",name());
        }
        protected abstract void observe(Inspection world, Mailbox mailbox);
    }
    public static final class PendingAgent extends ReactiveAgent {
        public String name() { return "pending"; }
        public String goal() { return "Detectar pendientes vencidas sin cambiar resultados de dosis"; }
        protected void observe(Inspection world, Mailbox mailbox) {
            for (Dose dose : world.doses())
                if (dose.state().equals("PENDING") && dose.scheduledAt() < world.now().toEpochMilli())
                    mailbox.send(name(), "coordinator", "OVERDUE", dose.id());
        }
    }
    public static final class DuplicateAgent extends ReactiveAgent {
        public String name() { return "duplicates"; }
        public String goal() { return "Detectar horarios repetidos sin eliminar registros"; }
        protected void observe(Inspection world, Mailbox mailbox) {
            Set<String> seen = new HashSet<>();
            for (Dose dose : world.doses())
                if (!seen.add(dose.treatmentId() + "|" + dose.scheduledAt()))
                    mailbox.send(name(), "coordinator", "DUPLICATE", dose.id());
        }
    }
    public Report inspect(Inspection world) {
        Mailbox mailbox = new Mailbox();
        List<Agent> agents = List.of(new PendingAgent(), new DuplicateAgent());
        for (Agent agent : agents) {
            mailbox.send("coordinator", agent.name(), "OBSERVE", agent.goal());
            agent.perceive(world, mailbox);
        }
        List<Finding> findings = mailbox.forAgent("coordinator").stream()
            .filter(m -> Set.of("OVERDUE","DUPLICATE").contains(m.kind()))
            .map(m -> new Finding(m.kind(), m.reference(), m.kind().equals("OVERDUE")
                ? "Horario vencido con registro pendiente; no confirma una omisión."
                : "Más de un registro para el mismo tratamiento y horario; requiere revisión."))
            .toList();
        return new Report(UUID.randomUUID().toString(), "COMPLETED", findings, mailbox.trace());
    }
}
