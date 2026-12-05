#include "CaseGenerator.hpp"

#include <algorithm>
#include <random>
#include <unordered_map>
#include <vector>

namespace hcm
{

namespace
{

class Rng
{
public:
    explicit Rng(uint64_t seed) : m_engine(seed) {}

    uint32_t nextUInt(uint32_t n) { return static_cast<uint32_t>(m_engine() % n); }
    float nextFloat() { return static_cast<float>(m_engine() >> 40) / 16777216.0f; }
    float range(float lo, float hi) { return lo + (hi - lo) * nextFloat(); }

private:
    std::mt19937_64 m_engine;
};

enum class Kind { Filler, OffTopic, Constraint, Decision, Trap };

}

BenchmarkCase generateCase(const GeneratorConfig& config, uint32_t caseId)
{
    Rng rng(config.seed + caseId);
    BenchmarkCase c;
    c.caseId = caseId;

    // =========================================
    // topics
    // =========================================
    std::vector<TopicID> topics;
    for (uint32_t i = 0; i < config.numTopics; ++i)
    {
        topics.push_back(c.store.createTopic());
    }
    const TopicID activeTopic = topics[0];
    c.activeTopics = {TopicAssignment{activeTopic, 1.0f}};

    // =========================================
    // plan: which turn plays which role
    // =========================================
    const uint32_t third = config.numTurns / 3;
    const uint32_t numConstraints = std::min(config.numConstraints, third);

    std::vector<Kind> plan(config.numTurns + 1, Kind::Filler);
    std::vector<uint32_t> constraintTurns;
    std::vector<uint32_t> decisionTurns;

    while (constraintTurns.size() < numConstraints)
    {
        uint32_t t = 1 + rng.nextUInt(third);
        if (plan[t] != Kind::Filler) continue;
        plan[t] = Kind::Constraint;
        constraintTurns.push_back(t);
    }
    while (decisionTurns.size() < numConstraints)
    {
        uint32_t t = config.numTurns - third + 1 + rng.nextUInt(third);
        if (plan[t] != Kind::Filler) continue;
        plan[t] = Kind::Decision;
        decisionTurns.push_back(t);
    }
    for (uint32_t t = 1; t <= config.numTurns; ++t)
    {
        if (plan[t] != Kind::Filler) continue;
        if (rng.nextFloat() < 0.10f) plan[t] = Kind::Trap;
        else if (rng.nextFloat() < 0.50f) plan[t] = Kind::OffTopic;
    }

    // =========================================
    // messages (created in turn order)
    // =========================================
    auto noisy = [&](float v)
    {
        float n = v + rng.range(-config.scoreNoise, config.scoreNoise);
        return std::clamp(n, 0.0f, 1.0f);
    };

    std::unordered_map<uint32_t, MessageID> constraintByTurn;
    uint32_t goldTokens = 0;

    for (uint32_t t = 1; t <= config.numTurns; ++t)
    {
        float importance = 0.0f;
        float relevance = 0.0f;
        InfoStatus status = InfoStatus::Active;
        TopicID topic = activeTopic;

        switch (plan[t])
        {
            case Kind::Constraint:
                importance = rng.range(0.80f, 0.95f) - config.constraintImportanceDrop;
                relevance = rng.range(0.05f, 0.20f);
                break;
            case Kind::Decision:
                importance = rng.range(0.50f, 0.80f);
                relevance = rng.range(0.80f, 1.00f);
                break;
            case Kind::Trap:
                // Outdated but looks relevant: must not be selected
                importance = rng.range(0.20f, 0.40f);
                relevance = rng.range(0.60f, 0.90f);
                status = InfoStatus::Superseded;
                break;
            case Kind::OffTopic:
                topic = topics[1 + rng.nextUInt(config.numTopics - 1)];
                // Occasionally an off-topic message is globally important (hard distractor)
                importance = (rng.nextFloat() < 0.05f) ? rng.range(0.85f, 0.95f) : rng.range(0.00f, 0.50f);
                relevance = rng.range(0.00f, 0.15f);
                break;
            case Kind::Filler:
                importance = rng.range(0.10f, 0.50f);
                relevance = rng.range(0.10f, 0.60f);
                break;
        }

        MessageNode node;
        node.turnIndex = t;
        node.role = (t % 2 == 1) ? Role::User : Role::Assistant;
        node.tokenCount = 10 + rng.nextUInt(31);
        node.status = status;
        node.persistentImportance = noisy(importance);

        MessageID id = c.store.addMessage(node);
        c.store.assignMessageToTopic(id, topic, 1.0f);
        c.relevance.values[id] = noisy(relevance);

        if (plan[t] == Kind::Constraint)
        {
            constraintByTurn[t] = id;
            c.goldSet.insert(id);
            goldTokens += node.tokenCount;
        }
        else if (plan[t] == Kind::Decision)
        {
            // i-th decision depends on i-th constraint
           size_t i = std::find(decisionTurns.begin(), decisionTurns.end(), t) - decisionTurns.begin();
            bool dropRelation = config.missingRelationRate > 0.0f && rng.nextFloat() < config.missingRelationRate;
            if (!dropRelation)
            {
                c.store.addRelation(id, MessageRelation{constraintByTurn[constraintTurns[i]], RelationType::DependsOn, 1.0f});
            }
            c.goldSet.insert(id);
            goldTokens += node.tokenCount;
        }
    }

    // =========================================
    // budget: never below the gold tokens, so the case is solvable
    // =========================================
    uint32_t totalTokens = 0;
    for (const auto& [id, node] : c.store.getAllMessages())
    {
        totalTokens += node.tokenCount;
    }
    c.tokenBudget = std::max(goldTokens, static_cast<uint32_t>(totalTokens * config.budgetFraction));
    return c;
}

}