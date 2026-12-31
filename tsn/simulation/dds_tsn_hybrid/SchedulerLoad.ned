// Deterministic simulator-event workload for separating event-loop load from
// external Ethernet ingress load in real-time HIL experiments.
package simulation.dds_tsn_hybrid;

simple SchedulerLoad
{
    parameters:
        double eventRate @unit(Hz) = default(0Hz);
        double workTime @unit(s) = default(0s);
        double startTime @unit(s) = default(6s);
        double stopTime @unit(s) = default(50s);
        bool traceEvents = default(false);
        @class(SchedulerLoad);
        @display("i=block/cogwheel");
}
