#ifndef CONTEXT_ASSEMBLER_HPP
#define CONTEXT_ASSEMBLER_HPP

#include "core/ContextStore.hpp"
#include "core/Types.hpp"
#include <cstdint>
#include <unordered_map>
#include <vector>
#include <unordered_set>

namespace hcm 
{

struct AssemblerConfig
{
    uint32_t tokenBudget = 2048;
    float persistentWeight = 0.4f; // alpha
    float relevanceWeight = 0.6f; // beta
    float globalPersistentThreshold = 0.85f;
    float outOfTopicConfidence = 0.8f;
    bool includeHistorical = true;
};

struct AssembledContext
{
    std::vector<const MessageNode*> selectedMessages;
    uint32_t totalTokensUsed = 0;
    uint32_t candidateCount = 0;
    uint32_t dependenciesResolved = 0;
};

class ContextAssembler
{
public:
    explicit ContextAssembler(AssemblerConfig config = {}): m_config(config) {}

    void setConfig(const AssemblerConfig& config) { m_config = config; }
    const AssemblerConfig& getConfig() const { return m_config; }

    AssembledContext assemble(const ContextStore& store,
                              const std::vector<TopicAssignment>& activeTopics,
                              const std::unordered_map<MessageID, float>& relevanceMap) const;
                              
private:
    AssemblerConfig m_config;

    struct ScoredCandidate
    {
        const MessageNode* node;
        float finalScore;
    };

    bool isEligible(const MessageNode& node) const;
    float computeScore(const MessageNode& node, float topicConfidence, float queryRelevance) const;

    void collectWithDependencies(const ContextStore& store,
                                 const MessageNode* node, 
                                 std::unordered_set<MessageID>& visited,
                                 std::vector<const MessageNode*>& chain,
                                 uint32_t& chainTokens) const;
};

}

#endif