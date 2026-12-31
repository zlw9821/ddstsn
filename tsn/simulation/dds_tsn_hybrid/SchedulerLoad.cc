#include <omnetpp.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>

using namespace omnetpp;

/**
 * Generates a controlled stream of self-messages. Each event optionally
 * consumes a fixed amount of wall-clock CPU time. This creates simulator-event
 * pressure without changing TAP ingress rate, link utilization, queueing, or
 * the DDS workload.
 */
class SchedulerLoad : public cSimpleModule
{
  private:
    cMessage *tick = nullptr;
    simtime_t interval;
    simtime_t stopTime;
    int64_t workTimeNs = 0;
    uint64_t handledEvents = 0;
    int64_t totalHandlerNs = 0;
    int64_t maxHandlerNs = 0;

  protected:
    void initialize() override
    {
        const double eventRate = par("eventRate").doubleValue();
        workTimeNs = std::max<int64_t>(0, par("workTime").doubleValue() * 1e9);
        stopTime = par("stopTime");

        if (eventRate < 0)
            throw cRuntimeError("eventRate must be non-negative");
        if (eventRate == 0)
            return;

        interval = SimTime(1.0 / eventRate);
        if (interval <= SIMTIME_ZERO)
            throw cRuntimeError("eventRate is too high for the configured simulation time resolution");

        const simtime_t firstEvent = std::max(simTime(), (simtime_t)par("startTime"));
        if (firstEvent < stopTime) {
            tick = new cMessage("schedulerLoadTick");
            scheduleAt(firstEvent, tick);
        }
    }

    void handleMessage(cMessage *message) override
    {
        const auto begin = std::chrono::steady_clock::now();
        if (workTimeNs > 0) {
            const auto deadline = begin + std::chrono::nanoseconds(workTimeNs);
            while (std::chrono::steady_clock::now() < deadline) {
                // Deliberately occupy the simulator thread for a calibrated
                // wall-clock duration; the clock read prevents optimization.
            }
        }
        const auto end = std::chrono::steady_clock::now();
        const auto elapsedNs = std::chrono::duration_cast<std::chrono::nanoseconds>(end - begin).count();
        const auto beginNs = std::chrono::duration_cast<std::chrono::nanoseconds>(begin.time_since_epoch()).count();
        const auto endNs = std::chrono::duration_cast<std::chrono::nanoseconds>(end.time_since_epoch()).count();

        handledEvents++;
        totalHandlerNs += elapsedNs;
        maxHandlerNs = std::max(maxHandlerNs, elapsedNs);
        if (par("traceEvents").boolValue()) {
            std::fprintf(stderr,
                    "[SCHEDLOAD-EVENT] index=%llu sim_time_ns=%lld wall_begin_ns=%lld "
                    "wall_end_ns=%lld work_ns=%lld elapsed_ns=%lld\n",
                    (unsigned long long)handledEvents,
                    (long long)simTime().inUnit(SIMTIME_NS), (long long)beginNs,
                    (long long)endNs, (long long)workTimeNs, (long long)elapsedNs);
        }

        const simtime_t nextEvent = message->getArrivalTime() + interval;
        if (nextEvent < stopTime)
            scheduleAt(nextEvent, message);
    }

    void finish() override
    {
        const double meanHandlerNs = handledEvents == 0 ? 0.0 : (double)totalHandlerNs / handledEvents;
        std::fprintf(stderr,
                "[SCHEDLOAD] events=%llu work_ns=%lld mean_handler_ns=%.1f max_handler_ns=%lld\n",
                (unsigned long long)handledEvents, (long long)workTimeNs,
                meanHandlerNs, (long long)maxHandlerNs);
        recordScalar("handledEvents", (double)handledEvents);
        recordScalar("meanHandlerTimeNs", meanHandlerNs);
        recordScalar("maxHandlerTimeNs", (double)maxHandlerNs);
    }

    ~SchedulerLoad() override
    {
        cancelAndDelete(tick);
    }
};

Define_Module(SchedulerLoad);
