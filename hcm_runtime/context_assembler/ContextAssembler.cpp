#include "ContextAssembler.hpp"
#include "core/Types.hpp"

#include <algorithm>
#include <cstdint>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace hcm 
{

bool ContextAssembler::isEligible(const MessageNode &node) const
{
    switch (node.status) 
    {
        case InfoStatus::Active:
            return true;
        case InfoStatus::Historical:
            return m_config.includeHistorical;
        case InfoStatus::Superseded:
        case InfoStatus::Redundant:
        case InfoStatus::Archived:
            return false;
    }
    return false;
}

float ContextAssembler::computeScore(const MessageNode &node, float topicConfidence, float queryRelevance) const
{
    float baseScore = (m_config.persistentWeight * node.persistentImportance) + 
                      (m_config.relevanceWeight * queryRelevance);
    return baseScore * topicConfidence;
}

void ContextAssembler::collectWithDependencies(const ContextStore &store, const MessageNode *node, std::unordered_set<MessageID> &visited, std::vector<const MessageNode *> &chain, uint32_t &chainTokens) const
{
    if (!node || visited.count(node->id)) return;
    visited.insert(node->id);

    for (const auto& rel : node->relations)
    {
        if (rel.type == RelationType::DependsOn)
        {
            const MessageNode* depNode = store.getMessage(rel.targetMessageId);
            if (depNode && !visited.count(depNode->id))
            {
                collectWithDependencies(store, depNode, visited, chain, chainTokens);
            }
        }
    }

    chain.push_back(node);
    chainTokens += node->tokenCount;
}

AssembledContext ContextAssembler::assemble(const ContextStore &store, const std::vector<TopicAssignment> &activeTopics, const std::unordered_map<MessageID, float>& relevanceMap) const
{
    AssembledContext result;
    std::unordered_map<MessageID, ScoredCandidate> candidateMap;

    for (const auto& topicAssign : activeTopics)
    {
        auto topicMessages = store.getMessagesByTopic(topicAssign.topicId);
        for (const MessageNode* msg : topicMessages)
        {
            if (!isEligible(*msg)) continue;
            
            float score = computeScore(*msg, topicAssign.confidence, relevanceMap.at(msg->id));
            auto it = candidateMap.find(msg->id);
            if (it == candidateMap.end() || score > it->second.finalScore)
            {
                candidateMap[msg->id] = ScoredCandidate{msg, score};
            }
        }
    }

    for (const auto& [id, msg] : store.getAllMessages()) 
    {
        if (msg.persistentImportance >= m_config.globalPersistentThreshold && isEligible(msg)) 
        {
            if (!candidateMap.count(id)) 
            {
                // Confidence reduces (0.8) <- out of topic
                float score = computeScore(msg, m_config.outOfTopicConfidence, relevanceMap.at(msg.id));
                candidateMap[id] = ScoredCandidate{&msg, score};
            }
        }
    }

    std::vector<ScoredCandidate> ranked;
    ranked.reserve(candidateMap.size());
    for (auto& [id, cand] : candidateMap)
    {
        ranked.push_back(cand);
    }
    result.candidateCount = static_cast<uint32_t>(ranked.size());

    std::sort(ranked.begin(), ranked.end(), [](const ScoredCandidate& a, const ScoredCandidate& b) 
    {
        if (a.finalScore != b.finalScore) 
        {
            return a.finalScore > b.finalScore; // Higher score first
        }
        if (a.node->turnIndex != b.node->turnIndex) 
        {
            return a.node->turnIndex > b.node->turnIndex; // More recent turn first
        }
        return a.node->id.value > b.node->id.value; // Deterministic fallback: higher ID first (or < for lower ID first)
    });

    std::unordered_set<MessageID> selectedIds;

    for (const auto& cand : ranked)
    {
        if (selectedIds.count(cand.node->id)) continue;

        std::unordered_set<MessageID> tempVisited = selectedIds;
        std::vector<const MessageNode*> dependencyChain;
        uint32_t chainTokens = 0;

        collectWithDependencies(store, cand.node, tempVisited, dependencyChain, chainTokens);

        if (result.totalTokensUsed + chainTokens <= m_config.tokenBudget)
        {
            if (dependencyChain.size() > 1)
            {
                result.dependenciesResolved += static_cast<uint32_t>(dependencyChain.size() -1);
            }
            for (const MessageNode* chainNode : dependencyChain)
            {
                selectedIds.insert(chainNode->id);
                result.selectedMessages.push_back(chainNode);
            }
            result.totalTokensUsed += chainTokens;
        }
    }

    std::sort(result.selectedMessages.begin(), result.selectedMessages.end(), [](const MessageNode* a, const MessageNode* b) {
        return a->turnIndex < b->turnIndex;
    });

    return result;
}

}