// dds_pub.cpp — Multi-topic DDS publisher for DDS-over-TSN HIL experiments
//
// Publishes 4 traffic classes matching the vehicle-network QoS model.
// Each topic runs in a SEPARATE DomainParticipant with a dedicated multicast
// user-data port (pub.xml profiles: pub_ctrl/pub_sensor/pub_video/pub_diag).
// This allows the INET StreamIdentifier to distinguish flows by UDP dest port
// and map each to an independent FRER stream with its own PCP/TC.
//
// Reliability: BEST_EFFORT — FRER (IEEE 802.1CB) provides link-layer
// redundancy; DDS-level retransmission would disrupt TAS time-slot planning.
//
//   Topic        Profile     Mcast Port  PCP  Rate     Payload  DEADLINE
//   ControlCmd   pub_ctrl    7501        7    1000 Hz    64 B     2 ms (E2E deadline: 2 ms)
//   SensorData   pub_sensor  7502        6     200 Hz  1024 B    10 ms
//   VideoStream  pub_video   7503        4      30 Hz  1200 B    66 ms
//   DiagLog      pub_diag    7504        2      10 Hz   256 B   200 ms

#include <cstdlib>   // getenv, atoi (env-selectable QoS)
#include "TsnDataPubSubTypes.hpp"

#include <fastdds/dds/domain/DomainParticipantFactory.hpp>
#include <fastdds/dds/domain/DomainParticipant.hpp>
#include <fastdds/dds/publisher/Publisher.hpp>
#include <fastdds/dds/publisher/DataWriter.hpp>
#include <fastdds/dds/publisher/DataWriterListener.hpp>
#include <fastdds/dds/topic/TypeSupport.hpp>
#include <fastdds/dds/topic/Topic.hpp>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <thread>
#include <vector>

using namespace eprosima::fastdds::dds;
using Clock = std::chrono::steady_clock;

// ---------------------------------------------------------------------------
// Global state
// ---------------------------------------------------------------------------
static std::atomic_bool g_running{true};
static void sig_handler(int) { g_running.store(false, std::memory_order_relaxed); }

// ---------------------------------------------------------------------------
// Flow configuration — matches 多级QoS分析.md traffic matrix
// ---------------------------------------------------------------------------
struct FlowConfig {
    const char* topic_name;
    const char* profile_name;     // XML participant profile
    uint32_t    rate_hz;
    uint32_t    payload_bytes;
    uint32_t    transport_prio;   // DDS TRANSPORT_PRIORITY (informational)
    int64_t     deadline_ns;      // DDS DEADLINE QoS (offered, ~2× period)
};

static constexpr std::array<FlowConfig, 4> g_flows = {{
    {"ControlCmd",  "pub_ctrl",   1000,   64,  7,   2'000'000},
    {"SensorData",  "pub_sensor",  200, 1024,  6,  10'000'000},
    {"VideoStream", "pub_video",    30, 1200,  4,  66'000'000},
    {"DiagLog",     "pub_diag",     10,  256,  2, 200'000'000},
}};

// Per-flow counters (lock-free, read by stats thread)
static std::array<std::atomic<uint64_t>, 4> g_sent{};
static std::array<std::atomic<uint64_t>, 4> g_attempted{};
static std::array<std::atomic<uint64_t>, 4> g_write_failed{};
static std::array<std::atomic<uint64_t>, 4> g_deadline_missed{};

struct SendRecord {
    uint64_t send_ns;
    uint32_t sequence;
    bool accepted;
    bool in_measure_window;
};

// Each vector has exactly one writer (its topic's publish thread) and is read
// only after all publish threads have joined.
static std::array<std::vector<SendRecord>, 4> g_send_records;
static int64_t g_measure_start_ns = 0;
static int64_t g_measure_stop_ns = std::numeric_limits<int64_t>::max();

// ---------------------------------------------------------------------------
// Deadline-missed listener (publisher side)
// ---------------------------------------------------------------------------
class PubListener : public DataWriterListener {
public:
    explicit PubListener(size_t idx) : idx_(idx) {}

    void on_offered_deadline_missed(
            DataWriter* /*writer*/,
            const OfferedDeadlineMissedStatus& status) override
    {
        g_deadline_missed[idx_].fetch_add(
            status.total_count_change, std::memory_order_relaxed);
    }

    void on_publication_matched(
            DataWriter* /*writer*/,
            const PublicationMatchedStatus& status) override
    {
        if (status.current_count_change > 0)
            std::cout << "[PUB " << g_flows[idx_].topic_name
                      << "] Subscriber matched\n";
        else if (status.current_count_change < 0)
            std::cout << "[PUB " << g_flows[idx_].topic_name
                      << "] Subscriber unmatched\n";
    }

private:
    size_t idx_;
};

// ---------------------------------------------------------------------------
// Per-flow publish loop (one thread each)
// ---------------------------------------------------------------------------
static void publish_loop(DataWriter* writer, size_t idx)
{
    const auto& cfg = g_flows[idx];
    // Per-topic rate/payload/burst overrides let the external ingress workload
    // vary independently of SchedulerLoad's internal event workload. A burst of
    // N samples is emitted back-to-back every N/rate seconds, preserving the
    // configured long-run sample rate while changing arrival burstiness.
    uint32_t rate_hz       = cfg.rate_hz;
    uint32_t payload_bytes = cfg.payload_bytes;
    uint32_t burst_size    = 1;
    {
        const std::string t = cfg.topic_name;
        if (const char* e = std::getenv(("DDS_RATE_HZ_" + t).c_str())) {
            const long v = std::atol(e); if (v > 0) rate_hz = static_cast<uint32_t>(v);
        }
        if (const char* e = std::getenv(("DDS_PAYLOAD_" + t).c_str())) {
            const long v = std::atol(e); if (v > 0) payload_bytes = static_cast<uint32_t>(v);
        }
        if (const char* e = std::getenv(("DDS_BURST_SIZE_" + t).c_str())) {
            const long v = std::atol(e); if (v > 0) burst_size = static_cast<uint32_t>(v);
        }
    }
    const auto burst_interval = std::chrono::nanoseconds(
        1'000'000'000LL * static_cast<int64_t>(burst_size) / rate_hz);

    uint32_t expected_duration_s = 120;
    if (const char* e = std::getenv("DDS_RUN_DURATION_S")) {
        const long v = std::atol(e);
        if (v > 0)
            expected_duration_s = static_cast<uint32_t>(v);
    }
    g_send_records[idx].reserve(
        static_cast<size_t>(rate_hz) * (expected_duration_s + 5));

    std::fprintf(stderr, "[PUBCFG] topic=%s rate_hz=%u payload_bytes=%u burst_size=%u\n",
        cfg.topic_name, rate_hz, payload_bytes, burst_size);

    TsnPayload sample;
    sample.payload().assign(payload_bytes, 0xAA);

    uint32_t seq = 0;
    auto next_send = Clock::now();

    while (g_running.load(std::memory_order_relaxed)) {
        for (uint32_t i = 0; i < burst_size && g_running.load(std::memory_order_relaxed); ++i) {
            auto now_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                Clock::now().time_since_epoch()).count();

            const uint32_t sequence = seq++;
            sample.send_timestamp_ns(static_cast<uint64_t>(now_ns));
            sample.seq_num(sequence);

            g_attempted[idx].fetch_add(1, std::memory_order_relaxed);
            const bool accepted = writer->write(&sample) == RETCODE_OK;
            if (accepted)
                g_sent[idx].fetch_add(1, std::memory_order_relaxed);
            else
                g_write_failed[idx].fetch_add(1, std::memory_order_relaxed);
            g_send_records[idx].push_back({
                static_cast<uint64_t>(now_ns), sequence, accepted,
                now_ns >= g_measure_start_ns && now_ns < g_measure_stop_ns});
        }

        next_send += burst_interval;
        if (auto now = Clock::now(); next_send < now)
            next_send = now + burst_interval;
        std::this_thread::sleep_until(next_send);
    }
}

// ---------------------------------------------------------------------------
// Stats printer (runs in its own thread)
// ---------------------------------------------------------------------------
static void stats_loop()
{
    std::array<uint64_t, 4> prev_sent{};
    while (g_running.load(std::memory_order_relaxed)) {
        for (int i = 0; i < 50 && g_running.load(std::memory_order_relaxed); ++i)
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        if (!g_running) break;

        std::cout << "\n[PUB stats 5s] ";
        for (size_t i = 0; i < g_flows.size(); ++i) {
            auto sent = g_sent[i].load(std::memory_order_relaxed);
            auto dm   = g_deadline_missed[i].load(std::memory_order_relaxed);
            std::cout << g_flows[i].topic_name
                      << ":" << (sent - prev_sent[i]) << "tx"
                      << "/" << dm << "dm  ";
            prev_sent[i] = sent;
        }
        std::cout << std::endl;
    }
}

// ===========================================================================
// main
// ===========================================================================
int main()
{
    std::signal(SIGINT,  sig_handler);
    std::signal(SIGTERM, sig_handler);

    // --- Load XML profiles ---
    if (DomainParticipantFactory::get_instance()
            ->load_XML_profiles_file("pub.xml") != RETCODE_OK) {
        std::cerr << "Cannot load pub.xml\n";
        return 1;
    }

    // --- Per-flow: create participant, type, topic, publisher, writer ---
    struct FlowCtx {
        DomainParticipant* participant = nullptr;
        Publisher*         publisher   = nullptr;
        DataWriter*        writer      = nullptr;
        std::unique_ptr<PubListener> listener;
    };
    std::array<FlowCtx, 4> ctx{};

    for (size_t i = 0; i < g_flows.size(); ++i) {
        const auto& cfg = g_flows[i];

        ctx[i].participant = DomainParticipantFactory::get_instance()
            ->create_participant_with_profile(0, cfg.profile_name);
        if (!ctx[i].participant) {
            std::cerr << "Participant " << cfg.profile_name << " failed\n";
            return 1;
        }

        TypeSupport ts(new TsnPayloadPubSubType());
        if (ts.register_type(ctx[i].participant) != RETCODE_OK) {
            std::cerr << "Type registration failed for " << cfg.topic_name << "\n";
            return 1;
        }

        ctx[i].publisher = ctx[i].participant->create_publisher(PUBLISHER_QOS_DEFAULT);
        if (!ctx[i].publisher) {
            std::cerr << "Publisher for " << cfg.topic_name << " failed\n";
            return 1;
        }

        auto* topic = ctx[i].participant->create_topic(
            cfg.topic_name, ts.get_type_name(), TOPIC_QOS_DEFAULT);
        if (!topic) {
            std::cerr << "Topic " << cfg.topic_name << " failed\n";
            return 1;
        }

        // Reliability is env-selectable for the reliability x FRER experiment
        // (docs/FRAMEWORK_RECONCEPTION.md P4.2): DDS_RELIABLE=1 turns on RTPS
        // ACKNACK retransmission (the closed-loop behaviour FRER masks and a
        // traffic generator cannot reproduce); default BEST_EFFORT (FRER at L2).
        // Per-topic reliability override for the cross-flow contagion
        // experiment: DDS_RELIABLE_TOPICS="SensorData,VideoStream" makes only
        // those topics RELIABLE (the aggressors that storm under loss) and
        // leaves every other topic BEST_EFFORT, so a clean best-effort victim
        // (ControlCmd) can only be perturbed through the shared host->sim I/O
        // boundary. Falls back to the global DDS_RELIABLE flag when unset.
        bool ddsReliable = std::getenv("DDS_RELIABLE")
                        && std::atoi(std::getenv("DDS_RELIABLE")) != 0;
        if (const char* relTopics = std::getenv("DDS_RELIABLE_TOPICS");
            relTopics && relTopics[0] != '\0') {
            const std::string want = relTopics;
            const std::string tn   = cfg.topic_name;
            ddsReliable = false;
            for (size_t pos = 0; pos <= want.size(); ) {
                const size_t comma = want.find(',', pos);
                const size_t len   = (comma == std::string::npos ? want.size() : comma) - pos;
                if (want.compare(pos, len, tn) == 0) { ddsReliable = true; break; }
                if (comma == std::string::npos) break;
                pos = comma + 1;
            }
        }
        DataWriterQos wqos;
        ctx[i].publisher->get_default_datawriter_qos(wqos);
        wqos.reliability().kind = ddsReliable ? RELIABLE_RELIABILITY_QOS
                                              : BEST_EFFORT_RELIABILITY_QOS;
        wqos.history().kind     = KEEP_LAST_HISTORY_QOS;
        wqos.history().depth    = ddsReliable ? 200 : 10;
        // Heartbeat period is env-selectable (DDS_HEARTBEAT_MS) for the
        // retransmission-onset sweep; unset keeps the FastDDS default (~3 s).
        // Only meaningful for RELIABLE (it drives ACKNACK/retransmit timing).
        if (ddsReliable) {
            if (const char* hbEnv = std::getenv("DDS_HEARTBEAT_MS")) {
                const int hbMs = std::atoi(hbEnv);
                if (hbMs > 0) {
                    wqos.reliable_writer_qos().times.heartbeat_period.seconds =
                        static_cast<int32_t>(hbMs / 1000);
                    wqos.reliable_writer_qos().times.heartbeat_period.nanosec =
                        static_cast<uint32_t>((hbMs % 1000) * 1'000'000ULL);
                    fprintf(stderr, "[dds_pub] writer[%zu] heartbeat_period set to %d ms "
                        "(sec=%d nsec=%u)\n", (size_t)i, hbMs,
                        wqos.reliable_writer_qos().times.heartbeat_period.seconds,
                        wqos.reliable_writer_qos().times.heartbeat_period.nanosec);
                }
            }
        }
        wqos.transport_priority().value = cfg.transport_prio;
        wqos.deadline().period.seconds =
            static_cast<int32_t>(cfg.deadline_ns / 1'000'000'000);
        wqos.deadline().period.nanosec =
            static_cast<uint32_t>(cfg.deadline_ns % 1'000'000'000);
        // LIFESPAN QoS (DDS_LIFESPAN_MS = milliseconds, or "deadline" for this
        // topic's own deadline): a sample older than the lifespan is purged from
        // the writer cache and never (re)transmitted -- a NACK for it draws a GAP
        // instead of a resend. reliable+LIFESPAN(deadline) is deadline-aware
        // reliability: it recovers only frames that can still meet the deadline
        // and drops the rest, suppressing the late-retransmission storm that
        // plain reliable produces under loss. Applied whenever set (harmless on
        // best-effort, which already drops).
        if (const char* ls = std::getenv("DDS_LIFESPAN_MS"); ls && ls[0] != '\0') {
            const int64_t lifespan_ns = (std::string(ls) == "deadline")
                ? cfg.deadline_ns
                : std::atoll(ls) * 1'000'000LL;
            if (lifespan_ns > 0) {
                wqos.lifespan().duration.seconds =
                    static_cast<int32_t>(lifespan_ns / 1'000'000'000);
                wqos.lifespan().duration.nanosec =
                    static_cast<uint32_t>(lifespan_ns % 1'000'000'000);
            }
        }

        ctx[i].listener = std::make_unique<PubListener>(i);
        ctx[i].writer = ctx[i].publisher->create_datawriter(
            topic, wqos, ctx[i].listener.get());
        if (!ctx[i].writer) {
            std::cerr << "DataWriter " << cfg.topic_name << " failed\n";
            return 1;
        }
    }

    // --- Banner ---
    std::cout << "Publisher running — " << g_flows.size() << " flows (separate participants):\n";
    for (const auto& c : g_flows) {
        std::cout << "  " << std::left << std::setw(14) << c.topic_name
                  << std::right
                  << std::setw(5) << c.rate_hz << " Hz  "
                  << std::setw(5) << c.payload_bytes << " B  PCP "
                  << c.transport_prio
                  << "  DEADLINE " << (c.deadline_ns / 1'000'000) << " ms"
                  << "  [" << c.profile_name << "]\n";
    }

    // --- Start threads ---
    const int64_t publisher_start_ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
        Clock::now().time_since_epoch()).count();
    int64_t measure_delay_ms = 0;
    int64_t measure_duration_ms = 0;
    if (const char* e = std::getenv("DDS_MEASURE_DELAY_MS"))
        measure_delay_ms = std::max<int64_t>(0, std::atoll(e));
    if (const char* e = std::getenv("DDS_MEASURE_DURATION_MS"))
        measure_duration_ms = std::max<int64_t>(0, std::atoll(e));
    g_measure_start_ns = publisher_start_ns + measure_delay_ms * 1'000'000LL;
    g_measure_stop_ns = measure_duration_ms > 0
        ? g_measure_start_ns + measure_duration_ms * 1'000'000LL
        : std::numeric_limits<int64_t>::max();
    std::fprintf(stderr,
        "[PUB-MEASURE-WINDOW] start_ns=%lld stop_ns=%lld delay_ms=%lld duration_ms=%lld\n",
        static_cast<long long>(g_measure_start_ns),
        static_cast<long long>(g_measure_stop_ns),
        static_cast<long long>(measure_delay_ms),
        static_cast<long long>(measure_duration_ms));

    std::vector<std::thread> threads;
    for (size_t i = 0; i < g_flows.size(); ++i)
        threads.emplace_back(publish_loop, ctx[i].writer, i);
    std::thread stats_thr(stats_loop);

    while (g_running)
        std::this_thread::sleep_for(std::chrono::milliseconds(200));

    for (auto& t : threads)  t.join();
    stats_thr.join();

    // --- Final summary ---
    std::cout << "\n===== PUBLISHER FINAL =====\n";
    for (size_t i = 0; i < g_flows.size(); ++i) {
        std::cout << g_flows[i].topic_name << ": "
                  << g_attempted[i].load() << " attempted, "
                  << g_sent[i].load() << " sent, "
                  << g_write_failed[i].load() << " write-failed, "
                  << g_deadline_missed[i].load() << " deadline-missed\n";
    }

    bool ledger_ok = true;
    if (const char* ledger_path = std::getenv("DDS_PUB_SEND_CSV");
        ledger_path && ledger_path[0] != '\0') {
        std::ofstream ledger(ledger_path);
        if (!ledger) {
            std::cerr << "Cannot open publisher send ledger: " << ledger_path << "\n";
            ledger_ok = false;
        }
        else {
            ledger << "topic,seq,send_ns,accepted,in_measure_window\n";
            for (size_t i = 0; i < g_flows.size(); ++i) {
                uint64_t measured_attempted = 0;
                uint64_t measured_accepted = 0;
                uint64_t measured_failed = 0;
                uint32_t first_seq = 0;
                uint32_t last_seq = 0;
                uint64_t first_send_ns = 0;
                uint64_t last_send_ns = 0;
                bool have_accepted = false;
                for (const auto& record : g_send_records[i]) {
                    ledger << g_flows[i].topic_name << ',' << record.sequence << ','
                           << record.send_ns << ',' << (record.accepted ? 1 : 0) << ','
                           << (record.in_measure_window ? 1 : 0) << '\n';
                    if (!record.in_measure_window)
                        continue;
                    ++measured_attempted;
                    if (!record.accepted) {
                        ++measured_failed;
                        continue;
                    }
                    ++measured_accepted;
                    if (!have_accepted) {
                        first_seq = record.sequence;
                        first_send_ns = record.send_ns;
                        have_accepted = true;
                    }
                    last_seq = record.sequence;
                    last_send_ns = record.send_ns;
                }
                std::fprintf(stderr,
                    "[PUB-MEASURE] topic=%s attempted=%llu accepted=%llu failed=%llu "
                    "first_seq=%u last_seq=%u first_send_ns=%llu last_send_ns=%llu\n",
                    g_flows[i].topic_name,
                    static_cast<unsigned long long>(measured_attempted),
                    static_cast<unsigned long long>(measured_accepted),
                    static_cast<unsigned long long>(measured_failed), first_seq, last_seq,
                    static_cast<unsigned long long>(first_send_ns),
                    static_cast<unsigned long long>(last_send_ns));
            }
            std::fprintf(stderr, "[PUB-MEASURE] wrote ledger=%s\n", ledger_path);
        }
    }

    // --- Cleanup ---
    for (auto& c : ctx) {
        c.participant->delete_contained_entities();
        DomainParticipantFactory::get_instance()->delete_participant(c.participant);
    }
    return ledger_ok ? 0 : 2;
}
