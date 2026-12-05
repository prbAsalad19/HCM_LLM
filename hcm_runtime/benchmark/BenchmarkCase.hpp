#pragma once

#include "core/ContextStore.hpp"
#include "core/Types.hpp"

#include <cstdint>
#include <unordered_set>
#include <vector>

namespace hcm 
{

struct BenchmarkCase
{
    uint32_t caseId = 0;

    ContextStore store;
    std::vector<TopicAssignment> activeTopics;
    RelevanceMap relevance;

    std::unordered_set<MessageID> goldSet;

    uint32_t tokenBudget = 0;
};

}
