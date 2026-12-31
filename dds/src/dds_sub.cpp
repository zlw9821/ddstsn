// dds_sub.cpp — Multi-topic DDS subscriber for DDS-over-TSN HIL experiments
//
// Each topic uses a SEPARATE DomainParticipant with a dedicated multicast
// user-data port (sub.xml profiles: sub_ctrl/sub_sensor/sub_video/sub_diag),
// matching the publisher's 4-participant architecture.
//
// Reliability: BEST_EFFORT — FRER (IEEE 802.1CB) provides link-layer
// redundancy; DDS-level retransmission would disrupt TAS time-slot planning.
//
// For each received sample the subscriber:
//   1. Extracts send_timestamp_ns and computes E2E latency.
//   2. Checks against the application-level E2E deadline.
//   3. Detects sequence gaps (lost packets).
//   4. Monitors DDS DEADLINE QoS violations via listener callback.
//   5. Records the latency in memory for CSV export after reception ends.
//   6. Prints periodic (5 s) and final statistics to stdout.

#include <cstdlib>   // getenv, atoi (env-selectable QoS)
#include "TsnDataPubSubTypes.hpp"

#include <fastdds/dds/domain/DomainParticipantFactory.hpp>
#include <fastdds/dds/domain/DomainParticipant.hpp>
#include <fastdds/dds/subscriber/Subscriber.hpp>
#include <fastdds/dds/subscriber/DataReader.hpp>
#include <fastdds/dds/subscriber/DataReaderListener.hpp>
#include <fastdds/dds/subscriber/SampleInfo.hpp>
#include <fastdds/dds/topic/TypeSupport.hpp>
#include <fastdds/dds/topic/Topic.hpp>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <charconv>
#include <climits>
#include <cstdint>
#include <csignal>
#include <exception>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <mutex>
#include <string>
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
// Flow specification — must match publisher's g_flows
// ---------------------------------------------------------------------------
struct FlowSpec {
    const char* topic_name;
    const char* profile_name;     // XML participant profile
    int64_t     e2e_deadline_us;  // application-level E2E latency threshold
    int64_t     dds_deadline_ns;  // DDS DEADLINE QoS (requested, same as offered)
};

static constexpr std::array<FlowSpec, 4> g_flows = {{
    {"ControlCmd",  "sub_ctrl",     2'000,   2'000'000},
    {"SensorData",  "sub_sensor",   5'000,  10'000'000},
    {"VideoStream", "sub_video",   20'000,  66'000'000},
    {"DiagLog",     "sub_diag",   100'000, 200'000'000},
}};

// ---------------------------------------------------------------------------
// Per-flow statistics
// ---------------------------------------------------------------------------
struct FlowStats {
    std::mutex  mtx;
    uint64_t    rx_count              = 0;
    uint64_t    e2e_violations        = 0;
    uint64_t    dds_deadline_missed   = 0;
    int64_t     lat_min_us            = INT64_MAX;
    int64_t     lat_max_us            = 0;
    int64_t     lat_sum_us            = 0;
    uint32_t    last_seq              = UINT32_MAX;
    uint64_t    lost_count            = 0;

    // For periodic delta reporting
    uint64_t    prev_rx               = 0;
    uint64_t    prev_e2e_viol         = 0;
};

static std::array<FlowStats, 4> g_stats;

// ---------------------------------------------------------------------------
// Preallocated latency log. Each block has one writer, including when two
// transport threads deliver callbacks for the same reader.
// ---------------------------------------------------------------------------
struct LogRow {
    uint64_t recv_ns;
    int64_t latency_us;
    uint32_t seq;
    uint32_t flow;
};

struct LogBlock {
    std::array<LogRow, 256> rows;
    size_t used = 0;
};

static std::vector<LogBlock> g_log_blocks;
static std::atomic<size_t> g_next_block{0};
static std::atomic_bool g_log_full{false};

static bool prepare_log()
{
    size_t blocks = 4096;  // 1,048,576 rows by default
    if (const char* value = std::getenv("DDS_SUB_LOG_BLOCKS")) {
        const char* end = value + std::char_traits<char>::length(value);
        auto parsed = std::from_chars(value, end, blocks);
        if (parsed.ec != std::errc{} || parsed.ptr != end || blocks == 0) {
            std::cerr << "DDS_SUB_LOG_BLOCKS must be a positive integer\n";
            return false;
        }
    }
    try {
        g_log_blocks.resize(blocks);
    } catch (const std::exception& err) {
        std::cerr << "Cannot preallocate subscriber log: " << err.what() << '\n';
        return false;
    }
    return true;
}

static void record_latency(const LogRow& row)
{
    static thread_local LogBlock* block = nullptr;
    if (block == nullptr || block->used == block->rows.size()) {
        const size_t slot = g_next_block.fetch_add(1, std::memory_order_relaxed);
        if (slot >= g_log_blocks.size()) {
            g_log_full.store(true, std::memory_order_relaxed);
            g_running.store(false, std::memory_order_relaxed);
            return;
        }
        block = &g_log_blocks[slot];
    }
    block->rows[block->used++] = row;
}

static bool export_log(std::ofstream& csv)
{
    // Readers have stopped. Sort the populated rows by their original timestamps.
    std::vector<const LogRow*> ordered;
    size_t count = 0;
    for (const auto& block : g_log_blocks) count += block.used;
    ordered.reserve(count);
    for (const auto& block : g_log_blocks)
        for (size_t i = 0; i < block.used; ++i)
            ordered.push_back(&block.rows[i]);
    std::stable_sort(ordered.begin(), ordered.end(), [](const LogRow* a, const LogRow* b) {
        return a->recv_ns < b->recv_ns;
    });
    csv << "recv_ns,topic,seq,latency_us\n";
    for (const auto* row : ordered)
        csv << row->recv_ns << ',' << g_flows[row->flow].topic_name << ','
            << row->seq << ',' << row->latency_us << '\n';
    csv.close();
    if (!csv) std::cerr << "Failed writing latency_log.csv\n";
    if (g_log_full) std::cerr << "Subscriber latency log exhausted; increase DDS_SUB_LOG_BLOCKS\n";
    return csv.good() && !g_log_full;
}

// ---------------------------------------------------------------------------
// Listener — one instance per DataReader
// ---------------------------------------------------------------------------
class FlowListener : public DataReaderListener {
public:
    explicit FlowListener(size_t idx) : idx_(idx) {}

    void on_data_available(DataReader* reader) override
    {
        TsnPayload sample;
        SampleInfo  info;

        while (reader->take_next_sample(&sample, &info) == RETCODE_OK) {
            if (!info.valid_data) continue;

            // --- Latency computation ---
            auto recv_ns = static_cast<uint64_t>(
                std::chrono::duration_cast<std::chrono::nanoseconds>(
                    Clock::now().time_since_epoch()).count());
            uint64_t send_ns  = sample.send_timestamp_ns();
            int64_t  lat_us   = static_cast<int64_t>((recv_ns - send_ns) / 1000);

            uint32_t seq = sample.seq_num();

            // --- Update stats (under lock) ---
            {
                auto& s = g_stats[idx_];
                std::lock_guard<std::mutex> lk(s.mtx);

                s.rx_count++;
                s.lat_sum_us += lat_us;
                s.lat_min_us = std::min(s.lat_min_us, lat_us);
                s.lat_max_us = std::max(s.lat_max_us, lat_us);

                if (lat_us > g_flows[idx_].e2e_deadline_us)
                    s.e2e_violations++;

                // Sequence gap detection
                if (s.last_seq != UINT32_MAX && seq > s.last_seq + 1)
                    s.lost_count += (seq - s.last_seq - 1);
                s.last_seq = seq;
            }

            record_latency({recv_ns, lat_us, seq, static_cast<uint32_t>(idx_)});
        }
    }

    void on_requested_deadline_missed(
            DataReader* /*reader*/,
            const RequestedDeadlineMissedStatus& status) override
    {
        auto& s = g_stats[idx_];
        std::lock_guard<std::mutex> lk(s.mtx);
        s.dds_deadline_missed += status.total_count_change;
    }

    void on_subscription_matched(
            DataReader* /*reader*/,
            const SubscriptionMatchedStatus& status) override
    {
        if (status.current_count_change > 0)
            std::cout << "[SUB " << g_flows[idx_].topic_name
                      << "] Publisher matched\n";
        else if (status.current_count_change < 0)
            std::cout << "[SUB " << g_flows[idx_].topic_name
                      << "] Publisher unmatched\n";
    }

private:
    size_t idx_;
};

// ---------------------------------------------------------------------------
// Stats printer (5-second intervals)
// ---------------------------------------------------------------------------
static void stats_loop()
{
    while (g_running.load(std::memory_order_relaxed)) {
        // Sleep in small increments so join() doesn't block long after SIGTERM
        for (int i = 0; i < 50 && g_running.load(std::memory_order_relaxed); ++i)
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        if (!g_running) break;

        std::cout << "\n===== Subscriber stats (last 5 s) =====\n"
                  << std::left  << std::setw(14) << "Topic"
                  << std::right << std::setw(8)  << "Rx"
                  << std::setw(12) << "Lat.min"
                  << std::setw(12) << "Lat.avg"
                  << std::setw(12) << "Lat.max"
                  << std::setw(8)  << "E2E.V"
                  << std::setw(8)  << "DDS.V"
                  << std::setw(8)  << "Lost"
                  << '\n';

        for (size_t i = 0; i < g_flows.size(); ++i) {
            auto& s = g_stats[i];
            std::lock_guard<std::mutex> lk(s.mtx);

            uint64_t delta_rx  = s.rx_count - s.prev_rx;
            uint64_t delta_vio = s.e2e_violations - s.prev_e2e_viol;
            int64_t  avg_us    = (s.rx_count > 0)
                                     ? (s.lat_sum_us / static_cast<int64_t>(s.rx_count))
                                     : 0;

            std::cout << std::left  << std::setw(14) << g_flows[i].topic_name
                      << std::right << std::setw(8)  << delta_rx;
            if (s.rx_count > 0) {
                std::cout << std::setw(10) << s.lat_min_us << "us"
                          << std::setw(10) << avg_us       << "us"
                          << std::setw(10) << s.lat_max_us << "us";
            } else {
                std::cout << std::setw(12) << "-"
                          << std::setw(12) << "-"
                          << std::setw(12) << "-";
            }
            std::cout << std::setw(8) << delta_vio
                      << std::setw(8) << s.dds_deadline_missed
                      << std::setw(8) << s.lost_count
                      << '\n';

            s.prev_rx       = s.rx_count;
            s.prev_e2e_viol = s.e2e_violations;
        }

    }
}

// ===========================================================================
// main
// ===========================================================================
int main()
{
    std::signal(SIGINT,  sig_handler);
    std::signal(SIGTERM, sig_handler);

    // --- CSV log ---
    std::ofstream csv("latency_log.csv");
    if (!csv) {
        std::cerr << "Cannot open latency_log.csv\n";
        return 1;
    }
    if (!prepare_log()) return 1;

    // --- Load XML profiles ---
    if (DomainParticipantFactory::get_instance()
            ->load_XML_profiles_file("sub.xml") != RETCODE_OK) {
        std::cerr << "Cannot load sub.xml\n";
        return 1;
    }

    // --- Per-flow: create participant, type, topic, subscriber, reader ---
    struct FlowCtx {
        DomainParticipant* participant = nullptr;
        Subscriber*        subscriber = nullptr;
        DataReader*        reader     = nullptr;
        std::unique_ptr<FlowListener> listener;
    };
    std::array<FlowCtx, 4> ctx{};

    for (size_t i = 0; i < g_flows.size(); ++i) {
        const auto& spec = g_flows[i];

        ctx[i].participant = DomainParticipantFactory::get_instance()
            ->create_participant_with_profile(0, spec.profile_name);
        if (!ctx[i].participant) {
            std::cerr << "Participant " << spec.profile_name << " failed\n";
            return 1;
        }

        TypeSupport ts(new TsnPayloadPubSubType());
        if (ts.register_type(ctx[i].participant) != RETCODE_OK) {
            std::cerr << "Type registration failed for " << spec.topic_name << "\n";
            return 1;
        }

        ctx[i].subscriber = ctx[i].participant->create_subscriber(SUBSCRIBER_QOS_DEFAULT);
        if (!ctx[i].subscriber) {
            std::cerr << "Subscriber for " << spec.topic_name << " failed\n";
            return 1;
        }

        auto* topic = ctx[i].participant->create_topic(
            spec.topic_name, ts.get_type_name(), TOPIC_QOS_DEFAULT);
        if (!topic) {
            std::cerr << "Topic " << spec.topic_name << " failed\n";
            return 1;
        }

        // Env-selectable reliability (see dds_pub.cpp): DDS_RELIABLE=1 makes the
        // reader request RELIABLE, so missed sequence numbers trigger ACKNACK and
        // the writer retransmits. Must match the writer to establish a reliable
        // endpoint pair. Default BEST_EFFORT.
        // Per-topic override (see dds_pub.cpp): DDS_RELIABLE_TOPICS names the
        // topics whose reader requests RELIABLE; the reader side must match the
        // writer for the reliable pair (and hence the retransmission storm) to
        // form. Falls back to the global DDS_RELIABLE flag when unset.
        bool ddsReliable = std::getenv("DDS_RELIABLE")
                        && std::atoi(std::getenv("DDS_RELIABLE")) != 0;
        if (const char* relTopics = std::getenv("DDS_RELIABLE_TOPICS");
            relTopics && relTopics[0] != '\0') {
            const std::string want = relTopics;
            const std::string tn   = spec.topic_name;
            ddsReliable = false;
            for (size_t pos = 0; pos <= want.size(); ) {
                const size_t comma = want.find(',', pos);
                const size_t len   = (comma == std::string::npos ? want.size() : comma) - pos;
                if (want.compare(pos, len, tn) == 0) { ddsReliable = true; break; }
                if (comma == std::string::npos) break;
                pos = comma + 1;
            }
        }
        DataReaderQos rqos;
        ctx[i].subscriber->get_default_datareader_qos(rqos);
        rqos.reliability().kind = ddsReliable ? RELIABLE_RELIABILITY_QOS
                                              : BEST_EFFORT_RELIABILITY_QOS;
        rqos.history().kind     = KEEP_LAST_HISTORY_QOS;
        rqos.history().depth    = ddsReliable ? 200 : 10;
        rqos.deadline().period.seconds =
            static_cast<int32_t>(spec.dds_deadline_ns / 1'000'000'000);
        rqos.deadline().period.nanosec =
            static_cast<uint32_t>(spec.dds_deadline_ns % 1'000'000'000);
        // LIFESPAN (see dds_pub.cpp): the reader also purges samples older than
        // the lifespan, so expired recovered frames are dropped rather than
        // delivered stale. Must match the writer for deadline-aware reliability.
        if (const char* ls = std::getenv("DDS_LIFESPAN_MS"); ls && ls[0] != '\0') {
            const int64_t lifespan_ns = (std::string(ls) == "deadline")
                ? spec.dds_deadline_ns
                : std::atoll(ls) * 1'000'000LL;
            if (lifespan_ns > 0) {
                rqos.lifespan().duration.seconds =
                    static_cast<int32_t>(lifespan_ns / 1'000'000'000);
                rqos.lifespan().duration.nanosec =
                    static_cast<uint32_t>(lifespan_ns % 1'000'000'000);
            }
        }

        ctx[i].listener = std::make_unique<FlowListener>(i);
        ctx[i].reader = ctx[i].subscriber->create_datareader(
            topic, rqos, ctx[i].listener.get());
        if (!ctx[i].reader) {
            std::cerr << "DataReader " << spec.topic_name << " failed\n";
            return 1;
        }
    }

    // --- Banner ---
    std::cout << "Subscriber running — " << g_flows.size() << " flows:\n";
    for (const auto& s : g_flows) {
        std::cout << "  " << std::left << std::setw(14) << s.topic_name
                  << " E2E " << std::setw(7) << std::right
                  << (s.e2e_deadline_us / 1000) << " ms"
                  << "  DDS DEADLINE "
                  << (s.dds_deadline_ns / 1'000'000) << " ms\n";
    }
    std::cout << "  CSV log: latency_log.csv\n";

    // --- Stats thread ---
    std::thread stats_thr(stats_loop);

    while (g_running)
        std::this_thread::sleep_for(std::chrono::milliseconds(200));

    stats_thr.join();

    for (auto& c : ctx) {
        if (c.participant->delete_contained_entities() != RETCODE_OK ||
            DomainParticipantFactory::get_instance()->delete_participant(c.participant) != RETCODE_OK) {
            std::cerr << "Failed to stop subscriber before CSV export\n";
            return 1;
        }
    }
    const bool saved = export_log(csv);

    // --- Final summary ---
    std::cout << "\n===== SUBSCRIBER FINAL =====\n";
    for (size_t i = 0; i < g_flows.size(); ++i) {
        auto& s = g_stats[i];
        int64_t avg = (s.rx_count > 0)
                          ? (s.lat_sum_us / static_cast<int64_t>(s.rx_count))
                          : 0;
        double loss_pct = (s.rx_count + s.lost_count > 0)
            ? 100.0 * static_cast<double>(s.lost_count)
                     / static_cast<double>(s.rx_count + s.lost_count)
            : 0.0;
        double viol_pct = (s.rx_count > 0)
            ? 100.0 * static_cast<double>(s.e2e_violations)
                     / static_cast<double>(s.rx_count)
            : 0.0;

        std::cout << g_flows[i].topic_name << ":\n"
                  << "  Received:       " << s.rx_count << '\n'
                  << "  Lost:           " << s.lost_count
                  << " (" << std::fixed << std::setprecision(2) << loss_pct << "%)\n";
        if (s.rx_count > 0) {
            std::cout << "  Latency (us):   min=" << s.lat_min_us
                      << "  avg=" << avg
                      << "  max=" << s.lat_max_us << '\n';
        } else {
            std::cout << "  Latency (us):   (no data)\n";
        }
        std::cout << "  E2E violations: " << s.e2e_violations
                  << " (" << viol_pct << "%)"
                  << "  [threshold " << g_flows[i].e2e_deadline_us << " us]\n"
                  << "  DDS violations: " << s.dds_deadline_missed << "\n\n";
    }

    return saved ? 0 : 1;
}
